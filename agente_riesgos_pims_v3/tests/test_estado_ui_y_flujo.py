"""Pruebas de regresión para /api/estado, granularidad de estado Ollama y autenticación UI en VPS."""
import base64
from contextlib import contextmanager
import os
import unittest
from unittest.mock import patch

from flask import Flask

import app as app_modulo
from db.repositorio import BaseNoDisponible
from llm.ollama_client import OllamaTransporteError, consultar_estado
from seguridad_vps import instalar


class _CursorFake:
    def __init__(self, filas):
        self._filas = list(filas)

    def __iter__(self):
        return iter(self._filas)

    def fetchone(self):
        return self._filas[0] if self._filas else None


class _TransaccionFake:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _ConexionEstadoFake:
    def __init__(self, *, documentos=29, en_curso=0, pendientes=0, con_asincrono=True):
        self.documentos = documentos
        self.en_curso = en_curso
        self.pendientes = pendientes
        self.con_asincrono = con_asincrono

    def transaction(self):
        return _TransaccionFake()

    def execute(self, consulta, params=None):
        sql = str(consulta)
        if 'FROM pims_riesgos.documentos' in sql or 'FROM riesgos.documentos' in sql:
            return _CursorFake([(self.documentos,)])
        if 'SELECT DISTINCT tipo' in sql:
            return _CursorFake([('iso',), ('ley',), ('rag',)])
        if 'embedding IS NOT NULL' in sql:
            return _CursorFake([(2302,)])
        if "estado='en_curso'" in sql:
            if not self.con_asincrono:
                raise RuntimeError('sin tabla asincrona')
            return _CursorFake([(self.en_curso,)])
        if "estado='pendiente'" in sql:
            return _CursorFake([(self.pendientes,)])
        return _CursorFake([(0,)])


