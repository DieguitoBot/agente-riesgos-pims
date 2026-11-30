# Verificación final del Agente PIMS V3 y pgAdmin

Fecha: **29 de noviembre de 2026**. Alcance: comprobación de la consolidación,
puesta en marcha del visor existente y preparación de la sustentación.

## Git y cambios

- `git fetch origin main` confirmó `origin/main` en
  `9a408f5f6b7c620d4cc3866439f5d8503f2b6a05`, merge del PR #11.
- Estado inicial: rama `consolidacion/entrega-final-pims-v3`, HEAD
  `fa2d2c4b5e6a970b841de53569382c7f15f5a40f`, sin cambios pendientes.
  Estaba un commit detrás de `origin/main`, sin commits exclusivos.
- Rama de trabajo creada desde el remoto actualizado:
  `mantenimiento/pgadmin-cierre-final-v3`. Su HEAD permanece en `9a408f5`.
- Archivos nuevos: `docs/entrega_final/CONSULTAS_PGADMIN.md`,
  `docs/entrega_final/GUIA_DEMOSTRACION_FINAL.md` y este informe.
  No se cambió código operativo, plantillas, documentos PIMS ni dependencias.
- Se conservaron los ignorados: `.env`, `.venv/`, `datos/`, cachés y la norma
  privada `ISO_IEC_27701_2025.md`. Evidencias nuevas y comprobadores temporales
  quedan dentro de `agente_riesgos_pims_v3/datos/`, fuera de Git.
- No se ejecutaron push, merge, migraciones, reindexado ni borrado de registros.
  La protección del entorno exigió autorización para actualizar `.git` y
  acceder a servicios locales; no se modificó `main`.

## Servicios y acceso

| Componente | Resultado comprobado |
|---|---|
| Flask | HTTP 200 en `http://127.0.0.1:8180`, lanzador `bash iniciar.sh --sin-navegador --port 8180` |
| PostgreSQL del agente | Base existente `pims_riesgos_experimental`, socket Unix `datos/socket_demo`, puerto 55440 |
| pgAdmin | Versión 9.10 instalada previamente en `datos/pgadmin/venv`, independiente de Flask |
| URL del visor | HTTP 200 en `http://127.0.0.1:5050`, interfaz y conexión verificadas en Chromium |
| Ollama | Servicio ya activo en loopback:11434; modelo configurado `qwen3.5:4b-q4_K_M` instalado |
| Embeddings | `embeddinggemma` instalado; recuperación híbrida real disponible |

Se inició únicamente el clúster privado existente y una instancia de Flask y
pgAdmin. El PostgreSQL del sistema en 5432 y Ollama ya estaban activos y no se
detuvieron ni modificaron. El clúster del agente mantiene `listen_addresses=''`;
no se expuso PostgreSQL por TCP. Flask y pgAdmin escuchan en 127.0.0.1.

Se reutilizó `scripts/visualizar_bd.py` (la ruta real del visor). Configuración
privada existente: `datos/pgadmin/config_9_10.py`, `SERVER_MODE=False`, host
127.0.0.1 y puerto 5050. No requiere autenticación web ni contraseña maestra;
es acceso local de escritorio y usa el rol de aplicación actual por socket.
No se guardaron credenciales nuevas en archivos versionados ni se alteró `.env`.
El SQLite de pgAdmin solo contiene su configuración; los documentos permanecen
en PostgreSQL.

En el navegador se comprobó el registro **PIMS UNSA → PIMS V3 — PostgreSQL**,
la conexión efectiva, **Databases → pims_riesgos_experimental → Schemas**,
las siete tablas de los dos esquemas y cuadrículas reales de `documentos` y
`evaluaciones`. El recorrido visual final completo terminó correctamente, sin
errores JavaScript. El rol tiene
permiso SELECT en las siete tablas del producto. Se conserva su permiso de
gestión de planes; no es un rol globalmente limitado a solo lectura.

## Datos e integridad

| Dato | Valor histórico | Valor actual |
|---|---:|---:|
| Documentos | 29 | 29 |
| Fragmentos | 2.428 | 2.428 |
| Embeddings | 2.302 | 2.302 |
| Versiones archivadas | 16 | 16 |
| Evaluaciones | 29 | 29 |
| Tratamientos | — | 85 |
| Actividades | — | 85 |
| Cambios de planes | — | 6 |

Los diez DOCX versionados están disponibles; sus SHA-256 coinciden con los
originales almacenados. Sus **254 fragmentos** tienen vectores y pueden
cotejarse mediante el repositorio. No hay duplicados por clave documental,
código PIMS o identidad de fragmento; tampoco relaciones huérfanas entre
documentos/fragmentos, evaluaciones/tratamientos, tratamientos/actividades o
tratamientos/cambios. Las restricciones únicas y las versiones siguen presentes.

Cobertura correcta: **2.302 fragmentos RAG, todos con embedding**. Los otros
**86 ISO + 40 Ley** se consultan mediante recuperación especializada y no
requieren vector propio. No se intentó convertir estos 126 nulos en embeddings.

Se cotejaron cantidades y huellas agregadas de todas las filas de las siete
tablas antes y después de las comprobaciones: sin diferencias. El SHA-256 de
`.env` permaneció igual. Las pruebas existentes de persistencia usan rollback
sobre registros sintéticos; sus secuencias pueden avanzar sin dejar filas.
No se borraron ni restauraron manualmente registros históricos.

## RAG, utilización documental y reportes

