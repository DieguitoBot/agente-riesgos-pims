"""Pruebas unitarias de capacidad asíncrona, calidad Qwen y fronteras de esquema."""
import copy
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch
from uuid import uuid4

from flask import Flask
import app as nativa
from config import obtener_configuracion
from db.entorno import sql_entorno
from llm.ollama_client import OllamaError, analizar_con_ollama, consultar_estado
from seguridad_vps import instalar
from skills.evaluacion_riesgo import evaluar_riesgo
from skills.reporte import generar_reporte, preparar_reporte
from tests.test_ollama_client import ANALISIS
import trabajos
import worker_riesgos

VPS = {
    'PIMS_ENTORNO': 'vps',
    'OLLAMA_URL': 'http://ollama-riesgos:11434',
    'PIMS_SERVICE_TOKEN': 's' * 40,
    'PIMS_DATABASE_URL': 'host=pims-postgres port=5432 dbname=pims user=pims_riesgos_app',
}

ENTRADA_VALIDA = {
    'descripcion': 'Los expedientes de matrícula quedan accesibles sin control de acceso por permisos excesivos.',
    'probabilidad': 3,
    'impacto': 4,
    'categorias': ['Datos académicos'],
    'rol_privacidad': 'responsable',
    'exigir_ia': True,
}


def _app_vps():
    aplicacion = Flask(__name__)
    instalar(aplicacion)
    aplicacion.add_url_rule('/api/evaluar', view_func=nativa.api_evaluar, methods=['POST'])
    aplicacion.add_url_rule('/api/evaluaciones/asincronas', view_func=nativa.api_crear_evaluacion_asincrona, methods=['POST'])
    aplicacion.add_url_rule('/api/evaluaciones/asincronas', view_func=nativa.api_listar_evaluaciones_asincronas, methods=['GET'])
    aplicacion.add_url_rule('/api/evaluaciones/asincronas/<trabajo_id>', view_func=nativa.api_consultar_evaluacion_asincrona, methods=['GET'])
    aplicacion.add_url_rule('/api/evaluaciones/asincronas/<trabajo_id>/cancelar', view_func=nativa.api_cancelar_evaluacion_asincrona, methods=['POST'])
    return aplicacion


def _trabajo_sintetico(estado='pendiente', *, reutilizado=False, evaluacion_id=None, resultado=None):
    tid = str(uuid4())
    oid = evaluacion_id or str(uuid4())
    return {
        'trabajo_id': tid,
        'estado': estado,
        'reutilizado': reutilizado,
        'evaluacion_id': evaluacion_id if estado == 'completado' else None,
        'evaluacion_objetivo_id': oid,
        'trazabilidad': {'request_id': str(uuid4()), 'correlation_id': None, 'execution_id': None, 'trabajo_id': tid},
        'creado_en': '2026-12-06T20:00:00+00:00',
        'actualizado_en': '2026-12-06T20:00:00+00:00',
        'iniciado_en': None,
        'finalizado_en': '2026-12-06T20:03:00+00:00' if estado in trabajos.ESTADOS_TERMINALES else None,
        'latido_en': None,
        'duracion_segundos': 151.5 if estado == 'completado' else None,
        'intentos': 1 if estado != 'pendiente' else 0,
        'max_intentos': 1,
        'tiempo_maximo_segundos': 1800,
        'cancelacion_solicitada': False,
        'cancelacion_solicitada_en': None,
        'consulta_url': f'/api/evaluaciones/asincronas/{tid}',
        'cancelar_url': f'/api/evaluaciones/asincronas/{tid}/cancelar',
        'reporte_url': f'/api/experimento/evaluaciones/{evaluacion_id}/reporte' if evaluacion_id and estado == 'completado' else None,
        'codigo_error': None,
        'error': None,
        'detalle_estado': 'ok',
        'resultado': resultado if estado == 'completado' else None,
    }


