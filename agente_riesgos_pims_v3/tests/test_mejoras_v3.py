"""Pruebas de regresión para las correcciones y mejoras de Agente PIMS V3."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app import app
from db.repositorio import BaseNoDisponible
from knowledge.documento_iso import recuperar_contexto
from knowledge.documento_ley import recuperar_contexto_legal, validar_referencias
from knowledge.normalizacion import colapsar_espacios, evidencia_en_descripcion
from prompts.riesgo_prompt import citas_disponibles
from rag.documentos import leer_documentos
from rag.embeddings import _validar_url_local
from skills.evaluacion_riesgo import _complementar
from skills.reporte import generar_anexo_tecnico
from tests.iso_fixture import ACCESO, instalar_iso_sintetico
from tests.test_ollama_client import ANALISIS


class TestMejorasV3(unittest.TestCase):
    def test_normalizacion_evidencia_tolera_saltos_de_linea(self):
        desc = "El sistema almacena\n   datos sin   control de acceso\nen un servidor."
        self.assertTrue(evidencia_en_descripcion("datos sin control de acceso", desc))
        self.assertEqual(colapsar_espacios("hola\n\t mundo  "), "hola mundo")

        instalar_iso_sintetico(self)
        analisis = copy.deepcopy(ANALISIS)
        analisis["referencias_iso"] = [dict(
            riesgo="Acceso no autorizado", control="A.3.9",
            evidencia="datos sin control de acceso", motivo="Falta control de roles.",
            evidencia_requerida="Matriz de permisos.", cita_normativa=ACCESO,
        )]
        contexto = dict(
            descripcion=desc, probabilidad=4, impacto=4, puntaje=16, rol_privacidad="responsable",
            contexto_documental=recuperar_contexto(desc, "responsable"),
            contexto_legal={"fragmentos": [dict(
                articulo="9", titulo="Principio de seguridad", archivo="Ley-29733.md", linea=1,
                texto="Artículo 9. Principio de seguridad\nEl titular del banco de datos personales debe adoptar las medidas técnicas, organizativas y legales necesarias.",
            )]},
        )
        comp = _complementar(analisis, contexto, True)
        self.assertEqual(len(comp["referencias_iso"]), 1)

        analisis["referencias_ley"] = [dict(
            riesgo="Acceso no autorizado", articulo="9",
            evidencia="datos sin control de acceso", motivo="Falta seguridad.",
            evidencia_requerida="Controles técnicos.",
            cita_normativa="las medidas técnicas, organizativas y legales necesarias",
        )]
        legales, _ = validar_referencias(analisis, contexto, True)
        self.assertEqual(len(legales), 1)

    def test_fragmentos_markdown_mantienen_numeracion_por_archivo(self):
        with TemporaryDirectory() as carpeta:
            cuerpo = "Seguridad de los datos personales y restricciones de acceso por roles. " * 8
            Path(carpeta, "a_uno.md").write_text("# Uno\n\n## Art 1\n" + cuerpo, encoding="utf-8")
            Path(carpeta, "b_dos.md").write_text("# Dos\n\n## Art 1\n" + cuerpo + "\n## Art 2\n" + cuerpo, encoding="utf-8")
            fs = leer_documentos(carpeta)
        por_archivo = {}
        for f in fs:
            por_archivo.setdefault(f["archivo"], []).append(f["fragmento"])
        self.assertEqual(por_archivo["a_uno.md"], [1])
        self.assertEqual(por_archivo["b_dos.md"], [1, 2])

    def test_citas_disponibles_no_parten_palabras(self):
        frase = " ".join(f"termino{i}" for i in range(40))
        citas = citas_disponibles([{"texto": frase}], 100)
        self.assertGreater(len(citas), 1)
        for cita in citas:
            self.assertTrue(20 <= len(cita) <= 100)
            self.assertIn(cita, frase)
            for palabra in cita.split():
                self.assertIn(palabra, frase.split())

    def test_embeddings_valida_puertos_locales_y_rechaza_externos(self):
        for url in ("http://127.0.0.1:11434", "http://localhost:11435", "http://[::1]:11434"):
            self.assertEqual(_validar_url_local(url), url)
        for url in ("https://127.0.0.1:11434", "http://example.com:11434", "http://127.0.0.1:11434/ruta"):
            with self.assertRaises(ValueError):
                _validar_url_local(url)

    def test_fuente_iso_y_ley_devuelven_503_si_base_no_disponible(self):
        cliente = app.test_client()
        with patch("app.leer_secciones", side_effect=BaseNoDisponible("caida")):
            self.assertEqual(cliente.get("/api/fuente-iso/A.3.9").status_code, 503)
        with patch("app.leer_articulos", side_effect=BaseNoDisponible("caida")):
            self.assertEqual(cliente.get("/api/fuente-ley/9").status_code, 503)

    def test_endpoint_cambios_plan_y_limite_historial(self):
        cliente = app.test_client()
        with patch("app.gestion.listar_cambios_plan", return_value=[{"id": 1, "creado": "2026-11-24T00:00:00Z", "antes": {}, "despues": {"version": 2}}]):
            r = cliente.get("/api/experimento/planes/5/cambios")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(len(r.get_json()["cambios"]), 1)
        self.assertEqual(cliente.get("/api/experimento/evaluaciones?limite=0").status_code, 400)
        self.assertEqual(cliente.get("/api/experimento/evaluaciones?limite=abc").status_code, 400)

    def test_anexo_tecnico_conserva_fecha_de_evaluacion(self):
        r = {
            "llm_disponible": False, "modelo": "test", "mensaje": "ok",
            "descripcion": "Caso de prueba.", "rol_privacidad": "responsable",
            "categorias": [], "probabilidad": 2, "impacto": 3, "puntaje": 6, "nivel": "Medio",
            "fecha_evaluacion": "2026-11-20T10:00:00+00:00",
            "valoracion_ia": None, "justificacion": "Justificación.",
            "analisis_ia": {"riesgos_identificados": []},
            "referencias_iso": [], "referencias_ley": [], "indicadores_riesgo": [],
            "consecuencias": [], "recomendaciones": [], "avisos_revision": [],
            "documentacion_iso": {"estado": "ok", "sha256": None, "mensaje": "ok"},
            "documentacion_ley": {"estado": "ok", "sha256": None, "mensaje": "ok"},
        }
        anexo = generar_anexo_tecnico(r)
        self.assertIn("Fecha UTC: 2026-11-20T10:00:00+00:00", anexo)

    def test_recuperacion_ley_ampliada_y_acotada(self):
        from knowledge.documento_ley import DOCUMENTO, leer_articulos
        articulos = leer_articulos(DOCUMENTO)
        with patch("db.repositorio.leer_norma", return_value=articulos):
            res = recuperar_contexto_legal("Un proveedor encargado procesa datos sensibles de salud con perfilado automatizado sin consentimiento ni cifrado.")
        nums = {f["articulo"] for f in res["fragmentos"]}
        self.assertTrue({"5", "14", "13", "23", "30"} <= nums)
        self.assertLessEqual(len(res["fragmentos"]), 9)


if __name__ == "__main__":
    unittest.main()
