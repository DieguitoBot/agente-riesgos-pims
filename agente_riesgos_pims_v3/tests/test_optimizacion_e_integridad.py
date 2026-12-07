"""Pruebas de optimización de inferencia (Objetivo A) e integridad histórica determinista (Objetivo D)."""
import json
import os
import unittest
from unittest.mock import patch

from config import limites_contexto, obtener_configuracion, perfil_inferencia
from db.traslado import (
    CLAVES_PRIMARIAS,
    comparar_inventarios_por_fila,
    hash_fila_canonica,
    inventariar,
    normalizar_valor_canonico,
    serializar_fila_canonica,
)
from llm.ollama_client import OllamaFormatoError, analizar_con_ollama
from mantenimiento.evaluar_calidad_qwen import _evaluar_con_telemetria
from prompts.riesgo_prompt import (
    construir_esquema,
    construir_esquema_compacto,
    construir_mensajes,
    construir_mensajes_compactos,
    construir_paquete_compacto,
    hidratar_analisis_compacto,
)
from skills.evaluacion_riesgo import evaluar_riesgo


def _contexto_realista():
    desc = (
        "TRA-001 / ACT-001: el sistema académico de matrícula permite acceso a expedientes "
        "personales de estudiantes mediante cuentas compartidas y permisos excesivos. "
        "No consta revisión periódica de accesos. Existe copia diaria en el servidor institucional."
    )
    iso_frags = [
        {
            "control": f"A.3.{i}",
            "guia": f"B.3.{i}",
            "nombre": f"Control de acceso y seguridad {i}",
            "archivo": "ISO_IEC_27701_2025.md",
            "pagina": 50 + i,
            "linea": 100 + i * 20,
            "sha256": "a" * 64,
            "version": "2025",
            "estado_ocr": "Pendiente de cotejo con PDF autorizado",
            "texto": (
                f"B.3.{i} Control de seguridad {i}\n"
                + f"La organización debe restringir el acceso a datos personales mediante cuentas individuales y privilegios mínimos verificables en el control {i}. " * 10
            )[:1800],
        }
        for i in (8, 9, 23, 24, 25, 26, 7, 10)
    ]
    ley_frags = [
        {
            "articulo": str(n),
            "titulo": f"Principio normativo {n}",
            "archivo": "Ley-29733.md",
            "linea": n * 10,
            "texto": (
                f"Artículo {n}. Principio normativo {n}\n"
                + f"El titular del banco de datos personales debe adoptar medidas técnicas, organizativas y legales para garantizar la seguridad en el artículo {n}. " * 10
            )[:1800],
        }
        for n in (9, 16, 17, 18, 5, 14, 7, 8)
    ]
    rag_frags = [
        {
            "id": f"F{i}",
            "archivo": f"PIMS-RIE-0{i % 6 + 1}.docx",
            "pagina": i,
            "fragmento": i,
            "codigo_documental": f"PIMS-RIE-0{i % 6 + 1}",
            "version": "0.3",
            "simulado": True,
            "sha256": f"{i:064x}",
            "texto": (
                f"Criterio documental {i}: los accesos a expedientes personales deben limitarse a usuarios nominados con revisión periódica documentada y evidencia de verificación. " * 8
            )[:1400],
        }
        for i in range(1, 13)
    ]
    return {
        "descripcion": desc,
        "categorias": ["Identificación", "Datos académicos"],
        "rol_privacidad": "responsable",
        "probabilidad": 4,
        "impacto": 4,
        "puntaje": 16,
        "nivel": "Alto",
        "contexto_documental": {"estado": "recuperado", "fragmentos": iso_frags, "sha256": "a" * 64},
        "contexto_legal": {"estado": "recuperado", "fragmentos": ley_frags, "sha256": "b" * 64},
        "contexto_rag": {"estado": "recuperado", "fragmentos": rag_frags},
        "soa": {"version": "0.3", "sha256": "c" * 64, "controles": []},
    }


