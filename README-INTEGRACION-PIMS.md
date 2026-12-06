# Riesgos V3 en PIMS — preparación para VPS

Estado: **en preparación de integración**, sin despliegue ni conexión a producción.
Se conserva la aplicación V3, su interfaz, contratos, fuentes, reportes e historial.
La adaptación es incremental; los documentos históricos siguen siendo referencia.

- [Diagnóstico y línea base](docs/integracion/DIAGNOSTICO_VPS.md).
- [Migraciones, traslado y recuperación](docs/integracion/MIGRACIONES.md).
- [Recursos, Ollama y mediciones](docs/integracion/RECURSOS.md).
- [Ficha, contratos y evidencia](docs/integracion/FICHA_ENTREGA.md).

## Configuración y arquitectura

`PIMS_ENTORNO=local` es el valor predeterminado: conserva base, esquemas, herramientas
y lanzador históricos. El `.env` existente permanece intacto. `PIMS_ENTORNO=vps`
solo admite base `pims`, host `pims-postgres:5432`, usuario web `pims_riesgos_app`,
mantenimiento `pims_riesgos_mantenimiento` y esquema `riesgos`. Los nombres son una
propuesta concreta que debe cotejar el administrador con las identidades reservadas.
No basta con desactivar la validación para usar otra identidad.

Agente `agente-riesgos:8180` en `pims_backend` existente y en una segunda red interna
exclusiva. Ollama `ollama-riesgos:11434` solo en la segunda. No se publica ningún
puerto. La imagen copia únicamente código, plantillas y estáticos; ni documentación
privada ni corpus original, `.env`, dumps, modelos o clústeres locales.
La aplicación obtiene toda la normativa de PostgreSQL durante la evaluación.

El proceso web usa Gunicorn, UID/GID 10818, un proceso y cuatro threads. Tanto la
admisión síncrona (`POST /api/evaluar`, incluida la UI nativa) como el worker
independiente (`worker-riesgos`) comparten una exclusión mutua en PostgreSQL
(`pg_try_advisory_lock(170018184)` con TCP keepalives + verificación de trabajos `en_curso`).
Ante caída de la conexión PostgreSQL del candado durante un trabajo asíncrono, el registro
durable `estado = 'en_curso'` sigue bloqueando nuevas evaluaciones hasta cierre o vencimiento
del arrendamiento; en cambio, si cae la sesión PostgreSQL durante una llamada síncrona
`POST /api/evaluar` mientras Ollama continúa procesando, PostgreSQL libera el candado de sesión
y solo actúa como defensa secundaria `OLLAMA_NUM_PARALLEL=1`/`OLLAMA_MAX_QUEUE=1` (no se
afirma exclusión distribuida absoluta ante caída de sesión en la ruta síncrona; la ruta
asíncrona es la recomendada en VPS). Si otra evaluación está activa, `POST /api/evaluar`
responde `429` (y falla cerrado con `503` si PostgreSQL no está disponible). No aumentar
workers Gunicorn. Lecturas y salud pueden atenderse durante una evaluación.

En modo VPS se aplica una matriz explícita de privilegios mínimos: `servicio:orquestador`
puede evaluar, gestionar sus propios trabajos asíncronos, consultar historial y exportar
reportes, pero recibe `403` (`permiso_insuficiente`) ante `PUT /api/experimento/planes/{id}`,
reservado a la identidad humana/administrativa de la UI (`ui:*`). La retención de idempotencia
(`720 h`, límite `PIMS_ASYNC_MAX_IDEMPOTENCIA`) rechaza nuevas claves con `429`
(`idempotencia_saturada`) si se alcanza el cupo con claves vigentes, sin borrar claves
vigentes y preservando el replay `202` y la detección `409` de las existentes.

Para evaluaciones largas en CPU que superen el límite HTTP de 120 s del orquestador,
el servicio incorpora una **capacidad asíncrona opcional** sobre PostgreSQL 17
(exclusivamente en el esquema `riesgos`, sin Redis/Celery/RabbitMQ):
`POST /api/evaluaciones/asincronas` (HTTP 202), `GET /api/evaluaciones/asincronas/{id}`,
`GET /api/evaluaciones/asincronas` y `POST /api/evaluaciones/asincronas/{id}/cancelar`.
El acceso a consulta, listado y cancelación verifica la **identidad autorizada** (`actor`),
devolviendo `403` ante intentos cruzados entre identidades. La idempotencia se registra
en una tabla durable separada (`riesgos.trabajos_idempotencia`, retención explícita de
720 h / 30 días) que sobrevive a la purga del historial detallado (`500` registros / `168 h`).
Tanto `agente-riesgos` como `worker-riesgos` son de solo lectura, sin capacidades, sin
socket Docker y sin credenciales de mantenimiento; `worker-riesgos` únicamente monta el
secreto SQL de aplicación.

