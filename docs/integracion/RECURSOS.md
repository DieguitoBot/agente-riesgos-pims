# Recursos, inferencia CPU y persistencia

## Presupuesto inicial ajustable

| Servicio | CPU | RAM | Estado persistente | Redes |
|---|---:|---:|---|---|
| agente-riesgos | 0,5 | 512 MiB (provisional; medir RSS real) | PostgreSQL central, esquema `riesgos` | `pims_backend` + `pims-riesgos_inferencia` |
| worker-riesgos | 0,5 | 512 MiB (provisional; medir RSS real) | PostgreSQL central, esquema `riesgos` | `pims_backend` + `pims-riesgos_inferencia` |
| ollama-riesgos | 4 | 8 GiB | volumen `pims_riesgos_ollama_models` (`external: true`) | solo `pims-riesgos_inferencia` |

Los límites de **512 MiB** para `agente-riesgos` y `worker-riesgos` son **provisionales**
y quedan pendientes de medición real de pico RSS/cgroup en Contabo con corpus real,
contexto 32768 y exportación HTML/CSV; pueden elevarse vía `.env` (`RIESGOS_MEMORY`,
`RIESGOS_WORKER_MEMORY`, p. ej. `768m` o `1g`) sin reconstruir la imagen.

VPS declarado: 8 vCPU, 23 GiB RAM, sin swap ni GPU, 290 GB de disco. No se volvió
a inspeccionar ni se accedió por SSH. Reservar margen real para PostgreSQL, Caddy,
orquestador, sistema y demás agentes antes de aprobar límites. Los 9 GiB propuestos
no garantizan que contexto/modelo quepan: medir RSS/cgroup/OOM con cargas reales.
Los límites Compose se ajustan sin reconstruir la imagen; requieren recrear solo el
servicio correspondiente. Los modelos persisten fuera del contenedor, la normativa
y las evaluaciones en PostgreSQL. No existen índices RAG independientes en disco.

## Modelos y parámetros

