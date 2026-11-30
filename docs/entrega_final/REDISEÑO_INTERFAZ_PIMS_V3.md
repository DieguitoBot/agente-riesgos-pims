# Rediseño de interfaz y experiencia — Agente PIMS V3

## Estado inicial y alcance

Trabajo iniciado desde `origin/main`, actualizado mediante `git fetch origin main`, commit `9a408f5f6b7c620d4cc3866439f5d8503f2b6a05` (merge de la consolidación final). Rama inicial: `mantenimiento/pgadmin-cierre-final-v3`. Implementación en `feature/rediseño-ui-ux-pims-v3`, sin push ni merge.

Existían cinco archivos locales sin seguimiento: `CONSULTAS_PGADMIN.md`, `GUIA_DEMOSTRACION_FINAL.md`, `INFORME_FINAL_PIMS_V3.docx`, `INFORME_FINAL_PIMS_V3.md` y `VERIFICACION_FINAL_PGADMIN.md`. Se conservaron intactos.

La interfaz original utilizaba una cabecera horizontal, cuatro pestañas y estilos azules acumulados. Ya funcionaban el formulario, los resultados, las referencias, el historial, el editor de planes y las exportaciones. El endpoint `/api/documentos` existía, pero no tenía una sección de inventario en la interfaz principal.

Objetivo: organizar estas capacidades como un **espacio de trabajo de un agente inteligente especializado en riesgos de privacidad**. Al abrir la aplicación se muestra directamente el escenario y los parámetros de evaluación. La respuesta estructurada y su evidencia son el centro de la experiencia; no hay dashboard administrativo ni conversación simulada.

## Identidad y sistema de diseño

| Token de identidad | Aplicación |
| --- | --- |
| `#00203B` | Sidebar, títulos y estructura visual |
| `#0F1665` | Indicadores y navegación secundaria |
| `#2B1681` | Selección activa y énfasis |
| `#642694` | Acciones principales e iconografía |
| `#B13DA9` | Acento de navegación y foco |

Superficies: `#FFFFFF`; fondo: `#F7F8FC`; bordes: `#E5E7EB`; texto principal: `#172033`. El secundario `#64748B` se conserva sobre blanco. Sobre fondos tintados se usa `#5F6F85`: el color original producía 4,48:1 sobre el fondo general y no alcanzaba 4,5:1.

`style.css` centraliza colores, tipografía del sistema, escala de espacios, radios, sombra discreta, transiciones y estados de riesgo en variables CSS. `experimento.css` consume esos tokens para historial y planes. SVG lineales consistentes, sin biblioteca de iconos, fuentes remotas ni dependencias nuevas de ejecución.

## Componentes y navegación

- Navegación compacta con seis accesos: Agente de Riesgos, Nueva evaluación, Historial, Documentos PIMS, Planes de tratamiento y Reportes. La respuesta es un estado del espacio del agente, no un módulo de estadísticas.
- Inicio directamente en la interacción: identidad del agente, capacidades, entrada de escenario, parámetros guiados y acción «Iniciar análisis de riesgos». El formulario existente sigue siendo un formulario de evaluación única.
- Servicios reales: disponibilidad de Ollama en la cabecera y detalles de Ollama y consulta documental en la navegación izquierda. El modelo se selecciona en una sección ampliable del formulario.
- Respuesta del agente con nivel, puntaje, escenario, opinión complementaria, riesgos, justificación, consecuencias, recomendaciones y referencias. Los indicadores se presentan como una franja compacta de la evaluación, no como tarjetas administrativas.
- Panel derecho de evidencia asociado a la respuesta seleccionada. Expone controles ISO, referencias legales, aplicaciones RAG y fragmentos recuperados mediante desplegables con citas, origen, código, versión, localizador, huella y enlaces de cotejo disponibles. No atribuye validación a fuentes cuyo estado no está informado.
- Antes de evaluar, la evidencia está vacía. Durante la solicitud se indica que se espera la respuesta; no se muestran fuentes supuestas ni etapas intermedias. Al volver al formulario con una evaluación seleccionada, se aclara que esas fuentes pertenecen a la respuesta previa y que el nuevo escenario aún no está analizado.
- El panel de evidencia puede ocultarse para ampliar el área de trabajo. En tablet y móvil se adapta debajo del contenido; su control permite mostrarlo y llevar el foco visual a esa sección.
- La matriz 5×5 se consulta desde un apartado de apoyo desplegable, después de la justificación. No desplaza al análisis principal.
- Acciones directas desde la respuesta para revisar planes, exportar o evaluar otro escenario. Se conserva el borrador al navegar.
- Historial con búsqueda local, páginas de diez filas, identificador y acceso al detalle. Los conteos se ubican en las colecciones respectivas, sin métricas globales en el inicio.
- Inventario documental real agrupado por tipo y con búsqueda. Metadatos ausentes se declaran como tales.
- Planes y exportaciones conservan sus controles y contratos anteriores. No se modifican los registros históricos ni el contenido técnico del análisis.