class TestOptimizacionInferencia(unittest.TestCase):
    def test_perfil_compacto_reduce_drasticamente_prompt_y_esquema(self):
        ctx = _contexto_realista()
        with patch.dict(os.environ, {"PIMS_PERFIL_INFERENCIA": "estandar"}):
            esquema_std = json.dumps(construir_esquema(ctx), ensure_ascii=False)
            mensajes_std = construir_mensajes(ctx)
            chars_prompt_std = sum(len(m["content"]) for m in mensajes_std)

        with patch.dict(os.environ, {"PIMS_PERFIL_INFERENCIA": "compacto"}):
            self.assertEqual(perfil_inferencia(), "compacto")
            lim = limites_contexto()
            self.assertEqual(lim["max_iso"], 5)
            self.assertEqual(lim["max_ley"], 5)
            self.assertEqual(lim["max_rag"], 6)
            ctx_cmp = dict(ctx)
            ctx_cmp["contexto_documental"] = {"fragmentos": ctx["contexto_documental"]["fragmentos"][: lim["max_iso"]]}
            ctx_cmp["contexto_legal"] = {"fragmentos": ctx["contexto_legal"]["fragmentos"][: lim["max_ley"]]}
            ctx_cmp["contexto_rag"] = {"fragmentos": ctx["contexto_rag"]["fragmentos"][: lim["max_rag"]]}
            paquete = construir_paquete_compacto(ctx_cmp)
            esquema_cmp = json.dumps(construir_esquema_compacto(paquete), ensure_ascii=False)
            mensajes_cmp = construir_mensajes_compactos(ctx_cmp, paquete)
            chars_prompt_cmp = sum(len(m["content"]) for m in mensajes_cmp)

        # Reducción real y verificable: esquema >85% más pequeño y sin anyOf; prompt >60% más pequeño.
        self.assertNotIn('"anyOf"', esquema_cmp)
        self.assertLess(len(esquema_cmp), len(esquema_std) * 0.15)
        self.assertLess(chars_prompt_cmp, chars_prompt_std * 0.40)

    def test_hidratacion_compacta_preserva_citas_controles_y_reporte_completo(self):
        ctx = _contexto_realista()
        with patch.dict(os.environ, {"PIMS_PERFIL_INFERENCIA": "compacto"}):
            paquete = construir_paquete_compacto(ctx)
            cid_rag = next(iter(paquete["citas_rag"]))
            cid_ley = next(iter(paquete["citas_ley"]))
            cid_iso = next(iter(paquete["citas_iso"]))
            respuesta_compacta = {
                "riesgos_identificados": [
                    {
                        "riesgo": "Acceso no autorizado mediante cuentas compartidas",
                        "hecho_id": "H1",
                        "explicacion": "Hecho: cuentas compartidas y permisos excesivos en matrícula. Inferencia: posible consulta indebida sin trazabilidad individual.",
                        "amenaza": "Usuario con acceso a cuenta compartida",
                        "vulnerabilidad": "Cuentas compartidas y permisos excesivos",
                        "dano_personas": "Exposición no autorizada de expedientes académicos de estudiantes.",
                        "medida_concreta": "Eliminar cuentas compartidas en matrícula y aplicar cuentas nominales con mínimo privilegio.",
                        "verificacion": "Revisar inventario de cuentas activas y confirmar cero cuentas compartidas.",
                        "prioridad": "alta",
                    }
                ],
                "justificacion": "Escenario de riesgo alto por cuentas compartidas y permisos excesivos, conservando el respaldo diario declarado.",
                "opinion_llm": {
                    "probabilidad": 4,
                    "impacto": 4,
                    "justificacion_probabilidad": "Cuentas compartidas aumentan la probabilidad de acceso indebido.",
                    "justificacion_impacto": "Expedientes personales estudiantiles expuestos sin trazabilidad.",
                    "confianza": "media",
                    "datos_faltantes": ["Confirmar pruebas de restauración de la copia diaria"],
                },
                "indicadores_riesgo": [
                    {
                        "riesgo_idx": 1,
                        "indicador": "Porcentaje de cuentas compartidas activas",
                        "formula": "cuentas_compartidas / cuentas_activas * 100",
                        "fuente_datos": "Registro de usuarios del sistema de matrícula",
                        "frecuencia": "Mensual propuesta",
                        "umbral_propuesto": "0%",
                    }
                ],
                "referencias_rag": [
                    {"riesgo_idx": 1, "cita_id": cid_rag, "aplicacion": "Orienta la restricción de accesos nominales."}
                ],
                "referencias_ley": [
                    {
                        "riesgo_idx": 1,
                        "cita_id": cid_ley,
                        "motivo": "Posible brecha de medidas técnicas de seguridad sujeta a verificación.",
                        "evidencia_requerida": "Matriz de roles y bitácora de cuentas nominales.",
                    }
                ],
                "referencias_iso": [
                    {
                        "riesgo_idx": 1,
                        "cita_id": cid_iso,
                        "motivo": "Control candidato para cuentas nominales y mínimo privilegio.",
                        "evidencia_requerida": "Revisión firmada de privilegios del sistema de matrícula.",
                    }
                ],
            }
            with patch(
                "llm.ollama_client._solicitar",
                return_value={"done": True, "done_reason": "stop", "message": {"content": json.dumps(respuesta_compacta, ensure_ascii=False)}},
            ):
                analisis = analizar_con_ollama(ctx)

        self.assertEqual(len(analisis["riesgos_identificados"]), 1)
        self.assertEqual(analisis["riesgos_identificados"][0]["evidencia"], paquete["hechos"]["H1"])
        self.assertEqual(analisis["referencias_rag"][0]["cita"], paquete["citas_rag"][cid_rag]["cita"])
        self.assertEqual(analisis["referencias_ley"][0]["cita_normativa"], paquete["citas_ley"][cid_ley]["cita_normativa"])
        self.assertEqual(analisis["referencias_iso"][0]["cita_normativa"], paquete["citas_iso"][cid_iso]["cita_normativa"])
        # Consecuencias y recomendaciones derivadas determinísticamente en Python
        self.assertTrue(analisis["consecuencias"])
        self.assertTrue(analisis["recomendaciones"])
        self.assertIn("Contención prioritaria", analisis["recomendaciones"][0])

    def test_hidratacion_rechaza_indices_o_ids_invalidos(self):
        ctx = _contexto_realista()
        paquete = construir_paquete_compacto(ctx)
        invalido = {
            "riesgos_identificados": [{"riesgo": "R1", "hecho_id": "H999"}],
            "justificacion": "j",
            "opinion_llm": {},
        }
        with self.assertRaises(ValueError):
            hidratar_analisis_compacto(invalido, paquete)

    def test_perfil_invalido_lanza_error_en_config(self):
        with patch.dict(os.environ, {"PIMS_PERFIL_INFERENCIA": "invalido"}):
            with self.assertRaises(ValueError):
                obtener_configuracion()

    def test_evaluar_calidad_qwen_registra_telemetria_completa(self):
        caso = {
            "id": "caso_sintetico_telemetria",
            "descripcion": "El sistema académico permite cuentas compartidas sin revisión de accesos.",
            "probabilidad": 4,
            "impacto": 4,
            "categorias": ["Identificación"],
            "rol_privacidad": "responsable",
        }
        falso_compacto = {
            "riesgos_identificados": [
                {
                    "riesgo": "Acceso no autorizado",
                    "hecho_id": "H1",
                    "explicacion": "Hecho: cuentas compartidas.",
                    "amenaza": "Usuario no trazable",
                    "vulnerabilidad": "Cuentas compartidas",
                    "dano_personas": "Exposición de datos estudiantiles.",
                    "medida_concreta": "Crear cuentas individuales.",
                    "verificacion": "Auditar cuentas activas.",
                    "prioridad": "alta",
                }
            ],
            "justificacion": "Riesgo alto por cuentas compartidas.",
            "opinion_llm": {
                "probabilidad": 4,
                "impacto": 4,
                "justificacion_probabilidad": "Cuentas compartidas.",
                "justificacion_impacto": "Datos académicos.",
                "confianza": "media",
                "datos_faltantes": [],
            },
            "indicadores_riesgo": [
                {
                    "riesgo_idx": 1,
                    "indicador": "Cuentas compartidas",
                    "formula": "cuentas_compartidas / total_cuentas * 100",
                    "fuente_datos": "Directorio de usuarios",
                    "frecuencia": "Mensual",
                    "umbral_propuesto": "0%",
                }
            ],
            "referencias_rag": [],
            "referencias_ley": [],
            "referencias_iso": [],
        }
        with patch("skills.evaluacion_riesgo.recuperar_contexto", return_value={"estado": "sin_coincidencias", "fragmentos": [], "sha256": None, "mensaje": "Prueba ISO"}), \
                patch("skills.evaluacion_riesgo.recuperar_contexto_legal", return_value={"estado": "sin_coincidencias", "fragmentos": [], "sha256": None, "mensaje": "Prueba Ley"}), \
                patch("rag.recuperar_contexto.recuperar_contexto_rag", return_value={"estado": "sin_coincidencias", "fragmentos": [], "mensaje": "Prueba"}), \
                patch("db.repositorio.leer_soa", return_value={"controles": [], "version": None, "sha256": None}), \
                patch("llm.ollama_client._solicitar", return_value={
                    "done": True, "done_reason": "stop", "eval_count": 300, "prompt_eval_count": 1200,
                    "load_duration": 150_000_000, "prompt_eval_duration": 2_000_000_000, "eval_duration": 60_000_000_000,
                    "message": {"content": json.dumps(falso_compacto, ensure_ascii=False)},
                }):
            res = _evaluar_con_telemetria(caso, "false", perfil="compacto")
        self.assertEqual(res["perfil_inferencia"], "compacto")
        self.assertTrue(res["llm_disponible"])
        self.assertEqual(res["llamadas_ollama"][0]["eval_tokens_por_segundo"], 5.0)
        self.assertGreater(res["llamadas_ollama"][0]["prompt_chars"], 0)
        self.assertGreater(res["llamadas_ollama"][0]["schema_chars"], 0)