Modelos originales: `qwen3.5:4b-q4_K_M` (~3,3 GB) y
`embeddinggemma:latest` (~621 MB), tamaños declarados por el usuario. No se usan
llama3.1 ni qwen2.5-coder. Los tamaños de disco no equivalen al consumo RAM/KV.
La imagen oficial del motor propuesta es Ollama 0.40.21 amd64, con digest fijado
en deploy/riesgos/.env.example, publicado como versión estable según la
[release oficial](https://github.com/ollama/ollama/releases/tag/v0.40.21).
La imagen del motor no contiene modelos; el arranque no descarga ninguno.

| Variable | Inicial VPS | Propósito |
|---|---|---|
| OLLAMA_URL | http://ollama-riesgos:11434 | Generación, destino cerrado |
| RAG_OLLAMA_URL | http://ollama-riesgos:11434 | Embeddings, misma validación |
| OLLAMA_MODEL | qwen3.5:4b-q4_K_M | Único modelo aceptado para evaluar en VPS |
| RAG_EMBED_MODEL | embeddinggemma | Identificador histórico conservado en vectores |
| OLLAMA_TIMEOUT | 900 | Timeout HTTP por llamada de generación |
| OLLAMA_NUM_CTX | 32768 | Contexto histórico conservado |
| OLLAMA_NUM_PREDICT | 5120 | Presupuesto histórico conservado |
| OLLAMA_NUM_THREAD | 4 | Hilos de inferencia CPU por solicitud |
| OLLAMA_KEEP_ALIVE | 0 | Descargar generación de RAM después de responder |
| OLLAMA_EMBED_KEEP_ALIVE | 0 | Descargar embeddings de RAM después de responder |
| RAG_EMBED_TIMEOUT | 180 | Timeout de embedding |
| PIMS_EVALUACIONES_SIMULTANEAS | 1 | Admisión por proceso web |
| OLLAMA_NUM_PARALLEL | 1 | Paralelismo del motor |
| OLLAMA_MAX_LOADED_MODELS | 1 | Residencia simultánea de modelos |
| OLLAMA_MAX_QUEUE | 1 | Cola acotada del motor |
| PIMS_HTTP_THREADS | 4 | Salud/lecturas mientras hay inferencia |
| PIMS_WEB_TIMEOUT | 2100 | Vigilancia del worker Gunicorn, no deadline del cliente |

No normalizar silenciosamente `embeddinggemma` a `embeddinggemma:latest` en SQL:
la recuperación filtra por la cadena registrada. Inspeccionar el inventario de
modelo_embedding y configurar exactamente el identificador del corpus migrado.
No mezclar vectores de pesos distintos aunque una etiqueta tenga el mismo nombre.
Conservar manifiestos/digest de los modelos instalados y no actualizar latest sin
un plan de reindexación/versionado autorizado.

La descarga de RAM no borra modelos del volumen. Con un modelo cargado a la vez,
las fases embedding/generación pueden recargar pesos; medir ese coste antes de
retener ambos. Se conserva 10m como valor histórico local del cliente generativo.
Estos parámetros corresponden a la [FAQ oficial de Ollama](https://github.com/ollama/ollama/blob/main/docs/faq.mdx).
OLLAMA_NO_CLOUD=1, red de inferencia interna y validaciones del cliente impiden
configurar un modelo cloud o una URL externa arbitraria. Ni generación ni embeddings
heredan proxies del entorno, ni siguen redirects. La allowlist VPS es únicamente
ollama-riesgos:11434; ampliarla requiere cambio revisado de código/configuración.

## Metodología reproducible de evaluación

Ejecutar solo en ensayo con copia autorizada o corpus sintético representativo. No
usar el benchmark como prueba inocua en producción: cada llamada del medidor crea
una evaluación y prueba sus exportaciones. Ejemplo en un contenedor de ensayo ya
configurado y autenticado:

```bash
python -m mantenimiento.medir_evaluacion
```

El medidor utiliza el token de servicio inyectado en modo VPS; imprime tiempos,
cantidades, UUID y códigos de exportación, sin normativa ni credenciales. Las etapas
incluyen PostgreSQL, recuperación, embedding, prompt, Ollama, validaciones y reporte;
los tiempos padre/hijo se solapan y no se suman. Capturar métricas del cgroup y
`docker stats --no-stream` desde administración, nunca montar docker.sock en el agente.

1. Congelar versión de código/imágenes, ambos modelos por digest, manifiesto del
   corpus, entrada ficticia, fuentes y configuración. Registrar CPU/RAM disponibles,
   ausencia de GPU, carga externa, reinicios y condición fría/caliente.
2. Ejecutar cinco casos representativos ya documentados, una vez en frío y al menos
   tres repeticiones en caliente por caso. Usar una evaluación simultánea y la misma
   entrada en todas las configuraciones; separar carga de modelo de generación.
3. Línea base: 32768/5120, 4 hilos, un modelo cargado, keep_alive 0. Primero probar
   mantener la generación 10m para caracterizar recargas; después 2/4 hilos sin
   cambiar fuentes. Contextos 49152 y/o generación 7168 son variantes de ensayo
   sujetas al límite 8 GiB. Un contexto menor solo se considera si caben íntegros
   prompt y fuentes, sin truncamiento, con calidad equivalente demostrada.
4. Medir latencia total y por fase, p50/p95 con número de muestras declarado,
   timeouts/429, RSS y pico cgroup, OOM, CPU, tokens/s y duración de carga del motor
   cuando se capture desde su respuesta. No inventar tokens/s a partir de caracteres.
5. Revisar score Python, JSON completo, citas literales verificables, hashes/versiones,
   diversidad/pertinencia de fuentes, justificación, riesgos infundados, alertas de
   revisión, estado humano, UUID e integridad de los cuatro reportes. Revisión humana
   ciega de los mismos casos y criterios; más rapidez no compensa citas perdidas.
6. Interrumpir una variante si hay OOM, truncamiento, pérdida de fuentes, reportes
   incompletos o regresión en trazabilidad. Conservar la línea base y registrar el
   fallo. No sustituir modelos por conveniencia; otro modelo exige comparación y
   aprobación específica antes de cambiar el original.

## Timeout, duplicados y cancelación

El registro desplegado del orquestador fija **120 s** para riesgos; su configuración
global además tiene tope 300 s. El timeout del cliente Ollama de 900 s no se ha
reducido. El cliente V3 puede hacer un segundo intento por formato inválido, además
de embedding y validaciones. Gunicorn ofrece margen para ese trabajo, pero eso no
amplía el plazo del orquestador ni garantiza latencia en CPU.

Un timeout del cliente HTTP no cancela necesariamente el trabajo del agente: este
puede terminar y persistir. No hay idempotencia de POST declarada; dos envíos pueden
crear dos UUID. No reintentar automáticamente. Buscar la evaluación por UUID y por
trazabilidad en resultado JSONB antes de decidir un nuevo envío. Los tres UUID HTTP
del orquestador (X-Request-ID, X-Correlation-ID, X-Execution-ID) se validan y guardan
en `resultado.trazabilidad`. No son claves de deduplicación ni aprobación humana.

La promoción exige medir CPU y acordar con administración un plazo/flujo compatible.
No se modifica aquí el registro, adaptador o repositorio del orquestador. Si 120 s
resulta insuficiente, preparar una propuesta de contrato/ejecución asíncrona para su
responsable; no devolver una evaluación ficticia como éxito ni cambiar a un modelo
distinto sin aprobación.

## Pendientes de rendimiento

No se ha ejecutado una evaluación con los modelos originales en el VPS. No se
declaran latencias CPU, RAM real del contexto 32768 ni equivalencia de calidad.
Los tiempos históricos locales del mantenimiento/auditoría permanecen como
evidencia histórica y no predicen este VPS sin GPU.
