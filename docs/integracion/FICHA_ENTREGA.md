# Ficha de entrega — Riesgos V3 / 6 de diciembre de 2026

**Estado:** preparación local de integración; no desplegado ni declarado integrado.
**Equipo:** Evaluación de Riesgos V3. **Responsable técnico/contacto:** confirmar por
canal privado con el equipo. No se inventan datos de contacto.

Repositorio: https://github.com/DieguitoBot/agente-riesgos-pims.
Rama: integracion/pims-vps-riesgos-v3. Base verificada:
`aa5fed73826bb5576336685e4683ade1b5ae25a1`. Los cambios de integración están en el
árbol de trabajo, **sin commit nuevo, push o merge**. Antes de promover, registrar
el SHA inmutable del candidato revisado y su imagen/digest final. El SHA base no
identifica por sí solo estos cambios. Orquestador de referencia, solo lectura:
`53d072051cdf8cc97b38f5f7a1dcc90b350f2b24`.

## Contrato

ID riesgos; HTTP; adaptador legacy; capacidad evaluar_riesgos; contrato 1.0;
URL interna propuesta http://agente-riesgos:8180; salud nativa /api/status;
Bearer exclusivo del servicio mediante RIESGOS_TOKEN / PIMS_SERVICE_TOKEN_FILE.
Cuenta de panel, rol SQL, token de servicio y credencial UI son identidades distintas.

Entrada ficticia nativa:

```json
{"descripcion":"Las cuentas de prueba pueden consultar expedientes ficticios por permisos excesivos.","probabilidad":3,"impacto":4,"rol_privacidad":"responsable","exigir_ia":true}
```

Fragmento de salida ficticia de contrato (no representa una inferencia ejecutada):

```json
{"puntaje":12,"nivel":"Alto","experimento_id":"11111111-2222-4333-8444-555555555555","fuentes_rag":[]}
```

La salida real conserva todos los campos V3, análisis, referencias, reportes y UUID.
RiskOutput valida puntaje entero 1–25 o experimento_id, permitiendo campos adicionales.
No se sustituye la respuesta completa por el fragmento ilustrativo.

| Operación | Entrada/efecto | Respuesta y errores |
|---|---|---|
| GET / | UI nativa | HTML; 401 sin identidad VPS |
| GET /api/status | No genera ni descarga modelos | JSON nativo con disponibilidad; un 200 no acredita IA disponible |
| POST /api/evaluar | Descripción, P/I 1–5, categorías/rol/modelo opcional; puede guardar evaluación/planes | 200 JSON; 400 validación; 401 auth VPS; 403 origen; 429 concurrencia; 503 IA exigida/persistencia |
| POST /api/evaluaciones/asincronas | Registro asíncrono con `Idempotency-Key` (obligatorio en VPS) y trazabilidad HTTP; misma entrada validada | 202 JSON (`Location`, `Retry-After`, `X-Idempotent-Replay` en repetición); 400; 401; 403; 409 conflicto idempotencia; 429 cola llena; 503 |
| GET /api/evaluaciones/asincronas | Listado acotado de trabajos propios de la identidad autenticada (`limite` 1–100) | 200 JSON; 400; 401; 503 |
| GET /api/evaluaciones/asincronas/{uuid} | Estado, eventos, trazabilidad, `evaluacion_id` y `resultado` solo si `completado` y pertenece a la identidad | 200 JSON (`Retry-After` si pendiente/en_curso); 401; 403 identidad ajena; 404; 503 |
| POST /api/evaluaciones/asincronas/{uuid}/cancelar | Cancela si `pendiente`; si `en_curso` registra solicitud sin afirmar detención remota en Ollama | 200 si cancelado antes de inferencia o terminal; 202 si en curso; 401; 403 origen/identidad ajena; 404; 503 |
| GET /api/documentos | Inventario autorizado SQL | 200 JSON; 401; 503 dependencia |
| GET /api/fuente-rag/{sha}/{fragmento} | Coteja texto vigente/archivado | 200 JSON; 401; 404; 503 |
| GET /api/fuente-iso/{codigo} | SHA opcional; sección vigente/archivada | 200 texto; 400 SHA; 401; 404; 503 |
| GET /api/fuente-ley/{numero} | Artículo SQL | 200 texto; 401; 404; 503 |
| GET /api/experimento/evaluaciones | límite positivo, tope efectivo 500 | 200 JSON; 400; 401; 503 |
| GET /api/experimento/evaluaciones/{uuid} | Resultado original y planes | 200 JSON; 401; 404; 503 |
| GET /api/experimento/planes/{id}/cambios | Bitácora del plan | 200 JSON; 401; 404; 503 |
| PUT /api/experimento/planes/{id} | Edición/actividades con versión; en VPS restringido a identidad humana/UI (`planes:escribir`) | 200 JSON; 400; 401; 403 origen o `servicio:orquestador` (`permiso_insuficiente`); 404; 409 conflicto; 503 |
| GET /api/experimento/evaluaciones/{uuid}/reporte | formato txt/base/csv/html | 200 exportación; 400; 401; 404; 503 |
| GET /health/live | Sin datos, sin auth | 200 proceso vivo |
| GET /health/ready | Identidad VPS y dependencias completas (`generacion`, `embeddings`, `corpus`, `asincrono_disponible`) | 200 listo o 503; 401 sin auth |

