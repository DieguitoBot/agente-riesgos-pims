# Auditoría Independiente Final — Agente de Riesgos PIMS V3

- **Proyecto auditado:** `agente_riesgos_pims_v3/` (`https://github.com/DieguitoBot/agente-riesgos-pims`)
- **Fecha de auditoría:** 29/11/2026
- **Naturaleza del ejercicio:** Implementación académica simulada de un PIMS bajo ISO/IEC 27701:2025 en la Universidad Nacional de San Agustín de Arequipa (UNSA). **No constituye certificación ni aprobación institucional.**
- **Rama original inspeccionada:** `trabajo/expediente-privacidad-unsa` (`dba3449`)
- **Rama aislada de correcciones controladas:** `auditoria/correcciones-entrega-final` (sin modificar `main`, sin `push` ni `merge`)

---

## 1. Resumen ejecutivo

La auditoría independiente verificó directamente el estado Git, los 10 documentos DOCX del expediente PIMS UNSA, la fuente local `ISO_IEC_27701_2025.md` (OCR autorizado), el catálogo de 78 controles y la SoA, el clúster PostgreSQL real (`pims_riesgos_experimental`), el flujo RAG, los artefactos reales generados por Ollama, los exportadores de reportes (TXT/CSV/HTML/PDF), la postura de seguridad, el contrato API multiagente y la suite completa de pruebas.

