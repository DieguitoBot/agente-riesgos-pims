# Traslado V3 → PostgreSQL 17 / pims.riesgos

No se ejecuta sobre producción ni al arrancar la aplicación. No se migra el origen.
Hay dos rutas excluyentes: inicialización vacía o traslado de los datos existentes.
El ensayo automatizado usa únicamente datos sintéticos y PostgreSQL 17.12.

## Entidades y garantías

| Origen histórico | Destino | Conservación |
|---|---|---|
| pims_riesgos.documentos | riesgos.documentos | ID identity, original bytea, SHA-256, contenido, metadatos |
| pims_riesgos.fragmentos | riesgos.fragmentos | ID/FK, datos, array double precision[], modelo_embedding |
| pims_riesgos.versiones_documentales | riesgos.versiones_documentales | PK compuesta, originales y JSONB archivado íntegro |
| gestitel_experimental.evaluaciones | riesgos.evaluaciones | UUID, resultado JSONB, fecha y reporte original |
| gestitel_experimental.tratamientos | riesgos.tratamientos | FK, estado humano, responsable, residual y versión |
| gestitel_experimental.actividades | riesgos.actividades | IDs, orden, fechas y cumplimiento |
| gestitel_experimental.cambios | riesgos.cambios | historial antes/después y fecha |