## Construcción y ensayo local

Desde la raíz:

```bash
docker build -t pims-riesgos:ensayo .
python3 deploy/riesgos/ensayar.py
agente_riesgos_pims_v3/.venv/bin/python agente_riesgos_pims_v3/tests/run_unitarias.py
```

El ensayo crea exclusivamente una red interna efímera y PostgreSQL 17 con datos
sintéticos en tmpfs. Usa el daemon **local**, nunca SSH ni producción. Se retiran
solo sus contenedores/red al terminar; no utiliza ni borra volúmenes persistentes.
Requiere la imagen postgres:17-alpine disponible. No descarga modelos.

## Preparación de promoción por administración

Estos pasos son un procedimiento para el administrador, no evidencia de despliegue:

1. Revisar SHA del candidato, pruebas, digests y recursos; resolver el timeout de
   120 s del orquestador. No hay un commit nuevo creado por esta preparación.
2. Provisionar roles/esquema con `deploy/riesgos/roles.sql` tras inspeccionar permisos
   y objetos preexistentes. Ensayar y restaurar según MIGRACIONES.md. Tras restaurar
   los datos históricos (7 entidades nativas), aplicar la migración incremental v2
   idempotente de trabajos asíncronos mediante `python -m db.vps --migrar-asincrono`
   (o `python -m db.vps` en instalación vacía).
3. Crear archivos privados con DSN web y token de servicio aleatorio (al menos 32
   caracteres), permisos mínimos legibles por UID 10818. DSN con `host=pims-postgres
   port=5432 dbname=pims user=pims_riesgos_app`; nunca credenciales administrativas.
   Variables admiten sufijo `_FILE` para secretos. No poner DSN en argumentos, logs
   o archivos versionados. El token debe coincidir con `RIESGOS_TOKEN` del orquestador.
4. Copiar `deploy/riesgos/.env.example` a un archivo Compose privado y
   `runtime.env.example` a `deploy/riesgos/runtime.env` (ignorado). Ajustar rutas de
   secretos e imagen del candidato por digest. No copiar el `.env` local.
5. Reutilizar el volumen de modelos existente (`pims_riesgos_ollama_models`, declarado
   `external: true` en `compose.yaml` para que Compose nunca lo recree ni lo borre).
   **Transición segura desde `ollama-riesgos-ensayo` en Contabo (sin redescargar modelos):**
   - Comprobar previamente que el volumen y los modelos existen y conservar sus digests:
     `docker volume inspect pims_riesgos_ollama_models`
   - Detener y retirar **únicamente** el contenedor temporal (jamás usar `-v` ni `volume rm`):
     `docker stop ollama-riesgos-ensayo && docker rm ollama-riesgos-ensayo`
   - Comprobar si la red `pims-riesgos_inferencia` ya existe fuera de Compose:
     `docker network inspect pims-riesgos_inferencia`. Si ya existe sin etiquetas de Compose,
     añadir `-f deploy/riesgos/compose.red-existente.yaml` al comando `docker compose up`
     (o eliminar la red vacía si ningún otro contenedor la usa para que Compose la cree como `internal: true`).
   - Solo en una instalación nueva donde el volumen aún no exista, crearlo y asignar `10819:10819`:

   ```bash
   docker volume create pims_riesgos_ollama_models
   # OLLAMA_IMAGE debe contener el digest revisado del ejemplo de Compose.
   docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN \
     --mount type=volume,src=pims_riesgos_ollama_models,dst=/models \
     --entrypoint chown "$OLLAMA_IMAGE" 10819:10819 /models
   ```

   Esta operación solo cambia propietario del directorio raíz de ese volumen;
   no elimina ni reinicializa modelos existentes. Revisar propietario antes si ya
   contiene modelos. Ollama se ejecuta como UID/GID 10819 y guarda sus archivos
   dentro de `/models`. No usar root como solución permanente.