En local se conserva el control documental histórico y el modo síncrono/asíncrono;
la autenticación global aplica solo al modo VPS. En este modo incluye estáticos y errores 404.
El body mantiene el límite 1 MiB; un exceso puede recibir 413. Una entrada autenticada con UUID
de trazabilidad inválido recibe 400. No se admiten secretos por query string.

`POST /api/evaluar` conserva su contrato síncrono sin idempotencia nativa (no reintentar a ciegas).
`POST /api/evaluaciones/asincronas` incorpora idempotencia durable y transaccional asociada a
`(actor, Idempotency-Key)` y huella SHA-256 de la entrada normalizada (409 ante reutilización
con datos diferentes), UUID determinista de evaluación (`evaluacion_objetivo_id`), guardado
atómico en una sola transacción junto al cierre del trabajo, y conciliación/recuperación segura
ante caída del worker (sin reintentos automáticos ciegos). Los estados de aprobación,
verificación y aceptación siguen siendo humanos.

## Recursos y persistencia

Agente web (`agente-riesgos`): 0,5 vCPU / 512 MiB provisionales; worker independiente
(`worker-riesgos`): 0,5 vCPU / 512 MiB provisionales (total Python 1 vCPU / 1 GiB);
Ollama (`ollama-riesgos`): 4 vCPU / 8 GiB, CPU sin GPU, un modelo residente y una evaluación
simultánea. Ningún servicio publica puertos host. PostgreSQL 17 `pims.riesgos` almacena las
siete entidades nativas más dos tablas incrementales v2 (`trabajos_evaluacion` y
`trabajos_evaluacion_eventos`, 9 tablas con RLS). Volumen independiente de modelos.
Sin IA, V3 conserva cálculo y reglas locales; `exigir_ia=true` devuelve 503 en síncrono o
marca el trabajo `fallido` (`ia_no_disponible`) en asíncrono sin guardar resultados ficticios.

## Evidencias locales ejecutadas