## Interacciones y procesamiento

El formulario conserva sus identificadores, categorías, opciones y payload: `descripcion`, `probabilidad`, `impacto`, `categorias`, `rol_privacidad`, `modelo` y `exigir_ia`.

Durante la solicitud se muestra un estado general de IA local y recuperación documental, un indicador discreto y tiempo transcurrido real. No se inventan porcentajes ni etapas terminadas. El botón y una guarda en JavaScript evitan solicitudes duplicadas. El estado accesible permanece estable; el contador visual no provoca anuncios cada segundo.

Se mantienen errores del servidor, reintento y cancelación de la espera mediante el mecanismo existente. El mensaje de cancelación aclara que el servidor podría continuar procesando y guardar el resultado; se recomienda revisar el historial antes de reenviar.

Las fuentes RAG conservan citas, documento, código, versión, localizador, fragmento y estado. Las huellas técnicas se pueden ampliar. Los enlaces de cotejo siguen utilizando los endpoints protegidos existentes; no se crean enlaces públicos a los archivos originales.

## Indicadores y matriz de riesgo

| Nivel | Banda intacta | Color semántico |
| --- | --- | --- |
| Bajo | 1–5 | `#237A57` |
| Medio | 6–11 | `#A66300` |
| Alto | 12–19 | `#C2410C` |
| Crítico | 20–25 | `#B42318` |

Las etiquetas utilizan fondos claros y texto contrastado; el ámbar se oscurece en etiquetas pequeñas. El resultado muestra nombre del nivel y puntaje `/25`. La matriz de 25 celdas utiliza el producto P×I, encabezados de probabilidad e impacto, leyenda y borde en la celda evaluada. Cada celda dispone de una descripción accesible con P, I, nivel y puntaje.

La matriz permanece subordinada a la respuesta: se abre a petición del usuario. La vista previa replica las bandas de `_nivel_riesgo` sin modificar el backend. Se identifica como preliminar y nunca sustituye la respuesta recibida ni la opinión complementaria de IA. La prueba visual recorre las 25 combinaciones de entrada.

Los planes mantienen los estados reales: propuesto, en revisión, aprobado, en curso, verificado y descartado. Las actividades conservan su condición completada/pendiente. No se incorpora un estado de plan «completado» que el contrato no admite. Las condiciones de verificación permanecen bajo validación del servidor.

## Accesibilidad y responsive

- Enlace para saltar al contenido, formularios con etiquetas y ayudas relacionadas, errores con `role="alert"` y estados con `role="status"`.
- Navegación por flechas, Home y End; orientación ARIA vertical en escritorio y horizontal en móvil.
- Foco visible; controles habituales de al menos 44 px; diálogo nativo con cierre mediante Escape y retorno del foco.
- Identificación del nivel mediante texto y puntaje, además del color; documentos y resultados con controles nativos `details/summary`.
- Respeto de `prefers-reduced-motion` para transiciones e indicador de espera.
- Sidebar completa en escritorio, compacta en tablet y navegación horizontal desplazable dentro de su propia barra en móvil.
- Formularios, tarjetas, tablas y editor adaptados a 390, 768, 1024 y 1440 px. Los nombres documentales largos pueden dividirse; no se recorta información.