La consulta real `TRA-002 bienestar permisos excesivos` recuperó fuentes PIMS
con el método **semántica + términos sobre PostgreSQL**, no solo BM25 de
respaldo. Conserva SHA-256, identidad, versión y localizadores. Las pruebas
reales cotejaron los fragmentos PIMS mediante `leer_fuente_rag`.

Se verificaron **55 citas PIMS de 28 evaluaciones históricas**: su texto
normalizado coincide literalmente con la fuente vigente o archivada, aparece
en el reporte original y conserva aplicación y riesgo asociados. Las citas
corresponden a PIMS-RIE-01, 02, 03, 05A, 05B y 21. Esto acredita uso documental
guardado; no se afirma que cada evaluación utilice los diez documentos ni que
los diez aparezcan citados en el historial. La disponibilidad de los diez se
comprobó por separado. La revisión de pertinencia académica sigue siendo humana.

Se recuperó la evaluación ficticia histórica
`b482a17f-8c39-4365-804f-ac2c2d714289` y sus planes mediante HTTP. Las cuatro
exportaciones **base, TXT, CSV y HTML** respondieron 200 y devolvieron contenido.
También se abrió el historial en Chromium, se recuperó el plan existente y se
imprimió el HTML a un PDF de **63.885 bytes**, sin errores JavaScript. Se
conservaron archivos de evidencia privados en `datos/cierre_final/`.

Se verificaron los cálculos de las **29 evaluaciones**: enteros P e I entre
1 y 5, P×I, bandas 1–5 Bajo, 6–11 Medio, 12–19 Alto y 20–25 Crítico.
Las pruebas comprueban también que el modelo no altera el cálculo, las
prioridades ni las condiciones humanas de verificación de planes.

Ollama respondió **OK** a una comprobación controlada, en aproximadamente
5 segundos, con el mismo modelo configurado. Fue una llamada breve, sin
evaluación ni persistencia. No se ejecutó una evaluación generativa completa
nueva: se reutilizó la evidencia histórica conforme al alcance solicitado.

## Pruebas y contratos

| Comprobación ejecutada ahora | Resultado |
|---|---|
| `compileall` con la exclusión del workflow | Correcto |
| `tests/run_unitarias.py` | 153 pruebas descubiertas: 140 ejecutadas, 13 omitidas; sin fallos |
| Integración seleccionada | 12 pruebas ejecutadas, todas correctas |
| `pip check` de Flask y pgAdmin | Sin dependencias rotas en ambos entornos |
| Consultas SQL de demostración | 11 bloques ejecutados en transacción de solo lectura |
| HTTP de estado, inventario, historial, detalle y exportaciones | Correcto |
| Chromium: siete tablas, cuadrícula de evaluaciones, historial y PDF | Correcto, sin errores JavaScript |
| `POST /api/evaluar` con P=0 | HTTP 400, validación conservada |

La integración seleccionada incluye `tests.test_postgres_lectura`,
`tests.test_consolidacion.TestNormativaSQLReal`,
`tests.test_pims_documental.TestPIMSPostgresReal.test_diez_documentos_con_vectores_y_huella_cotejable`
y `tests.test_experimento.TestPersistenciaReal`. Se excluyó la prueba de
migración idempotente para no ejecutar migraciones en este cierre.

Las unitarias cubren seguridad documental, API, matriz completa, Ollama
simulado, recuperación, reportes, planes y correcciones de auditoría anteriores.
El comando del runner y la comprobación de sintaxis de
`.github/workflows/pruebas-v3.yml` se ejecutaron localmente con Python 3.10.12.
**No se afirma una nueva ejecución de GitHub Actions**, ni del entorno Ubuntu
alojado por GitHub: estos cambios no se publicaron.

Los contratos `POST /api/evaluar` y `GET /api/status` se conservaron sin editar
entrada ni salida. El POST exitoso se comprueba mediante las pruebas existentes
con respuesta simulada y la persistencia en transacción; no mediante una nueva
evaluación Ollama completa. No se tocaron los otros siete repositorios ni el
orquestador, ni se combinaron matrices 5×5 y 4×4.

Las consultas y el recorrido reproducible están en
[CONSULTAS_PGADMIN.md](CONSULTAS_PGADMIN.md) y
[GUIA_DEMOSTRACION_FINAL.md](GUIA_DEMOSTRACION_FINAL.md).

## Límites conservados y conclusión

No se encontraron regresiones nuevas del producto en las comprobaciones
ejecutadas. Los primeros intentos del comprobador auxiliar del visor tuvieron
timeouts al expandir/restaurar el árbol virtual. La prueba se ajustó con doble
clic, esperas y plegado alternado de esquemas; el recorrido final pasó y
comprobó la conexión real. No requirió modificar pgAdmin ni el agente.

Permanecen los límites documentados: simulación académica, decisiones humanas
de aplicabilidad/aceptación, residuales previstos sin acreditar implementación,
y cotejo pendiente de identificadores/tablas afectados por OCR en la norma
privada. El modo local de pgAdmin no constituye una instalación multiusuario
ni un despliegue remoto. Su arranque emite avisos de dependencias antiguas
(`pkg_resources`, soporte de Python 3.10 de `google.api_core`) y de servidor de
desarrollo; no impidieron la operación local verificada. No se actualizó el
entorno estable por esos avisos.

La verificación se limita a este equipo y sus datos existentes. No se hizo una
reinstalación limpia, otra auditoría extensa ni pruebas distribuidas. Con estos
límites explícitos, el producto está preparado para cerrar el desarrollo de la
tercera entrega y pasar a la sustentación académica.