class TestAsincronoHTTPYContrato(unittest.TestCase):
    def test_rutas_asincronas_exigen_autenticacion_y_origen_en_vps(self):
        with patch.dict(os.environ, VPS, clear=True):
            cliente = _app_vps().test_client()
            self.assertEqual(cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA).status_code, 401)
            self.assertEqual(cliente.get('/api/evaluaciones/asincronas').status_code, 401)
            self.assertEqual(cliente.get(f'/api/evaluaciones/asincronas/{uuid4()}').status_code, 401)
            self.assertEqual(cliente.post(f'/api/evaluaciones/asincronas/{uuid4()}/cancelar').status_code, 401)
            auth = {'Authorization': 'Bearer ' + 's' * 40, 'Origin': 'https://malicioso.test'}
            self.assertEqual(cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA, headers=auth).status_code, 403)

    def test_creacion_202_idempotencia_conflicto_cola_llena_y_trazabilidad(self):
        auth = {'Authorization': 'Bearer ' + 's' * 40}
        req_id, corr_id, exec_id = str(uuid4()), str(uuid4()), str(uuid4())
        with patch.dict(os.environ, VPS, clear=True):
            cliente = _app_vps().test_client()
            # Sin Idempotency-Key en VPS -> 400.
            r = cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA, headers=auth)
            self.assertEqual(r.status_code, 400)
            # Idempotency-Key inválida -> 400.
            r = cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA,
                             headers={**auth, 'Idempotency-Key': 'corta'})
            self.assertEqual(r.status_code, 400)
            # Creación exitosa -> 202 + Location + Retry-After + actor/trazabilidad propagados.
            esperado = _trabajo_sintetico('pendiente')
            with patch('app.cola_trabajos.crear_trabajo', return_value=esperado) as crear:
                cab = {
                    **auth,
                    'Idempotency-Key': 'clave-idempotente-001',
                    'X-Request-ID': req_id,
                    'X-Correlation-ID': corr_id,
                    'X-Execution-ID': exec_id,
                }
                resp = cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA, headers=cab)
                self.assertEqual(resp.status_code, 202)
                self.assertEqual(resp.headers['Location'], esperado['consulta_url'])
                self.assertEqual(resp.headers['Retry-After'], '5')
                self.assertIsNone(resp.get_json()['resultado'])
                self.assertEqual(crear.call_args.kwargs['actor'], 'servicio:orquestador')
                self.assertEqual(crear.call_args.kwargs['clave_idempotencia'], 'clave-idempotente-001')
                self.assertEqual(crear.call_args.kwargs['trazabilidad'], {
                    'request_id': req_id, 'correlation_id': corr_id, 'execution_id': exec_id,
                })
            # Reutilización idempotente -> 202 + X-Idempotent-Replay.
            reutilizado = _trabajo_sintetico('pendiente', reutilizado=True)
            with patch('app.cola_trabajos.crear_trabajo', return_value=reutilizado):
                resp = cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA,
                                    headers={**auth, 'Idempotency-Key': 'clave-idempotente-001'})
                self.assertEqual(resp.status_code, 202)
                self.assertEqual(resp.headers.get('X-Idempotent-Replay'), 'true')
                self.assertTrue(resp.get_json()['reutilizado'])
            # Conflicto de idempotencia -> 409.
            with patch('app.cola_trabajos.crear_trabajo', side_effect=trabajos.ConflictoIdempotencia('distinto')):
                resp = cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA,
                                    headers={**auth, 'Idempotency-Key': 'clave-idempotente-001'})
                self.assertEqual(resp.status_code, 409)
                self.assertEqual(resp.get_json()['codigo'], 'conflicto_idempotencia')
            # Cola llena -> 429 + Retry-After.
            with patch('app.cola_trabajos.crear_trabajo', side_effect=trabajos.ColaLlena('cola llena')):
                resp = cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA,
                                    headers={**auth, 'Idempotency-Key': 'clave-idempotente-002'})
                self.assertEqual(resp.status_code, 429)
                self.assertEqual(resp.get_json()['codigo'], 'cola_llena')
                self.assertEqual(resp.headers['Retry-After'], '30')
            # Saturación de registro de idempotencia -> 429 + Retry-After: 60.
            with patch('app.cola_trabajos.crear_trabajo', side_effect=trabajos.RegistroIdempotenciaLleno('lleno')):
                resp = cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA,
                                    headers={**auth, 'Idempotency-Key': 'clave-idempotente-003'})
                self.assertEqual(resp.status_code, 429)
                self.assertEqual(resp.get_json()['codigo'], 'idempotencia_saturada')
                self.assertEqual(resp.headers['Retry-After'], '60')

    def test_consulta_y_cancelacion_honesta(self):
        auth = {'Authorization': 'Bearer ' + 's' * 40}
        with patch.dict(os.environ, VPS, clear=True):
            cliente = _app_vps().test_client()
            eval_id = str(uuid4())
            completado = _trabajo_sintetico(
                'completado', evaluacion_id=eval_id,
                resultado={'puntaje': 12, 'nivel': 'Alto', 'experimento_id': eval_id, 'fuentes_rag': []},
            )
            with patch('app.cola_trabajos.obtener_trabajo', return_value=completado):
                r = cliente.get(f"/api/evaluaciones/asincronas/{completado['trabajo_id']}", headers=auth)
                self.assertEqual(r.status_code, 200)
                self.assertNotIn('Retry-After', r.headers)
                self.assertEqual(r.get_json()['evaluacion_id'], eval_id)
                self.assertEqual(r.get_json()['resultado']['puntaje'], 12)
            with patch('app.cola_trabajos.obtener_trabajo', side_effect=trabajos.TrabajoNoEncontrado('no existe')):
                self.assertEqual(cliente.get(f'/api/evaluaciones/asincronas/{uuid4()}', headers=auth).status_code, 404)
            en_curso_cancel = {
                **_trabajo_sintetico('en_curso'),
                'cancelacion_solicitada': True,
                'cancelacion_remota_confirmada': False,
                'inferencia_iniciada': True,
                'mensaje': 'Cancelación solicitada; no se garantiza detención remota en Ollama.',
            }
            with patch('app.cola_trabajos.solicitar_cancelacion', return_value=(en_curso_cancel, 202)):
                r = cliente.post(f"/api/evaluaciones/asincronas/{en_curso_cancel['trabajo_id']}/cancelar", headers=auth)
                self.assertEqual(r.status_code, 202)
                self.assertFalse(r.get_json()['cancelacion_remota_confirmada'])
                self.assertTrue(r.get_json()['inferencia_iniciada'])

    def test_compatibilidad_sincrona_y_trazabilidad_local_en_asincrono(self):
        # Modo local conserva /api/evaluar y valida trazabilidad en rutas asíncronas.
        cliente = nativa.app.test_client()
        r = cliente.post('/api/evaluaciones/asincronas', json=ENTRADA_VALIDA,
                         headers={'X-Correlation-ID': 'no-es-uuid'})
        self.assertEqual(r.status_code, 400)
        with patch('app.evaluar_riesgo', return_value={'puntaje': 12, 'nivel': 'Alto', 'llm_disponible': True, 'reporte_ia_generado': False}):
            r_sync = cliente.post('/api/evaluar', json={'descripcion': ENTRADA_VALIDA['descripcion'], 'probabilidad': 3, 'impacto': 4})
            self.assertEqual(r_sync.status_code, 200)
            self.assertEqual(r_sync.get_json()['puntaje'], 12)