class TestIntegridadHistoricaDeterminista(unittest.TestCase):
    def test_normalizacion_canonica_independiente_de_timezone_y_orden_json(self):
        fila_local = {
            "id": 10,
            "actualizado": "2026-12-06T10:15:30.123456-05:00",
            "metadatos": {"z": 1, "a": {"b": -0.0, "c": 2}},
        }
        fila_vps = {
            "metadatos": {"a": {"c": 2, "b": 0.0}, "z": 1},
            "actualizado": "2026-12-06T15:15:30.123456+00:00",
            "id": 10,
        }
        self.assertEqual(serializar_fila_canonica(fila_local), serializar_fila_canonica(fila_vps))
        self.assertEqual(hash_fila_canonica(fila_local), hash_fila_canonica(fila_vps))

    def test_comparacion_por_fila_detecta_intercambio_de_asociaciones_entre_filas(self):
        """Igualdad de valores por columna NO implica igualdad de asociaciones dentro de cada fila."""
        fila_a_orig = {"id": 1, "codigo": "R-01", "estado": "aprobado"}
        fila_b_orig = {"id": 2, "codigo": "R-02", "estado": "propuesto"}
        # Mismo multiconjunto exacto por columna (id={1,2}, codigo={R-01,R-02}, estado={aprobado,propuesto}),
        # pero asociación (id -> estado) intercambiada.
        fila_a_swap = {"id": 1, "codigo": "R-01", "estado": "propuesto"}
        fila_b_swap = {"id": 2, "codigo": "R-02", "estado": "aprobado"}

        def _inv(f1, f2):
            tablas = {t: {"filas": 0, "sha256_filas": "0" * 64} for t in CLAVES_PRIMARIAS}
            filas_pk = {t: {} for t in CLAVES_PRIMARIAS}
            tablas["tratamientos"] = {"filas": 2, "sha256_filas": hash_fila_canonica({"1": f1, "2": f2})}
            filas_pk["tratamientos"] = {"1": hash_fila_canonica(f1), "2": hash_fila_canonica(f2)}
            return {"tablas": tablas, "filas_por_pk": filas_pk, "restricciones": {}, "indices": {}, "secuencias": {}}

        origen = _inv(fila_a_orig, fila_b_orig)
        destino_igual = _inv(fila_a_orig, fila_b_orig)
        destino_swap = _inv(fila_a_swap, fila_b_swap)

        ok = comparar_inventarios_por_fila(origen, destino_igual)
        self.assertTrue(ok["integro_global"])
        self.assertTrue(ok["integro_por_fila"])
        self.assertEqual(ok["tablas"]["tratamientos"]["coincidencias_exactas_pk"], 2)

        roto = comparar_inventarios_por_fila(origen, destino_swap)
        self.assertFalse(roto["integro_por_fila"])
        self.assertEqual(roto["tablas"]["tratamientos"]["filas_con_asociacion_distinta"], ["1", "2"])
        self.assertEqual(roto["tablas"]["tratamientos"]["coincidencias_exactas_pk"], 0)

    def test_normalizacion_canonica_fechas_iso_fracciones_cortas_python310(self):
        """Regresión Python 3.10: fracciones de segundos con 1-5 dígitos deben normalizarse igual que en 3.12."""
        casos = [
            ("2026-11-23T15:08:30.76914+00:00", "2026-11-23T15:08:30.769140+00:00"),
            ("2026-11-23 10:44:14.43362-05:00", "2026-11-23T15:44:14.433620+00:00"),
            ("2026-11-23T15:08:30.5Z", "2026-11-23T15:08:30.500000+00:00"),
            ("2026-11-23T15:08:30.12+00", "2026-11-23T15:08:30.120000+00:00"),
            ("2026-11-23T15:08:30.1234+0000", "2026-11-23T15:08:30.123400+00:00"),
            ("2026-11-23T15:08:30+00:00", "2026-11-23T15:08:30.000000+00:00"),
        ]
        for entrada, esperado in casos:
            self.assertEqual(normalizar_valor_canonico(entrada), esperado)
            self.assertEqual(
                hash_fila_canonica({"id": 1, "archivado": entrada}),
                hash_fila_canonica({"id": 1, "archivado": esperado}),
            )

    def test_inventariar_metadatos_pg17_consulta_pg_database_sin_abortar_transaccion(self):
        """Regresión PG17: no ejecutar SHOW lc_collate/lc_ctype (inexistentes en PG17) y usar pg_database."""
        import psycopg

        class _CursorFalso:
            def __init__(self, filas):
                self._filas = list(filas)

            def __iter__(self):
                return iter(self._filas)

            def fetchone(self):
                return self._filas[0] if self._filas else None

            def fetchall(self):
                return list(self._filas)

        class _ConexionPG17Simulada:
            def __init__(self):
                self.abortada = False
                self.consultas = []

            def execute(self, query, params=None):
                if self.abortada:
                    raise psycopg.errors.InFailedSqlTransaction("current transaction is aborted")
                texto = query.as_string(None) if hasattr(query, "as_string") else str(query)
                self.consultas.append(texto)
                if "SHOW" in texto and ("lc_collate" in texto or "lc_ctype" in texto):
                    self.abortada = True
                    raise psycopg.errors.UndefinedObject("unrecognized configuration parameter")
                if texto.startswith("SET LOCAL"):
                    return _CursorFalso([])
                if "SHOW" in texto:
                    valores = {
                        "server_version": "17.12 (Debian 17.12-1.pgdg13+1)",
                        "TimeZone": "UTC",
                        "bytea_output": "hex",
                        "extra_float_digits": "1",
                    }
                    for k, v in valores.items():
                        if k in texto:
                            return _CursorFalso([(v,)])
                if "pg_catalog.pg_database" in texto:
                    return _CursorFalso([("en_US.utf8", "en_US.utf8")])
                if "SELECT count(*)" in texto:
                    return _CursorFalso([(0,)])
                return _CursorFalso([])

        con = _ConexionPG17Simulada()
        inv = inventariar(con, unificado=True, incluir_filas=True, incluir_metadatos_pg=True)
        self.assertFalse(con.abortada)
        self.assertEqual(inv["metadatos_pg"]["server_version"], "17.12 (Debian 17.12-1.pgdg13+1)")
        self.assertEqual(inv["metadatos_pg"]["lc_collate"], "en_US.utf8")
        self.assertEqual(inv["metadatos_pg"]["lc_ctype"], "en_US.utf8")
        self.assertTrue(any("pg_catalog.pg_database" in q for q in con.consultas))
        self.assertFalse(any("SHOW" in q and ("lc_collate" in q or "lc_ctype" in q) for q in con.consultas))


if __name__ == "__main__":
    unittest.main()
