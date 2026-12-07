# Cambios de integración y compatibilidad

Preparación sobre aa5fed73826bb5576336685e4683ade1b5ae25a1, sin commit, push,
merge o despliegue. V3 se amplía; no se reconstruye ni se rediseña su interfaz.

| Archivos | Cambio y motivo |
|---|---|
| db/entorno.py | Entornos local/VPS cerrados, secretos FILE, validación DSN y composición segura de esquemas |
| db/repositorio.py | Base por entorno y consultas documentales cualificadas seguras; conserva API de lectura |
| experimento.py | Mismas operaciones/transacciones/edición concurrente en el esquema del entorno |
| db/admin.py | Identidad de mantenimiento separada; permisos documentales por tabla/rol del entorno |
| db/migrar.py, rag/indexar.py | Mantenimiento documental y embeddings compatible con riesgos; no ejecutado contra el origen |
| db/traslado.py | Snapshot de lectura, manifiesto, restricciones/índices, secuencias y conversión exclusiva PG17 de ensayo |
| db/trabajos.sql, db/trabajos_v3.sql | Migraciones incrementales v2+v3: `trabajos_evaluacion`, `trabajos_evaluacion_eventos`, `expira_cola_en` y registro durable `trabajos_idempotencia` |
| db/vps.py | DDL nativo idempotente v1, migraciones incrementales v2+v3 (`--migrar-asincrono`, `--local-asincrono`), huellas y permisos/RLS en 10 tablas |
| trabajos.py | Cola durable PostgreSQL, exclusión global multi-proceso (`170018184`), idempotencia durable (720 h), expiración de cola, autorización por `actor` (403), guardado atómico, conciliación y purga |
| worker_riesgos.py | Worker independiente de Gunicorn con candado exclusivo, exclusión compartida con sync/UI, plazo efectivo (`plazo_ejecucion`), latidos, recuperación y `--salud` |
| skills/evaluacion_riesgo.py | Parámetro opcional `evaluacion_id` para UUID determinista compartido con reporte y persistencia atómica |
| config.py | URL Ollama cerrada, validación de modelos, `OLLAMA_THINK` (`auto`/`false`/`true`) y control de plazo efectivo `plazo_ejecucion`/`TiempoTrabajoExcedido` |
| llm/ollama_client.py | Transmite hilos/residencia/`OLLAMA_THINK` y acota timeouts HTTP al plazo restante del trabajo |
| rag/embeddings.py, rag/recuperar_contexto.py | Allowlist cerrada, no proxies/redirects y respeto del plazo efectivo (`TiempoTrabajoExcedido` no absorbido) |
| seguridad_vps.py | Autenticación global VPS, registro de `g.actor`, defensa de origen, trazabilidad y exclusión global PostgreSQL en `limitar_evaluacion` (429/503 fail-closed) |
| seguridad_documental.py | Reconoce identidad VPS ya autenticada, conservando defensas locales/documentales |
| app.py | Instala controles VPS; añade `/health/live`, `/health/ready` (`asincrono_disponible`), rutas `/api/evaluaciones/asincronas*` con autorización por `actor` (403) y conserva `POST /api/evaluar` |
| mantenimiento/evaluar_calidad_qwen.py, comparar_embeddings.py | Procedimientos reproducibles de validación real de calidad Qwen (`false` vs `true`, 5 casos, 32768) y comparación de embeddings `0.35.0` vs `0.40.21` sin reindexar |
| mantenimiento/medir_evaluacion.py | Medidor existente autentica solicitudes en modo VPS sin imprimir secretos |
| mantenimiento/verificar_consolidacion.py | Cualificación de consultas por entorno; conserva comprobaciones históricas |
| scripts/preparar_demo.py, preparar_experimento.py, visualizar_bd.py | Rechazan modo VPS; evitan inicializadores/visor históricos en el despliegue central |
| requirements-vps.lock | Dependencias de producción y transitivas fijadas, con Gunicorn |
| Dockerfile, .dockerignore | Python por digest, UID 10818, copias explícitas de código/plantillas/estáticos, exclusión de corpus y secretos |
| deploy/riesgos/compose.yaml, compose.red-existente.yaml | Tres servicios (`agente-riesgos`, `worker-riesgos`, `ollama-riesgos`), volumen `external: true` `pims_riesgos_ollama_models`, red `pims-riesgos_inferencia` y cero puertos |
| deploy/riesgos/compose.ui.yaml | Override opcional para secretos Basic de la interfaz, sin tocar proxy |
| deploy/riesgos/compose.mantenimiento.yaml | Proceso temporal independiente con credencial SQL de mantenimiento, sin token web |
| deploy/riesgos/gunicorn.conf.py | Un worker, threads, espera suficiente y logs sin rutas/cabeceras/cuerpo |
| deploy/riesgos/roles.sql | Preparación DBA explícita de las dos identidades, sin privilegios globales ni contraseñas |
| deploy/riesgos/.env.example, runtime.env.example | Valores por servicio sin secretos; límites web/worker, parámetros `PIMS_ASYNC_*` y `OLLAMA_THINK` |
| deploy/riesgos/descargar_modelos.sh | Operación manual explícita; salida temporal de Ollama sin pims_backend ni puertos |
| deploy/riesgos/ensayar.py, ensayo_pg17.py, ensayo_asincrono_pg17.py | Ensayo sintético PG17 completo: traslado, v2 incremental, aislamiento, concurrencia, fallos, conciliación y contenedores web+worker |
| deploy/riesgos/ensayar_ollama.py | Arranque del motor real no root, sin modelos, puertos o volumen persistente |
| deploy/riesgos/contrato_orquestador.py | Comprueba adaptador exacto en copia externa de solo lectura y transporte sintético |
| tests/test_integracion_vps.py, test_asincrono_y_calidad.py | Fronteras VPS, contratos asíncronos, worker, calidad Qwen (`OLLAMA_THINK`, JSON, citas, planes, reportes) y aislamiento de esquema |
| tests/test_rag_calidad.py | Adapta el mock al cliente Session sin proxies; mantiene la prueba de prefijos |
| tests/run_unitarias.py | Fija modo local y conserva bloqueo SQL/HTTP y de integraciones históricas |
| .github/workflows/pruebas-v3.yml | Añade build/ensayo PG17 sin publicar imágenes ni desplegar |
| README.md, .env.example V3, README-INTEGRACION-PIMS.md | Enlaces y configuración incremental; no sustituye documentos existentes |
| .gitignore, docs/integracion/* | Excluye secretos/evidencias privadas de despliegue; documenta diagnóstico, ficha, recursos y traslado |

Las rutas Python de la tabla son relativas a agente_riesgos_pims_v3. Los archivos
SQL históricos permanecen disponibles para instalaciones locales. No se cambian
plantillas, CSS/JS, DOCX, normativa, fórmulas 1–5 ni formatos de reportes.

Reversión: volver al digest de imagen/configuración anterior tras drenar solicitudes,
conservando PostgreSQL y volumen. No ejecutar down -v, prune ni un down SQL de borrado.
Si ya hay escrituras nuevas, preservar ambos estados y conciliar antes de restaurar
datos antiguos. No promover mientras no se resuelvan los pendientes de la ficha.