class TestWorkerLogicaYRecuperacion(unittest.TestCase):
    def test_worker_rechaza_credencial_mantenimiento_en_vps(self):
        with patch.dict(os.environ, {**VPS, 'PIMS_DATABASE_ADMIN_URL': 'dbname=pims'}, clear=True):
            with self.assertRaises(ValueError):
                worker_riesgos.validar_entorno_worker()

    def test_worker_reutiliza_evaluar_riesgo_y_completa_atomicamente(self):
        tid, oid, cid = uuid4(), uuid4(), uuid4()
        trabajo = {
            'id': tid, 'evaluacion_objetivo_id': oid, 'entrada': dict(ENTRADA_VALIDA),
            'trazabilidad': {'request_id': str(uuid4())}, 'request_id': uuid4(),
            'correlation_id': cid, 'execution_id': None,
        }
        salida_ia = {'puntaje': 12, 'nivel': 'Alto', 'llm_disponible': True, 'reporte_ia_generado': True}
        with patch('worker_riesgos.trabajos.cancelacion_pedida', return_value=False), \
             patch('worker_riesgos.trabajos.renovar_latido', return_value=True), \
             patch('worker_riesgos.trabajos.completar_trabajo_atomico', return_value=str(oid)) as completar:
            estado = worker_riesgos.procesar_trabajo(
                trabajo, 'worker-1', evaluador=lambda **kw: dict(salida_ia, evaluacion_id=kw['evaluacion_id']),
                latido_segundos=5, arrendamiento_segundos=30,
            )
            self.assertEqual(estado, 'completado')
            res_enviado = completar.call_args.args[2]
            self.assertEqual(res_enviado['evaluacion_id'], str(oid))
            self.assertEqual(res_enviado['trazabilidad']['correlation_id'], str(cid))
            self.assertEqual(res_enviado['trazabilidad']['trabajo_id'], str(tid))

    def test_worker_fallo_inferencia_y_conciliacion_tras_error_persistencia(self):
        tid, oid = uuid4(), uuid4()
        trabajo = {
            'id': tid, 'evaluacion_objetivo_id': oid, 'entrada': dict(ENTRADA_VALIDA),
            'trazabilidad': {}, 'request_id': uuid4(), 'correlation_id': None, 'execution_id': None,
        }
        # 1) Excepción en inferencia -> fallido sin persistir.
        with patch('worker_riesgos.trabajos.cancelacion_pedida', return_value=False), \
             patch('worker_riesgos.trabajos.marcar_fallido', return_value='fallido') as fallar:
            estado = worker_riesgos.procesar_trabajo(
                trabajo, 'worker-1', evaluador=lambda **_kw: (_ for _ in ()).throw(RuntimeError('boom')),
                latido_segundos=5, arrendamiento_segundos=30,
            )
            self.assertEqual(estado, 'fallido')
            self.assertEqual(fallar.call_args.args[2], 'error_inferencia')

        # 2) Error tras persistencia pero evaluación ya guardada -> conciliado a completado.
        salida_ia = {'puntaje': 12, 'nivel': 'Alto', 'llm_disponible': True, 'reporte_ia_generado': True}
        with patch('worker_riesgos.trabajos.cancelacion_pedida', return_value=False), \
             patch('worker_riesgos.trabajos.completar_trabajo_atomico', side_effect=RuntimeError('ack perdido')), \
             patch('worker_riesgos.trabajos.marcar_fallido', return_value='conciliado') as fallar:
            estado = worker_riesgos.procesar_trabajo(
                trabajo, 'worker-1', evaluador=lambda **_kw: dict(salida_ia),
                latido_segundos=5, arrendamiento_segundos=30,
            )
            self.assertEqual(estado, 'completado')
            self.assertEqual(fallar.call_args.args[2], 'error_persistencia')

        # 3) Cancelación antes de invocar Ollama -> cancelado sin llamar evaluador.
        llamado = []
        with patch('worker_riesgos.trabajos.cancelacion_pedida', return_value=True), \
             patch('worker_riesgos.trabajos.marcar_cancelado_antes_inferencia', return_value=True):
            estado = worker_riesgos.procesar_trabajo(
                trabajo, 'worker-1', evaluador=lambda **_kw: llamado.append(1),
                latido_segundos=5, arrendamiento_segundos=30,
            )
            self.assertEqual(estado, 'cancelado')
            self.assertEqual(llamado, [])