Se mueven objetos PostgreSQL dentro de una copia, sin reemplazar cadenas en un dump.
ALTER TABLE SET SCHEMA conserva las FK y traslada índices y secuencias dependientes
([documentación PostgreSQL 17](https://www.postgresql.org/docs/17/sql-altertable.html)).
Los vectores son arrays nativos: no es necesario instalar pgvector.
El traslado conserva lo que existe en las versiones archivadas; no puede reconstruir
vectores que una versión histórica nunca hubiera archivado.

## Identidades y precondiciones

El DBA revisa `deploy/riesgos/roles.sql`: crea solo las dos identidades de riesgos
si faltan, sin superusuario, CREATEDB, CREATEROLE, replicación o BYPASSRLS. No contiene
contraseñas. Las contraseñas SCRAM se provisionan por canal privado. Confirmar que
la cuenta web no tiene membresías ni propiedad de esquema/tablas, ni permisos
heredados o concedidos sobre tablas ajenas. No cambiar permisos globales de public
o de otros agentes para resolver un hallazgo: detener la promoción y coordinarlo.

La cuenta de mantenimiento posee exclusivamente los objetos de riesgos. Su DSN se
monta solo en un proceso temporal explícito, nunca en Compose del proceso web. El
servidor VPS rechaza arrancar si recibe PIMS_DATABASE_ADMIN_URL o su variante FILE.
`db.vps.permisos` rechaza membresías, elevación y propiedad del esquema por el rol web.

Antes de restaurar: verificar nombre de base, versión 17, propietario, ausencia de
objetos y conexiones de escritores al esquema destino, permisos técnicos reales,
respaldo de la base central y restauración ensayada. Una cuenta del panel no concede
autorización SQL. Nada de este documento habilita acceso remoto a 5432.

## Ruta A: instalación sin datos previos

Solo después de confirmar que riesgos está vacío y que se trata de una instalación
nueva autorizada, ejecutar un proceso temporal de mantenimiento con:

```text
PIMS_ENTORNO=vps
PIMS_DATABASE_ADMIN_URL_FILE=/run/secrets/risks_maintenance_database
python -m db.vps
```

El archivo independiente `deploy/riesgos/compose.mantenimiento.yaml` describe ese
proceso sin montar la credencial de aplicación o el token del orquestador. Después
de aprobación, con RIESGOS_IMAGE y RIESGOS_MAINTENANCE_SECRET_FILE en un archivo
privado específico de mantenimiento:

```bash
docker compose --env-file /ruta/privada/mantenimiento.env \
  -f deploy/riesgos/compose.mantenimiento.yaml run --rm mantenimiento-riesgos
```

Para una restauración ya verificada, añadir `--solo-permisos` al final. No ejecutar
ninguno de estos comandos contra producción durante la preparación del candidato.

La cuenta web no participa. El DDL reutiliza schema.sql y experimento.sql nativos
(versión 1) y las migraciones incrementales `trabajos.sql` (versión 2: `trabajos_evaluacion`
y `trabajos_evaluacion_eventos`) y `trabajos_v3.sql` (versión 3: `expira_cola_en` y tabla
separada `trabajos_idempotencia`), con identificadores compuestos mediante `psycopg.sql`
y destino constante `riesgos`. La tabla privada `riesgos._migraciones` registra versión y
hashes de DDL y estructura de cada versión (1, 2 y 3). La repetición comprueba esos hashes
y reaplica los permisos y RLS en las 10 tablas sin insertar datos ni duplicar tablas.
Un esquema con objetos sin ese registro se rechaza; no se adopta automáticamente. Para bases
restauradas mediante Ruta B (que ya contienen las 7 tablas nativas), ejecutar las migraciones
incrementales v2+v3 idempotentes con:

```bash
docker compose --env-file /ruta/privada/mantenimiento.env \
  -f deploy/riesgos/compose.mantenimiento.yaml run --rm mantenimiento-riesgos --migrar-asincrono
```

La retención del historial detallado (`trabajos_evaluacion`: 168 h / 500 registros) está
desacoplada de la retención del registro mínimo de idempotencia (`trabajos_idempotencia`:
720 h / 30 días, reforzado con RLS `USING (expira_en < now())`). Ninguna purga elimina
filas de `riesgos.evaluaciones`, planes, bitácoras ni reportes.

En modo local, las mismas tablas asíncronas v2+v3 pueden crearse de forma idempotente en
`gestitel_experimental` con `python -m db.vps --local-asincrono` usando `PIMS_DATABASE_ADMIN_URL`.
No cargar la demostración local en el VPS mediante preparar_demo.py.

## Ruta B: traslado de la instalación existente

1. Detener admisión de nuevas evaluaciones/ediciones en la instalación origen y
   esperar las operaciones en curso. No borrar ni modificar su `.env` o clúster.
   Conservar originales y respaldo privado independiente. El origen seguirá siendo
   utilizable si se cancela el traslado.
2. Utilizar **clientes pg_dump/pg_restore 17**; comprobar `--version`. La función de
   exportación exige pg_dump 17 y un archivo privado DSN de una identidad autorizada
   para lectura del origen local. No se carga implícitamente `.env`, no acepta
   producción ni host remoto. Permisos de archivo/directorio 0600/0700.

   ```bash
   # Desde V3; PATH debe seleccionar los binarios PostgreSQL 17 instalados.
   .venv/bin/python -m db.traslado exportar \
     --credencial /ruta/privada/origen_dsn \
     --directorio /ruta/privada/exportacion-nueva
   ```

   Genera `historico.dump` y `manifiesto.json` en una carpeta que no debe existir.
   Exporta ambos esquemas juntos, sin owners ni ACL, dentro de una instantánea
   REPEATABLE READ READ ONLY compartida mediante `pg_export_snapshot`/`--snapshot`.
   Revisa estados de secuencias al terminar; si cambiaron, detiene el proceso y
   requiere repetir en otra carpeta. Las secuencias no son MVCC: mantener escritores
   detenidos durante la captura. No se habilitan conexiones nuevas al origen desde
   el VPS para esta operación.
3. En PostgreSQL 17 **desechable y aislado**, crear `pims_rehearsal`; crear los roles
   históricos referenciados por políticas y las dos identidades destino, sin
   contraseñas de producción. Restaurar el dump en una sola transacción con
   `--exit-on-error --no-owner --no-acl`. El ensayo automatizado muestra la secuencia
   exacta de pg_dump/pg_restore; no utiliza el origen real.
4. Ejecutar la conversión en esa instancia usando un DSN local privado:

   ```bash
   .venv/bin/python -m db.traslado convertir \
     --credencial /ruta/privada/ensayo_dsn \
     --manifiesto /ruta/privada/exportacion-nueva/manifiesto.json
   ```

   Solo admite base `pims_rehearsal`, PostgreSQL 17 y ausencia del esquema riesgos.
   Verifica el manifiesto exportado antes de modificar la copia. Renombra el esquema
   documental y mueve las cuatro tablas operativas con sus dependencias. Cambia
   destinatarios de políticas al rol web nuevo. La transacción revierte si cambia
   cualquier huella, restricción, índice o secuencia. Rutinas/tipos/tablas adicionales
   se rechazan para revisión específica. Una segunda conversión se detiene ante el
   esquema existente; no repite escrituras ni mezcla conjuntos.
5. Verificar iguales cantidades y SHA-256 de filas serializadas completas para las
   siete tablas, bytes originales y SHA documentales, restricciones/FK, índices,
   last_value/is_called de identidades, modelos y vectores. Verificar reportes con
   sus UUID y estados humanos. Esas comprobaciones están en db.traslado y en el
   ensayo. Guardar manifiestos privados del antes/después y comparar de nuevo el
   origen para detectar actividad inesperada antes de promover.
6. Exportar **solo riesgos** desde la copia ya convertida con pg_dump 17 -Fc,
   `--no-owner --no-acl --schema=riesgos`. Conservar hash SHA-256 del dump final,
   manifiesto, versión de clientes, candidato e imágenes por digest. No incluir los
   esquemas históricos vacíos ni dumps en Git o imagen Docker.
7. Ensayar también la restauración final en una base `pims` vacía aislada, con owner
   `pims_riesgos_mantenimiento` y rol de aplicación sin DDL. Aplicar permisos mediante
   `db.vps --solo-permisos`; este modo no crea ni reescribe datos. Comparar nuevamente
   manifiestos **antes de crear evaluaciones nuevas**.
8. La restauración en producción es un paso separado del administrador. Si riesgos
   ya existe vacío y reservado, revisar la TOC de `pg_restore --list` y preparar
   `--use-list` omitiendo únicamente la entrada CREATE SCHEMA riesgos: el esquema
   autorizado debe conservar su propietario. No ocultar errores de schema con
   `|| true`, no usar `--clean` ni ignorar objetos existentes. Restaurar con
   `--single-transaction --exit-on-error --no-owner --no-acl` y la identidad de
   mantenimiento. No se proporciona un script de importación automática a producción.
9. Reaplicar y auditar los permisos mínimos; comprobar autenticación técnica real
   TCP dentro de pims_backend y verificar que el rol web no puede escribir corpus,
   editar/borrar evaluaciones o cambios, crear objetos ni acceder a esquemas ajenos.
   Probar lectura RAG, edición con versión, exportaciones y reinicio antes de habilitar
   el orquestador. Conservar el origen y los respaldos hasta aceptación explícita.

## Conflictos y recuperación

Si hay datos u objetos destino: **detener promoción**. No renombrar ni fusionar a
ciegas. Comparar UUID, PK documentales y SHA completos en un área aislada. Si existe
coincidencia exacta, diseñar una conciliación auditada; si los mismos IDs tienen
contenido diferente, conservar ambos conjuntos y decidir identidad/procedencia
con responsables. Las FK, secuencias y referencias en JSONB requieren un plan común;
no basta con ON CONFLICT DO NOTHING. No sobrescribir un historial aprobado.

Antes del primer uso, una restauración fallida se revierte mediante su transacción;
no habilitar el servicio. Después de escrituras nuevas, detener admisión y respaldar
el estado actual antes de considerar recuperación. La imagen anterior puede volver
sin borrar tablas; volver a una copia de datos antigua requiere conciliación de
evaluaciones nuevas. No se ofrece un `down` destructivo ni se borran volúmenes.

## Evidencia y límites

`python3 deploy/riesgos/ensayar.py` realiza creación de siete entidades sintéticas,
dump/restore PG17, conversión, segundo dump/restore, comparación de origen/copia/
destino, permisos/RLS, secuencias, escritura/edición por el usuario web y cuatro
reportes. Ejecuta dos inicializaciones y rechaza conflicto de conversión. También
ejecuta el CLI de exportación con snapshot compartido, pg_dump 17 real y un socket
temporal sintético; el cliente se ejecuta con el UID del autor del respaldo para
conservar 0600 sin cambiar propietarios de datos del usuario.
No ensaya la ISO privada ni el volumen real del corpus. Repetir la validación de
manifiestos con el origen autorizado antes de promover; no se ha accedido al origen
real ni a PostgreSQL de producción.