| Prueba | Resultado real |
|---|---|
| Línea base tests/run_unitarias.py | 153 descubiertas; 140 aprobadas, 13 omitidas; cero fallos |
| Suite con integración VPS + asíncrono + auditorías OBS/REV (unitarias con mocks, sin Ollama real) | 178 descubiertas; 165 aprobadas, 13 omitidas; cero fallos |
| Construcción Docker | Imagen pims-riesgos:ensayo construida; dependencias fijadas |
| Inspección imagen | UID 10818; sin .env, clústeres, corpus, PDF/DOCX, dumps, secretos ni ISO privada |
| PostgreSQL 17 | 17.12 real, contenedor efímero, red interna, sin puertos host ni volúmenes persistentes (datos sintéticos) |
| Traslado | CLI snapshot/pg_dump17, restore, conversión, segundo dump/restore y comparación de siete entidades |
| Migraciones incrementales v2+v3 | `db.vps --migrar-asincrono` idempotente sobre base restaurada; 10 tablas RLS (`trabajos_evaluacion`, `trabajos_evaluacion_eventos`, `trabajos_idempotencia`); deriva estructural rechazada; 7 tablas nativas intactas |
| Aislamiento y permisos PG17 | Rol web sin acceso a esquema ajeno `core`, sin DDL, sin UPDATE/DELETE en evaluaciones/eventos, RLS impide borrar trabajos pendientes/activos y claves de idempotencia vigentes |
| Pruebas asíncronas reales PG17 (sintéticas) | Exclusión multi-proceso sync/UI/worker, pérdida real de candado PG (`pg_terminate_backend`), autorización histórica (`PUT /planes` 403 servicio / 200 UI), saturación real `PIMS_ASYNC_MAX_IDEMPOTENCIA` (429/202/409 sin borrar claves vigentes), expiración de cola, timeout efectivo, autorización `403` por actor, rollback atómico, conciliación post-persistencia, cancelación honesta, 4 reportes y compatibilidad síncrona |
| Gunicorn + Worker HTTP | Contenedores independientes `agente-riesgos` y `worker-riesgos` con salud, 200/202/400/401, readiness `asincrono_disponible=true` y reinicio de ambos conservando datos |
| Compose | Configuración validada (base + override `compose.red-existente.yaml` con `!override`, sin `internal: true` sobre red externa): tres servicios, cero puertos, volumen `external: true` `pims_riesgos_ollama_models`, red `pims-riesgos_inferencia`, `read_only` y `cap_drop` |
| Contrato orquestador exacto | Adaptador legacy real y `RiskOutput` Pydantic en commit `53d072051cdf8cc97b38f5f7a1dcc90b350f2b24` verificados offline |
| Validación real Qwen (`OLLAMA_THINK`) y embeddings `0.35.0` vs `0.40.21` | **PENDIENTE en Contabo** (scripts reproducibles `mantenimiento/evaluar_calidad_qwen.py` y `mantenimiento/comparar_embeddings.py` preparados; no se declara calidad real validada mediante mocks ni pruebas sintéticas) |
| Sintaxis | `compileall` Python y `git diff --check` ejecutados |

El CI se amplía con construcción/ensayo PG17, sin publicación ni despliegue. Sus
comandos se ejecutaron localmente; **GitHub Actions no se ejecutó remotamente**.
Las 13 pruebas omitidas son integraciones históricas desactivadas por el runner;
no se presentan como aprobadas ni se habilitan contra el origen.

Salidas conservadas sin secretos: [línea base](evidencias/unitarias_base.txt),
[unitarias finales](evidencias/unitarias_final.txt), [PG17](evidencias/ensayo_pg17.txt),
[motor sin modelos](evidencias/ollama_sin_modelos.txt) y
[contrato sintético](evidencias/contrato_orquestador.txt).

## Pendientes para aceptación central

- Secretos/propietarios y permisos técnicos confirmados por administración; conexión
  TCP autenticada real a PostgreSQL central, sin usar cuentas administrativas web.
- Traslado del corpus autorizado real y comparación de manifiestos; no se ha
  accedido al origen original o a producción.
- Inferencia/embeddings con los dos modelos originales en CPU del VPS y validación
  humana de calidad, referencias, contexto 32768 y límite RAM; no se descargaron modelos.
- Llamada real del orquestador por red privada, plazo compatible con su límite
  efectivo de 120 s, persistencia y cotejo de UUID. El transporte sintético no
  equivale a una operación distribuida ejecutada.
- Aprobación del presupuesto de recursos, respaldos externos, restauración y
  acceso HTTPS de la UI nativa, si se desea habilitarla desde el panel central.
- Commit del candidato, digest final y aprobación de promoción; no se ejecutó SSH,
  despliegue, migración de producción, push o merge.

Inventario de cambios: [CAMBIOS.md](CAMBIOS.md). Recuperación y conflictos:
[MIGRACIONES.md](MIGRACIONES.md). Recursos/modelos: [RECURSOS.md](RECURSOS.md).