class TestEstadoOllamaYUI(unittest.TestCase):
    def test_consultar_estado_distingue_modelo_en_reposo_vs_cargado_en_ram(self):
        tags = {'models': [{'name': 'qwen3.5:4b-q4_K_M'}, {'name': 'embeddinggemma:latest'}]}

        def _fake_reposo(metodo, ruta, config, **kwargs):
            if ruta == '/api/tags':
                return tags
            if ruta == '/api/ps':
                return {'models': []}
            raise AssertionError(ruta)

        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M'}), \
                patch('llm.ollama_client._solicitar', side_effect=_fake_reposo):
            estado = consultar_estado()
        self.assertTrue(estado['ollama'])
        self.assertTrue(estado['ollama_conectado'])
        self.assertTrue(estado['modelo_disponible'])
        self.assertFalse(estado['modelo_cargado'])
        self.assertEqual(estado['modelos_cargados'], [])

        def _fake_cargado(metodo, ruta, config, **kwargs):
            if ruta == '/api/tags':
                return tags
            if ruta == '/api/ps':
                return {'models': [{'name': 'qwen3.5:4b-q4_K_M'}]}
            raise AssertionError(ruta)

        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M'}), \
                patch('llm.ollama_client._solicitar', side_effect=_fake_cargado):
            estado_ram = consultar_estado()
        self.assertTrue(estado_ram['ollama_conectado'])
        self.assertTrue(estado_ram['modelo_disponible'])
        self.assertTrue(estado_ram['modelo_cargado'])
        self.assertEqual(estado_ram['modelos_cargados'], ['qwen3.5:4b-q4_K_M'])

    def test_consultar_estado_tolera_fallo_de_ps_sin_marcar_ollama_caido(self):
        def _fake(metodo, ruta, config, **kwargs):
            if ruta == '/api/tags':
                return {'models': [{'name': 'qwen3.5:4b-q4_K_M'}]}
            raise OllamaTransporteError('ps no disponible')

        with patch.dict(os.environ, {'OLLAMA_MODEL': 'qwen3.5:4b-q4_K_M'}), \
                patch('llm.ollama_client._solicitar', side_effect=_fake):
            estado = consultar_estado()
        self.assertTrue(estado['ollama_conectado'])
        self.assertTrue(estado['modelo_disponible'])
        self.assertFalse(estado['modelo_cargado'])

    def test_api_estado_distingue_disponible_generando_y_temporalmente_no_disponible(self):
        cliente = app_modulo.app.test_client()
        base_ollama = {
            'ollama': True,
            'ollama_conectado': True,
            'modelo_disponible': True,
            'modelo_cargado': False,
            'modelos_cargados': [],
            'servicio_disponible': True,
            'modelo': 'qwen3.5:4b-q4_K_M',
            'modelos_instalados': ['embeddinggemma:latest', 'qwen3.5:4b-q4_K_M'],
            'timeout_segundos': 900.0,
            'perfil_inferencia': 'compacto',
            'mensaje': 'Ollama conectado.',
        }

        @contextmanager
        def _con_libre():
            yield _ConexionEstadoFake(documentos=29, en_curso=0, pendientes=0)

        @contextmanager
        def _con_generando():
            yield _ConexionEstadoFake(documentos=29, en_curso=1, pendientes=2)

        @contextmanager
        def _con_caida():
            raise BaseNoDisponible('sin pg')
            yield

        with patch('app.consultar_estado', return_value=base_ollama), \
                patch('db.repositorio.conectar', side_effect=_con_libre):
            r = cliente.get('/api/estado')
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertEqual(d['estado_general'], 'disponible')
        self.assertTrue(d['ollama_conectado'])
        self.assertTrue(d['modelo_disponible'])
        self.assertFalse(d['modelo_cargado'])
        self.assertFalse(d['generando'])
        self.assertTrue(d['base_documental_disponible'])
        self.assertEqual(d['documentos_count'], 29)
        self.assertTrue(d['embeddings_disponible'])
        self.assertTrue(d['asincrono_disponible'])
        self.assertEqual(d['modelos_generacion'], ['qwen3.5:4b-q4_K_M'])

        with patch('app.consultar_estado', return_value=base_ollama), \
                patch('db.repositorio.conectar', side_effect=_con_generando):
            d_gen = cliente.get('/api/estado').get_json()
        self.assertEqual(d_gen['estado_general'], 'generando')
        self.assertTrue(d_gen['generando'])
        self.assertEqual(d_gen['trabajos_pendientes'], 2)

        with patch('app.consultar_estado', return_value=dict(base_ollama, ollama=False, ollama_conectado=False, modelo_disponible=False)), \
                patch('db.repositorio.conectar', side_effect=_con_libre):
            d_off = cliente.get('/api/estado').get_json()
        self.assertEqual(d_off['estado_general'], 'temporalmente_no_disponible')
        self.assertFalse(d_off['ollama_conectado'])
        self.assertTrue(d_off['base_documental_disponible'])

        with patch('app.consultar_estado', return_value=base_ollama), \
                patch('db.repositorio.conectar', side_effect=_con_caida):
            d_pg = cliente.get('/api/estado').get_json()
        self.assertEqual(d_pg['estado_general'], 'temporalmente_no_disponible')
        self.assertTrue(d_pg['ollama_conectado'])
        self.assertFalse(d_pg['base_documental_disponible'])

    def test_api_estado_exige_autenticacion_en_vps_y_no_expone_secretos(self):
        entorno = {
            'PIMS_ENTORNO': 'vps',
            'PIMS_SERVICE_TOKEN': 's' * 40,
            'PIMS_DATABASE_URL': 'postgresql://pims_riesgos_app:clave_secreta_123@pims-postgres:5432/pims',
            'PIMS_UI_USER': 'operador_ui',
            'PIMS_UI_PASSWORD': 'p' * 40,
            'PIMS_UI_ORIGIN': 'https://riesgos.77.216.205.19.sslip.io',
        }
        with patch.dict(os.environ, entorno, clear=True):
            aplicacion = Flask(__name__)
            instalar(aplicacion)
            aplicacion.add_url_rule('/api/estado', view_func=app_modulo.api_estado_ui, methods=['GET'])
            cliente = aplicacion.test_client()

            self.assertEqual(cliente.get('/api/estado').status_code, 401)

            basic = base64.b64encode(f"operador_ui:{'p' * 40}".encode()).decode()
            estado_fake = {
                'ollama': True, 'ollama_conectado': True, 'modelo_disponible': True,
                'modelo_cargado': False, 'modelos_cargados': [], 'servicio_disponible': True,
                'modelo': 'qwen3.5:4b-q4_K_M', 'modelos_instalados': ['qwen3.5:4b-q4_K_M'],
                'timeout_segundos': 900.0, 'perfil_inferencia': 'compacto', 'mensaje': 'OK',
            }

            @contextmanager
            def _con():
                yield _ConexionEstadoFake(documentos=29, en_curso=0, pendientes=0)

            with patch('app.consultar_estado', return_value=estado_fake), \
                    patch('db.repositorio.conectar', side_effect=_con):
                resp = cliente.get('/api/estado', headers={'Authorization': f'Basic {basic}'})
            self.assertEqual(resp.status_code, 200)
            cuerpo = resp.get_data(as_text=True)
            self.assertNotIn('clave_secreta_123', cuerpo)
            self.assertNotIn('s' * 40, cuerpo)
            self.assertNotIn('p' * 40, cuerpo)
            self.assertNotIn('ollama-riesgos', cuerpo)


if __name__ == '__main__':
    unittest.main()