6. Arrancar únicamente estos servicios con el archivo privado explícito:

   ```bash
   docker compose --env-file /ruta/privada/compose.env \
     -f deploy/riesgos/compose.yaml up -d --no-build
   # Si pims-riesgos_inferencia ya existe fuera de Compose, añadir:
   #   -f deploy/riesgos/compose.red-existente.yaml
   ```

   Verificar después que `ollama-riesgos` lista los dos modelos originales con los mismos
   digests (`docker exec ollama-riesgos ollama list`) sin realizar ninguna descarga.
   Compose no crea ni modifica PostgreSQL, Caddy u orquestador. La red
   `pims_backend` debe existir previamente. El modelo no se descarga al arrancar.
7. Para descargar los **dos modelos originales**, la operación manual separada es:

   ```bash
   bash deploy/riesgos/descargar_modelos.sh --descargar-modelos /ruta/privada/compose.env
   ```

   Añade una red bridge temporal exclusivamente al contenedor Ollama para salida
   hacia el registro oficial y sus CDN; no lo conecta a pims_backend ni publica
   su API. Retira esa red al terminar o fallar. No ejecutar descargas de modelos
   en healthchecks, builds o arranque. Si una política exige egress por dominio,
   aprobar registro/CDN efectivos antes; no se promete una lista de CDN inmutable.
8. Verificar `/health/live` (solo proceso) y `/health/ready` autenticado (SQL,
   tipos ISO/Ley/RAG, vectores del modelo configurado y ambos modelos instalados).
   `/api/status` conserva su respuesta nativa y también exige autenticación en VPS.
9. Solicitar al administrador, sin modificar aquí el orquestador:
   `RIESGOS_URL=http://agente-riesgos:8180`, token exclusivo y añadir
   `agente-riesgos` a su allowlist `PIMS_ALLOWED_HOSTS`, conservando los otros hosts.
   Su registro actual limita riesgos a 120 s; elevar solo AGENT_TIMEOUT_SECONDS
   no basta. No declarar integrado sin una llamada real, contrato válido y UUID
   persistido. Evitar reenvíos automáticos de POST.

## Interfaz nativa y seguridad

En VPS todas las rutas, estáticos e historial exigen Bearer de servicio o Basic
de interfaz. Solo `/health/live` ofrece una señal pública sin datos. Se conservan
las defensas documentales locales; una identidad VPS autenticada puede cotejar las
fuentes. No se entrega el token del orquestador al JavaScript ni a enlaces.
El override `compose.ui.yaml` permite secretos de usuario y contraseña UI separados
(contraseña de al menos 32 caracteres) y RIESGOS_UI_ORIGIN con el origen HTTPS exacto
autorizado. No equivale a la cuenta humana del panel.

La UI requiere que administración publique su origen HTTPS autorizado a través de
un proxy confiable o un acceso privado aprobado. No se configuró aquí Caddy ni se
añadieron puertos. La aplicación usa rutas absolutas `/api` y `/static`: no colocar
la UI bajo un prefijo sin un diseño de proxy específico. Basic funciona con el
diálogo nativo del navegador; no se modifica el diseño ni se almacenan tokens en
el navegador. Se rechazan escrituras con Origin diferente o Sec-Fetch-Site
cross-site. PIMS_UI_ORIGIN permite comprobar el origen HTTPS tras el proxy sin
confiar en X-Forwarded-Proto suministrado por el cliente. El proxy debe preservar
Host/Origin y la autenticación correspondiente.

Los logs web registran método, estado y duración, sin rutas/query ni cabeceras.
No habilitar logs de depuración con prompts o normativa. Las respuestas VPS son
privadas y sin caché. Los permisos de la identidad técnica representan al servicio,
no una autorización individual por usuario o por plan.

## Reversión del servicio

Conservar imagen/digest y configuración anteriores; detener admisión, esperar que
termine la evaluación en curso y sustituir solo la imagen del agente. No ejecutar
`down -v`, prune, borrado de datos ni recreación de la base. Las migraciones de esta
fase son aditivas; no se ofrece un down que borre información. Tras primeras
escrituras, una reversión de datos requiere respaldo del estado nuevo y conciliación
de UUID/planes: nunca restaurar a ciegas un respaldo antiguo encima de datos nuevos.
