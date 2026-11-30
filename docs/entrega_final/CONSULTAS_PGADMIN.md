# Consultas para la demostración en pgAdmin

Verificación local: 29 de noviembre de 2026. Base existente
`pims_riesgos_experimental`; esquemas y columnas contrastados con
`information_schema.columns`. Abrir Query Tool sobre esa base. Todas las
consultas siguientes se ejecutaron con el rol de aplicación en una transacción
de solo lectura. No seleccionan el texto íntegro ni los originales de la norma.

Para ejecutar el conjunto con protección adicional, abrir con `BEGIN READ ONLY;`
y finalizar con `ROLLBACK;`. Esto no modifica registros.

## 1. Cantidad de documentos

Demuestra el tamaño actual del repositorio: **29 documentos**.

```sql
SELECT count(*) AS documentos FROM pims_riesgos.documentos;
```

## 2. Los diez documentos PIMS

Demuestra identidad documental, versión, huella y disponibilidad del original.
Resultado: **10 filas**, con originales y contenido disponibles.

```sql
SELECT id, metadatos->>'codigo_documental' AS codigo,
       titulo, metadatos->>'version' AS version, sha256,
       octet_length(original) AS bytes_original,
       length(contenido) AS caracteres
FROM pims_riesgos.documentos
WHERE metadatos ? 'codigo_documental'
ORDER BY codigo;
```

## 3. Versiones documentales archivadas

Demuestra conservación histórica: **16 versiones**. La versión vigente se
consulta en `documentos`; esta tabla contiene las sustituidas.

```sql
SELECT clave, metadatos->>'codigo_documental' AS codigo,
       metadatos->>'version' AS version, sha256, archivado,
       jsonb_array_length(fragmentos) AS fragmentos_archivados
FROM pims_riesgos.versiones_documentales
ORDER BY archivado DESC, clave;
```

## 4. Fragmentos RAG de los documentos PIMS

Demuestra la segmentación y su procedencia sin mostrar la norma privada.
El código y SHA-256 permiten cotejar el fragmento en el agente.

```sql
SELECT d.metadatos->>'codigo_documental' AS documento,
       f.id, f.codigo, f.datos->>'localizador' AS localizador,
       f.datos->>'seccion' AS seccion,
       length(f.datos->>'texto') AS caracteres, d.sha256
FROM pims_riesgos.fragmentos f
JOIN pims_riesgos.documentos d ON d.id=f.documento_id
WHERE f.tipo='rag' AND d.metadatos ? 'codigo_documental'
ORDER BY documento, f.id;
```

## 5. Cobertura de embeddings

Demuestra **2.302/2.302 RAG** con vector y **0 RAG pendientes**. Los 86
fragmentos ISO y 40 Ley usan recuperación especializada: sus 126 valores
nulos no representan falta de indexación RAG. Total: **2.428 fragmentos**.

```sql
SELECT tipo, count(*) AS fragmentos,
       count(embedding) AS con_embedding,
       count(*) FILTER (WHERE tipo='rag' AND embedding IS NULL) AS rag_pendientes,
       array_agg(DISTINCT modelo_embedding)
         FILTER (WHERE modelo_embedding IS NOT NULL) AS modelos
FROM pims_riesgos.fragmentos
GROUP BY tipo ORDER BY tipo;
```

## 6. Evaluaciones guardadas

Demuestra el historial, su procedencia y el cálculo conservado. **29 filas**;
recuperar una evaluación existente evita crear registros durante la sustentación.

```sql
SELECT id, creado, titulo, procedencia,
       resultado->>'probabilidad' AS probabilidad,
       resultado->>'impacto' AS impacto,
       resultado->>'puntaje' AS puntaje,
       resultado->>'nivel' AS nivel
FROM gestitel_experimental.evaluaciones
ORDER BY creado DESC;
```

## 7. Riesgos evaluados

Demuestra los riesgos persistidos como tratamientos: **85 filas**. No existe
una tabla separada denominada `riesgos`.

```sql
SELECT evaluacion_id, codigo, riesgo, amenaza, vulnerabilidad, dano, prioridad
FROM gestitel_experimental.tratamientos
ORDER BY evaluacion_id, codigo;
```

## 8. Planes de tratamiento y procedencia documental

Demuestra medidas, seguimiento y referencias de cada plan: **85 filas**.
El rol puede editar planes en la aplicación; en esta demostración solo se leen.

```sql
SELECT id, evaluacion_id, codigo, medida, verificacion, estado,
       responsable, area, fecha_inicio, fecha_fin, version,
       probabilidad_residual, impacto_residual,
       jsonb_array_length(referencias) AS referencias
FROM gestitel_experimental.tratamientos
ORDER BY evaluacion_id, codigo;
```

## 9. Actividades

Demuestra la relación actividad → tratamiento → evaluación: **85 filas**.

```sql
SELECT a.id, t.evaluacion_id, t.codigo, a.orden, a.descripcion,
       a.responsable, a.fecha_fin, a.completada
FROM gestitel_experimental.actividades a
JOIN gestitel_experimental.tratamientos t ON t.id=a.tratamiento_id
ORDER BY a.tratamiento_id, a.orden, a.id;
```

## 10. Historial de cambios

Demuestra modificaciones registradas: **6 filas**. Se muestran versiones y
estados, sin volcar el JSON completo del plan.

```sql
SELECT c.id, c.creado, c.tratamiento_id, t.evaluacion_id, t.codigo,
       c.antes->>'version' AS version_anterior,
       c.despues->>'version' AS version_posterior,
       c.antes->>'estado' AS estado_anterior,
       c.despues->>'estado' AS estado_posterior
FROM gestitel_experimental.cambios c
JOIN gestitel_experimental.tratamientos t ON t.id=c.tratamiento_id
ORDER BY c.creado DESC, c.id DESC;
```

## 11. Uso documentado en evaluaciones y planes

Demuestra citas PIMS efectivamente guardadas, con aplicación al riesgo y
procedencia; recuperar un fragmento por sí solo no demuestra ese uso.
Una referencia archivada puede apuntar a `versiones_documentales`.

```sql
SELECT e.id AS evaluacion, r->>'codigo_documental' AS documento,
       r->>'version' AS version, r->>'sha256' AS sha256,
       r->>'fragmento' AS fragmento, r->>'localizador' AS localizador,
       r->>'riesgo' AS riesgo, r->>'aplicacion' AS aplicacion
FROM gestitel_experimental.evaluaciones e
CROSS JOIN LATERAL jsonb_array_elements(
  COALESCE(e.resultado->'referencias_rag', '[]'::jsonb)) r
WHERE r->>'codigo_documental' LIKE 'PIMS-RIE-%'
ORDER BY e.creado DESC, documento;
```

Para cotejar una cita, abrir desde el reporte el enlace de fuente o consultar
`/api/fuente-rag/<sha256>/<fragmento>` desde loopback. Comparar texto, versión y
localizador; los DOCX usan ubicaciones XML, no números de página de Word.