class TestCalidadQwenYEsquemaUnico(unittest.TestCase):
    def test_ollama_think_configurable_y_validado(self):
        contexto = {'descripcion': 'Datos sin control de acceso', 'modelo_solicitado': 'qwen3.5:4b-q4_K_M'}
        for valor, esperado in (('auto', False), ('false', False), ('true', True)):
            with self.subTest(think=valor), \
                 patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M', 'OLLAMA_THINK': valor}), \
                 patch('llm.ollama_client._solicitar', return_value={'done': True, 'message': {'content': json.dumps(ANALISIS)}}) as pedir:
                analizar_con_ollama(contexto)
                solicitud = pedir.call_args.kwargs['json']
                self.assertIs(solicitud['think'], esperado)
                if not esperado:
                    self.assertEqual(solicitud['options']['temperature'], 0.2)
                else:
                    self.assertEqual(solicitud['options']['temperature'], 0)
        with patch.dict(os.environ, {'OLLAMA_THINK': 'invalido'}):
            with self.assertRaises(ValueError):
                obtener_configuracion()
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M', 'OLLAMA_THINK': 'false'}), \
             patch('llm.ollama_client._solicitar', return_value={'models': [{'name': 'qwen3.5:4b-q4_K_M'}]}):
            self.assertEqual(consultar_estado()['think_configurado'], 'false')

    def test_calidad_integral_json_citas_referencias_planes_reportes_y_riskoutput(self):
        analisis = copy.deepcopy(ANALISIS)
        cita_rag = 'Los accesos a los registros académicos deben limitarse a personal autorizado con rol vigente.'
        cita_ley = 'El titular del banco de datos personales debe adoptar medidas técnicas y organizativas de seguridad.'
        cita_iso = 'La organización debe controlar el acceso a la información personal conforme a responsabilidades asignadas.'
        analisis['referencias_rag'] = [{
            'riesgo': 'Acceso no autorizado', 'fuente_id': 'F1',
            'evidencia': 'sin control de acceso', 'cita': cita_rag,
            'aplicacion': 'Aplicar control de acceso basado en roles y revisión periódica.',
        }]
        analisis['referencias_ley'] = [{
            'riesgo': 'Acceso no autorizado', 'articulo': '9',
            'evidencia': 'sin control de acceso', 'cita_normativa': cita_ley,
            'motivo': 'Seguridad de datos personales', 'evidencia_requerida': 'Registro de permisos',
        }]
        analisis['referencias_iso'] = [{
            'riesgo': 'Acceso no autorizado', 'control': 'A.1.2.1',
            'evidencia': 'sin control de acceso', 'cita_normativa': cita_iso,
            'motivo': 'Control de acceso por rol', 'evidencia_requerida': 'Matriz de roles',
        }]
        analisis['indicadores_riesgo'] = [{
            'riesgo': 'Acceso no autorizado', 'indicador': 'Cuentas sin rol autorizado',
            'evidencia': 'sin control de acceso',
            'formula': 'cuentas_sin_rol / cuentas_activas * 100',
            'fuente_datos': 'Registro de identidad institucional',
            'frecuencia': 'Mensual', 'umbral_propuesto': '0%',
        }]
        iso_ctx = {
            'estado': 'recuperado', 'sha256': 'a' * 64, 'mensaje': 'OK',
            'fragmentos': [{
                'control': 'A.1.2.1', 'archivo': 'ISO_IEC_27701_2025.md', 'pagina': 42, 'linea': 120,
                'sha256': 'a' * 64, 'version': '2025', 'texto': cita_iso,
            }],
        }
        ley_ctx = {
            'estado': 'recuperado', 'sha256': 'b' * 64, 'mensaje': 'OK',
            'fragmentos': [{
                'articulo': '9', 'titulo': 'Principio de seguridad', 'archivo': 'Ley-29733.md', 'linea': 88,
                'sha256': 'b' * 64, 'texto': 'Artículo 9. Principio de seguridad\n' + cita_ley,
            }],
        }
        rag_ctx = {
            'estado': 'recuperado', 'mensaje': 'OK',
            'fragmentos': [{
                'id': 'F1', 'archivo': 'PIMS-POL-01.md', 'codigo_documental': 'PIMS-POL-01',
                'version': '1.0', 'sha256': 'c' * 64, 'localizador': 'Sección 4', 'pagina': 4,
                'fragmento': 1, 'categoria': 'institucional', 'texto': cita_rag, 'similitud': 0.81,
            }],
        }
        eval_id = str(uuid4())
        with patch('skills.evaluacion_riesgo.recuperar_contexto', return_value=iso_ctx), \
             patch('skills.evaluacion_riesgo.recuperar_contexto_legal', return_value=ley_ctx), \
             patch('rag.recuperar_contexto.recuperar_contexto_rag', return_value=rag_ctx), \
             patch('db.repositorio.leer_soa', return_value={'controles': [], 'version': '0.3', 'sha256': 'd' * 64}), \
             patch('skills.evaluacion_riesgo.analizar_con_ollama', return_value=analisis):
            resultado = evaluar_riesgo(
                descripcion=ENTRADA_VALIDA['descripcion'],
                probabilidad=3, impacto=4, categorias=['Datos académicos'],
                rol_privacidad='responsable', evaluacion_id=eval_id,
            )
        # 1) Integridad JSON, UUID determinista y contrato RiskOutput (puntaje int 1..25 + experimento_id).
        self.assertEqual(resultado['evaluacion_id'], eval_id)
        self.assertEqual(resultado['puntaje'], 12)
        self.assertEqual(resultado['nivel'], 'Alto')
        self.assertTrue(resultado['llm_disponible'])
        self.assertTrue(resultado['reporte_ia_generado'])
        self.assertIs(type(resultado['puntaje']), int)
        self.assertTrue(1 <= resultado['puntaje'] <= 25)
        # 2) Citas, referencias y procedencia SHA-256 conservadas.
        self.assertEqual(len(resultado['referencias_rag']), 1)
        self.assertEqual(resultado['referencias_rag'][0]['sha256'], 'c' * 64)
        self.assertEqual(len(resultado['referencias_ley']), 1)
        self.assertEqual(resultado['referencias_ley'][0]['articulo'], '9')
        self.assertEqual(len(resultado['indicadores_riesgo']), 1)
        # 3) Plan de tratamiento y reportes conservan UUID, citas, medidas y estado humano.
        self.assertEqual(resultado['analisis_ia']['riesgos_identificados'][0]['prioridad'], 'alta')
        reporte_txt = generar_reporte(resultado)
        self.assertIn(eval_id, reporte_txt)
        self.assertIn(cita_rag, reporte_txt)
        self.assertIn(cita_ley, reporte_txt)
        self.assertIn('Definir roles de acceso', reporte_txt)
        self.assertIn('BORRADOR', reporte_txt)
        doc_html = preparar_reporte(resultado)
        self.assertEqual(doc_html['identificador'], eval_id)
        self.assertGreaterEqual(len(doc_html['referencias']), 2)

    def test_sql_asincrono_solo_accede_al_esquema_riesgos_en_vps(self):
        raiz = Path(__file__).resolve().parents[1]
        ddl_v2 = (raiz / 'db' / 'trabajos.sql').read_text(encoding='utf-8')
        ddl_v3 = (raiz / 'db' / 'trabajos_v3.sql').read_text(encoding='utf-8')
        codigo_trabajos = (raiz / 'trabajos.py').read_text(encoding='utf-8')
        for prohibido in ('core.', 'public.', 'incidentes.', 'dsar.', 'terceros.', 'evidencias.', 'consentimientos.', 'soa_studio.'):
            self.assertNotIn(prohibido, ddl_v2.lower())
            self.assertNotIn(prohibido, ddl_v3.lower())
            self.assertNotIn(prohibido, codigo_trabajos.lower())
        with patch.dict(os.environ, VPS, clear=True):
            for ddl in (ddl_v2, ddl_v3):
                traducido = sql_entorno(ddl).as_string()
                self.assertNotIn('gestitel_experimental', traducido)
                self.assertNotIn('pims_riesgos', traducido)
                sin_comentarios = '\n'.join(l for l in traducido.splitlines() if not l.lstrip().startswith('--'))
                esquemas = set(re.findall(r'([A-Za-z0-9_"]+)(?=\.[a-z_]+\b)', sin_comentarios))
                self.assertEqual(esquemas, {'"riesgos"'})

    def test_autorizacion_por_actor_en_consulta_y_cancelacion(self):
        auth = {'Authorization': 'Bearer ' + 's' * 40}
        tid = str(uuid4())
        with patch.dict(os.environ, VPS, clear=True):
            cliente = _app_vps().test_client()
            with patch('app.cola_trabajos.obtener_trabajo', side_effect=trabajos.AccesoDenegadoTrabajo('denegado')) as obt:
                r = cliente.get(f'/api/evaluaciones/asincronas/{tid}', headers=auth)
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.get_json()['codigo'], 'acceso_denegado')
                self.assertEqual(obt.call_args.kwargs['actor'], 'servicio:orquestador')
            with patch('app.cola_trabajos.solicitar_cancelacion', side_effect=trabajos.AccesoDenegadoTrabajo('denegado')) as can:
                r = cliente.post(f'/api/evaluaciones/asincronas/{tid}/cancelar', headers=auth)
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.get_json()['codigo'], 'acceso_denegado')
                self.assertEqual(can.call_args.kwargs['actor'], 'servicio:orquestador')

    def test_plazo_efectivo_acota_timeout_ollama_y_embeddings(self):
        import requests
        from config import TiempoTrabajoExcedido, plazo_ejecucion
        from rag.embeddings import generar_embeddings

        contexto = {'descripcion': 'Datos sin control de acceso', 'modelo_solicitado': 'qwen3.5:4b-q4_K_M'}
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M', 'OLLAMA_TIMEOUT': '900'}), \
             patch('llm.ollama_client.requests.Session') as mock_sess:
            inst = mock_sess.return_value.__enter__.return_value
            inst.request.return_value.status_code = 200
            inst.request.return_value.json.return_value = {'done': True, 'message': {'content': json.dumps(ANALISIS)}}
            with plazo_ejecucion(2.0):
                analizar_con_ollama(contexto)
            timeout_pasado = inst.request.call_args.kwargs['timeout']
            self.assertLessEqual(timeout_pasado[1], 2.0)

        # Vencimiento durante llamada bloqueante /api/chat -> TiempoTrabajoExcedido(inferencia_iniciada=True)
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M', 'OLLAMA_TIMEOUT': '900'}), \
             patch('llm.ollama_client.requests.Session') as mock_sess:
            inst = mock_sess.return_value.__enter__.return_value
            def _lento(*_a, **_kw):
                import time
                time.sleep(0.15)
                raise requests.Timeout('timeout local')
            inst.request.side_effect = _lento
            with plazo_ejecucion(0.1), self.assertRaises(TiempoTrabajoExcedido) as cm:
                analizar_con_ollama(contexto)
            self.assertTrue(cm.exception.inferencia_iniciada)

        # Vencimiento antes de embedding -> TiempoTrabajoExcedido(inferencia_iniciada=False)
        with plazo_ejecucion(0.01):
            import time
            time.sleep(0.06)
            with self.assertRaises(TiempoTrabajoExcedido) as cm:
                generar_embeddings(['texto de prueba'], consulta=True)
            self.assertFalse(cm.exception.inferencia_iniciada)

    def test_worker_respeta_exclusion_global_y_marca_interrumpido_en_timeout_remoto(self):
        from contextlib import nullcontext
        from config import TiempoTrabajoExcedido
        # Si POST /api/evaluar tiene la exclusión global, el worker no reclama trabajos.
        with patch('worker_riesgos.trabajos.recuperar_trabajos_interrumpidos', return_value={'conciliados': [], 'interrumpidos': [], 'expirados_cola': []}), \
             patch('worker_riesgos.trabajos.exclusion_evaluacion_global', return_value=nullcontext(False)), \
             patch('worker_riesgos.trabajos.reclamar_siguiente_trabajo') as reclamar:
            self.assertIsNone(worker_riesgos.ejecutar_ciclo('w-1'))
            reclamar.assert_not_called()

        # Timeout durante inferencia iniciada -> marcar_interrumpido (no afirmar cancelación remota).
        tid, oid = uuid4(), uuid4()
        trabajo = {
            'id': tid, 'evaluacion_objetivo_id': oid, 'entrada': dict(ENTRADA_VALIDA),
            'trazabilidad': {}, 'request_id': uuid4(), 'correlation_id': None, 'execution_id': None,
            'tiempo_maximo_segundos': 30,
        }
        with patch('worker_riesgos.trabajos.cancelacion_pedida', return_value=False), \
             patch('worker_riesgos.trabajos.marcar_interrumpido', return_value='interrumpido') as interr:
            estado = worker_riesgos.procesar_trabajo(
                trabajo, 'w-1',
                evaluador=lambda **_kw: (_ for _ in ()).throw(TiempoTrabajoExcedido('timeout remoto', inferencia_iniciada=True)),
                latido_segundos=5, arrendamiento_segundos=30,
            )
            self.assertEqual(estado, 'interrumpido')
            self.assertEqual(interr.call_args.args[2], 'tiempo_maximo_excedido')

    def test_comparador_embeddings_sintetico(self):
        import tempfile
        from mantenimiento.comparar_embeddings import DOCUMENTOS_SONDA, CONSULTAS_SONDA, comparar_sondas
        with tempfile.TemporaryDirectory() as tmp:
            p1, p2 = Path(tmp) / 'ref.json', Path(tmp) / 'obj.json'
            vecs_d = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [0.7, 0.7, 0.0], [0.0, 0.7, 0.7]]
            vecs_q = [[0.99, 0.01, 0.0], [0.01, 0.99, 0.0], [0.0, 0.01, 0.99]]
            base = {'info': {'modelo': 'embeddinggemma', 'version_ollama': '0.35.0', 'digest': 'sha256:abc'},
                    'dimension': 3, 'documentos': DOCUMENTOS_SONDA, 'consultas': CONSULTAS_SONDA,
                    'vectores_documentos': vecs_d, 'vectores_consultas': vecs_q}
            p1.write_text(json.dumps(base), encoding='utf-8')
            p2.write_text(json.dumps({**base, 'info': {**base['info'], 'version_ollama': '0.40.21'}}), encoding='utf-8')
            res = comparar_sondas(str(p1), str(p2))
            self.assertTrue(res['digests_coinciden'])
            self.assertEqual(res['recuperacion_mixta_ref_docs_vs_obj_queries']['acuerdo_top1'], 3)
            self.assertFalse(res['reindexacion_automatica'])

    def test_rev01_diferencia_transporte_timeout_y_formato_sin_reintentar_timeout(self):
        import requests
        from llm.ollama_client import OllamaFormatoError, OllamaTimeoutError, OllamaTransporteError

        contexto = {'descripcion': 'Datos sin control de acceso', 'modelo_solicitado': 'qwen3.5:4b-q4_K_M'}
        # 1) Timeout -> OllamaTimeoutError, exactamente 1 intento (sin reenvío).
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M', 'OLLAMA_TIMEOUT': '120'}), \
             patch('llm.ollama_client.requests.Session') as mock_sess:
            inst = mock_sess.return_value.__enter__.return_value
            inst.request.side_effect = requests.Timeout('timeout remoto')
            with self.assertRaises(OllamaTimeoutError):
                analizar_con_ollama(contexto)
            self.assertEqual(inst.request.call_count, 1)

        # 2) Error de transporte -> OllamaTransporteError, exactamente 1 intento.
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M', 'OLLAMA_TIMEOUT': '120'}), \
             patch('llm.ollama_client.requests.Session') as mock_sess:
            inst = mock_sess.return_value.__enter__.return_value
            inst.request.side_effect = requests.ConnectionError('sin conexión')
            with self.assertRaises(OllamaTransporteError):
                analizar_con_ollama(contexto)
            self.assertEqual(inst.request.call_count, 1)

        # 3) Error de formato -> OllamaFormatoError permite 1 reintento de reparación y se recupera.
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M', 'OLLAMA_TIMEOUT': '120'}), \
             patch('llm.ollama_client.requests.Session') as mock_sess:
            inst = mock_sess.return_value.__enter__.return_value
            r_bad = unittest.mock.MagicMock(status_code=200)
            r_bad.json.return_value = {'done': True, 'message': {'content': '{"incompleto": true}'}}
            r_ok = unittest.mock.MagicMock(status_code=200)
            r_ok.json.return_value = {'done': True, 'message': {'content': json.dumps(ANALISIS)}}
            inst.request.side_effect = [r_bad, r_ok]
            self.assertEqual(analizar_con_ollama(contexto), ANALISIS)
            self.assertEqual(inst.request.call_count, 2)

        # 4) Dos errores de formato -> OllamaFormatoError tras 2 intentos.
        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M', 'OLLAMA_TIMEOUT': '120'}), \
             patch('llm.ollama_client.requests.Session') as mock_sess:
            inst = mock_sess.return_value.__enter__.return_value
            r_bad = unittest.mock.MagicMock(status_code=200)
            r_bad.json.return_value = {'done': True, 'message': {'content': 'no-json'}}
            inst.request.return_value = r_bad
            with self.assertRaises(OllamaFormatoError):
                analizar_con_ollama(contexto)
            self.assertEqual(inst.request.call_count, 2)

        # 5) Worker marca interrumpido (no fallido) cuando Ollama devolvió timeout incierto.
        tid, oid = uuid4(), uuid4()
        trabajo = {
            'id': tid, 'evaluacion_objetivo_id': oid, 'entrada': dict(ENTRADA_VALIDA),
            'trazabilidad': {}, 'request_id': uuid4(), 'correlation_id': None, 'execution_id': None,
            'tiempo_maximo_segundos': 120,
        }
        salida_timeout = {'llm_disponible': False, 'reporte_ia_generado': False,
                          'timeout_remoto_incierto': True, 'mensaje': 'Timeout Ollama'}
        with patch('worker_riesgos.trabajos.cancelacion_pedida', return_value=False), \
             patch('worker_riesgos.trabajos.marcar_interrumpido', return_value='interrumpido') as interr:
            estado = worker_riesgos.procesar_trabajo(
                trabajo, 'w-1', evaluador=lambda **_kw: dict(salida_timeout),
                latido_segundos=5, arrendamiento_segundos=30,
            )
            self.assertEqual(estado, 'interrumpido')
            self.assertEqual(interr.call_args.args[2], 'timeout_ollama_incierto')

    def test_rev02_matriz_permisos_historicos_servicio_vs_ui(self):
        import base64
        entorno = {**VPS, 'PIMS_UI_USER': 'admin_ui', 'PIMS_UI_PASSWORD': 'u' * 40}
        auth_srv = {'Authorization': 'Bearer ' + 's' * 40}
        auth_ui = {'Authorization': 'Basic ' + base64.b64encode(('admin_ui:' + 'u' * 40).encode()).decode()}
        eval_id = str(uuid4())
        detalle_mock = {'id': eval_id, 'creado': '2026-12-06', 'resultado': {'puntaje': 12},
                        'reporte_base': 'base', 'planes': []}
        with patch.dict(os.environ, entorno, clear=True):
            app = Flask(__name__)
            instalar(app)
            app.add_url_rule('/api/experimento/evaluaciones', view_func=nativa.historial, methods=['GET'])
            app.add_url_rule('/api/experimento/evaluaciones/<evaluacion>', view_func=nativa.detalle_experimental, methods=['GET'])
            app.add_url_rule('/api/experimento/evaluaciones/<evaluacion>/reporte', view_func=nativa.exportar_experimento, methods=['GET'])
            app.add_url_rule('/api/experimento/planes/<int:plan_id>/cambios', view_func=nativa.historial_cambios_plan, methods=['GET'])
            app.add_url_rule('/api/experimento/planes/<int:plan_id>', view_func=nativa.editar_plan, methods=['PUT'])
            cliente = app.test_client()
            with patch('app.gestion.listar_evaluaciones', return_value=[]), \
                 patch('app.gestion.obtener_evaluacion', return_value=detalle_mock), \
                 patch('app.gestion.comparar', return_value={}), \
                 patch('app.gestion.listar_cambios_plan', return_value=[]), \
                 patch('app.gestion.actualizar_plan', return_value={'id': 1, 'version': 2}) as actualizar:
                # Lecturas autorizadas para servicio:orquestador y UI.
                for auth in (auth_srv, auth_ui):
                    self.assertEqual(cliente.get('/api/experimento/evaluaciones', headers=auth).status_code, 200)
                    self.assertEqual(cliente.get(f'/api/experimento/evaluaciones/{eval_id}', headers=auth).status_code, 200)
                    self.assertEqual(cliente.get(f'/api/experimento/evaluaciones/{eval_id}/reporte?formato=base', headers=auth).status_code, 200)
                    self.assertEqual(cliente.get('/api/experimento/planes/1/cambios', headers=auth).status_code, 200)
                # Escritura de planes DENEGADA para servicio:orquestador (403) y AUTORIZADA para UI (200).
                r_den = cliente.put('/api/experimento/planes/1', json={'version': 1}, headers=auth_srv)
                self.assertEqual(r_den.status_code, 403)
                self.assertEqual(r_den.get_json()['codigo'], 'permiso_insuficiente')
                actualizar.assert_not_called()
                r_ok = cliente.put('/api/experimento/planes/1', json={'version': 1}, headers=auth_ui)
                self.assertEqual(r_ok.status_code, 200)
                actualizar.assert_called_once()