**Diagnóstico inicial (antes de correcciones):** la rama `trabajo/expediente-privacidad-unsa` **NO estaba lista para entrega ni publicación en GitHub** por **3 fallos críticos confirmados**:
1. Un cambio en *staging* en `agente_riesgos_pims_v3/knowledge/evidencia_rag.py` importaba `mantenimiento.metricas`, módulo inexistente en esa rama (solo presente en `origin/main` vía PR #9), provocando **14 `ModuleNotFoundError`** en la suite unitaria y la caída al arrancar Flask.
2. Un archivo residual con comilla literal en el nombre (`funcionales y reorganizacion del agente PIMS V3"`) commiteado y subido en `dba3449`, incompatible con sistemas Windows (`git clone`/`checkout`).
3. Divergencia respecto a `origin/main` (`c147d99`, PR #9), dejando a esta rama sin `seguridad_documental.py`, sin `.github/workflows/pruebas-v3.yml` y con una **ruptura garantizada de CI** cuando se fusionen (`origin/main:tests/run_unitarias.py` invoca `loadTestsFromName('tests_experimento')`, pero `af0b19b` movió ese archivo a `tests/test_experimento.py`).

Adicionalmente se confirmaron **5 fallos de severidad alta** (falsos positivos sistemáticos por coincidencia de subcadenas `'formacion'`/`'informa'` en `'informacion'`, omisión de `sha256` en referencias legales y brechas de coherencia en reporte HTML/PDF, omisión de validación de actividad mínima al verificar un plan, fallo en descripciones cortas < 8 caracteres, y brechas de seguridad en despliegue compartido) y **5 debilidades documentales/normativas/operativas relevantes** (encabezados `4.` duplicados en `PIMS-RIE-04`, sección 8 posterior a firmas en `PIMS-RIE-06`, desajuste entre matriz `02`, plan `03` y SoA `04`, sobre-inferencias y latencias de 78–155 s en Ollama, y 7 documentos `proyecto` desincronizados en PostgreSQL tras la reorganización).

En la rama aislada `auditoria/correcciones-entrega-final` se aplicaron correcciones quirúrgicas a los hallazgos críticos y altos de código/reportes/seguridad, añadiendo `tests/test_auditoria_regresion.py` y verificando la suite sin regresiones.

---

## 2. Alcance de la auditoría

- **Incluido y verificado directamente:** repositorio Git local y ramas/worktrees, 10 DOCX en `knowledge/documentos/pims_unsa/`, `ISO_IEC_27701_2025.md` y `Ley-29733.md` locales, módulos Python y JS de `agente_riesgos_pims_v3/`, clúster PostgreSQL real `datos/postgres_demo` (consultas en `SET TRANSACTION READ ONLY` + pruebas de integración con `ROLLBACK`), 10 escenarios ficticios ejecutados contra recuperación RAG/ISO/Ley en PostgreSQL real, inspección de los 5 casos reales con Ollama y el PDF impreso de `datos/consolidacion/`, contratos API HTTP y seguridad.
- **No verificado en vivo (registrado como limitación):** generación nueva con el servicio Ollama en vivo (el puerto `127.0.0.1:11434` no fue accesible desde el entorno aislado de auditoría), ejecución distribuida con `pims-orquestador` (repositorio externo no clonado localmente ni accesible públicamente), y cotejo visual del PDF oficial original de ISO/IEC 27701:2025 (solo se dispone del Markdown OCR).

---

## 3. Fuentes revisadas

| Tipo | Archivos / Evidencias inspeccionadas |
|---|---|
| Repositorio y CI | `git status`, `git log`, `git worktree list`, `git merge-tree`, `.gitignore`, `agente_riesgos_pims_v3/.gitignore`, `origin/main:.github/workflows/pruebas-v3.yml`, `origin/main:agente_riesgos_pims_v3/tests/run_unitarias.py`, `origin/main:agente_riesgos_pims_v3/seguridad_documental.py`, `origin/main:agente_riesgos_pims_v3/mantenimiento/metricas.py` |
| Documentación proyecto | `README.md`, `CONTRIBUTING.md`, `agente_riesgos_pims_v3/README.md`, `agente_riesgos_pims_v3/docs/PROMPT_SKILL.md`, `docs/OPERACION_V3.md`, `docs/REFERENCIA_GESTITEL.md`, `docs/MEJORAS_IMPLEMENTACION_PIMS_27701.md` |
| Instrucciones locales | `agente_riesgos_pims_v3/knowledge/documentos/pims_unsa/LEEME_PRIMERO.txt`, `PROMPT_CODEX_INTEGRACION.txt` |
| Expediente PIMS (10 DOCX) | `PIMS-RIE-01`, `02`, `03`, `03A`, `04`, `05A`, `05B`, `06`, `07`, `21` (extracción íntegra de XML: párrafos, tablas y metadatos) |
| Normativa local | `ISO_IEC_27701_2025.md` (4 590 líneas, SHA256 `3ebb2f46...717f`), `Ley-29733.md` (SHA256 `491b1e2b...63d1`) |
| Código aplicación | `app.py`, `config.py`, `experimento.py`, `iniciar.sh`, `iniciar_local.py`, `db/*`, `knowledge/*`, `rag/*`, `llm/ollama_client.py`, `prompts/riesgo_prompt.py`, `skills/*`, `mantenimiento/*`, `templates/reporte.html`, `static/js/app.js`, `static/js/experimento.js` |
| Datos y evidencias privadas | PostgreSQL `pims_riesgos_experimental` (`pims_riesgos.*` y `gestitel_experimental.*`), `datos/consolidacion/auditoria_final.json`, `datos/consolidacion/funcional/caso_1..5.json`, `datos/consolidacion/visual/reporte_impreso.pdf` |
| Pruebas | Los 18 módulos en `agente_riesgos_pims_v3/tests/` + nuevo `test_auditoria_regresion.py` |

---

## 4. Estado del repositorio

Observado antes de crear la rama aislada:
- **Rama activa:** `trabajo/expediente-privacidad-unsa` en `dba3449` (2 commits por encima de `8f9dc59`: `af0b19b` reorganización/mejoras y `dba3449` commit accidental duplicado con archivo basura).
- **Rama `main` local:** desactualizada en `2ad8ad8` (4 commits detrás de `origin/main` en `c147d99`, que ya contiene PR #8 y PR #9).
- **Worktrees detectados:** `/tmp/pims-mantenimiento-final` (`2492340`, estado `prunable`) y `/tmp/pims-entrega-final-v3` (`mejora/entrega-final-pims-v3`, con trabajo no commiteado — no modificado durante esta auditoría).
- **Cambio en *staging* previo:** `agente_riesgos_pims_v3/knowledge/evidencia_rag.py` (+78/-16 líneas), importando `mantenimiento.metricas.medir` (inexistente en esa rama).
- **Higiene de secretos y tamaños:** `.env`, `ISO_IEC_27701_2025.md`, `.venv/` (144 MB) y `datos/` (>300 MB) están correctamente excluidos por `.gitignore`. No se detectaron credenciales ni claves rastreadas. Los archivos rastreados más pesados son `MOF-2005-TOMO-II.pdf` (25 MB) y `MOF-2005-TOMO-I.pdf` (23 MB), por debajo del límite de 50/100 MB de GitHub.

---

## 5. Requisitos del ingeniero

Reconstrucción estricta a partir de los documentos presentes en el repositorio (`CONTRIBUTING.md`, `README.md`, `PROMPT_SKILL.md`, `LEEME_PRIMERO.txt`, `PROMPT_CODEX_INTEGRACION.txt`, `docs/REFERENCIA_GESTITEL.md`, `docs/MEJORAS_IMPLEMENTACION_PIMS_27701.md`). No se halló una rúbrica oficial del docente en archivo separado dentro del repositorio.

| # | Requisito | Estado | Evidencia / Verificación | Brecha / Confirmación requerida |
|---|---|---|---|---|
| 1 | Adaptar plantillas ISO/IEC 27001:2013 | **Cumplido** | 10 DOCX redactados desde cero (`pims_unsa/`), sin reproducir plantillas licenciadas; `PIMS-RIE-01` §7 documenta sustitución de escala 0–2 suma por 1–5 P×I | Confirmar con docente si exige además tabla explícita de trazabilidad plantilla legada → PIMS-RIE |
| 2 | Alinear con ISO/IEC 27701:2025 | **Parcialmente cumplido** | 78 controles A/B validados contra `ISO_IEC_27701_2025.md` (`controles_iso.py`, `revision_soa.py`, `PIMS-RIE-04` v0.3) | `documento_iso.py` solo extrae 5 cláusulas (`4.3, 6.1.2, 6.1.3, 8.2, 8.3`); tablas A y enumeración 6.1.3 pendientes de cotejo con PDF oficial; etiqueta `A.3.16` imprecisa |
| 3 | Completar documentos para simulación académica UNSA | **Parcialmente cumplido** | 10 DOCX completos para `TRA-001/002/003`, marcados como `SIMULADO`, sin datos reales | Inconsistencias cruzadas entre `02`, `03` y `04`; encabezados `4.` repetidos en `04`; sección 8 tras firmas en `06`; 67 decisiones abiertas en SoA |
| 4 | Usar IA como apoyo en documentación y evaluación | **Cumplido (con límites)** | `llm/ollama_client.py`, `prompts/riesgo_prompt.py`, 5 casos reales en `datos/consolidacion/funcional/`, validadores deterministas | Persisten sobre-inferencias del modelo 4B (alertas en 4/5 casos) y latencias de 78–155 s |
| 5 | Incorporar documentación al funcionamiento del agente | **Cumplido** | `db/migrar.py`, `rag/documentos.py`, `rag/recuperar_contexto.py`, 29 docs / 2 428 fragmentos / 2 302 embeddings en PostgreSQL | 4 `.md` de proyecto y 3 claves movidas desincronizados en PG; 24/78 controles sin `TEMAS` explícitos en `documento_iso.py` |
| 6 | Justificar decisiones técnicas y normativas | **Cumplido** | `docs/MEJORAS_IMPLEMENTACION_PIMS_27701.md`, `docs/OPERACION_V3.md`, `docs/REFERENCIA_GESTITEL.md`, `PIMS-RIE-01` | Actualizar cifras de evaluaciones (`29` actuales vs `23` reportadas) y documentar divergencia 5×5 Gestitel (puntaje 12) |
| 7 | Presentar resultados verificables | **Parcialmente cumplido** | Pruebas unitarias y SQL reales pasando; 5 casos reales guardados; PDF impreso en `datos/consolidacion/visual/` | Reporte HTML/PDF previo omitía indicadores, SHA256 legal y título de artículo (corregido en rama aislada; requiere regenerar PDF) |
| 8 | Mantener compatibilidad multiagente | **Parcialmente cumplido (contrato)** | `POST /api/evaluar` y `GET /api/status` preservados y probados (`test_api.py`, `test_experimento.py`) | **Sin prueba distribuida real** contra `pims-orquestador`; riesgo de timeout HTTP en el orquestador ante respuestas de 120–155 s |
| — | Rúbrica oficial detallada del curso / criterios de calificación | **Sin evidencia / Requiere confirmación docente** | No existe PDF/MD oficial de rúbrica en el repositorio | Confirmar con el docente: umbral de puntaje 12 (Gestitel vs V3), número mínimo de controles cerrados en SoA y rol encargado UNSA |

---

## 6. Hallazgos confirmados (Matriz completa)

### Matriz de hallazgos

| ID | Hallazgo | Evidencia | Severidad | Impacto académico | Solución | Riesgo de regresión |
|---|---|---|---|---|---|---|
| **AUD-01** | `evidencia_rag.py` en *staging* importa `mantenimiento.metricas` inexistente en esta rama | `git diff --cached` L7; `unittest` arroja 14 `ModuleNotFoundError` | **CRÍTICO** | Impide ejecutar app y pruebas en entrega | Incorporar `mantenimiento/metricas.py` compatible con `origin/main` | Bajo |
| **AUD-02** | Archivo basura `funcionales y reorganizacion del agente PIMS V3"` commiteado (`dba3449`) | Raíz del repo (41 líneas ANSI); comilla `"` ilegal en Windows | **CRÍTICO** | Rompe `git clone` en Windows; mala presentación | Eliminar archivo (`rm`/`git rm`) en rama limpia antes de PR | Ninguno |
| **AUD-03** | Divergencia con `origin/main` (`c147d99`) + ruptura de CI (`run_unitarias.py`) al fusionar | `origin/main:tests/run_unitarias.py:20` busca `tests_experimento`, movido a `tests/test_experimento.py` en `af0b19b` | **CRÍTICO** | GitHub Actions fallará en el PR hacia `main` | Al integrar `origin/main`, eliminar `loadTestsFromName('tests_experimento')` en `run_unitarias.py` | Bajo |
| **AUD-04** | Sin `seguridad_documental.py` en esta rama + falta `MAX_CONTENT_LENGTH` + `embeddings.py` sin `allow_redirects=False`/sin bypass de proxy + rutas de historial/planes sin protección remota | `app.py`, `rag/embeddings.py:24`, `origin/main:seguridad_documental.py` | **ALTO** | Exposición de normativa ISO privada y APIs si se publica fuera de loopback | Incorporar `seguridad_documental.py` en fuentes (incl. Ley), limitar body a 1 MB, endurecer `embeddings.py`; documentar límite de despliegue compartido | Bajo |
| **AUD-05** | Falsos positivos sistemáticos por coincidencia de subcadenas (`'formacion'` en `'informacion'` y `'informa'` en `'informacion'`) | `documento_iso.py:58`, `documento_ley.py:21`; reproducido en escenario `E08` (disparó `A.3.17` y `Ley 18`) | **ALTO** | Contamina el contexto enviado al LLM con controles y artículos irrelevantes | Usar límites de palabra `\b` en ambos recuperadores y refinar términos de Art. 18 | Bajo |
| **AUD-06** | Omisión de `sha256` en referencias legales + brechas de coherencia en reporte HTML/PDF (sin indicadores, sin título de artículo Ley, enlaces muertos en PDF, header UNSA fijo, tarjetas `.riesgo` cortadas entre páginas) | `documento_ley.py:91`, `templates/reporte.html:7-17`, `datos/consolidacion/visual/reporte_impreso.pdf` págs. 2–6 | **ALTO** | Reporte PDF/HTML incompleto e incoherente frente a TXT y al contrato `PIMS-RIE-06` | Propagar `sha256` legal, renderizar indicadores, título de artículo, datos de verificación, header configurable y CSS `@media print` | Bajo |
| **AUD-07** | Validación permite marcar plan `verificado` con lista vacía `actividades=[]` | `experimento.py:199` (`any(not a['completada'] for a in []) == False`) | **ALTO** | Permite cerrar un tratamiento sin ninguna actividad ejecutada | Exigir `not salida['actividades'] or any(...)` cuando `estado == 'verificado'` | Bajo |
| **AUD-08** | Descripciones válidas < 8 chars fallan siempre en `ollama_client.py` + sin límite máximo de descripción | `evaluacion_riesgo.py:178`, `ollama_client.py:165`, `evidencia_rag.py:34` | **ALTO** | Error 503/fallback forzado ante entradas cortas y vector DoS en entradas gigantes | Acotar `minimo` a `min(8, len(desc))` y limitar `descripcion` a 20 000 chars | Bajo |
| **AUD-09** | Inconsistencias documentales en los 10 DOCX (`4.` duplicado en `04`, §8 tras firmas en `06`, `02` omite `A.3.25`/`A.1.2.6`, `01/02/06` y prompt dicen "SoA parcial", `A.3.16` mal resumido, `Aprobación` `PENDIENTE` vs `NO APLICA`, `LEEME_PRIMERO`/`PROMPT_CODEX` aún presentes) | Extracción XML de los 10 DOCX, `actualizar_soa.py:71`, `actualizar_formato_informe.py:34`, `riesgo_prompt.py:116` | **ALTO** | Cuestionamiento directo en sustentación por falta de trazabilidad interna | Corregidos `riesgo_prompt.py`, `PROMPT_SKILL.md` y `actualizar_soa.py`; revisión coordinada de DOCX + `db.migrar --solo` propuesta | Medio (cambia SHA DOCX/PG) |
| **AUD-10** | Cobertura parcial de cláusulas ISO en `documento_iso.py` (solo 5 cláusulas) y 24/78 controles sin `TEMAS` + defectos OCR adicionales no documentados (`7.8.1`, `6.1.2` `©)`/`qd)`, `6.1.3` `4)`/`8)`/`hy)`, `B.24.1`) | `documento_iso.py:10-68,123`; `ISO_IEC_27701_2025.md` L574–3147 | **MEDIO** | Pérdida de contexto normativo en escenarios sobre cláusulas 4.1/4.2/5.3/7.5/9/10 o controles sin palabras clave | Documentar defectos OCR y ampliar progresivamente cláusulas y `TEMAS` | Bajo |
| **AUD-11** | Sobre-inferencia del LLM 4B (alertas en 4/5 casos reales), omisión de controles clave (`A.3.5`/`A.1.2.6` en Caso 3, `A.3.8`/`A.3.25` en Caso 1), cita de Art. 14 como brecha (Caso 5) y latencias de 78–155 s | `datos/consolidacion/funcional/caso_1..5.json` | **MEDIO** | Riesgo de timeout en demostración en vivo y en `pims-orquestador`; requiere revisión humana obligatoria | Mantener alertas visibles, evaluar modelo más capaz o `num_ctx` calibrado, y documentar tiempos | Medio |
| **AUD-12** | PostgreSQL: 4 `.md` desincronizados y 3 claves huérfanas tras `af0b19b`; sin índice en `cambios(tratamiento_id)`; `recuperar_contexto_rag` lee 2 302 vectores antes de comprobar Ollama y recorta top-30 antes de `filtrar_alcance_pims`; fallo SQL tras Ollama descarta análisis (HTTP 503) | Inspección directa de `pims_riesgos_experimental`, `rag/recuperar_contexto.py:95-162`, `app.py:83` | **MEDIO** | Inventario de proyecto desfasado y penalización de ~1.4 s cuando falla embeddings | Reejecutar `db.migrar` para `.md` cuando se consolide; índice y reordenamiento propuestos como mejora segura | Medio |
| **AUD-13** | Deuda técnica menor: `normalizar` duplicada en 5 archivos, rama muerta `if admin` en `db/repositorio.py:36`, `PROMPT_SKILL.md` desactualizado ("13 controles"), CSV omite `dano`/`verificado_por`/`fecha_verificacion` | Análisis AST, `db/repositorio.py:36`, `PROMPT_SKILL.md:54`, `experimento.py:286` | **BAJO** | Mantenibilidad y pequeñas brechas de coherencia entre formatos | Limpiados `db/repositorio.py` y `PROMPT_SKILL.md`; consolidación de `normalizar` opcional | Bajo |

### Clasificación separada (A–E)
- **A. Fallos confirmados:** `AUD-01`, `AUD-02`, `AUD-03`, `AUD-04`, `AUD-05`, `AUD-06`, `AUD-07`, `AUD-08`.
- **B. Debilidades comprobadas:** `AUD-09`, `AUD-10`, `AUD-11`, `AUD-12`, `AUD-13`.
- **C. Limitaciones conocidas:** falta de PDF oficial ISO/IEC 27701:2025 para cotejo OCR; 67 decisiones SoA abiertas por ausencia de evidencia institucional UNSA; modelo local ligero (`qwen3.5:4b-q4_K_M`) con latencia alta en CPU/GPU modesta; `Ley-29733.md` con concordancias históricas de 2013; ausencia de autenticación en historial/planes para despliegue en red pública.
- **D. Mejoras opcionales:** índice `cambios(tratamiento_id)`, invertir orden de lectura de vectores vs `generar_embedding`, filtrar alcance PIMS antes del recorte top-30 semántico, añadir columnas `dano`/`verificado_por`/`fecha_verificacion` al final del CSV, unificar `normalizar()`.
- **E. Problemas no reproducidos:** no se pudo reproducir en vivo la generación Ollama ni la comunicación HTTP real con `pims-orquestador` por aislamiento del entorno de auditoría.

---

## 7. Inconsistencias documentales (Auditoría de los 10 DOCX)

Se extrajo directamente el XML (`word/document.xml`) de los 10 archivos en `agente_riesgos_pims_v3/knowledge/documentos/pims_unsa/`:

1. **Encabezados repetidos en `PIMS-RIE-04_SoA_Extracto.docx` (v0.3):** las secciones de las tres tablas se titulan todas `4. Revisión A.1`, `4. Revisión A.2` y `4. Revisión A.3` (error originado en `mantenimiento/actualizar_soa.py:71`).
2. **Orden estructural roto en `PIMS-RIE-06_Informe_Evaluacion_Tratamiento.docx` (v0.3):** el apartado `Revisión y firmas` (`[P25]`) aparece *antes* de `8. Estructura profesional del reporte dinámico` (`[P27]`), porque `mantenimiento/actualizar_formato_informe.py` anexó la sección 8 al final del archivo.
3. **Contradicción de nomenclatura sobre la SoA:** `PIMS-RIE-01` (`[P12]`), `PIMS-RIE-02` (`[P18]`) y `PIMS-RIE-06` (`[P24]`, Anexo 3) aún llaman a `PIMS-RIE-04` *"SoA parcial"*, y el archivo mantiene el nombre `PIMS-RIE-04_SoA_Extracto.docx`, mientras su contenido v0.3 se presenta como *"revisión sistemática de controles"* (78 controles).
4. **Ruptura de trazabilidad entre `PIMS-RIE-02`, `PIMS-RIE-03` y `PIMS-RIE-04`:**
   - `PIMS-RIE-04` propone **11 controles**, pero `PIMS-RIE-02` solo registra **5** (`A.3.8`, `A.3.9`, `A.3.5`, `A.1.4.8`, `A.1.4.9`). Omite **`A.3.25`** en `RIE-001` (pese a incluir `ACC-002`: registrar accesos) y **`A.1.2.6`** en `RIE-002` (pese a incluir `ACC-004`: evaluar EIPD), además de omitir `A.1.2.2`, `A.1.2.3`, `A.1.2.9` y `A.3.3`.
   - `PIMS-RIE-03` no tiene columna de control ISO asociado ni acciones `ACC-xxx` para los 4 controles transversales incluidos en la SoA (`programación pendiente`).
5. **Inconsistencia de tabla de metadatos y estado de aprobación:** `01`, `02`, `03`, `03A` y `06` usan 9 filas con `Aprobación: PENDIENTE`; `04` usa 7 filas con `Aprobación institucional: PENDIENTE`; mientras `05A`, `05B`, `07` y `21` declaran `Aprobación institucional: NO APLICA`.
6. **Contradicción menor en aceptación residual (`03` vs `03A`):** `PIMS-RIE-03` (`[P16]`) declara *"Estado actual de todas las aceptaciones: PENDIENTE"*, mientras `PIMS-RIE-03A` marca `RIE-002` como *"No aceptado; revisar opciones"* y `RIE-001`/`003` como *"Pendiente de verificar y aceptar"*.
7. **Abreviaturas no normalizadas en `PIMS-RIE-06`:** `[P12]` escribe `RIE-05A, RIE-05B, RIE-21 y RIE-04` sin prefijo `PIMS-`, y `[TBL15]` agrupa `ACC-001/002` y `ACC-003/004`.
8. **Restos operativos en carpeta `pims_unsa/`:** en esta rama siguen presentes `LEEME_PRIMERO.txt` y `PROMPT_CODEX_INTEGRACION.txt` (ya eliminados en `origin/main` `2492340`). No se encontraron restos de *prompts* de IA dentro del texto de los 10 DOCX; la única mención `27001:2013` aparece justificadamente en `PIMS-RIE-01` §7 explicando el descarte de la escala legada 0–2.
9. **Versionado en PostgreSQL:** los 10 DOCX coinciden 100 % en SHA256 con PostgreSQL y conservan 12 revisiones previas en `pims_riesgos.versiones_documentales` (`01`: 2, `02`: 2, `03A`: 2, `04`: 3, `06`: 3).

---

## 8. Validación normativa (ISO/IEC 27701:2025 y OCR)

Verificación directa sobre `ISO_IEC_27701_2025.md` (4 590 líneas, SHA256 `3ebb2f46b928d3a82570cb9cba8cb4bcd1ab5f632fbb24929c1507a58b3a717f`, privado y excluido de Git):

- **Estructura del Anexo A y Anexo B confirmada:** 78 controles/guías totales (`A.1`: 31 controles `A.1.2.2–A.1.5.5`; `A.2`: 18 controles `A.2.2.2–A.2.5.9`; `A.3`: 29 controles `A.3.3–A.3.31`, iniciando en `.3` porque `B.3.1` es *Objective* y `B.3.2` es *General*). **0 identificadores inventados y 0 controles omitidos** respecto al Anexo B del texto disponible.
- **Verificación de Cláusula 6.1.3 (`PIMS-RIE-03`):** en `ISO_IEC_27701_2025.md` L706–799 se confirma que `6.1.3` tiene subapartados `a)` a `h)` (donde `f)` es formular el plan de tratamiento, `g)` obtener aprobación/aceptación de propietarios y `h)` considerar las guías del Anexo B). La referencia `6.1.3 f)–g)` en `PIMS-RIE-03` es coherente, aunque el OCR dañó todas las etiquetas posteriores a `b)`.
- **Defectos OCR detectados más allá de `B.14.4`:**
  - `L574`: `## Leadership` (falta `5`).
  - `L676 / L684 / L696` (cláusula `6.1.2`): `©)` por `c)`, `qd)` por `d)`, falta etiqueta `e)`.
  - `L751 / L787 / L788 / L790` (cláusula `6.1.3`): falta `c)`, `4)` por `d)`, falta `e)`, `)` por `f)`, `8)` por `g)`, `hy)` por `h)`.
  - `L880`: `74 Communication` (por `7.4`).
  - `L896`: `#### 7.8.1 General` (por `7.5.1`).
  - `L2096 / L2098 / L2143`: `B.14`, `B.14.1`, `B.14.4` (solo `B.14.4` tenía corrección derivada en `documento_iso.py`).
  - `L2507`: `B.24.1` (por `B.2.4.1`).
  - `L2955`: `B,3.12` (capturado por la regex `B[.,]`).
  - `L3147`: `B.3.18 Confidentiality or non-` (título cortado en salto de línea).
  - Tablas `A.1`, `A.2` y `A.3`: columnas y códigos deteriorados por OCR — **no puede validarse el texto literal de las tablas A sin el PDF oficial autorizado**.
- **Brechas de cobertura normativa en el código:** `documento_iso.py:123` solo indexa 5 cláusulas (`4.3`, `6.1.2`, `6.1.3`, `8.2`, `8.3`), dejando fuera `4.1`, `4.2`, `4.4`, `5.3`, `7.5`, `9.1–9.3` y `10.1–10.2`. Además, el nombre resumido de `A.3.16` en `revision_soa.py` (`"Revisión de políticas de seguridad"`) distorsiona el título ISO (`B.3.16 Compliance with policies, rules and standards for information security` → *Cumplimiento de políticas, normas y estándares*).

---

## 9. Estado de la SoA

- **Cobertura del catálogo:** 78/78 controles presentes (`31 A.1 + 18 A.2 + 29 A.3`). Ningún control propuesto figura como `Implementado` ni existen exclusiones definitivas sin sustento.
- **Distribución actual (`PIMS-RIE-04` v0.3):** 11 `Incluido propuesto`, 49 `Pendiente de decisión`, 18 `Pendiente de rol` (`A.2.*`).
- **Análisis independiente de las 67 decisiones abiertas:**
  - **18 controles `A.2.*` (Encargado):** su estado `Pendiente de rol` es metodológicamente honesto mientras la UNSA no confirme formalmente que los tres procesos en alcance (`TRA-001/002/003`) actúan exclusivamente como Responsable (`PII Controller`). Una vez confirmado el rol, los 18 controles podrían excluirse con justificación explícita de no aplicabilidad por rol (6.1.3 e).
  - **Controles entre los 49 `Pendiente de decisión` que SÍ cuentan con evidencia parcial suficiente en el paquete documental para pasar a `Incluido propuesto` (sin forzar implementación):**
    - `A.1.3.2`, `A.1.3.3`, `A.1.3.4`, `A.1.3.7`, `A.1.3.10` (derechos e información a titulares): exigidos por la Ley 29733 (Arts. 18–20) y mencionados en `politica_privacidad_unsa.md`.
    - `A.1.4.2` y `A.1.4.3` (limitación de recogida y tratamiento): directamente vinculados al principio de proporcionalidad (Ley 29733 Art. 7) y a `TRA-002`/`TRA-003`.
    - `A.3.4` (roles de seguridad), `A.3.13` (requisitos legales — Ley 29733), `A.3.17` (sensibilización y formación — explícitamente prevista en `PIMS-RIE-03` §2 `[P14]`), `A.3.18` (confidencialidad — central en `RIE-001` y `RIE-002`) y `A.3.23` (autenticación segura — complementaria a `A.3.8`/`A.3.9`).
  - **Controles que DEBEN permanecer abiertos por falta real de evidencia:** `A.1.2.7` (contratos con encargados), `A.1.2.8` (corresponsabilidad), `A.1.3.11` (decisiones automatizadas), `A.1.5.2–A.1.5.5` (transferencias internacionales), `A.3.20–A.3.22` (medios/equipos físicos) y `A.3.27–A.3.30` (desarrollo/externalización).
- **Frontera con SoA Studio (multiagente):** este agente debe limitarse a producir **recomendaciones de controles derivadas de riesgos** (entrada a 6.1.3 b/d) y su extracto documental del módulo de riesgos (`PIMS-RIE-04`). La consolidación oficial de la SoA corporativa (y cualquier mapeo hacia otras ediciones como ISO 27001:2022) corresponde a **SoA Studio**, evitando duplicación de fuente de verdad.

---

## 10. Estado de PostgreSQL

Comprobado directamente sobre `pims_riesgos_experimental` (clúster `datos/postgres_demo`, socket Unix `.s.PGSQL.55440`, transacción `READ ONLY`):

| Métrica | Documentado (`docs/MEJORAS...`) | Comprobado en PostgreSQL real | Observación |
|---|---:|---:|---|
| Documentos en `pims_riesgos.documentos` | 29 | **29** (`8 inst / 3 norm / 18 proy`) | Coincide exacto |
| Fragmentos en `pims_riesgos.fragmentos` | 2 428 | **2 428** (`2 302 rag / 86 iso / 40 ley`) | Coincide exacto |
| Vectores (`embeddinggemma`, 768 dims) | 2 302 | **2 302** (0 nulos en `rag`) | Coincide exacto |
| Versiones archivadas (`versiones_documentales`) | 12 | **12** (`01`:2, `02`:2, `03A`:2, `04`:3, `06`:3) | Coincide exacto |
| Integridad `sha256` vs `encode(sha256(original),'hex')` | 0 errores | **0 discrepancias** | Íntegro |
| Evaluaciones en `gestitel_experimental.evaluaciones` | 23 previas (+5 = 28) | **29** (`1 demo + 28 ollama`, última 24/11 11:58) | +1 evaluación posterior del 24/11 |
| Planes / Actividades / Cambios | — | **85 / 85 / 6** (`0` verificados, `0` con responsable) | Sin destrucción de datos |

- **Protección de privilegios y RLS comprobada:** el rol `pims_experimental_app` tiene **solo `SELECT`** sobre `pims_riesgos.*` (`RLS=true`) y **solo `SELECT, INSERT`** sobre `gestitel_experimental.evaluaciones` y `cambios` (no puede hacer `UPDATE` ni `DELETE` de evaluaciones ni de la bitácora).
- **Hallazgos en BD:**
  1. **Desincronización disco vs PG en 7 archivos `proyecto`:** tras `af0b19b`, 4 archivos (`README.md`, `CONTRIBUTING.md`, `agente_riesgos_pims_v3/README.md`, `docs/OPERACION_V3.md`) cambiaron de SHA en disco y 3 claves huérfanas (`PROMPT_SKILL.md`, `RAG.md`, `VALIDACION.md` en ruta anterior) siguen en `pims_riesgos.documentos`. (Tienen 0 fragmentos RAG; los 10 DOCX, ISO, Ley y 8 institucionales sí están 100 % sincronizados).
  2. **Duplicado heredado:** `Ley-29733.md` y `knowledge/documentos/ley_29733.md` comparten SHA256 `491b1e2b...` (40 artículos `ley` vs 51 fragmentos `rag`), documentado y aceptado.
  3. **Falta índice en `gestitel_experimental.cambios(tratamiento_id)`** y `RLS=false` en `gestitel_experimental.*`.
  4. **Cierre previo no limpio del clúster:** `postgres_demo.log` mostró múltiples arranques con recuperación automática de WAL por detenciones abruptas (`Ctrl+C`/apagado sin `pg_ctl stop`).

---

## 11. Calidad del RAG

Se probó la recuperación real (`documento_iso`, `documento_ley`, `rag/recuperar_contexto.py`) sobre PostgreSQL real con **10 escenarios ficticios variados** (`E01`–`E10`, en modo BM25 porque Ollama embeddings no estaba activo en el entorno aislado):

| Escenario | P×I (Nivel) | ISO recuperados (antes de fix) | Ley recuperados (antes de fix) | Hallazgo clave |
|---|---|---|---|---|
| `E01` TRA-001 permisos excesivos | 12 (Alto) | `A.3.9, A.3.31, A.1.4.2, A.3.25, A.3.8, A.1.3.7, A.3.15, A.3.16` | `9, 7, 16` | Recupera todos los controles clave y el expediente PIMS |
| `E02` TRA-001 enlace público | 16 (Alto) | `A.3.23, A.3.7, A.3.9` | `17, 9, 16` | Preciso, incluye `politica_privacidad_unsa.md` |
| `E03` TRA-002 bienestar salud | 15 (Alto) | `A.3.5, A.3.9, A.1.2.6, A.1.2.3, A.1.4.2, A.3.8` | `2, 5, 7, 9, 13, 14` | Recupera `A.3.5` y `A.1.2.6` correctamente |
| `E04` TRA-003 retención biblioteca | 9 (Medio) | `A.1.4.8, A.1.4.9, A.1.4.6` | `8, 20` | Muy preciso y sin mezcla de otros `TRA` |
| `E05` TRA-001 correo a terceros | 20 (Crítico) | `A.1.4.10, A.3.26, A.3.7, A.1.2.3, A.1.2.7, A.1.5.5, A.3.10, A.1.3.8` | `17, 5, 9, 16, 21, 14` | Amplio y pertinente; incluye `Art. 14` (excepciones) |
| `E06` Encargado sin contrato | 12 (Alto) | `A.2.4.3, A.2.2.2, A.3.10, A.3.30` | `30, 20` | Filtra correctamente por rol `encargado` (0 `A.1.*`); BM25 arrastra ruido (`estatuto`, `MOF`) |
| `E07` Derechos ARCO | 8 (Medio) | `A.1.3.10, A.1.3.7, A.1.4.4, A.1.4.9` | `20, 19, 22, 8` | Pertinente |
| `E08` Respaldos / pérdida información | 12 (Alto) | `A.3.24, A.3.17 (!), A.3.20, A.3.8, A.3.9` | `16, 9, 18 (!)` | **Falso positivo confirmado:** `'informacion'` disparó `A.3.17` y `Art. 18` (**corregido**) |
| `E09` Transferencia internacional | 16 (Alto) | `A.1.5.2, A.1.5.4, A.3.25, A.1.2.3, A.3.14, A.3.7, A.1.2.5, A.1.2.9` | `11, 15` | Pertinente; BM25 incluye `ROF`/`MOF` con ruido |
| `E10` Controles existentes + negación | 4 (Bajo) | `A.3.9, A.3.25, A.3.24, A.3.26, ...` | `16, 9` | La discriminación de controles ya existentes recae enteramente en el LLM |

Debilidades técnicas adicionales detectadas en RAG:
- `recuperar_contexto_rag` carga 2 302×768 floats (~1.4 s) desde PostgreSQL *antes* de comprobar si `generar_embedding()` responde.
- `semanticos = semanticos[:30]` se trunca *antes* de aplicar `filtrar_alcance_pims()`, lo que puede reducir candidatos semánticos del tratamiento solicitado.
- La evaluación de pertinencia semántica de los fragmentos frente a riesgos concretos sigue requiriendo revisión humana.

---

## 12. Calidad de Ollama

Inspección independiente (sin usar el LLM como juez) de los **5 casos reales ejecutados con `qwen3.5:4b-q4_K_M`** (`datos/consolidacion/funcional/caso_1..5.json`):

| Caso | P×I Usuario vs IA | Tiempo | Citas ISO obtenidas vs esperadas | Citas RAG | Alertas coherencia | Evaluación crítica independiente |
|---|---|---:|---|---|---:|---|
| 1 (`RIE-001`) | 12 Alto vs 12 Alto | 77.9 s | `A.3.9` (omitidas `A.3.8`, `A.3.25`, `A.3.31`) | `F1` (`PIMS-RIE-01`) **×2** | **3** | Sobre-infirió 2 riesgos desde "no consta"; omitió `PIMS-RIE-02/03/05A` y 3 controles clave |
| 2 (Enlace) | 16 Alto vs 9 Medio | 125.9 s | `A.3.7`, `A.3.9` | `PIMS-RIE-01`, `ISO` | **3** | Sobre-infirió 3 riesgos secundarios (transferencia, rol, EIPD) no declarados |
| 3 (`RIE-002`) | 15 Alto vs 15 Alto | 130.1 s | `A.3.9` (**omitidas `A.3.5`, `A.1.2.6`**) | `01`, `ISO`, `02`, `05A` | **1** | Buen RAG documental, pero perdió los 2 controles más críticos para datos sensibles de bienestar |
| 4 (`RIE-003`) | 9 Medio vs 9 Medio | 120.2 s | `A.1.4.8`, `A.1.4.9` | `01`, `ISO` | **0** | Mejor resultado del conjunto; aún agregó un riesgo secundario de prioridad `alta` en caso `Medio` |
| 5 (Terceros) | 20 Crítico vs 12 Alto | 154.7 s | `A.3.7`, `A.3.26`, `A.1.2.3` | `01`, `ISO`, `política` ×2 | **1** | Citó **Ley Art. 14** (excepciones al consentimiento) como brecha; latencia > 2.5 min |

**Conclusión sobre Ollama:** los guardarraíles deterministas (JSON Schema con `enum` de citas por fuente, cálculo P×I en Python, `validar_vinculos_documentales`, `revisar_contenido`) funcionan muy bien evitando citas inventadas y señalando sobre-inferencias, pero el modelo `4B` aún presenta sub-cobertura de controles, repetición de `F1` y tiempos de 78–155 s incompatibles con *timeouts* cortos en demostraciones o integración multiagente.

---

## 13. Resultados y reportes (TXT, CSV, HTML y PDF)

Inspección directa de `skills/reporte.py`, `experimento.py`, `templates/reporte.html` y `datos/consolidacion/visual/reporte_impreso.pdf` (7 páginas A4, 596×843 pt):

- **TXT (`base` y `txt`):** completo, distingue cálculo Python, opinión IA, citas verificadas, fuentes consultadas, indicadores propuestos y plan vigente.
- **CSV:** incluye escape contra inyección de fórmulas (`=`, `+`, `-`, `@`, `\t`, `\r`) y BOM UTF-8. **Brecha menor:** omite las columnas `dano`, `verificado_por` y `fecha_verificacion` presentes en SQL; además mostraba `"No declarado"` en `sha256` de referencias legales (resuelto al propagar `sha256` en `documento_ley.py`).
- **HTML y PDF impreso (inspeccionados página a página antes del fix):**
  1. **Omitía `indicadores_riesgo`** completamente (presentes en TXT y JSON).
  2. **Omitía `evidencia_verificacion`, `verificado_por` y `fecha_verificacion`** de planes verificados.
  3. **Mostraba `"7 · Ley-29733.md"`** sin `"Artículo 7 — <título>"` y sin `SHA256` (comprobado en `reporte_impreso.pdf` pág. 6).
  4. **Imprimía el texto muerto `"Cotejar fuente en PostgreSQL"`** en papel/PDF (pág. 6).
  5. **Partía tarjetas `.riesgo` entre páginas** (págs. 2→3 y 3→4 del PDF).
  6. **Ignoraba `PIMS_INSTITUCION` y `PIMS_ETIQUETA_ENTORNO`**, dejando fija la cabecera UNSA.
  - **Estado tras corrección en rama aislada:** los 6 defectos fueron corregidos en `skills/reporte.py`, `knowledge/documento_ley.py` y `templates/reporte.html` y validados con `test_auditoria_regresion.py`. **Limitación:** el PDF `datos/consolidacion/visual/reporte_impreso.pdf` no fue regenerado en esta auditoría (requiere Chromium/Playwright con servidor Flask activo).

---

## 14. Seguridad

| Aspecto | Entorno local (`127.0.0.1`) | Despliegue compartido / red | Estado en auditoría |
|---|---|---|---|
| Inyección SQL | Consultas parametrizadas (`%s`) + `sql.Identifier` en DDL | Seguro | Verificado |
| XSS | `app.js`/`experimento.js` usan `textContent`; Jinja2 autoescapa HTML (probado en `test_consolidacion.py`) | Seguro | Verificado |
| CSV Formula Injection | Prefijo `'` ante `= + - @ \t \r` (`experimento.py:297`) | Seguro | Verificado |
| Protección fuentes privadas (`/api/documentos`, `/api/fuente-rag`, `/api/fuente-iso`, `/api/fuente-ley`) | Permitido en loopback sin proxy | Requiere `Authorization: Bearer <PIMS_DOCUMENTOS_TOKEN>` (`seguridad_documental.py`) | **Corregido** en rama aislada (incluido `/api/fuente-ley`) |
| Tamaño de payload y `descripcion` | `MAX_CONTENT_LENGTH = 1 MB`, `descripcion <= 20 000` chars | Acotado | **Corregido** en rama aislada |
| Comunicación con Ollama | `ollama_client.py` valida loopback, `trust_env=False`, `allow_redirects=False`; `embeddings.py` endurecido con `allow_redirects=False` y `proxies={None}` | Seguro local | **Corregido** en rama aislada |
| Historial, edición de planes y `/api/evaluar` | Sin auth (asumido usuario único en loopback) | **Expuesto sin auth ni CSRF/rate-limit** si se publica fuera de loopback | **Riesgo residual documentado** (requiere proxy con auth global en red) |
| Cabeceras HTTP en `/` y reportes HTML | `Cache-Control: no-store` en `/`; faltan `CSP` / `X-Frame-Options` globales | Recomendable en proxy inverso | Limitación conocida |
| Credenciales y norma privada | `.env` con modo `0600` y fuera de Git; `ISO_IEC_27701_2025.md` ignorado | Seguro | Verificado |

---

## 15. Compatibilidad multiagente

- **Independencia operativa verificada:** `agente_riesgos_pims_v3` no importa ni depende en tiempo de ejecución de ninguno de los otros 7 agentes ni del orquestador.
- **Contrato API preservado:**
  - `POST /api/evaluar`: acepta `{descripcion, probabilidad, impacto, categorias?, rol_privacidad?, modelo?, exigir_ia?}`; devuelve HTTP 200 con `agente`, `skill`, `puntaje`, `nivel`, `riesgos_identificados`, `justificacion`, `recomendaciones`, `analisis_ia`, `llm_disponible`, `modo`, `modelo`, `mensaje`, `reporte_texto`, `evaluacion_id`, `experimento_id` (cuando persiste IA), `referencias_iso`, `referencias_ley`, `referencias_rag`, `documentacion_soa`. HTTP 400 en entrada inválida; HTTP 503 si `exigir_ia: true` y falla Ollama o si falla persistencia tras IA.
  - `GET /api/status`: devuelve HTTP 200 con `ollama`, `servicio_disponible`, `modelo`, `skill: "evaluar_riesgo"`, `mensaje`, `modelos_instalados`, `timeout_segundos`.
- **Diferencias de dominio respetadas:**
  - Matriz **5×5** (`1–5 Bajo, 6–11 Medio, 12–19 Alto, 20–25 Crítico`), explícitamente diferenciada del módulo de Terceros (**4×4**) y de la semilla Gestitel (donde 12 es Medio).
  - SoA propia acotada al alcance de riesgos bajo ISO/IEC 27701:2025, sin sobreescribir el catálogo de **SoA Studio**.
- **Riesgos de integración pendientes de prueba distribuida real:**
  1. `pims-orquestador` no está clonado localmente: solo se validó el **contrato local**, NO una prueba distribuida real.
  2. Las respuestas con Ollama real tardan **78–155 s**: si el orquestador usa un *timeout* HTTP de 30–60 s, cortará la petición antes de recibir respuesta.
  3. Si el orquestador envía `POST /api/evaluar` desde otro host (no loopback) y luego intenta consultar `/api/fuente-iso/...` o `/api/fuente-rag/...`, deberá enviar `Authorization: Bearer <PIMS_DOCUMENTOS_TOKEN>`.

---

## 16. Pruebas ejecutadas

1. **Verificación sintáctica Python y JS:**
   - `.venv/bin/python -m compileall -q -x '(^|/)(\.venv|datos)/' .` → **OK (exit 0)**.
   - `node --check static/js/app.js` y `node --check static/js/experimento.js` → **OK (exit 0)**.
2. **Suite unitaria (sin PostgreSQL ni Ollama reales) antes de correcciones:**
   - `Ran 42 tests — FAILED (errors=14, skipped=4)` por `ModuleNotFoundError: No module named 'mantenimiento.metricas'`.
3. **Suite unitaria después de correcciones (`auditoria/correcciones-entrega-final`):**
   - `.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v` → **Ran 145 tests in 0.468s — OK (skipped=13)** (132 unitarias pasadas, 0 fallos, 0 errores, incluidas las 5 nuevas pruebas de `test_auditoria_regresion.py`).
4. **Suite completa con PostgreSQL real (`PIMS_TEST_CONSOLIDACION=1 PIMS_TEST_DOCUMENTAL=1 PIMS_TEST_LECTURA=1 PIMS_TEST_EXPERIMENTO=1`):**
   - `.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v` contra `pims_riesgos_experimental` real (rollback automático de transacciones sintéticas y apagado limpio `pg_ctl -m fast stop`) → **Ran 145 tests in 89.094s — OK (0 fallos, 0 errores, 0 omitidas)**.
5. **Prueba funcional de recuperación en PostgreSQL real (10 escenarios `E01`–`E10`):**
   - Ejecutada en modo solo lectura sobre los 2 428 fragmentos reales, descubriendo y verificando el fallo `AUD-05` (`E08`).

---

## 17. Pruebas pendientes

- Ejecución de **10 escenarios en vivo contra Ollama** (`127.0.0.1:11434`) tras el fix `AUD-05` para medir reducción de falsos positivos y latencia real.
- Regeneración y verificación visual del **PDF impreso** vía Playwright/Chromium tras las mejoras de `templates/reporte.html` (`@media print`, indicadores, artículos Ley 29733 y SHA256).
- **Prueba distribuida real con `pims-orquestador`** verificando *timeouts*, códigos HTTP, cabeceras Bearer y coexistencia con los otros 7 agentes.
- **Cotejo manual con el PDF oficial autorizado de ISO/IEC 27701:2025** de la cláusula `6.1.3` y las tablas `A.1`, `A.2` y `A.3`.
- **Sincronización con `origin/main` (`c147d99`)** y corrección de `tests/run_unitarias.py` antes de ejecutar GitHub Actions (`.github/workflows/pruebas-v3.yml`).

---

## 18. Correcciones realizadas (rama `auditoria/correcciones-entrega-final`)

Sin modificar `main`, sin modificar `trabajo/expediente-privacidad-unsa`, sin alterar `.env` ni datos de PostgreSQL y sin ejecutar `push`/`merge`:

1. `agente_riesgos_pims_v3/mantenimiento/metricas.py` *(nuevo)*: módulo de medición optativa compatible con `origin/main` y `knowledge/evidencia_rag.py` (**resuelve `AUD-01`**).
2. Eliminación de `funcionales y reorganizacion del agente PIMS V3"` en la rama aislada (**resuelve `AUD-02`**).
3. `agente_riesgos_pims_v3/seguridad_documental.py` *(nuevo)* + `agente_riesgos_pims_v3/app.py` + `agente_riesgos_pims_v3/rag/embeddings.py`: protección `@acceso_documental` en `/api/documentos`, `/api/fuente-rag`, `/api/fuente-iso` y `/api/fuente-ley`; `MAX_CONTENT_LENGTH = 1 MB`; `allow_redirects=False` y `proxies={None}` en embeddings (**resuelve `AUD-04` en ámbito de fuentes y límites de entrada**).
4. `agente_riesgos_pims_v3/knowledge/documento_iso.py` y `documento_ley.py`: coincidencia por límite de palabra `\b` y refinamiento de palabras clave de Art. 18 (**resuelve `AUD-05`**).
5. `agente_riesgos_pims_v3/knowledge/documento_ley.py`, `skills/reporte.py` y `templates/reporte.html`: propagación de `sha256` legal, título completo de artículos Ley 29733, tabla de indicadores propuestos, detalles de verificación de planes, cabecera configurable por variables de entorno y reglas CSS `@media print` (`break-inside: avoid`, ocultar enlaces relativos) (**resuelve `AUD-06`**).
6. `agente_riesgos_pims_v3/experimento.py`: exige al menos una actividad registrada y completada para marcar `estado='verificado'` (**resuelve `AUD-07`**).
7. `agente_riesgos_pims_v3/skills/evaluacion_riesgo.py`, `llm/ollama_client.py`, `knowledge/evidencia_rag.py`: tope de 20 000 caracteres para `descripcion` y ajuste de `minimo_ev = max(1, min(8, len(desc)))` (**resuelve `AUD-08`**).
8. `agente_riesgos_pims_v3/prompts/riesgo_prompt.py`, `docs/PROMPT_SKILL.md`, `mantenimiento/actualizar_soa.py`, `db/repositorio.py`: sincronización de texto SoA 0.3 / 78 controles, corrección de numeración `4.1/4.2/4.3` en el generador de SoA y eliminación de rama muerta `if admin` (**resuelve parcialmente `AUD-09`/`AUD-13`**).
9. `agente_riesgos_pims_v3/tests/test_auditoria_regresion.py` *(nuevo)*: 5 pruebas de regresión cubriendo todos los hallazgos corregidos.

*Nota:* No se modificaron los archivos `.docx` en disco ni el esquema SQL para no alterar hashes respecto a PostgreSQL ni modificar relaciones documentales sin revisión del equipo.

---

## 19. Limitaciones

- No existe PDF oficial de ISO/IEC 27701:2025 en el entorno; la validación se realizó contra `ISO_IEC_27701_2025.md` (OCR).
- No se pudo invocar Ollama en vivo ni `pims-orquestador` desde el entorno aislado de auditoría.
- No se regeneró el PDF de muestra tras el ajuste de `templates/reporte.html`.
- No existe rúbrica oficial del docente como archivo dentro del repositorio.
- Los 10 documentos DOCX y la SoA siguen siendo una simulación académica sin evidencia operativa ni aprobación de la UNSA.

---

## 20. Riesgos residuales

1. **Riesgo de fallo en GitHub Actions al fusionar ramas:** mientras no se integre `origin/main` y se retire `loadTestsFromName('tests_experimento')` de `tests/run_unitarias.py`, el workflow `pruebas-v3.yml` fallará en PR.
2. **Riesgo en demostración en vivo (latencia Ollama):** evaluaciones de 78–155 s pueden parecer colgadas o expirar si el orquestador o navegador esperan menos tiempo.
3. **Riesgo de cuestionamiento documental en sustentación:** los 10 DOCX aún mantienen el encabezado `4.` duplicado en `PIMS-RIE-04`, sección 8 tras firmas en `PIMS-RIE-06`, y omisión de `A.3.25`/`A.1.2.6` en `PIMS-RIE-02`.
4. **Riesgo de exposición en despliegue compartido:** publicar Flask fuera de `127.0.0.1` expondría historial, edición de planes y `/api/evaluar` si no se coloca un proxy inverso con autenticación global.
5. **Riesgo de caída de PostgreSQL tras análisis IA:** `POST /api/evaluar` devuelve HTTP 503 y descarta el análisis si falla `guardar_evaluacion()`.

---

## 21. Evaluación académica orientativa

- **Fortalezas destacables:** arquitectura honesta y verificable (cálculo determinista en Python separado de la opinión LLM, guardarraíles estrictos contra citas inventadas, almacenamiento íntegro con SHA256 y versionado en PostgreSQL, permisos de mínimo privilegio con inmutabilidad de evaluaciones y bitácora, control de concurrencia HTTP 409, y transparencia explícita sobre el carácter simulado y los límites OCR).
- **Nivel actual (tras correcciones de esta rama):** **Muy sólido técnicamente (≈ 85–90 %)**; alcanzará **nivel sobresaliente (95 %+)** al integrar `origin/main` + corregir `tests/run_unitarias.py`, actualizar los 4 defectos menores en los DOCX (`02`, `04`, `06`) con re-migración selectiva, regenerar el PDF de muestra y ejecutar una prueba de integración real con `pims-orquestador`.

---

## 22. Recomendaciones finales

1. **Integrar `origin/main` y corregir CI (`tests/run_unitarias.py`):** quitar `loadTestsFromName('tests_experimento')` porque `discover('tests')` ya ejecuta `tests/test_experimento.py`, y confirmar que `LEEME_PRIMERO.txt`, `PROMPT_CODEX_INTEGRACION.txt` y `funcionales y reorganizacion...` queden fuera de la rama final.
2. **Consolidar los DOCX y resincronizar PostgreSQL:** corregir `A.3.16`, encabezados `4.1–4.3` en `PIMS-RIE-04`, posición de §8 en `PIMS-RIE-06`, añadir `A.3.25`/`A.1.2.6` en `PIMS-RIE-02`, y ejecutar `db.migrar --solo ...` + `rag.indexar`.
3. **Preparar respaldo de demostración:** verificar Ollama + `qwen3.5:4b-q4_K_M` y PostgreSQL antes de la sustentación, tener evaluaciones reales ya guardadas en el historial para demostrar edición/verificación/PDF instantáneamente, y coordinar el *timeout* HTTP (> 180 s) con el equipo de `pims-orquestador`.
4. **Cerrar decisiones justificables de la SoA** (o explicar explícitamente en sustentación por qué se dejaron 67 abiertas y cuál es la frontera con **SoA Studio**).

---

## 23. Consolidación y cierre final (rama `consolidacion/entrega-final-pims-v3`)

Tras la auditoría inicial se ejecutó la fase de consolidación en la rama local independiente `consolidacion/entrega-final-pims-v3` (preservando intactas `main`, `trabajo/expediente-privacidad-unsa` y `auditoria/correcciones-entrega-final`, sin `push` ni `merge` remoto, sin tocar `.env` ni eliminar datos).

### 23.1 Hallazgos resueltos vs. pendientes

| ID | Estado final | Evidencia de cierre / pendiente |
|---|---|---|
| **AUD-01** | **RESUELTO** | `mantenimiento/metricas.py` consolidado con `origin/main`; 0 `ModuleNotFoundError`. |
| **AUD-02** | **RESUELTO** | Archivo `funcionales y reorganizacion del agente PIMS V3"` eliminado de la rama final. |
| **AUD-03** | **RESUELTO** | `origin/main` (`c147d99`, PR #9) integrado localmente en `consolidacion/entrega-final-pims-v3`; conflicto en `evidencia_rag.py` resuelto; `tests/run_unitarias.py` corregido (retirado `loadTestsFromName('tests_experimento')`); comando exacto de GitHub Actions aprobado (**153 pruebas, 140 OK, 13 skip SQL, 0.473 s**). |
| **AUD-04** | **RESUELTO (fuentes/límites)** / **Residual en red pública** | `seguridad_documental.py` activo en `/api/documentos`, `/api/fuente-rag`, `/api/fuente-iso` y `/api/fuente-ley`; `MAX_CONTENT_LENGTH=1 MB`; `embeddings.py` con `allow_redirects=False` y bypass de proxy; `test_mantenimiento.py` + `test_auditoria_regresion.py` aprobados. Despliegue en red pública sigue requiriendo proxy con auth global para historial/planes/`/api/evaluar`. |
| **AUD-05** | **RESUELTO** | Límites `\b` en `documento_iso.py` y `documento_ley.py` + refinamiento de Art. 18; verificado en pruebas unitarias y en vivo en Caso 5 (desapareció el falso positivo `Art. 18`). |
| **AUD-06** | **RESUELTO** | `sha256` legal propagado, indicadores propuestos, título completo `Artículo X — Título`, verificación de planes, cabecera configurable y CSS `@media print` verificados sobre **PDF real generado con Chromium/Playwright** (`datos/consolidacion/post_auditoria/reporte_caso1_post.pdf`). |
| **AUD-07** | **RESUELTO** | `experimento.py:199` rechaza `estado='verificado'` si `actividades` está vacía (`test_auditoria_regresion.py`). |
| **AUD-08** | **RESUELTO** | Tope de 20 000 caracteres y `minimo_ev = max(1, min(8, len(desc)))` verificados. |
| **AUD-09** | **RESUELTO** | Actualizados únicamente los 4 DOCX con defectos reales (`PIMS-RIE-01` v0.3, `PIMS-RIE-02` v0.3 con `A.3.25` y `A.1.2.6`, `PIMS-RIE-04` v0.4 con secciones `4.1–4.3`, `A.3.16` corregido y advertencias OCR ampliadas, `PIMS-RIE-06` v0.4 con `Revisión y firmas` al cierre y códigos normalizados); `documento_pims.py:36` ampliado para reconocer encabezados `4.1/4.2/4.3`; `LEEME_PRIMERO.txt` y `PROMPT_CODEX_INTEGRACION.txt` eliminados (confirmado por `test_expediente_solo_contiene_diez_docx`). |
| **AUD-10** | **DOCUMENTADO / LIMITACIÓN** | Advertencias OCR ampliadas en `PIMS-RIE-04` v0.4 (`6.1.2`, `6.1.3`, `7.5.1/7.8.1`, `B.1.4.4/B.14.4`, `B.3.12`, `B.3.18` y tablas A). Sigue pendiente cotejo manual con PDF oficial ISO/IEC 27701:2025. |
| **AUD-11** | **ANALIZADO Y MEJORADO PARCIALMENTE** | Diagnóstico de causa raíz completado con 2 evaluaciones reales comparables post-corrección (`caso_1_post.json` y `caso_5_post.json`, ver §23.4). Persiste tendencia del modelo 4B a repetir una fuente RAG y elegir valores permitidos por el `enum` (Art. 14). |
| **AUD-12** | **PARCIALMENTE RESUELTO** | Los 4 DOCX modificados fueron migrados selectivamente y reindexados (180/180 embeddings nuevos, 2 302/2 302 RAG totales, 10/10 DOCX recuperados en RAG híbrido real). Quedan como mejoras no bloqueantes el índice `cambios(tratamiento_id)` y sincronizar los `.md` de documentación interna (`uso='archivo'`). |
| **AUD-13** | **PARCIALMENTE RESUELTO** | `PROMPT_SKILL.md` y `db/repositorio.py` limpiados; unificación de `normalizar()` y columnas extra del CSV quedan como deuda técnica menor no bloqueante. |

### 23.2 Versiones documentales vigentes y respaldos

| Documento | Versión anterior → vigente | SHA-256 vigente (prefijo) | Cambio aplicado |
|---|---|---|---|
| `PIMS-RIE-01` | `0.2` → **`0.3`** | `5edb6fb75407` | Referencia a `PIMS-RIE-04` armonizada (78 controles con decisiones pendientes) |
| `PIMS-RIE-02` | `0.2` → **`0.3`** | `bace534fcdcb` | Incorporados `A.3.25` (`RIE-001`) y `A.1.2.6` (`RIE-002`); armonizada referencia a `PIMS-RIE-04` |
| `PIMS-RIE-04` | `0.3` → **`0.4`** | `de96b55e63e2` | Secciones `4.1/4.2/4.3`, resumen `A.3.16` (*Cumplimiento de políticas y estándares de seguridad*), advertencias OCR ampliadas |
| `PIMS-RIE-06` | `0.3` → **`0.4`** | `9c7e40cb7cb2` | `Revisión y firmas` movida tras §8; códigos `PIMS-RIE-*` y `ACC-001; ACC-002` normalizados; Anexo 3 armonizado |
| `PIMS-RIE-03`, `03A`, `05A`, `05B`, `07`, `21` | Sin cambios (`0.1` / `0.2`) | Preservados | No requerían modificación |

Todas las versiones previas fueron respaldadas en `agente_riesgos_pims_v3/datos/documentos_antes/` (privado, fuera de Git) y archivadas automáticamente en `pims_riesgos.versiones_documentales`.

### 23.3 Estado final de PostgreSQL (`pims_riesgos_experimental`)

- **Migración selectiva ejecutada:** `migrar(['PIMS-RIE-01', 'PIMS-RIE-02', 'PIMS-RIE-04', 'PIMS-RIE-06'])` (2 pasadas verificando idempotencia).
- **Reindexación ejecutada:** `python -m rag.indexar` con `embeddinggemma` real → **180/180** fragmentos modificados reindexados.
- **Inventario final comprobado:** **29 documentos**, **2 428 fragmentos** (`2 302 rag`, `86 iso`, `40 ley`), **2 302/2 302 embeddings** (100 %, 768 dims), **16 versiones archivadas** (12 previas + 4 nuevas), **0 discrepancias SHA-256**, **0 duplicados nuevos**.
- **Evaluaciones históricas:** **29/29 intactas** (verificado mediante hash MD5 de `resultado` y `reporte_base` antes y después).
- **Recuperación RAG híbrida real (`semántica + términos sobre PostgreSQL`):** **10/10 documentos PIMS** recuperados por su consulta correspondiente.

### 23.4 Comparación real de Ollama (antes vs. después, sin modificar evaluaciones guardadas)

Ejecuciones reales con `qwen3.5:4b-q4_K_M` + `embeddinggemma` + PostgreSQL real (`datos/consolidacion/post_auditoria/caso_1_post.json` y `caso_5_post.json`):

| Caso | Métrica | Histórico (23/11) | Post-consolidación (29/11) | Diagnóstico de causa |
|---|---|---:|---:|---|
| **Caso 1 (`RIE-001`)** | Controles ISO citados | 1 (`A.3.9`) | **4 (`A.3.9`, `A.3.25`, `A.3.8`, `A.3.31`)** | Mejora directa tras incluir `A.3.31` en `TEMAS`, SoA `0.4` y ajuste de prompt |
| **Caso 1 (`RIE-001`)** | Ley / `sha256` | `7, 16` / sin `sha256` | **`9, 16` / `sha256` verificado** | Trazabilidad legal corregida (`AUD-06`) |
| **Caso 1 (`RIE-001`)** | Tiempos por etapa | 77.9 s total | 167.4 s (**PG+RAG: 1.72 s; Ollama: 165.66 s**) | 99 % del tiempo corresponde a inferencia local 4B |
| **Caso 1 (`RIE-001`)** | RAG / Alertas | `F1` ×2 / 3 alertas | `F2` ×2 / 4 alertas | Límite de razonamiento del modelo 4B (sobre-inferencia y repetición RAG) |
| **Caso 5 (`TRA-001`)** | Ley recuperada | `5, 9, 16, 17, 18 (!), 14` | **`17, 5, 9, 16, 21, 14` (sin falso positivo 18)** | `AUD-05` verificado en vivo |
| **Caso 5 (`TRA-001`)** | Valoración IA / Alertas | 12 Alto / 1 alerta | **20 Crítico (coincide) / 0 alertas** | Menor ruido contextual y `sha256` en 3/3 citas |
| **Caso 5 (`TRA-001`)** | Ley citadas / RAG | `14, 9, 17` / 4 citas | `5, 9, 14` / `F1` ×3 (135.5 s) | El modelo 4B sigue eligiendo `Art. 14` mientras permanezca en el `enum` del schema |

### 23.5 Reporte HTML y PDF real verificado con Chromium/Playwright

- **Artefactos generados (privados, en `datos/consolidacion/post_auditoria/`):** `reporte_caso1_post.html` (29 476 bytes), `reporte_caso1_post.pdf` (10 págs. A4, 596×843 pt) e imágenes de inspección visual (`pdf_pag_1.png`, `pdf_pag_6.png`, `pdf_pag_last.png`).
- **Comprobaciones pasadas (11/11 + inspección visual de imágenes):** encabezado UNSA + simulación académica, UUID coherente (`55ce044c-...`), puntaje `12/25 Alto`, SoA `0.4`, los 4 controles ISO (`A.3.9, A.3.25, A.3.8, A.3.31`), tabla de **Indicadores propuestos (pendientes de medición)** visible y legible (pág. 6), `Artículo 9 — Principio de seguridad` y `Artículo 16 — ...` con **SHA-256 completo** (pág. 8), **0 enlaces muertos `"Cotejar fuente en PostgreSQL"`**, tarjetas `.riesgo` sin cortes entre páginas, y vista móvil `390 <= 390` sin desbordamiento.
- **Observación estética menor:** en este caso extenso de 4 riesgos, el pie de página de 2 líneas cayó solo en la página 10.

### 23.6 Resultados de pruebas finales (ejecutadas el 29/11/2026)

| Suite | Comando ejecutado | Resultado real | Distinción |
|---|---|---|---|
| Sintaxis Python + JS | `compileall` + `node --check app.js experimento.js` | **OK (exit 0)** | Ejecutada ahora |
| **GitHub Actions CI** | `.venv/bin/python tests/run_unitarias.py` | **Ran 153 tests in 0.473s — OK (skipped=13)** | Ejecutada ahora |
| **Suite completa + PostgreSQL real** | `PIMS_TEST_CONSOLIDACION=1 PIMS_TEST_DOCUMENTAL=1 PIMS_TEST_LECTURA=1 PIMS_TEST_EXPERIMENTO=1 .venv/bin/python -m unittest discover -s tests -p "test_*.py" -v` | **Ran 153 tests in 95.188s — OK (0 fallos, 0 errores, 0 omitidas)** | Ejecutada ahora |
| RAG híbrido real (10 DOCX) | `rag.indexar` + `recuperar_contexto_rag` sobre 10 DOCX | **10/10 recuperados, 2 302/2 302 embeddings** | Ejecutada ahora |
| Ollama real comparable | `evaluar_riesgo()` en Casos 1 y 5 | **2/2 HTTP/LLM OK con métricas reales** | Ejecutada ahora |
| Reporte HTML + PDF Chromium | Playwright Chromium + `pymupdf` + inspección PNG | **11/11 checks + visual OK** | Ejecutada ahora |
| Prueba distribuida con `pims-orquestador` | No disponible localmente | **Pendiente (solo contrato validado)** | No ejecutada |
| Validación completa 5 POST HTTP en `/api/evaluar` | `datos/consolidacion/funcional/` (23/11/2026) | **5/5 HTTP 200** | Resultado histórico |

### 23.7 Veredicto de preparación para entrega

El producto en la rama `consolidacion/entrega-final-pims-v3` **está técnicamente preparado para entrega académica y publicación en GitHub** (tras revisión y `push`/PR manual por el equipo), con todas las incidencias críticas (`AUD-01`, `AUD-02`, `AUD-03`) y altas (`AUD-04` a `AUD-09`) resueltas y verificadas mediante 153/153 pruebas aprobadas, PostgreSQL real actualizado e íntegro, RAG híbrido 10/10, evaluación real con Ollama y PDF real inspeccionado visualmente.
