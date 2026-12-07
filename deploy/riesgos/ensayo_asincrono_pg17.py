"""Pruebas reales sobre PostgreSQL 17 aislado para la capacidad asíncrona V3.

Se ejecuta exclusivamente dentro de la red efímera interna creada por ensayar.py.
Verifica: migración incremental idempotente v2, ausencia de acceso a otros esquemas,
permisos mínimos y RLS, autenticación, idempotencia, conflicto, concurrencia,
cola llena, reinicio/caída del worker (antes y después de persistir), fallo en
inferencia, rollback atómico ante fallo en persistencia, recuperación de resultado,
conservación de 4 reportes, compatibilidad síncrona y contrato RiskOutput.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import sys
import time
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb

from config import TiempoTrabajoExcedido
from db.traslado import inventariar
from db.vps import migrar_asincrono, permisos
from demo import crear_resultado_demo
import experimento as gestion
import trabajos
import worker_riesgos


def abrir(base='pims', usuario='postgres'):
    return psycopg.connect(host='pims-postgres', dbname=base, user=usuario)


def _resultado_ia_valido(eval_id):
    res = crear_resultado_demo()
    res['evaluacion_id'] = str(eval_id)
    res['llm_disponible'] = True
    res['reporte_ia_generado'] = True
    res['modo'] = 'ollama'
    return res


def probar_asincrono_pg17():
    os.environ['PIMS_ENTORNO'] = 'vps'
    os.environ['PIMS_DATABASE_URL'] = 'host=pims-postgres port=5432 dbname=pims user=pims_riesgos_app'
    os.environ['PIMS_SERVICE_TOKEN'] = 'token-sintetico-exclusivo-del-ensayo-000000000'
    os.environ['PIMS_UI_USER'] = 'operador_ensayo'
    os.environ['PIMS_UI_PASSWORD'] = 'clave-ui-sintetica-exclusiva-del-ensayo-000000'
    os.environ['OLLAMA_URL'] = 'http://ollama-riesgos:11434'
    os.environ['PIMS_ASYNC_MAX_COLA'] = '5'

    # 1) Migración incremental v2 idempotente sobre base restaurada con datos previos.
    with abrir('pims', 'postgres') as con:
        inventario_antes = inventariar(con, True)
        # Crear un esquema ajeno simulado para verificar aislamiento estricto.
        con.execute('CREATE SCHEMA IF NOT EXISTS core')
        con.execute('REVOKE ALL ON SCHEMA core FROM PUBLIC')
        con.execute('CREATE TABLE IF NOT EXISTS core.executions (id uuid PRIMARY KEY)')
        con.execute('REVOKE ALL ON TABLE core.executions FROM PUBLIC')

    with abrir('pims', 'pims_riesgos_mantenimiento') as con:
        migrar_asincrono(con)
        migrar_asincrono(con)  # Idempotente en segunda ejecución (v2+v3).
        assert con.execute('SELECT count(*) FROM riesgos._migraciones WHERE version IN (2,3)').fetchone()[0] == 2
        # Verificar rechazo ante deriva estructural fuera de migración (en tablas v2 y v3).
        for tabla_deriva in ('trabajos_evaluacion', 'trabajos_idempotencia'):
            try:
                with con.transaction():
                    con.execute(f'ALTER TABLE riesgos.{tabla_deriva} ADD COLUMN deriva_sintetica text')
                    migrar_asincrono(con)
            except ValueError:
                pass
            else:
                raise AssertionError(f'Debe rechazar deriva estructural en {tabla_deriva}.')
        migrar_asincrono(con)

    # Las 7 tablas nativas migradas permanecen 100% intactas; ahora hay 10 tablas con RLS.
    with abrir('pims', 'postgres') as con:
        assert inventariar(con, True) == inventario_antes
        rls_total = con.execute("SELECT count(*) FROM pg_tables WHERE schemaname='riesgos' AND rowsecurity").fetchone()[0]
        assert rls_total == 10, f'Esperadas 10 tablas con RLS, encontradas {rls_total}'

    # 2) Ausencia de acceso a otros esquemas y permisos mínimos en tablas asíncronas.
    with abrir('pims', 'pims_riesgos_app') as con:
        assert not con.execute("SELECT has_schema_privilege(current_user, 'core', 'USAGE')").fetchone()[0]
        try:
            with con.transaction():
                con.execute('SELECT * FROM core.executions')
        except psycopg.errors.InsufficientPrivilege:
            pass
        else:
            raise AssertionError('pims_riesgos_app no debe poder leer core.executions')
        assert not con.execute("SELECT has_table_privilege(current_user, 'riesgos.trabajos_evaluacion_eventos', 'UPDATE')").fetchone()[0]
        assert not con.execute("SELECT has_table_privilege(current_user, 'riesgos.trabajos_evaluacion_eventos', 'DELETE')").fetchone()[0]
        assert not con.execute("SELECT has_table_privilege(current_user, 'riesgos.evaluaciones', 'UPDATE')").fetchone()[0]
        assert not con.execute("SELECT has_table_privilege(current_user, 'riesgos.evaluaciones', 'DELETE')").fetchone()[0]

    # 3) HTTP: Autenticación, creación 202, idempotencia, conflicto 409 y aislamiento por identidad.
    import importlib
    import app as modulo_app
    importlib.reload(modulo_app)
    cliente = modulo_app.app.test_client()
    auth_srv = {'Authorization': 'Bearer ' + os.environ['PIMS_SERVICE_TOKEN']}
    auth_ui = {
        'Authorization': 'Basic ' + base64.b64encode(
            (os.environ['PIMS_UI_USER'] + ':' + os.environ['PIMS_UI_PASSWORD']).encode()
        ).decode()
    }
    entrada = {
        'descripcion': 'Expedientes académicos expuestos sin control de acceso y con permisos excesivos.',
        'probabilidad': 3,
        'impacto': 4,
        'categorias': ['Datos académicos'],
        'rol_privacidad': 'responsable',
        'exigir_ia': True,
    }
    assert cliente.post('/api/evaluaciones/asincronas', json=entrada).status_code == 401
    assert cliente.post('/api/evaluaciones/asincronas', json=entrada, headers=auth_srv).status_code == 400

    req_id, corr_id, exec_id = str(uuid4()), str(uuid4()), str(uuid4())
    cab_srv = {
        **auth_srv,
        'Idempotency-Key': 'pg17-idem-key-0001',
        'X-Request-ID': req_id,
        'X-Correlation-ID': corr_id,
        'X-Execution-ID': exec_id,
    }
    r1 = cliente.post('/api/evaluaciones/asincronas', json=entrada, headers=cab_srv)
    assert r1.status_code == 202
    j1 = r1.get_json()
    assert j1['estado'] == 'pendiente' and j1['resultado'] is None and not j1['reutilizado']
    assert j1['trazabilidad']['request_id'] == req_id
    assert j1['trazabilidad']['correlation_id'] == corr_id
    assert j1['trazabilidad']['execution_id'] == exec_id

    # Reutilización idempotente devuelve el mismo trabajo sin duplicar.
    r1_dup = cliente.post('/api/evaluaciones/asincronas', json=entrada, headers=cab_srv)
    assert r1_dup.status_code == 202
    assert r1_dup.headers.get('X-Idempotent-Replay') == 'true'
    assert r1_dup.get_json()['trabajo_id'] == j1['trabajo_id']
    assert r1_dup.get_json()['reutilizado'] is True

    # Reutilización con datos diferentes -> 409.
    r1_conf = cliente.post('/api/evaluaciones/asincronas', json={**entrada, 'impacto': 5}, headers=cab_srv)
    assert r1_conf.status_code == 409 and r1_conf.get_json()['codigo'] == 'conflicto_idempotencia'

    # Misma clave con otra identidad autorizada (Basic UI) -> trabajo distinto permitido.
    r_ui = cliente.post('/api/evaluaciones/asincronas', json=entrada, headers={**auth_ui, 'Idempotency-Key': 'pg17-idem-key-0001'})
    assert r_ui.status_code == 202
    assert r_ui.get_json()['trabajo_id'] != j1['trabajo_id']

    # Autorización por identidad: UI no puede consultar ni cancelar trabajos de servicio:orquestador (403).
    assert cliente.get(f"/api/evaluaciones/asincronas/{j1['trabajo_id']}", headers=auth_ui).status_code == 403
    assert cliente.post(f"/api/evaluaciones/asincronas/{j1['trabajo_id']}/cancelar", headers=auth_ui).status_code == 403
    lista_ui = cliente.get('/api/evaluaciones/asincronas', headers=auth_ui).get_json()['trabajos']
    assert all(t['trabajo_id'] != j1['trabajo_id'] for t in lista_ui)
    assert any(t['trabajo_id'] == r_ui.get_json()['trabajo_id'] for t in lista_ui)

    # RLS impide borrar un trabajo pendiente desde pims_riesgos_app.
    with abrir('pims', 'pims_riesgos_app') as con:
        borrados = con.execute('DELETE FROM riesgos.trabajos_evaluacion WHERE id=%s RETURNING id', (j1['trabajo_id'],)).fetchall()
        assert len(borrados) == 0

    # Cancelar el trabajo de UI mientras está pendiente -> 200 cancelación confirmada antes de inferencia.
    r_cancel = cliente.post(f"/api/evaluaciones/asincronas/{r_ui.get_json()['trabajo_id']}/cancelar", headers=auth_ui)
    assert r_cancel.status_code == 200
    assert r_cancel.get_json()['estado'] == 'cancelado'
    assert r_cancel.get_json()['cancelacion_remota_confirmada'] is True
    assert r_cancel.get_json()['inferencia_iniciada'] is False

    # 4) Concurrencia: admisión idempotente concurrente y límite de cola llena (429).
    os.environ['PIMS_ASYNC_MAX_COLA'] = '2'  # Ya existe j1 pendiente (1/2).
    with ThreadPoolExecutor(max_workers=6) as pool:
        futuros = [
            pool.submit(
                trabajos.crear_trabajo, entrada,
                actor='servicio:orquestador', clave_idempotencia='pg17-race-idem-0002',
            )
            for _ in range(6)
        ]
        resultados_race = [f.result() for f in futuros]
    ids_race = {x['trabajo_id'] for x in resultados_race}
    assert len(ids_race) == 1, f'Carrera idempotente creó duplicados: {ids_race}'

    # Ahora hay 2 trabajos pendientes (j1 + race); un 3º debe recibir 429 cola llena.
    r_llena = cliente.post('/api/evaluaciones/asincronas', json=entrada,
                           headers={**auth_srv, 'Idempotency-Key': 'pg17-cola-llena-0003'})
    assert r_llena.status_code == 429 and r_llena.get_json()['codigo'] == 'cola_llena'

    # 5) Concurrencia de workers: 4 reclamadores simultáneos -> solo 1 obtiene trabajo (límite 1 activo).
    with ThreadPoolExecutor(max_workers=4) as pool:
        reclamados = [f.result() for f in [pool.submit(trabajos.reclamar_siguiente_trabajo, f'w-{i}') for i in range(4)]]
    exitosos = [x for x in reclamados if x is not None]
    assert len(exitosos) == 1, f'Más de un trabajo activo reclamado: {len(exitosos)}'
    trabajo_activo = exitosos[0]
    assert str(trabajo_activo['id']) == j1['trabajo_id']

    # Candado exclusivo de worker rechaza una segunda instancia.
    candado1 = worker_riesgos.adquirir_candado_worker()
    try:
        try:
            worker_riesgos.adquirir_candado_worker()
        except RuntimeError:
            pass
        else:
            raise AssertionError('Segundo worker no debe adquirir el candado exclusivo.')
    finally:
        candado1.close()

    # Cancelación sobre trabajo en_curso -> 202 honesto (sin afirmar cancelación remota).
    r_cancel_activo = cliente.post(f"/api/evaluaciones/asincronas/{j1['trabajo_id']}/cancelar", headers=auth_srv)
    assert r_cancel_activo.status_code == 202
    assert r_cancel_activo.get_json()['estado'] == 'en_curso'
    assert r_cancel_activo.get_json()['cancelacion_remota_confirmada'] is False
    assert r_cancel_activo.get_json()['inferencia_iniciada'] is True

    # Resetear cancelacion_solicitada en test solo para probar la ruta completa de ejecución normal de j1.
    with abrir('pims', 'postgres') as con:
        con.execute('UPDATE riesgos.trabajos_evaluacion SET cancelacion_solicitada=false, cancelacion_solicitada_en=NULL WHERE id=%s', (j1['trabajo_id'],))

    # 6) Ejecución atómica, recuperación del resultado, RiskOutput y 4 reportes.
    estado_proc = worker_riesgos.procesar_trabajo(
        trabajo_activo, trabajo_activo['worker_id'],
        evaluador=lambda **kw: _resultado_ia_valido(kw['evaluacion_id']),
        latido_segundos=5, arrendamiento_segundos=60,
    )
    assert estado_proc == 'completado'

    r_get = cliente.get(f"/api/evaluaciones/asincronas/{j1['trabajo_id']}", headers=auth_srv)
    assert r_get.status_code == 200
    datos_j1 = r_get.get_json()
    assert datos_j1['estado'] == 'completado'
    eval_id = datos_j1['evaluacion_id']
    assert eval_id == j1['evaluacion_objetivo_id']
    res = datos_j1['resultado']
    assert res is not None and type(res['puntaje']) is int and 1 <= res['puntaje'] <= 25
    assert res['experimento_id'] == eval_id
    assert res['trazabilidad']['correlation_id'] == corr_id
    assert res['trazabilidad']['execution_id'] == exec_id
    assert res['trazabilidad']['trabajo_id'] == j1['trabajo_id']
    for fmt in ('txt', 'base', 'csv', 'html'):
        rep = cliente.get(f'/api/experimento/evaluaciones/{eval_id}/reporte?formato={fmt}', headers=auth_srv)
        assert rep.status_code == 200 and len(rep.data) > 50

    # 7) Caída del worker DESPUÉS de persistir evaluación y ANTES de completar el trabajo -> conciliación.
    t2 = trabajos.reclamar_siguiente_trabajo('worker-caido-post-persist')
    assert t2 is not None
    t2_id = str(t2['id'])
    t2_eval_obj = str(t2['evaluacion_objetivo_id'])
    # Simulamos que la evaluación ya quedó guardada en riesgos.evaluaciones pero el worker murió antes de marcar completado.
    gestion.guardar_evaluacion(_resultado_ia_valido(t2_eval_obj), duracion=12.0, procedencia='ollama_experimental')
    rec = trabajos.recuperar_trabajos_interrumpidos(todos_en_curso=True, worker_id='worker-nuevo')
    assert t2_id in rec['conciliados']
    j2 = cliente.get(f'/api/evaluaciones/asincronas/{t2_id}', headers=auth_srv).get_json()
    assert j2['estado'] == 'completado' and j2['evaluacion_id'] == t2_eval_obj
    assert j2['resultado']['experimento_id'] == t2_eval_obj
    assert any(e['estado'] == 'conciliado_completado' for e in j2['eventos'])
    with abrir('pims', 'postgres') as con:
        assert con.execute('SELECT count(*) FROM riesgos.evaluaciones WHERE id=%s', (t2_eval_obj,)).fetchone()[0] == 1

    # 8) Caída del worker DURANTE inferencia (antes de persistir) -> interrumpido, NUNCA reintentado automáticamente.
    os.environ['PIMS_ASYNC_MAX_COLA'] = '10'
    t3_creado = trabajos.crear_trabajo(entrada, actor='servicio:orquestador', clave_idempotencia='pg17-crash-mid-0004')
    t3 = trabajos.reclamar_siguiente_trabajo('worker-caido-mid')
    assert str(t3['id']) == t3_creado['trabajo_id']
    rec_mid = trabajos.recuperar_trabajos_interrumpidos(todos_en_curso=True, worker_id='worker-nuevo')
    assert t3_creado['trabajo_id'] in rec_mid['interrumpidos']
    j3 = trabajos.obtener_trabajo(t3_creado['trabajo_id'])
    assert j3['estado'] == 'interrumpido' and j3['resultado'] is None and j3['evaluacion_id'] is None
    assert trabajos.reclamar_siguiente_trabajo('worker-nuevo') is None  # No se reintenta automáticamente.

    # 9) Fallo durante inferencia (IA exigida no disponible) -> fallido sin evaluación persistida.
    t4_creado = trabajos.crear_trabajo(entrada, actor='servicio:orquestador', clave_idempotencia='pg17-fail-ia-0005')
    t4 = trabajos.reclamar_siguiente_trabajo('worker-fail-ia')
    sin_ia = dict(_resultado_ia_valido(t4['evaluacion_objetivo_id']), llm_disponible=False, reporte_ia_generado=False, mensaje='Ollama no disponible')
    assert worker_riesgos.procesar_trabajo(t4, 'worker-fail-ia', evaluador=lambda **_kw: sin_ia, latido_segundos=5, arrendamiento_segundos=60) == 'fallido'
    j4 = trabajos.obtener_trabajo(t4_creado['trabajo_id'])
    assert j4['estado'] == 'fallido' and j4['codigo_error'] == 'ia_no_disponible' and j4['resultado'] is None
    with abrir('pims', 'postgres') as con:
        assert con.execute('SELECT count(*) FROM riesgos.evaluaciones WHERE id=%s', (t4['evaluacion_objetivo_id'],)).fetchone()[0] == 0

    # 10) Fallo durante persistencia -> rollback atómico (sin evaluación huérfana) y trabajo fallido.
    t5_creado = trabajos.crear_trabajo(entrada, actor='servicio:orquestador', clave_idempotencia='pg17-fail-db-0006')
    t5 = trabajos.reclamar_siguiente_trabajo('worker-fail-db')
    original_guardar = gestion.guardar_evaluacion_en_conexion

    def guardar_con_fallo_parcial(con, resultado, duracion=0, procedencia='ollama_experimental'):
        # Inserta en evaluaciones y luego falla para comprobar rollback real en PG17.
        original_guardar(con, resultado, duracion=duracion, procedencia=procedencia)
        raise psycopg.OperationalError('fallo simulado antes de commit')

    with patch('trabajos.gestion.guardar_evaluacion_en_conexion', side_effect=guardar_con_fallo_parcial):
        assert worker_riesgos.procesar_trabajo(
            t5, 'worker-fail-db',
            evaluador=lambda **kw: _resultado_ia_valido(kw['evaluacion_id']),
            latido_segundos=5, arrendamiento_segundos=60,
        ) == 'fallido'
    j5 = trabajos.obtener_trabajo(t5_creado['trabajo_id'])
    assert j5['estado'] == 'fallido' and j5['codigo_error'] == 'error_persistencia'
    with abrir('pims', 'postgres') as con:
        assert con.execute('SELECT count(*) FROM riesgos.evaluaciones WHERE id=%s', (t5['evaluacion_objetivo_id'],)).fetchone()[0] == 0

    # 11) Compatibilidad síncrona POST /api/evaluar contra el mismo PG17.
    eval_sync_id = str(uuid4())
    with patch.object(modulo_app, 'evaluar_riesgo', return_value=_resultado_ia_valido(eval_sync_id)):
        r_sync = cliente.post('/api/evaluar', json=entrada, headers=auth_srv)
        assert r_sync.status_code == 200
        assert r_sync.get_json()['experimento_id'] == eval_sync_id

    # 12) OBS-01: Exclusión real entre procesos independientes (POST /api/evaluar / UI <-> worker_riesgos).
    # Proceso A mantiene la exclusión global (simulando evaluación síncrona o UI activa en Gunicorn).
    script_lock = (
        'import sys, time\n'
        'from trabajos import exclusion_evaluacion_global\n'
        'with exclusion_evaluacion_global() as ok:\n'
        '    assert ok\n'
        '    print("LOCKED", flush=True)\n'
        '    sys.stdin.readline()\n'
    )
    proc_sync = subprocess.Popen(
        [sys.executable, '-c', script_lock],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=os.environ.copy(),
    )
    try:
        assert proc_sync.stdout.readline().strip() == 'LOCKED'
        # Mientras el proceso externo mantiene la exclusión:
        # a) POST /api/evaluar (tanto Bearer como Basic UI) recibe HTTP 429 sin ejecutar IA.
        assert cliente.post('/api/evaluar', json=entrada, headers=auth_srv).status_code == 429
        assert cliente.post('/api/evaluar', json=entrada, headers=auth_ui).status_code == 429
        # b) Un trabajo pendiente NO es reclamado por worker_riesgos.ejecutar_ciclo.
        t_excl = trabajos.crear_trabajo(entrada, actor='servicio:orquestador', clave_idempotencia='pg17-excl-mp-0007')
        assert worker_riesgos.ejecutar_ciclo('worker-mp-1', evaluador=lambda **kw: _resultado_ia_valido(kw['evaluacion_id'])) is None
        assert trabajos.obtener_trabajo(t_excl['trabajo_id'])['estado'] == 'pendiente'
    finally:
        proc_sync.stdin.write('release\n')
        proc_sync.stdin.flush()
        proc_sync.wait(timeout=10)
    # Una vez liberado el proceso síncrono, el worker reclama y completa normalmente.
    assert worker_riesgos.ejecutar_ciclo('worker-mp-1', evaluador=lambda **kw: _resultado_ia_valido(kw['evaluacion_id'])) == 'completado'
    assert trabajos.obtener_trabajo(t_excl['trabajo_id'])['estado'] == 'completado'

    # 13) OBS-02: Expiración de espera en cola y timeout efectivo durante inferencia.
    t_cola = trabajos.crear_trabajo(entrada, actor='servicio:orquestador', clave_idempotencia='pg17-exp-cola-0008')
    with abrir('pims', 'postgres') as con:
        con.execute("UPDATE riesgos.trabajos_evaluacion SET expira_cola_en = now() - interval '5 seconds' WHERE id=%s", (t_cola['trabajo_id'],))
    assert trabajos.reclamar_siguiente_trabajo('worker-cola') is None
    j_cola = trabajos.obtener_trabajo(t_cola['trabajo_id'])
    assert j_cola['estado'] == 'fallido' and j_cola['codigo_error'] == 'tiempo_cola_excedido'

    t_to = trabajos.crear_trabajo(entrada, actor='servicio:orquestador', clave_idempotencia='pg17-timeout-0009')
    t_to_row = trabajos.reclamar_siguiente_trabajo('worker-to')
    assert worker_riesgos.procesar_trabajo(
        t_to_row, 'worker-to',
        evaluador=lambda **_kw: (_ for _ in ()).throw(TiempoTrabajoExcedido('timeout efectivo remoto', inferencia_iniciada=True)),
        latido_segundos=5, arrendamiento_segundos=60,
    ) == 'interrumpido'
    j_to = trabajos.obtener_trabajo(t_to['trabajo_id'])
    assert j_to['estado'] == 'interrumpido' and j_to['codigo_error'] == 'tiempo_maximo_excedido'

    # 14) OBS-04: Purga de historial detallado conserva protección de idempotencia (trabajos_idempotencia) y evaluaciones.
    with abrir('pims', 'postgres') as con:
        evals_antes = con.execute('SELECT count(*) FROM riesgos.evaluaciones').fetchone()[0]
    # Forzar purga del trabajo completado j1 (pg17-idem-key-0001) en trabajos_evaluacion conservando su clave vigente.
    with abrir('pims', 'postgres') as con:
        con.execute("UPDATE riesgos.trabajos_evaluacion SET finalizado_en = now() - interval '200 hours' WHERE id=%s", (j1['trabajo_id'],))
    eliminados = trabajos.purgar_historial_trabajos(max_historial=2, retencion_horas=168)
    assert eliminados >= 1
    with abrir('pims', 'postgres') as con:
        assert con.execute('SELECT count(*) FROM riesgos.trabajos_evaluacion WHERE id=%s', (j1['trabajo_id'],)).fetchone()[0] == 0
        # RLS en trabajos_idempotencia impide borrar una clave aún vigente.
    with abrir('pims', 'pims_riesgos_app') as con:
        borrados_idem = con.execute('DELETE FROM riesgos.trabajos_idempotencia WHERE trabajo_id=%s RETURNING trabajo_id', (j1['trabajo_id'],)).fetchall()
        assert len(borrados_idem) == 0
    # Reenviar la misma Idempotency-Key tras purgar trabajos_evaluacion -> NO duplica y recupera evaluación/reportes.
    r_post_purga = cliente.post('/api/evaluaciones/asincronas', json=entrada, headers=cab_srv)
    assert r_post_purga.status_code == 202
    d_post = r_post_purga.get_json()
    assert d_post['reutilizado'] is True and d_post.get('historial_purgado') is True
    assert d_post['trabajo_id'] == j1['trabajo_id'] and d_post['evaluacion_id'] == eval_id
    assert d_post['resultado']['experimento_id'] == eval_id
    # Reenviar la misma clave purgada con entrada diferente -> sigue rechazando con 409.
    r_conf_post = cliente.post('/api/evaluaciones/asincronas', json={**entrada, 'impacto': 5}, headers=cab_srv)
    assert r_conf_post.status_code == 409 and r_conf_post.get_json()['codigo'] == 'conflicto_idempotencia'
    # Consulta por trabajo_id tras purga mantiene autorización por actor (403 para UI, 200 para servicio).
    assert cliente.get(f"/api/evaluaciones/asincronas/{j1['trabajo_id']}", headers=auth_ui).status_code == 403
    assert cliente.get(f"/api/evaluaciones/asincronas/{j1['trabajo_id']}", headers=auth_srv).status_code == 200
    # Todas las evaluaciones y los 4 reportes permanecen íntegros.
    with abrir('pims', 'postgres') as con:
        assert con.execute('SELECT count(*) FROM riesgos.evaluaciones').fetchone()[0] == evals_antes
    for fmt in ('txt', 'base', 'csv', 'html'):
        assert cliente.get(f'/api/experimento/evaluaciones/{eval_id}/reporte?formato={fmt}', headers=auth_srv).status_code == 200

    # 15) REV-02: Matriz de permisos históricos (servicio:orquestador solo lectura; UI puede editar planes).
    detalle_eval = cliente.get(f'/api/experimento/evaluaciones/{eval_id}', headers=auth_srv).get_json()
    plan_obj = detalle_eval['planes'][0]
    plan_payload = dict(plan_obj, responsable='Responsable humano', estado='en_revision')
    r_srv_put = cliente.put(f"/api/experimento/planes/{plan_obj['id']}", json=plan_payload, headers=auth_srv)
    assert r_srv_put.status_code == 403 and r_srv_put.get_json()['codigo'] == 'permiso_insuficiente'
    r_ui_put = cliente.put(f"/api/experimento/planes/{plan_obj['id']}", json=plan_payload, headers=auth_ui)
    assert r_ui_put.status_code == 200 and r_ui_put.get_json()['version'] == plan_obj['version'] + 1
    assert cliente.get(f"/api/experimento/planes/{plan_obj['id']}/cambios", headers=auth_srv).status_code == 200

    # 16) REV-03: Saturación real de PIMS_ASYNC_MAX_IDEMPOTENCIA con claves vigentes (sin borrar claves vigentes).
    os.environ['PIMS_ASYNC_MAX_COLA'] = '50'
    os.environ['PIMS_ASYNC_MAX_IDEMPOTENCIA'] = '10'
    with abrir('pims', 'postgres') as con:
        actuales_idem = con.execute('SELECT count(*) FROM riesgos.trabajos_idempotencia').fetchone()[0]
    for idx in range(max(0, 10 - actuales_idem)):
        r_fill = cliente.post('/api/evaluaciones/asincronas', json=entrada,
                              headers={**auth_srv, 'Idempotency-Key': f'pg17-sat-fill-{idx:04d}'})
        assert r_fill.status_code == 202
    with abrir('pims', 'postgres') as con:
        assert con.execute('SELECT count(*) FROM riesgos.trabajos_idempotencia').fetchone()[0] == 10
    # Nueva clave con 10/10 claves vigentes -> HTTP 429 idempotencia_saturada, sin borrar claves vigentes.
    r_sat = cliente.post('/api/evaluaciones/asincronas', json=entrada,
                         headers={**auth_srv, 'Idempotency-Key': 'pg17-sat-overflow-99'})
    assert r_sat.status_code == 429 and r_sat.get_json()['codigo'] == 'idempotencia_saturada'
    assert r_sat.headers.get('Retry-After') == '60'
    with abrir('pims', 'postgres') as con:
        assert con.execute('SELECT count(*) FROM riesgos.trabajos_idempotencia').fetchone()[0] == 10
    # Replay de clave existente y conflicto 409 siguen operando incluso con registro saturado.
    assert cliente.post('/api/evaluaciones/asincronas', json=entrada, headers=cab_srv).status_code == 202
    assert cliente.post('/api/evaluaciones/asincronas', json={**entrada, 'impacto': 5}, headers=cab_srv).status_code == 409
    # Al expirar 1 clave terminal, una nueva admisión limpia solo la expirada y admite el nuevo trabajo.
    with abrir('pims', 'postgres') as con:
        con.execute("UPDATE riesgos.trabajos_idempotencia SET expira_en = now() - interval '1 hour' WHERE trabajo_id=%s", (t_cola['trabajo_id'],))
    r_post_exp = cliente.post('/api/evaluaciones/asincronas', json=entrada,
                              headers={**auth_srv, 'Idempotency-Key': 'pg17-sat-tras-expirar-01'})
    assert r_post_exp.status_code == 202

    # 17) REV-04: Pérdida real de la conexión del candado consultivo (pg_terminate_backend).
    # Caso A: trabajo asíncrono en_curso mantiene barrera durable aunque caiga la conexión del candado.
    t_lock = trabajos.reclamar_siguiente_trabajo('worker-lock-drop')
    assert t_lock is not None
    script_pid = (
        'import sys, psycopg\n'
        'from db.entorno import secreto\n'
        'from trabajos import CANDADO_EVALUACION_ACTIVA\n'
        'con = psycopg.connect(secreto("PIMS_DATABASE_URL"), autocommit=True)\n'
        'assert con.execute("SELECT pg_try_advisory_lock(%s)", (CANDADO_EVALUACION_ACTIVA,)).fetchone()[0]\n'
        'print(con.info.backend_pid, flush=True)\n'
        'sys.stdin.readline()\n'
    )
    p_drop = subprocess.Popen(
        [sys.executable, '-c', script_pid],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=os.environ.copy(),
    )
    try:
        pid_drop = int(p_drop.stdout.readline().strip())
        with abrir('pims', 'postgres') as con:
            con.execute('SELECT pg_terminate_backend(%s)', (pid_drop,))
        time.sleep(0.2)
        # Aunque cayó la conexión del advisory lock, POST /api/evaluar SIGUE bloqueado (429) por el registro durable en_curso.
        assert cliente.post('/api/evaluar', json=entrada, headers=auth_srv).status_code == 429
    finally:
        try:
            p_drop.stdin.write('end\n'); p_drop.stdin.flush()
        except Exception:
            pass
        p_drop.wait(timeout=10)
    # Limpiar trabajos pendientes/en_curso creados por la prueba de saturación antes de comprobar_http.
    with abrir('pims', 'postgres') as con:
        con.execute("UPDATE riesgos.trabajos_evaluacion SET estado='cancelado', finalizado_en=now() WHERE estado IN ('pendiente','en_curso')")
        con.execute("DELETE FROM riesgos.trabajos_idempotencia WHERE trabajo_id NOT IN (%s, %s)", (j1['trabajo_id'], t2_id))

    # Caso B: sin trabajo en_curso (ruta síncrona pura), perder el backend PG libera el advisory lock.
    p_sync_drop = subprocess.Popen(
        [sys.executable, '-c', script_pid],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=os.environ.copy(),
    )
    try:
        pid_sync = int(p_sync_drop.stdout.readline().strip())
        with abrir('pims', 'postgres') as con:
            con.execute('SELECT pg_terminate_backend(%s)', (pid_sync,))
        time.sleep(0.2)
        with trabajos.exclusion_evaluacion_global() as libre:
            assert libre is True
    finally:
        try:
            p_sync_drop.stdin.write('end\n'); p_sync_drop.stdin.flush()
        except Exception:
            pass
        p_sync_drop.wait(timeout=10)

    print(
        'PG17 asíncrono aprobado (REV-01..06): migraciones v2+v3 (10 tablas RLS), '
        'exclusión multi-proceso, pérdida real de candado PG (pg_terminate_backend), '
        'autorización histórica 403/200, saturación real de PIMS_ASYNC_MAX_IDEMPOTENCIA (429/202/409), '
        'expiración de cola, timeout efectivo, conciliación post-persistencia y 4 reportes.'
    )


if __name__ == '__main__':
    probar_asincrono_pg17()
