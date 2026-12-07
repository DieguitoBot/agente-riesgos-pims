# Agente PIMS V3 — Evaluación y gestión de riesgos de privacidad

Preparación para el VPS central: [integración PIMS, Docker y PostgreSQL 17](README-INTEGRACION-PIMS.md).
El despliegue y la validación de inferencia en el VPS siguen pendientes.

**V3 es la única aplicación mantenida de este repositorio.** Incluye evaluación
con Ollama local, recuperación documental desde PostgreSQL, planes de tratamiento,
actividades, historial de cambios y exportación de reportes y CSV.

## Estructura del proyecto

```text
agente-riesgos-pims/
├── README.md
├── CONTRIBUTING.md
├── docs/                          # Documentación de operación, validación y mejoras
└── agente_riesgos_pims_v3/        # Aplicación única operativa (Flask + PostgreSQL + Ollama)
    ├── app.py                     # API HTTP y rutas web
    ├── config.py                  # Configuración validada desde .env / entorno
    ├── experimento.py             # Persistencia de evaluaciones, planes y bitácora
    ├── demo.py                    # Caso ficticio de demostración sin IA
    ├── iniciar.sh / iniciar_local.py
    ├── db/                        # Esquemas SQL, repositorio y migración del corpus
    ├── knowledge/                 # Catálogo ISO (78 controles), Ley 29733, SoA y normalización
    ├── llm/                       # Cliente Ollama local
    ├── prompts/                   # Contrato JSON Schema y prompt de evaluación
    ├── rag/                       # Fragmentación, embeddings y recuperación híbrida
    ├── skills/                    # Evaluación determinista/híbrida, coherencia y reportes
    ├── mantenimiento/             # Utilidades de autoría documental y auditoría
    ├── scripts/                   # Scripts de preparación, diagnóstico, visor BD y validación E2E
    ├── ejemplos/                  # Payloads JSON de ejemplo
    ├── docs/                      # Guías técnicas de V3 (PROMPT_SKILL, RAG, VALIDACION)
    ├── templates/ & static/       # Interfaz web y vista de impresión A4
    └── tests/                     # Suite unificada de pruebas unitarias e integración
```

## Instalación nueva en Ubuntu

```bash
sudo apt install python3-venv postgresql
cd agente_riesgos_pims_v3
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-rag.txt
.venv/bin/python scripts/preparar_demo.py
bash iniciar.sh
```

Abre http://127.0.0.1:8180 (el lanzador indica otro puerto si está ocupado).
La preparación inicial genera una base privada, credenciales locales y un caso
**ficticio sin IA**. No reemplaza un `.env` existente. El corpus inicial está vacío:
ver [la guía V3](agente_riesgos_pims_v3/README.md) para cargar las fuentes autorizadas.

## Si ya usabas V3

Conserva `agente_riesgos_pims_v3/.env`, su carpeta `datos/` y el clúster que
indica el DSN. Usa un entorno propio de V3. **No ejecutes una preparación nueva**.
Los nombres internos `pims_riesgos_experimental`, `pims_experimental_app` y
`gestitel_experimental` permanecen por compatibilidad con tus evaluaciones y planes.
El servidor se inicia con `bash iniciar.sh` desde la carpeta V3.

Si tus datos viven en el clúster privado de la raíz `.datos/`, debes mantenerlo:
la limpieza del código no elimina ni migra automáticamente tus bases locales.
Consulta [operación y migración](docs/OPERACION_V3.md) antes de actualizar.

## API e integración

- `POST /api/evaluar`: descripción, probabilidad e impacto (enteros 1–5), rol y modelo opcional.
- `GET /api/status`: disponibilidad de Ollama.
- `GET /api/documentos`: inventario PostgreSQL.
- `/api/experimento/evaluaciones` y `/api/experimento/planes/...`: historial y seguimiento.

Se conservan estas rutas para no romper clientes existentes. El orquestador es
un proyecto externo y debe configurar `RIESGOS_URL=http://127.0.0.1:8180`
(o el puerto efectivamente anunciado). No está integrado automáticamente.

## Verificación

Desde `agente_riesgos_pims_v3`:

```bash
.venv/bin/python -m unittest discover -s tests -v
PIMS_TEST_EXPERIMENTO=1 .venv/bin/python -m unittest tests.test_experimento -v
node --check static/js/app.js
node --check static/js/experimento.js
```

Las pruebas SQL requieren una base V3 preparada y revierten sus registros sintéticos.
El núcleo IA requiere Ollama y documentos autorizados. No se incluyen normativa
privada, bases de datos, credenciales ni modelos. Ningún resultado certifica
cumplimiento normativo; las decisiones requieren revisión humana.

## Mantenimiento final V3

El expediente y los reportes se incorporaron a `main` en `53a886b` (PR #8).
Los informes de validación anteriores conservan sus resultados históricos.
Consultar [el mantenimiento final](docs/MANTENIMIENTO_FINAL_PIMS_V3.md) para
las correcciones, mediciones y verificaciones de esta fase.

Las rutas de fuentes `/api/documentos`, `/api/fuente-rag/...` y
`/api/fuente-iso/...` permiten consulta local por defecto. El acceso remoto requiere
`PIMS_DOCUMENTOS_TOKEN` por cabecera Bearer. Los enlaces de cotejo siguen
funcionando en la interfaz local. Ver configuración y límites en la guía V3.
La evaluación y el historial también contienen extractos: el agente debe seguir
escuchando en loopback; una publicación en red requiere control de acceso global
en el despliegue. El control documental no convierte toda la API en un servicio público.

GitHub Actions ejecuta sintaxis y pruebas sin servicios reales. Para reproducirlo:

```bash
cd agente_riesgos_pims_v3
.venv/bin/python tests/run_unitarias.py
```
