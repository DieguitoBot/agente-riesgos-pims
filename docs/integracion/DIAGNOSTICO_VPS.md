# Diagnóstico previo — 6 de diciembre de 2026

Verificado antes de editar: rama `integracion/pims-vps-riesgos-v3`, HEAD
`aa5fed73826bb5576336685e4683ade1b5ae25a1`, árbol limpio. V3 es la única
aplicación mantenida. No se consultó el VPS ni PostgreSQL original.

Línea base ejecutada con `.venv/bin/python tests/run_unitarias.py`: **153 pruebas,
140 aprobadas, 13 omitidas, cero fallos**, 0,439 s. El runner desactiva las cuatro
integraciones y bloquea psycopg/HTTP. Las pruebas SQL documentales escriben fuentes
sintéticas incluso cuando revierten: no ejecutar sobre el origen. Los validadores
HTTP crean evaluaciones persistidas; las pruebas visuales pueden editar planes.

Fuentes consultadas: README raíz/V3; operación; auditoría independiente final
(incluida consolidación posterior); mantenimiento; documentación RAG; Guía Maestra
actualizada PDF del 06/12/2026 y kit ZIP en `~/Descargas` (referencias locales,
no redistribuidas). No se sustituyen esos documentos.

Orquestador consultado mediante GitHub y copia local de solo lectura, commit
`53d072051cdf8cc97b38f5f7a1dcc90b350f2b24`. `config/agents.json` fija riesgos,
HTTP, legacy, Bearer, RIESGOS_URL/RIESGOS_TOKEN, salud `/api/status`, operación
`POST /api/evaluar`, capacidad evaluar_riesgos y fuente aa5fed7. RiskOutput acepta
puntaje entero 1–25 o experimento_id y campos adicionales. El transporte no sigue
redirects, limita respuesta a 2 MB y NO reintenta POST. **Timeout efectivo máximo
120 s** por registro; la configuración global además se acota a 300 s. Cambiar
solo una variable del agente no resuelve este límite. Promoción condicionada a
mediciones CPU y coordinación con el administrador; no se modifica el orquestador.

Inventario persistente: documentos, fragmentos, versiones_documentales en
pims_riesgos; evaluaciones, tratamientos, actividades, cambios en
gestitel_experimental; base pims_riesgos_experimental; rol pims_experimental_app.
Originales bytea, SHA-256, JSONB, vectores double precision[] y modelo de embedding;
no requiere pgvector. Evaluaciones/reportes en SQL, sin almacenamiento alternativo.
Las versiones archivan fragmentos JSONB según el comportamiento existente.

Consultas cualificadas identificadas en db/repositorio.py, db/migrar.py,
experimento.py, rag/indexar.py y mantenimiento/verificar_consolidacion.py.
DDL/roles históricos en db/schema.sql, db/experimento.sql y db/admin.py.
Preparadores y visor son herramientas locales: deben rechazarse en VPS.
Las pruebas SQL históricas contienen nombres fijos: se conservan para instalaciones
locales y no se utilizan como ensayo de VPS.

HTTP: GET / y static (interfaz); GET /api/status (Ollama); GET /api/documentos,
/api/fuente-rag/<huella>/<fragmento>, /api/fuente-iso/<codigo>,
/api/fuente-ley/<numero> (fuentes); GET /api/experimento/evaluaciones,
/api/experimento/evaluaciones/<uuid>, /api/experimento/planes/<id>/cambios,
/api/experimento/evaluaciones/<uuid>/reporte (lectura/exportación);
POST /api/evaluar (inferencia y persistencia); PUT /api/experimento/planes/<id>
(edición, reemplazo de actividades, incremento de versión y bitácora).
Se conservan todos los endpoints y el diseño de interfaz.

Brechas: autenticación documental no cubre historial/evaluación; validación Ollama
solo loopback en generación y embeddings; SQL fija esquemas; no existen artefactos
Docker de V3. Docker local responde permiso denegado al daemon: todavía no se ha
ejecutado ensayo PostgreSQL 17 ni construcción de imagen.
