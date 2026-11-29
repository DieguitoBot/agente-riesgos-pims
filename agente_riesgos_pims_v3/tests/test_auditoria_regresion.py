"""Pruebas de regresión derivadas de la auditoría independiente final."""
from copy import deepcopy
from datetime import date
import json
import os
import unittest
from unittest.mock import patch

from app import app
import experimento as lab
from knowledge.documento_iso import recuperar_contexto
from knowledge.documento_ley import DOCUMENTO as DOC_LEY, leer_articulos, recuperar_contexto_legal, validar_referencias
from knowledge.evidencia_rag import validar_citas_rag
from llm.ollama_client import analizar_con_ollama
from mantenimiento.metricas import capturar
from skills.evaluacion_riesgo import _validar_entradas
from tests.iso_fixture import instalar_iso_sintetico
from tests.test_ollama_client import ANALISIS


class TestAuditoriaRegresion(unittest.TestCase):
    def test_palabra_informacion_no_dispara_falsos_positivos_iso_ni_ley(self):
        instalar_iso_sintetico(self)
        with patch('knowledge.documento_iso.leer_secciones', return_value=(
            {'B.3.17': {'seccion': 'B.3.17', 'pagina': 51, 'linea': 1, 'archivo': 'iso.md', 'texto': 'Formación.'},
             'B.3.24': {'seccion': 'B.3.24', 'pagina': 53, 'linea': 1, 'archivo': 'iso.md', 'texto': 'Respaldos.'}},
            'a' * 64,
        )):
            res_iso = recuperar_contexto('Pérdida de información sin copias de seguridad.', 'ambos')
        codigos = [f['control'] for f in res_iso['fragmentos']]
        self.assertIn('A.3.24', codigos)
        self.assertNotIn('A.3.17', codigos)

        articulos = leer_articulos(DOC_LEY)
        with patch('db.repositorio.leer_norma', return_value=articulos):
            res_ley = recuperar_contexto_legal('Pérdida de información por fallo de disco sin respaldo.')
        arts = [f['articulo'] for f in res_ley['fragmentos']]
        self.assertIn('16', arts)
        self.assertNotIn('18', arts)

    def test_referencias_ley_conservan_sha256_y_html_muestra_indicadores_y_titulo(self):
        analisis = deepcopy(ANALISIS)
        analisis['referencias_ley'] = [dict(
            riesgo='Acceso no autorizado', articulo='9',
            evidencia='Datos sin control de acceso', motivo='Falta seguridad.',
            evidencia_requerida='Controles.',
            cita_normativa='medidas técnicas, organizativas y legales necesarias para garantizar',
        )]
        huella_ley = 'b' * 64
        contexto = dict(
            descripcion='Datos sin control de acceso',
            contexto_legal=dict(
                sha256=huella_ley,
                fragmentos=[dict(
                    articulo='9', titulo='Principio de seguridad', archivo='Ley-29733.md', linea=90,
                    texto='Artículo 9. Principio de seguridad\nAdoptar medidas técnicas, organizativas y legales necesarias para garantizar la seguridad.',
                )],
            ),
        )
        refs, avisos = validar_referencias(analisis, contexto, True)
        self.assertFalse(avisos)
        self.assertEqual(refs[0]['sha256'], huella_ley)

        resultado = dict(
            evaluacion_id='11111111-1111-1111-1111-111111111111',
            fecha_evaluacion='2026-11-29T12:00:00+00:00',
            version_reporte='PIMS-RIE-06 / 1.0',
            descripcion='Datos sin control de acceso',
            rol_privacidad='responsable', categorias=['Salud'],
            probabilidad=4, impacto=4, puntaje=16, nivel='Alto',
            llm_disponible=True, valoracion_ia=None,
            justificacion='Justificación.', consecuencias=['Exposición'],
            recomendaciones=['Restringir acceso'], avisos_revision=[],
            alertas_contenido=[], analisis_ia=analisis,
            referencias_iso=[], referencias_ley=refs, referencias_rag=[],
            indicadores_riesgo=[dict(
                indicador='Cuentas sin revisión', riesgo='Acceso no autorizado',
                evidencia='Datos sin control de acceso',
                formula='cuentas_sin_revisar / cuentas_totales * 100',
                fuente_datos='Registro IAM', frecuencia='Mensual', umbral_propuesto='0%',
            )],
            documentacion_soa=dict(version='0.3', total_revisados=78, sha256='c' * 64),
        )
        detalle = dict(id=resultado['evaluacion_id'], creado=resultado['fecha_evaluacion'],
                       resultado=resultado, planes=[])
        with patch('app.gestion.obtener_evaluacion', return_value=detalle), \
             patch.dict(os.environ, {'PIMS_INSTITUCION': 'INSTITUCIÓN DE PRUEBA'}):
            resp = app.test_client().get('/api/experimento/evaluaciones/' + resultado['evaluacion_id'] + '/reporte?formato=html')
        html = resp.get_data(as_text=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('INSTITUCIÓN DE PRUEBA', html)
        self.assertIn('Artículo 9 — Principio de seguridad', html)
        self.assertIn(huella_ley, html)
        self.assertIn('Indicadores propuestos', html)
        self.assertIn('Cuentas sin revisión', html)

    def test_verificado_sin_actividades_se_rechaza(self):
        with self.assertRaises(ValueError):
            lab.validar_plan(dict(
                version=1, estado='verificado', responsable='Equipo', area='TI',
                medida='Restringir permisos', verificacion='Prueba de acceso',
                fecha_inicio=None, fecha_fin=None,
                evidencia_verificacion='Acta de prueba', verificado_por='Auditor',
                fecha_verificacion=date.today().isoformat(),
                probabilidad_residual=2, impacto_residual=3,
                actividades=[],
            ))

    def test_descripcion_corta_y_descripcion_excesiva(self):
        with self.assertRaises(ValueError):
            _validar_entradas('x' * 20001, 3, 3, [])
        fuente = dict(id='F1', archivo='doc.md', pagina=1, fragmento=1,
                      texto='Texto normativo suficientemente largo para citar literalmente.')
        analisis = dict(
            riesgos_identificados=[{'riesgo': 'Fuga'}],
            referencias_rag=[dict(
                riesgo='Fuga', fuente_id='F1',
                cita='Texto normativo suficientemente largo para citar',
                evidencia='Fuga DB', aplicacion='Mitigación propuesta',
            )],
        )
        with capturar() as metricas:
            refs, avisos = validar_citas_rag(analisis, dict(descripcion='Fuga DB', contexto_rag={'fragmentos': [fuente]}))
        self.assertEqual(len(refs), 1)
        self.assertFalse(avisos)
        self.assertEqual(metricas['validacion.rag']['llamadas'], 1)

    def test_acceso_documental_protege_fuentes_remotas_y_permite_local_y_token(self):
        cliente = app.test_client()
        with patch.dict(os.environ, {'PIMS_DOCUMENTOS_TOKEN': '', 'PIMS_DOCUMENTOS_LOCAL': '1'}), \
             patch('app.inventario', return_value=[]), \
             patch('app.leer_articulos', return_value=({'9': dict(archivo='Ley-29733.md', linea=1, texto='Art 9')}, 'a' * 64)):
            for ruta in ('/api/documentos', '/api/fuente-ley/9'):
                r_remoto = cliente.get(ruta, environ_overrides={'REMOTE_ADDR': '192.0.2.50'})
                self.assertEqual(r_remoto.status_code, 401)
                r_local = cliente.get(ruta, base_url='http://127.0.0.1', environ_overrides={'REMOTE_ADDR': '127.0.0.1'})
                self.assertEqual(r_local.status_code, 200)
                self.assertIn('no-store', r_local.headers['Cache-Control'])
            with patch.dict(os.environ, {'PIMS_DOCUMENTOS_TOKEN': 'tok-prueba'}):
                r_tok = cliente.get('/api/fuente-ley/9', headers={'Authorization': 'Bearer tok-prueba'},
                                    environ_overrides={'REMOTE_ADDR': '192.0.2.50'})
                self.assertEqual(r_tok.status_code, 200)


if __name__ == '__main__':
    unittest.main()
