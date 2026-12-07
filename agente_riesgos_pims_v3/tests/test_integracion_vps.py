"""Regresiones de fronteras VPS, sin SQL/HTTP reales."""
import importlib.util
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from flask import Flask, jsonify
from config import obtener_configuracion, validar_modelo, validar_url_ollama
from db.entorno import sql_entorno, validar_dsn
from seguridad_vps import instalar, limitar_evaluacion

VPS = {'PIMS_ENTORNO':'vps', 'OLLAMA_URL':'http://ollama-riesgos:11434',
       'PIMS_SERVICE_TOKEN':'s'*40,
       'PIMS_DATABASE_URL':'host=pims-postgres port=5432 dbname=pims user=pims_riesgos_app'}


class TestIntegracionVPS(unittest.TestCase):
    def test_destinos_ollama_cerrados(self):
        with patch.dict(os.environ, VPS, clear=True):
            self.assertEqual(obtener_configuracion()['num_ctx'], 32768)
            self.assertEqual(obtener_configuracion()['num_predict'], 5120)
            for url in ('http://127.0.0.1:11434', 'http://example.com:11434',
                        'http://ollama-riesgos:80', 'http://ollama-riesgos:11434/api',
                        'http://user@ollama-riesgos:11434', 'http://ollama-riesgos:bad',
                        'http://ollama-riesgos:11434?x=1', 'http://ollama-riesgos:11434#x'):
                with self.subTest(url=url), self.assertRaises(ValueError):
                    validar_url_ollama(url)
            for modelo in ('other:cloud','qwen3.5:cloud','gpt-oss:120b-cloud','otro:3b','https://ollama.com/model'):
                with self.assertRaises(ValueError):
                    validar_modelo(modelo)

    def test_dsn_no_admite_otros_hosts_roles_ni_bases(self):
        with patch.dict(os.environ, VPS, clear=True):
            validar_dsn(VPS['PIMS_DATABASE_URL'])
            for extra in (' dbname=postgres', ' host=localhost', ' user=postgres',
                          ' hostaddr=127.0.0.1', ' options=-csearch_path=core'):
                with self.assertRaises(ValueError):
                    validar_dsn(VPS['PIMS_DATABASE_URL']+extra)
            consulta = sql_entorno('SELECT * FROM pims_riesgos.documentos JOIN gestitel_experimental.evaluaciones ON true')
            self.assertEqual(consulta.as_string(), 'SELECT * FROM "riesgos".documentos JOIN "riesgos".evaluaciones ON true')

    def test_arranque_sin_token_o_con_admin_falla(self):
        for cambios in ({'PIMS_SERVICE_TOKEN':''}, {'PIMS_DATABASE_ADMIN_URL':'dbname=pims'}):
            with patch.dict(os.environ, {**VPS, **cambios}, clear=True), self.assertRaises(ValueError):
                instalar(Flask(__name__))

    def test_toda_api_protegida_y_errores_sin_cache(self):
        with patch.dict(os.environ, VPS, clear=True):
            app = Flask(__name__)
            instalar(app)
            app.add_url_rule('/health/live', endpoint='salud', view_func=lambda: jsonify(status='alive'))
            app.add_url_rule('/api/evaluar', endpoint='evaluar', view_func=lambda: jsonify(puntaje=12), methods=['POST'])
            cliente = app.test_client()
            self.assertEqual(cliente.get('/health/live').status_code,200)
            for ruta in ('/', '/static/test.js', '/api/documentos', '/api/status',
                         '/api/experimento/evaluaciones', '/api/experimento/planes/1'):
                self.assertEqual(cliente.get(ruta).status_code,401)
            auth = {'Authorization':'Bearer '+'s'*40}
            self.assertEqual(cliente.post('/api/evaluar',headers=auth).json,{'puntaje':12})
            self.assertEqual(cliente.post('/api/evaluar',headers={**auth,'Origin':'https://otro.test'}).status_code,403)
            error=cliente.post('/api/evaluar?token='+'s'*40)
            self.assertEqual(error.status_code,401)
            self.assertIn('no-store',error.headers['Cache-Control'])

    def test_ui_nativa_credencial_distinta_y_fuentes(self):
        import base64
        from seguridad_documental import acceso_documental
        with patch.dict(os.environ, {**VPS,'PIMS_UI_USER':'operador','PIMS_UI_PASSWORD':'u'*40,'PIMS_UI_ORIGIN':'https://riesgos.example.test'}, clear=True):
            app=Flask(__name__); instalar(app)
            app.add_url_rule('/fuente',view_func=acceso_documental(lambda: jsonify(ok=True)))
            app.add_url_rule('/editar',endpoint='editar',view_func=lambda: jsonify(ok=True),methods=['POST'])
            cliente=app.test_client()
            auth='Basic '+base64.b64encode(('operador:'+'u'*40).encode()).decode()
            self.assertEqual(cliente.get('/fuente',headers={'Authorization':auth}).status_code,200)
            self.assertEqual(cliente.get('/fuente',headers={'Authorization':'Bearer '+'u'*40}).status_code,401)
            self.assertEqual(cliente.post('/editar',headers={'Authorization':auth,'Origin':'https://riesgos.example.test'}).status_code,200)
            self.assertEqual(cliente.post('/editar',headers={'Authorization':auth,'Origin':'https://otro.test','X-Forwarded-Proto':'https'}).status_code,403)

    def test_admision_no_duplica_trabajo(self):
        from contextlib import nullcontext
        import seguridad_vps
        inicio, terminar = threading.Event(), threading.Event()
        llamadas=[]
        app=Flask(__name__)
        @limitar_evaluacion
        def evaluar():
            llamadas.append(1); inicio.set(); terminar.wait(timeout=3)
            return jsonify(ok=True)
        app.add_url_rule('/evaluar',view_func=evaluar,methods=['POST'])
        with patch.dict(os.environ,VPS,clear=True), patch.object(seguridad_vps,'_limite',None), \
             patch.object(seguridad_vps,'_adquirir_exclusion_compartida',return_value=nullcontext(True)):
            hilo=threading.Thread(target=lambda: app.test_client().post('/evaluar'))
            hilo.start()
            try:
                self.assertTrue(inicio.wait(timeout=2))
                self.assertEqual(app.test_client().post('/evaluar').status_code,429)
                self.assertEqual(len(llamadas),1)
            finally:
                terminar.set(); hilo.join(timeout=3)

    def test_exclusion_global_pg_bloquea_y_falla_cerrado(self):
        from contextlib import nullcontext
        import seguridad_vps
        from db.repositorio import BaseNoDisponible
        app=Flask(__name__)
        llamadas=[]
        @limitar_evaluacion
        def evaluar():
            llamadas.append(1)
            return jsonify(ok=True)
        app.add_url_rule('/evaluar',view_func=evaluar,methods=['POST'])
        with patch.dict(os.environ,VPS,clear=True), patch.object(seguridad_vps,'_limite',None):
            with patch.object(seguridad_vps,'_adquirir_exclusion_compartida',return_value=nullcontext(False)):
                r=app.test_client().post('/evaluar')
                self.assertEqual(r.status_code,429)
                self.assertEqual(r.headers.get('Retry-After'),'30')
            with patch.object(seguridad_vps,'_adquirir_exclusion_compartida',side_effect=BaseNoDisponible('pg fuera')):
                self.assertEqual(app.test_client().post('/evaluar').status_code,503)
            self.assertEqual(llamadas,[])

    def test_trazabilidad_llega_a_persistencia(self):
        from contextlib import nullcontext
        import app as nativa
        import seguridad_vps
        from uuid import uuid4
        identificador=str(uuid4())
        with patch.dict(os.environ,VPS,clear=True), \
             patch.object(seguridad_vps,'_adquirir_exclusion_compartida',return_value=nullcontext(True)):
            aplicacion=Flask(__name__); instalar(aplicacion)
            aplicacion.add_url_rule('/api/evaluar',view_func=nativa.api_evaluar,methods=['POST'])
            with patch('app.evaluar_riesgo',return_value={'reporte_ia_generado':True}), patch('app.gestion.guardar_evaluacion',return_value=identificador) as guardar:
                respuesta=aplicacion.test_client().post('/api/evaluar',json={},headers={
                    'Authorization':'Bearer '+'s'*40,'X-Correlation-ID':identificador})
                self.assertEqual(respuesta.status_code,200)
                self.assertEqual(guardar.call_args.args[0]['trazabilidad']['correlation_id'],identificador)
            self.assertEqual(aplicacion.test_client().post('/api/evaluar',json={},headers={
                'Authorization':'Bearer '+'s'*40,'X-Correlation-ID':'incorrecto'}).status_code,400)

    def test_contexto_docker_no_copia_raiz(self):
        texto=(Path(__file__).resolve().parents[2]/'Dockerfile').read_text()
        self.assertNotIn('COPY agente_riesgos_pims_v3/ /app/',texto)
        self.assertNotIn('COPY . ',texto)