La auditoría automatizada comprueba el contraste calculado del texto visible en el diseño, considerando sus fondos y el umbral correspondiente al tamaño. No equivale a una certificación WCAG ni reemplaza una evaluación manual completa con lectores de pantalla. No cubre imágenes, placeholders ni controles deshabilitados.

## Pruebas realizadas

| Comprobación | Resultado |
| --- | --- |
| Suite determinista `tests/run_unitarias.py` | 153 pruebas, 140 aprobadas y 13 opcionales omitidas; sin fallos |
| Suite con PostgreSQL: lectura, consolidación y planes | 153 pruebas, 151 aprobadas y 2 opcionales documentales omitidas; sin fallos |
| Inicio de Flask | Servidor local iniciado en `http://127.0.0.1:8185` |
| Evaluación real mediante `/api/evaluar` | HTTP 200; 138,67 s; 3 × 4 = 12/25, Alto; guardado habitual en historial |
| Recuperación de esa evaluación | 1 referencia ISO, 2 legales, 3 aplicaciones RAG y 12 fuentes recuperadas; alertas originales conservadas |
| Inventario e historial reales | 29 fuentes documentales; 30 evaluaciones disponibles después del ensayo |
| Chromium mediante Playwright | Sin errores JavaScript; entrada directa del agente, evidencia real y ocultación, navegación, formulario, espera, duplicados, detalle, búsquedas y diálogo comprobados |
| Responsive | 24 combinaciones: entrada y respuesta del agente, planes, historial, documentos y reportes × cuatro anchos, sin desbordamiento horizontal de página; editor comprobado en los cuatro anchos |
| Contraste de texto | Sin incumplimientos detectados en las 24 combinaciones auditadas |
| Exportaciones | Descargas TXT, CSV, TXT con plan y original; HTML real |
| PDF real | 11 páginas; comprobación de texto extraíble e inspección de páginas renderizadas, incluyendo tabla y referencias |
| Sintaxis JavaScript y diff | `node --check` en ambos scripts; `git diff --check` |

La instancia PostgreSQL local existente estaba detenida y se inició con su configuración actual para las comprobaciones. No se ejecutaron migraciones ni se modificaron esquemas o documentos. La evaluación de prueba creó un registro por el funcionamiento normal del producto. Las pruebas existentes de edición y persistencia usan transacciones revertidas.

La prueba visual reproduce la respuesta real guardada para ejercitar el formulario sin repetir inferencia. Historial, documentos, detalle, cotejo de fuentes y exportaciones se consultan realmente. Los escenarios 401/503, cancelación y rechazo del guardado del editor se controlan en el navegador y no alteran planes históricos. El guardado persistente se valida mediante la suite transaccional, no mediante el rechazo simulado.

Las dos pruebas documentales opcionales quedaron desactivadas; una de ellas realiza migraciones de ensayo dentro de una transacción. Se evitó activar ese grupo para respetar el alcance documental del trabajo.

La corrección al enfoque de agente se verificó reutilizando la evaluación real ya guardada. No se generaron nuevas inferencias ni se editaron evaluaciones históricas para probar el panel contextual.

### Reproducción

Desde `agente_riesgos_pims_v3`, con su entorno preparado:

```bash
.venv/bin/python tests/run_unitarias.py
PIMS_TEST_CONSOLIDACION=1 PIMS_TEST_LECTURA=1 PIMS_TEST_EXPERIMENTO=1 .venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/pruebas_redisenio_ui.py --url http://127.0.0.1:8185
```

La prueba visual requiere Playwright y Chromium. En este equipo se utilizó Chromium de Brave; se puede indicar otro binario con `--chromium /ruta/al/binario`. Requiere PostgreSQL disponible y una respuesta real guardada en `datos/redisenio_ui/evaluacion_real.json` o en el caso 1 de consolidación. Los datos de ensayo y el PDF permanecen en `agente_riesgos_pims_v3/datos/redisenio_ui/`, excluidos del control de versiones por la configuración existente.

## Capturas antes y después

Capturas reales de navegador, guardadas en `capturas_ui/`:

| Vista | Antes | Después |
| --- | --- | --- |
| Evaluación, escritorio | [Original 1440 px](capturas_ui/antes_evaluacion_1440.png) | [Rediseño 1440 px](capturas_ui/despues_evaluacion_1440.png) |
| Evaluación, móvil | [Original 390 px](capturas_ui/antes_evaluacion_390.png) | [Rediseño 390 px](capturas_ui/despues_evaluacion_390.png) |
| Inicio del agente | Formulario original | [Workspace con entrada central y evidencia contextual, 1440 px](capturas_ui/agente_workspace_1440.png) |
| Procesamiento | — | [Espera real de interfaz, respuesta reproducida](capturas_ui/despues_procesando_1440.png) |
| Resultados y matriz | — | [1440 px](capturas_ui/despues_resultados_1440.png) · [390 px](capturas_ui/despues_resultados_390.png) |
| Historial | — | [Historial paginado](capturas_ui/despues_historial_1440.png) |
| Tratamiento | — | [390 px](capturas_ui/despues_medidas_390.png) · [Editor y error controlado](capturas_ui/despues_editor_plan_1440.png) |
| Referencias | — | [Fuentes RAG](capturas_ui/despues_referencias_1440.png) |
| Documentación | Sin sección de inventario | [Inventario real](capturas_ui/despues_documentacion_1440.png) |
| Reportes | — | [Exportaciones](capturas_ui/despues_reportes_1440.png) · [HTML existente](capturas_ui/reporte_html_1440.png) |

También se incluyen capturas de entrada del agente, resultados y tratamiento a 768 px. El inventario y las métricas de las capturas provienen de esta instancia local; no son valores fijados en el frontend.

## Archivos modificados y compatibilidad

| Archivo | Cambio |
| --- | --- |
| `agente_riesgos_pims_v3/templates/index.html` | Estructura, navegación, ayudas, secciones y accesibilidad |
| `agente_riesgos_pims_v3/static/css/style.css` | Sistema de diseño y componentes responsive |
| `agente_riesgos_pims_v3/static/css/experimento.css` | Historial, estados, paginación y diálogo de planes |
| `agente_riesgos_pims_v3/static/js/app.js` | Espacio del agente, evidencia contextual, vista previa, matriz, inventario, navegación, carga y exportaciones |
| `agente_riesgos_pims_v3/static/js/experimento.js` | Presentación del identificador, paginación y evidencia del plan |
| `agente_riesgos_pims_v3/scripts/pruebas_redisenio_ui.py` | Validación visual y funcional reproducible |
| Este documento y `capturas_ui/` | Evidencia y descripción de entrega |

`templates/reporte.html` fue inspeccionado y conservado intacto. No cambiaron la estructura de reportes históricos ni su CSS de impresión. Se verificó su PDF real después del rediseño.

Permanecen intactos `app.py`, los contratos API, el cálculo y la clasificación de riesgos, PostgreSQL y sus esquemas, configuración, modelos, prompts, Ollama, recuperación RAG, SoA y documentos PIMS. El diff de implementación está limitado al frontend y al script de validación.

## Limitaciones

- El listado de historial no expone nivel, puntaje ni estado del plan. Esos datos se consultan en el detalle; no se añaden columnas ficticias ni llamadas masivas a todos los detalles.
- No se muestran distribuciones globales de riesgo o planes pendientes porque los endpoints actuales no proporcionan esos agregados.
- La evaluación local real conservó advertencias de coherencia y estado de revisión humana. El rediseño no corrige ni altera el contenido generado por IA.
- Cancelar detiene la espera del navegador; no garantiza detener el procesamiento en el servidor.
- La seguridad documental existente puede rechazar el inventario con HTTP 401 fuera del contexto autorizado. La interfaz informa el rechazo y no muestra un cero como si fuera una consulta válida.
- Validación automatizada con Chromium; no se afirma cobertura de Safari/Firefox ni certificación de accesibilidad.
