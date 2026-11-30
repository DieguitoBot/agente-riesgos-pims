# PORTADA

**UNIVERSIDAD NACIONAL DE SAN AGUSTÍN DE AREQUIPA**

**ESCUELA PROFESIONAL DE INGENIERÍA DE SISTEMAS**

---

## INFORME FINAL DEL PROYECTO

### INFORME FINAL DEL AGENTE DE EVALUACIÓN Y GESTIÓN DE RIESGOS DE PRIVACIDAD — PIMS V3

### AGENTE DE EVALUACIÓN Y GESTIÓN DE RIESGOS DE PRIVACIDAD BASADO EN ISO/IEC 27701:2025

**PROYECTO PIMS MULTIAGENTE**

---

**Integrante responsable:** Diego Raúl Yauli Merma

**Asignatura:** [Completar nombre de la asignatura]

**Semestre / Grupo:** [Completar semestre y grupo]

**Repositorio del agente:** https://github.com/DieguitoBot/agente-riesgos-pims (rama `main`, revisión `9a408f5`)

**Repositorio del orquestador:** https://github.com/DieguitoBot/pims-orquestador

**Arequipa, Perú — 2026**

*Nota de alcance académico: el presente informe documenta una implementación académica simulada en el contexto de la Universidad Nacional de San Agustín de Arequipa (UNSA). Ningún documento, evaluación o control presentado constituye aprobación institucional, auditoría oficial ni certificación de conformidad con la norma ISO/IEC 27701:2025.*

---

# ÍNDICE GENERAL

- Portada
- Resumen ejecutivo
- 1. Introducción
- 2. Objetivos
  - 2.1. Objetivo general
  - 2.2. Objetivos específicos
- 3. Marco teórico y normativo
  - 3.1. Sistemas de gestión de privacidad
  - 3.2. ISO/IEC 27701:2025
  - 3.3. Relación con ISO/IEC 27001
  - 3.4. Gestión de riesgos de privacidad
  - 3.5. Declaración de Aplicabilidad
  - 3.6. Inteligencia artificial aplicada a la gestión de riesgos
  - 3.7. Modelos de lenguaje locales
  - 3.8. Recuperación aumentada por generación (RAG)
  - 3.9. Bases de datos documentales
  - 3.10. Sistemas multiagente
  - 3.11. Legislación peruana relacionada con la protección de datos personales
- 4. Descripción general del proyecto
- 5. Arquitectura del sistema
  - 5.1. Arquitectura general
  - 5.2. Aplicación Flask
  - 5.3. Módulo de evaluación de riesgos
  - 5.4. PostgreSQL
  - 5.5. Recuperación RAG
  - 5.6. Ollama
  - 5.7. Validación documental
  - 5.8. Generación de reportes
  - 5.9. Interfaz web
  - 5.10. Integración con el orquestador
- 6. Tecnologías utilizadas
- 7. Creación y adaptación de documentos PIMS
- 8. Implementación simulada del PIMS en la UNSA
- 9. Implementación de PostgreSQL y gestión documental
- 10. Funcionamiento del sistema RAG
  - 10.1. Preparación de documentos
  - 10.2. Extracción de contenido
  - 10.3. Fragmentación
  - 10.4. Generación de embeddings
  - 10.5. Indexación
  - 10.6. Recuperación híbrida
  - 10.7. Selección de contexto
  - 10.8. Incorporación del contexto a Ollama
  - 10.9. Generación de recomendaciones
  - 10.10. Validación de citas
  - 10.11. Trazabilidad documental
- 11. Evaluación y gestión de riesgos
- 12. Declaración de Aplicabilidad
- 13. Generación de reportes
- 14. Integración multiagente
- 15. Pruebas y validación
- 16. Resultados obtenidos
- 17. Discusión
- 18. Conclusiones
- 19. Recomendaciones
- 20. Referencias bibliográficas
- 21. Anexos (Anexos A a J)

---

# RESUMEN EJECUTIVO

La gestión de riesgos de privacidad en instituciones de educación superior requiere identificar amenazas sobre los titulares de datos personales, sustentar la selección de controles en fuentes normativas verificables y mantener trazabilidad entre los documentos del sistema de gestión y las evaluaciones operativas. En el marco de una implementación académica simulada de un Sistema de Gestión de Información de Privacidad (PIMS) basado en la norma ISO/IEC 27701:2025 para la Universidad Nacional de San Agustín de Arequipa (UNSA), este proyecto tuvo como objetivo desarrollar el Agente de Evaluación y Gestión de Riesgos de Privacidad (PIMS V3), uno de los ocho componentes especializados de una arquitectura multiagente.

La solución integra un motor determinista en Python para el cálculo de riesgos mediante una matriz académica de 5×5, una aplicación web y API REST en Flask, un repositorio centralizado en PostgreSQL 14.24 con versionado documental y verificación criptográfica SHA-256, un subsistema de recuperación aumentada por generación (RAG) híbrida con búsqueda léxica BM25 y similitud coseno mediante `embeddinggemma`, y análisis contextual local con Ollama (`qwen3.5:4b-q4_K_M`). Se elaboraron y adaptaron diez documentos propios en formato DOCX (PIMS-RIE-01 a PIMS-RIE-21), incorporados directamente a PostgreSQL junto con normativa y documentos institucionales, conformando un corpus verificado de 29 documentos, 2.428 fragmentos, 2.302 vectores, 16 versiones archivadas y 29 evaluaciones persistidas.

Las pruebas ejecutadas aprobaron 153 casos en integración local con PostgreSQL real (140 en el corredor determinista sin servicios externos), demostrando recuperación híbrida de los diez documentos PIMS, 55 citas documentales cotejadas en el historial, revisión sistemática de 78 controles en la Declaración de Aplicabilidad, generación de reportes en TXT, CSV, HTML y PDF, y preservación del contrato API para el orquestador. El agente aporta una base auditable y reproducible para la gestión de riesgos del PIMS académico, manteniendo explícita la necesidad de validación y aprobación humana.

**Palabras clave:** ISO/IEC 27701:2025, PIMS, gestión de riesgos de privacidad, recuperación aumentada por generación (RAG), PostgreSQL, Ollama, sistemas multiagente, trazabilidad documental.

---

# 1. INTRODUCCIÓN

El tratamiento intensivo de datos personales en las organizaciones contemporáneas —incluidas las universidades públicas que administran expedientes académicos, registros de bienestar socioeconómico, antecedentes de salud y servicios bibliotecarios— incrementa la exposición de las personas frente a accesos no autorizados, divulgaciones indebidas, conservación excesiva o pérdidas de disponibilidad. A diferencia de la seguridad de la información tradicional, cuyo foco principal es proteger los activos organizacionales, la gestión de la privacidad sitúa en el centro las consecuencias potenciales sobre los titulares de los datos personales, exigiendo mecanismos sistemáticos para identificar riesgos, evaluar su magnitud y definir medidas proporcionales de tratamiento.

En este escenario, los Sistemas de Gestión de Información de Privacidad (PIMS, por sus siglas en inglés) proveen un marco estructurado para gobernar el ciclo de vida de la información personal identificable (PII). La publicación de la edición ISO/IEC 27701:2025 representa un hito relevante, al estructurar el PIMS como una norma de requisitos autónoma con un Anexo A normativo organizado en controles para responsables de PII (A.1), encargados de PII (A.2) y controles comunes de seguridad y privacidad (A.3), complementados por orientaciones detalladas de implementación en el Anexo B. Sin embargo, trasladar estos requisitos desde el plano normativo hacia la operación cotidiana demanda dos condiciones que con frecuencia aparecen desconectadas: documentación coherente y actualizada, y herramientas de apoyo capaces de utilizar dicha documentación de manera verificable.

En el ámbito académico de la Escuela Profesional de Ingeniería de Sistemas de la Universidad Nacional de San Agustín de Arequipa (UNSA), se planteó el desarrollo de un proyecto PIMS multiagente conformado por ocho agentes especializados. Dentro de este ecosistema, el componente objeto del presente informe es el **Agente de Evaluación y Gestión de Riesgos de Privacidad (PIMS V3)**. Su diseño responde a una problemática concreta: cuando las herramientas basadas en modelos de lenguaje operan sin anclaje documental, tienden a producir recomendaciones genéricas, citar controles inexistentes o desvincularse de la metodología y el alcance acordados por la organización.

El objetivo central de la tercera entrega académica consiste en cerrar la brecha entre elaborar documentos PIMS estáticos y hacer que los agentes inteligentes los utilicen de forma efectiva y auditable. Para responder a esta exigencia, el proyecto consolidó una cadena trazable que parte de la adaptación de formatos documentales a ISO/IEC 27701:2025 y su llenado para una simulación académica en la UNSA, continúa con su importación versionada a PostgreSQL e indexación vectorial para recuperación híbrida (RAG), se integra en el análisis contextual ejecutado localmente mediante Ollama con validación estricta de citas literales, y culmina en planes de tratamiento persistentes y reportes verificables en TXT, CSV, HTML y PDF. De este modo, la documentación deja de ser un anexo pasivo y se convierte en insumo operativo verificable del agente, conservando en todo momento el principio de que la inteligencia artificial asiste el análisis pero las decisiones de aplicabilidad, tratamiento y aceptación residual corresponden a revisores humanos.

---

# 2. OBJETIVOS

## 2.1. Objetivo general

Desarrollar, consolidar y validar un agente inteligente especializado para la evaluación y gestión de riesgos de privacidad (Agente PIMS V3), alineado con ISO/IEC 27701:2025 en el contexto de una implementación académica simulada para la UNSA, que combine cálculo determinista en Python, persistencia documental versionada en PostgreSQL, recuperación aumentada por generación (RAG) híbrida y análisis contextual mediante modelos de lenguaje locales en Ollama, asegurando trazabilidad verificable desde los documentos PIMS hasta los reportes y planes de tratamiento.

## 2.2. Objetivos específicos

1. **Adaptación documental:** diseñar y estructurar diez documentos originales del expediente de riesgos del PIMS (`PIMS-RIE-01` a `PIMS-RIE-21`), sustituyendo el enfoque legado asociado a ISO/IEC 27001:2013 por criterios alineados con ISO/IEC 27701:2025 y completándolos con escenarios académicos simulados para la UNSA.
2. **Integración normativa:** incorporar de forma controlada y privada la copia local autorizada de ISO/IEC 27701:2025 (en formato Markdown OCR) y el texto de la Ley N.º 29733 en PostgreSQL, garantizando la trazabilidad de sus secciones y el registro explícito de las limitaciones derivadas del reconocimiento óptico de caracteres.
3. **Evaluación determinista de riesgos:** mantener en Python el cálculo reproducible de riesgo inherente (`Probabilidad × Impacto`, escala 1–5 y bandas Bajo, Medio, Alto y Crítico), separándolo de la opinión complementaria generada por la inteligencia artificial.
4. **Almacenamiento y versionado en PostgreSQL:** consolidar una base de datos exclusiva con separación de esquemas para el corpus documental (`pims_riesgos`) y la gestión operativa de evaluaciones, planes, actividades y bitácora de cambios (`gestitel_experimental`), protegiendo la integridad mediante huellas SHA-256, archivado de versiones y privilegios de mínimo acceso.
5. **Recuperación aumentada por generación (RAG):** implementar y verificar un flujo híbrido que combine coincidencia léxica BM25 y similitud coseno de embeddings locales (`embeddinggemma`) para recuperar fragmentos normativos, institucionales y PIMS pertinentes sin mezclar tratamientos distintos.
6. **Análisis contextual con Ollama:** integrar inferencia local mediante `qwen3.5:4b-q4_K_M` con contratos JSON Schema estrictos, validación determinista de citas literales y alertas de coherencia que impidan publicar referencias fabricadas.
7. **Generación de reportes y seguimiento:** producir reportes estructurados conformes al formato propio `PIMS-RIE-06 / 1.0` en TXT, CSV, HTML e impresión PDF A4, junto con planes de tratamiento editables con control de concurrencia (HTTP 409) y criterios estrictos de verificación.
8. **Compatibilidad multiagente:** preservar los contratos HTTP (`POST /api/evaluar` y `GET /api/status`), la independencia de ejecución respecto de los otros siete agentes y la separación funcional frente a los módulos de Terceros y SoA Studio.
9. **Validación funcional y auditoría:** ejecutar pruebas unitarias, de integración real con PostgreSQL, de recuperación RAG, de seguridad, de interfaz/PDF y de auditoría independiente para respaldar cada afirmación técnica con evidencia reproducible.

---

# 3. MARCO TEÓRICO Y NORMATIVO

## 3.1. Sistemas de gestión de privacidad

Un Sistema de Gestión de Información de Privacidad (PIMS) es el conjunto de políticas, procesos, roles, controles y registros que permite a una organización dirigir y controlar el tratamiento de datos personales de manera sistemática y basada en riesgos. Su finalidad es proteger los derechos y libertades de los titulares de la información personal, dar cumplimiento a requisitos legales y contractuales, y sostener la mejora continua mediante el ciclo Planificar–Hacer–Verificar–Actuar (PHVA). En una institución universitaria, el PIMS abarca procesos heterogéneos que combinan datos académicos, socioeconómicos, laborales y, en determinados servicios, datos sensibles relacionados con la salud.

## 3.2. ISO/IEC 27701:2025

La norma internacional ISO/IEC 27701:2025 establece los requisitos y proporciona orientación para establecer, implementar, mantener y mejorar continuamente un PIMS. A diferencia de la edición de 2019 —que funcionaba estrictamente como extensión de ISO/IEC 27001 e ISO/IEC 27002—, la edición de 2025 adopta una estructura de norma de sistema de gestión independiente (cláusulas 4 a 10) con requisitos específicos para el contexto de la organización (4.1–4.4), liderazgo (5.1–5.3), planificación y evaluación/tratamiento de riesgos de privacidad (6.1.2 y 6.1.3), soporte e información documentada (7.1–7.5), operación de la evaluación y tratamiento de riesgos (8.2 y 8.3), evaluación del desempeño (9.1–9.3) y mejora (10.1–10.2).

En su estructura normativa, el **Anexo A** define objetivos de control y controles de referencia distribuidos en tres tablas: **Tabla A.1** para responsables del tratamiento de PII (*PII controllers*, 31 controles: `A.1.2.2` a `A.1.5.5`), **Tabla A.2** para encargados del tratamiento de PII (*PII processors*, 18 controles: `A.2.2.2` a `A.2.5.9`), y **Tabla A.3** para controles comunes de seguridad de la información y privacidad aplicables a ambos roles (29 controles: `A.3.3` a `A.3.31`), sumando un total de **78 controles**. El **Anexo B** provee orientación normativa de implementación con correspondencia directa (`B.1.*`, `B.2.*` y `B.3.*`) para los 78 controles. Adicionalmente, la norma incluye anexos informativos de mapeo hacia principios de privacidad (Anexo C), RGPD (Anexo D), ISO/IEC 27018/29151 (Anexo E) y correspondencia con ISO/IEC 27701:2019 (Anexo F).

## 3.3. Relación con ISO/IEC 27001

Históricamente, muchas plantillas académicas y corporativas de gestión de riesgos se diseñaron tomando como referencia ISO/IEC 27001:2013, centrada en confidencialidad, integridad y disponibilidad de la información corporativa. ISO/IEC 27701:2025 conserva la compatibilidad con el enfoque basado en riesgos y el programa de seguridad de la información (cláusula 6.1.3 c) y Nota 2 sobre ISO/IEC 27002), pero amplía el alcance al exigir explícitamente que se evalúen las consecuencias tanto para la organización como para los titulares de PII (cláusula 6.1.2 d) 1)), se diferencien los roles de responsable y encargado, y se integren controles específicos de finalidad, legitimación, derechos de los titulares, minimización, retención, disposición y transferencias. En consecuencia, adaptar formatos provenientes de ISO/IEC 27001:2013 no consiste únicamente en cambiar códigos, sino en reorientar la unidad de análisis hacia los tratamientos de datos personales y el daño potencial a las personas.

## 3.4. Gestión de riesgos de privacidad

Las cláusulas **6.1.2** y **8.2** de ISO/IEC 27701:2025 requieren definir y aplicar un proceso de evaluación de riesgos de privacidad que establezca criterios de aceptación y de evaluación, asegure resultados consistentes, válidos y comparables ante evaluaciones repetidas, identifique riesgos y propietarios de riesgos, analice consecuencias y probabilidad realista, determine niveles de riesgo y priorice los riesgos para tratamiento. Por su parte, las cláusulas **6.1.3** y **8.3** establecen el proceso de tratamiento: seleccionar opciones apropiadas, determinar los controles necesarios, documentar el programa de seguridad de la información, contrastar con el Anexo A para evitar omisiones, elaborar la Declaración de Aplicabilidad, formular el plan de tratamiento, obtener la aprobación del plan y la aceptación de los riesgos residuales por parte de los propietarios, y considerar las orientaciones del Anexo B.

Es fundamental distinguir entre **obligación normativa** y **decisión metodológica del proyecto**: ISO/IEC 27701:2025 exige criterios definidos y repetibles, pero **no impone** una fórmula matemática específica ni una escala numérica concreta. La adopción en este proyecto de la escala de 1 a 5, el producto `Probabilidad × Impacto` (1–25) y las bandas académicas (1–5 Bajo, 6–11 Medio, 12–19 Alto, 20–25 Crítico) constituye una decisión metodológica explícita del equipo, documentada en `PIMS-RIE-01`, no una exigencia atribuible a la norma.

## 3.5. Declaración de Aplicabilidad

Conforme a la cláusula 6.1.3 e) de ISO/IEC 27701:2025, la Declaración de Aplicabilidad (SoA, *Statement of Applicability*) debe contener los controles necesarios determinados tras la evaluación de riesgos y el programa de seguridad, la justificación de su inclusión, el estado real de implementación (implementado o no) y la justificación para excluir cualquiera de los controles del Anexo A. La propia norma señala que no es obligatorio incluir todos los controles del Anexo A si la evaluación de riesgos o el marco legal aplicable justifican su exclusión. En el contexto de una simulación académica, donde no existen evidencias operativas institucionales, una SoA rigurosa debe evitar dos errores opuestos: declarar controles como implementados por el solo hecho de redactar un documento, o excluir controles sin fundamento verificable.

## 3.6. Inteligencia artificial aplicada a la gestión de riesgos

Los modelos de lenguaje grandes (LLM) ofrecen capacidades útiles para redactar análisis de amenazas y vulnerabilidades, sintetizar contexto documental heterogéneo y proponer criterios de verificación adaptados a un escenario textual. No obstante, su naturaleza probabilística introduce riesgos conocidos: alucinaciones de citas o códigos normativos, inconsistencia aritmética, sobre-inferencia de fallos a partir de ausencia de información y sensibilidad al contenido de entrada (inyección de instrucciones). Por ello, una arquitectura responsable separa los cálculos deterministas, la validación de contratos y el cotejo literal de evidencias en código verificable (Python), reservando al LLM el razonamiento contextual supervisado bajo esquemas estructurados y revisión humana obligatoria.

## 3.7. Modelos de lenguaje locales

Ejecutar los modelos de lenguaje en infraestructura local mediante plataformas como Ollama evita transmitir escenarios potencialmente sensibles, borradores de riesgos o textos normativos con restricciones de licencia hacia servicios externos en la nube. Adicionalmente, permite controlar la versión exacta del modelo, los parámetros de generación (temperatura, longitud de contexto y presupuesto de salida) y los tiempos de espera, favoreciendo la reproducibilidad académica. Como contrapartida, los modelos locales cuantizados de tamaño compacto (como 4B parámetros) operan con mayor latencia en hardware convencional y menor capacidad de seguimiento de instrucciones complejas que modelos de gran escala, lo que refuerza la necesidad de guardarraíles programáticos.

## 3.8. Recuperación aumentada por generación (RAG)

La Recuperación Aumentada por Generación (RAG, *Retrieval-Augmented Generation*) consiste en recuperar dinámicamente fragmentos pertinentes desde una base de conocimiento externa e inyectarlos en el contexto de entrada del modelo generativo al momento de la consulta. En dominios normativos y documentales, el enfoque **híbrido** supera las limitaciones de los métodos aislados: la recuperación léxica (BM25) captura con precisión códigos exactos como `TRA-002`, `RIE-001` o `PIMS-RIE-04`, mientras que la búsqueda semántica mediante representaciones vectoriales (*embeddings*) y similitud coseno identifica correspondencias conceptuales aunque el escenario emplee sinónimos distintos a los del documento original. La combinación de ambos rankings (por ejemplo, mediante fusión recíproca de rangos) mejora la pertinencia y diversidad de las fuentes entregadas al LLM.

## 3.9. Bases de datos documentales

Aunque existen bases de datos vectoriales dedicadas, un sistema relacional maduro como PostgreSQL ofrece ventajas determinantes para un PIMS auditable: transacciones ACID, restricciones de unicidad e integridad referencial, tipos binarios (`bytea`) para conservar los bytes exactos de los documentos originales, almacenamiento semiestructurado (`jsonb`) para metadatos y fragmentos con localizadores, arreglos numéricos (`double precision[]`) para vectores de embeddings, seguridad a nivel de filas (RLS) y control granular de privilegios por rol. Esto permite unificar en un solo motor la custodia documental versionada, el soporte RAG y la persistencia operativa de evaluaciones y planes.

## 3.10. Sistemas multiagente

En ingeniería de software aplicada a sistemas de gestión complejos, una arquitectura multiagente descompone un dominio amplio en agentes autónomos con responsabilidades acotadas, contratos de comunicación explícitos (habitualmente sobre APIs HTTP/JSON) y capacidad de operación independiente. Un componente orquestador coordina el flujo entre agentes cuando se ejecutan flujos compuestos, sin acoplar sus bases de datos internas ni mezclar sus reglas metodológicas. La delimitación clara de fronteras evita duplicación de responsabilidades —por ejemplo, separando la evaluación de riesgos de privacidad de la gestión de terceros o de la consolidación corporativa de la SoA— y facilita la evolución y prueba independiente de cada módulo.

## 3.11. Legislación peruana relacionada con la protección de datos personales

En el Perú, el tratamiento de datos personales está regulado por la **Ley N.º 29733**, Ley de Protección de Datos Personales, y su normativa reglamentaria vigente. La ley consagra principios rectores directamente aplicables a la evaluación de riesgos: legalidad, consentimiento (Art. 5), finalidad (Art. 6), proporcionalidad (Art. 7), calidad y conservación (Art. 8), seguridad (Art. 9), así como disposiciones sobre tratamiento de datos sensibles (Arts. 2 y 13), limitaciones al consentimiento (Art. 14), flujo transfronterizo (Arts. 11 y 15), medidas de seguridad (Art. 16), deber de confidencialidad (Art. 17), derechos de los titulares —información, acceso, rectificación, cancelación y oposición— (Arts. 18 a 22), tratamiento automatizado (Art. 23), obligaciones del titular del banco de datos (Art. 28) y del encargado del tratamiento (Art. 30). En el proyecto se utiliza una copia en Markdown de la Ley N.º 29733 únicamente como soporte técnico de riesgos, haciendo explícito que sus concordancias históricas al reglamento de 2013 no se invocan como normativa vigente y que el agente no emite dictámenes jurídicos.

---

# 4. DESCRIPCIÓN GENERAL DEL PROYECTO

El **Agente de Evaluación y Gestión de Riesgos de Privacidad (PIMS V3)** es una aplicación web y servicio API desarrollado para apoyar la identificación, valoración, documentación y seguimiento de riesgos de privacidad dentro de la simulación académica del PIMS de la UNSA. Su propósito no es sustituir al oficial de privacidad ni automatizar la toma de decisiones institucionales, sino ofrecer un flujo estructurado que convierta un escenario textual de tratamiento de datos en un borrador técnico trazable, respaldado en documentos almacenados en PostgreSQL y editable posteriormente como plan de tratamiento.

**Alcance operativo:** el agente recibe una descripción del escenario de tratamiento, valores enteros de probabilidad e impacto (1 a 5) asignados por el usuario, categorías opcionales de datos personales, rol de privacidad (`responsable`, `encargado`, `ambos` o `no_definido`) y modelo local opcional. A partir de estas entradas, calcula el puntaje y nivel determinista, recupera evidencia documental desde PostgreSQL (norma ISO/IEC 27701:2025, Ley N.º 29733, fuentes institucionales y los diez documentos del expediente PIMS UNSA), consulta la SoA vigente, invoca a Ollama para producir un análisis estructurado, valida todas las citas literales y coherencia interna, construye el reporte `PIMS-RIE-06 / 1.0`, persiste la evaluación y sus planes iniciales, y habilita la gestión posterior de responsables, plazos, actividades, verificación con evidencia y exportación en TXT, CSV, HTML e impresión PDF.

**Usuarios previstos:** equipo académico responsable del módulo de riesgos, analistas de privacidad simulados, revisores funcionales encargados de validar planes y actividades, y el componente externo `pims-orquestador` que consume la API del agente.

**Limitaciones explícitas:** el agente opera sobre escenarios ficticios y documentación simulada sin aprobación de la UNSA; la norma ISO/IEC 27701:2025 procede de OCR privado y requiere cotejo manual con el PDF oficial autorizado; las citas literales demuestran procedencia textual pero no validan automáticamente la pertinencia semántica o jurídica de una recomendación; y el despliegue predeterminado escucha únicamente en bucle local (`127.0.0.1`), requiriendo un proxy con autenticación global si se llegara a publicar en red.

**Delimitación de responsabilidades en el PIMS multiagente:**

| Responsabilidad | Corresponde a Agente de Riesgos PIMS V3 | Corresponde a otros agentes / revisión humana |
|---|---|---|
| Evaluación inicial de riesgos de privacidad (matriz 5×5) | Sí (cálculo determinista + análisis IA) | Validación y aprobación humana del propietario del riesgo |
| Recuperación documental y citas verificables (ISO/Ley/PIMS) | Sí (RAG híbrido y recuperación especializada) | Verificación jurídica y cotejo OCR con PDF oficial |
| Recomendación de controles y extracto SoA de riesgos (`PIMS-RIE-04`) | Sí (propuestas vinculadas a riesgos) | Consolidación corporativa de la SoA global (**SoA Studio**) |
| Planes de tratamiento, actividades y bitácora de cambios | Sí (seguimiento y control de concurrencia HTTP 409) | Asignación real de recursos, ejecución operativa y aceptación residual |
| Evaluación de proveedores / terceros (matriz 4×4) | No | Agente especializado de **Terceros** |
| Auditorías oficiales, gestión de brechas o certificación ISO | No | Agentes correspondientes y autoridades institucionales |

---

# 5. ARQUITECTURA DEL SISTEMA

## 5.1. Arquitectura general

El Agente PIMS V3 adopta una arquitectura modular monolítica autocontenida dentro del directorio `agente_riesgos_pims_v3/`, diseñada para ejecutarse de manera autónoma sobre Linux/Ubuntu sin depender de servicios en la nube ni de la disponibilidad simultánea de los otros siete agentes del PIMS. Todas las fuentes documentales se importan de manera explícita mediante herramientas de mantenimiento hacia PostgreSQL; durante las solicitudes HTTP, la aplicación nunca recurre a archivos locales como respaldo silencioso si la base de datos no está disponible.

```text
+---------------------------------------------------------------------------------+
|                         USUARIO / NAVEGADOR  o  PIMS-ORQUESTADOR                |
+---------------------------------------+-----------------------------------------+
                                        | HTTP (127.0.0.1:8180)
                                        v
+---------------------------------------------------------------------------------+
|                       APLICACIÓN WEB Y API REST (app.py - Flask)                |
|  - GET / (UI web)              - POST /api/evaluar        - GET /api/status     |
|  - @acceso_documental: /api/documentos, /api/fuente-rag, /api/fuente-iso, ley   |
|  - /api/experimento/evaluaciones, /planes/<id> (PUT 409), /reporte?formato=...  |
+---------------------------------------+-----------------------------------------+
                                        |
                                        v
+---------------------------------------------------------------------------------+
|                 SKILL DE EVALUACIÓN (skills/evaluacion_riesgo.py)               |
|  1. Validación de entradas (P, I in 1..5; desc <= 20 000 chars; rol válido)     |
|  2. Cálculo determinista Python: Puntaje = P x I; Nivel (Bajo/Medio/Alto/Crít.) |
|  3. Recuperación de contexto desde PostgreSQL (db/repositorio.py - rol limitado)|
+-----------+---------------------------+-----------------------------+-----------+
            |                           |                             |
            v                           v                             v
+-----------------------+   +-----------------------+   +-------------------------+
| Recuperación normativa|   | Recuperación RAG      |   | Consulta SoA vigente    |
| - documento_iso.py    |   | (recuperar_contexto)  |   | (PIMS-RIE-04 en PG)     |
|   (86 secciones ISO)  |   | - BM25 léxico         |   | - 78 controles y estado |
| - documento_ley.py    |   | - Similitud coseno    |   |   documental            |
|   (40 arts. Ley 29733)|   |   (embeddinggemma)    |   +------------+------------+
+-----------+-----------+   +-----------+-----------+                |
            |                           |                            |
            +-------------+-------------+----------------------------+
                          |
                          v
+---------------------------------------------------------------------------------+
|                   POSTGRESQL 14.24 (pims_riesgos_experimental)                  |
|  Socket Unix privado (datos/socket_demo:55440, listen_addresses='')             |
|  - Esquema pims_riesgos (RLS, solo SELECT app):                                 |
|      documentos (29) | fragmentos (2.428; 2.302 vectores) | versiones_doc (16)  |
|  - Esquema gestitel_experimental (INSERT/SELECT inmutable en evals/cambios):    |
|      evaluaciones (29) | tratamientos (85) | actividades (85) | cambios (6)     |
+---------------------------------------------------------------------------------+
                          | Contexto recuperado + JSON Schema dinámico
                          v
+---------------------------------------------------------------------------------+
|                 CLIENTE OLLAMA LOCAL (llm/ollama_client.py)                     |
|  - prompts/riesgo_prompt.py: enums por fuente (citas literales y hechos)        |
|  - POST http://127.0.0.1:11434/api/chat (qwen3.5:4b-q4_K_M, num_ctx=32768)      |
|  - Reintento único ante error de formato/citas; sin reintento en timeout        |
+---------------------------------------+-----------------------------------------+
                                        | JSON validado
                                        v
+---------------------------------------------------------------------------------+
|          VALIDACIÓN DOCUMENTAL, COHERENCIA Y REPORTES                           |
|  - evidencia_rag.py, documento_ley.py, _complementar() (ISO + SoA + indicadores)|
|  - revision_contenido.py (alertas de sobre-inferencia y coherencia)             |
|  - reporte.py + templates/reporte.html (PIMS-RIE-06 / 1.0: TXT, CSV, HTML/PDF)  |
|  - experimento.py (persistencia transaccional separada del análisis original)   |
+---------------------------------------------------------------------------------+
```

*Figura 1. Arquitectura implementada y flujo completo de ejecución del Agente PIMS V3.*

## 5.2. Aplicación Flask

El módulo `app.py` expone la interfaz web y los puntos de acceso HTTP, arrancado mediante `iniciar.sh` e `iniciar_local.py` (servidor Werkzeug multihilo ligado estrictamente a `127.0.0.1`, con búsqueda automática de puerto libre a partir de 8180 evitando puertos restringidos por Chromium). Incorpora un límite de tamaño de solicitud (`MAX_CONTENT_LENGTH = 1 MB`), control de caché `no-store` y versionado por huella SHA-256 de recursos estáticos. Las cuatro rutas de consulta de fuentes (`/api/documentos`, `/api/fuente-rag/<huella>/<fragmento>`, `/api/fuente-iso/<codigo>` y `/api/fuente-ley/<numero>`) están protegidas por el decorador `@acceso_documental` definido en `seguridad_documental.py`, el cual autoriza acceso local directo por bucle local sin cabeceras de proxy o exige cabecera `Authorization: Bearer <PIMS_DOCUMENTOS_TOKEN>` con comparación en tiempo constante y cabeceras `Cache-Control: no-store, private`, `X-Content-Type-Options: nosniff` y `Referrer-Policy: no-referrer`.

## 5.3. Módulo de evaluación de riesgos

El núcleo de evaluación reside en `skills/evaluacion_riesgo.py` y puede invocarse directamente desde Python sin levantar Flask. Ejecuta una secuencia determinista: valida entradas, genera un UUID único (`evaluacion_id`) y fecha UTC estable, fija puntaje y nivel mediante la matriz 5×5, consulta ISO, Ley N.º 29733, RAG y SoA desde PostgreSQL, invoca al cliente de Ollama, impone prioridad `alta` en escenarios Altos o Críticos sin perder la sugerencia original del modelo (`prioridad_ia`), ejecuta las validaciones de citas y coherencia, y genera `reporte_texto`. Si Ollama no está disponible, el módulo ofrece un respaldo estructurado por reglas explícitamente etiquetado (`modo: "reglas_locales"`, `reporte_ia_generado: false`); sin embargo, cuando el cliente solicita `exigir_ia: true` (como hace la interfaz web), `app.py` responde HTTP 503 para no disfrazar un respaldo básico como análisis de inteligencia artificial.

## 5.4. PostgreSQL

El acceso a base de datos se divide en dos capas estrictamente separadas: `db/repositorio.py`, que utiliza exclusivamente el rol limitado `pims_experimental_app` (`PIMS_DATABASE_URL`) y rechaza explícitamente llamadas con `admin=True` o bases distintas de `pims_riesgos_experimental`; y `db/admin.py` junto con `db/migrar.py`, reservados a operaciones explícitas de mantenimiento y migración documental mediante `PIMS_DATABASE_ADMIN_URL`. El esquema `pims_riesgos` cuenta con Seguridad a Nivel de Filas (RLS) y concede al rol de aplicación únicamente `SELECT`; el esquema `gestitel_experimental` permite `SELECT` e `INSERT` sobre `evaluaciones` y `cambios` (impidiendo borrar o alterar el análisis original o la bitácora), y `UPDATE` controlado sobre `tratamientos` con bloqueo optimista (`version`).

## 5.5. Recuperación RAG

El subsistema en `rag/documentos.py`, `rag/embeddings.py`, `rag/indexar.py` y `rag/recuperar_contexto.py` transforma PDFs (con soporte de caché OCR en `knowledge/.ocr_cache/`), archivos Markdown y documentos DOCX (mediante `knowledge/documento_pims.py`) en fragmentos trazables. Durante cada evaluación, `recuperar_contexto_rag()` ejecuta búsqueda híbrida sobre PostgreSQL combinando ranking léxico BM25 y similitud coseno contra vectores de 768 dimensiones, aplica filtrado por alcance documental (`filtrar_alcance_pims`) cuando el escenario menciona identificadores `TRA`, `RIE` o `ACT`, reserva criterios metodológicos (`PIMS-RIE-01`) y cláusula `6.1.3` de ISO, limita la redundancia mediante similitud Jaccard y garantiza diversidad de fuentes (máximo dos fragmentos por archivo).

## 5.6. Ollama

El cliente `llm/ollama_client.py` se comunica exclusivamente con una instancia local de Ollama validada mediante `config.py` (`localhost`, `127.0.0.1` o `::1`, prohibiendo modelos con sufijo `:cloud`, desactivando `trust_env` y redirecciones HTTP). Envía el contexto y un JSON Schema construido dinámicamente por `prompts/riesgo_prompt.py` en el parámetro `format`, con `temperature=0` (o `0.2` con `think=False` para la familia `qwen3`/`qwen3.5`, evitando consumir el presupuesto en razonamiento previo al JSON), `num_ctx=32768` y `num_predict=5120`. Si el modelo incumple el esquema o devuelve citas no literales, se ejecuta un único reintento de reparación conservando las fuentes; los *timeouts* no se repiten automáticamente.

## 5.7. Validación documental

Toda salida producida por el modelo atraviesa cuatro filtros deterministas en Python antes de conformar el resultado final: `validar_vinculos_documentales()` en el cliente Ollama, `_complementar()` en `skills/evaluacion_riesgo.py` (controles ISO contra catálogo 2025, rol, cita literal y decisión SoA, más verificación de indicadores observables), `validar_referencias()` en `knowledge/documento_ley.py` (citas literales legales con propagación de `sha256`), `validar_citas_rag()` en `knowledge/evidencia_rag.py` (longitud 20–240 caracteres, coincidencia literal con el fragmento recuperado y enlace `/api/fuente-rag/<sha256>/<fragmento>`), y `revisar_contenido()` en `skills/revision_contenido.py`, que genera alertas conservadoras cuando el modelo infiere carencias no declaradas en la evidencia o reutiliza aplicaciones genéricas entre riesgos distintos.

## 5.8. Generación de reportes

El módulo `skills/reporte.py` construye el informe estructurado `PIMS-RIE-06 / 1.0` a partir del JSON validado sin realizar una segunda llamada al LLM. `preparar_reporte()` organiza once secciones formales, cabecera configurable (`PIMS_INSTITUCION`, `PIMS_ETIQUETA_ENTORNO`), indicadores propuestos y referencias clasificadas por categoría (normativa, institucional e implementación PIMS). Sobre esta base y el estado persistido en `experimento.py`, el agente genera cuatro salidas: reporte original inmutable (`base`), reporte ampliado con plan vigente (`txt`), tabla tabular con neutralización contra inyección de fórmulas (`csv`) y vista de impresión A4 (`html` mediante `templates/reporte.html`) preparada para exportación PDF desde el navegador.

## 5.9. Interfaz web

La interfaz en `templates/index.html`, `static/css/style.css`, `static/css/experimento.css`, `static/js/app.js` y `static/js/experimento.js` se organiza en cuatro pestañas accesibles por teclado: **01 · Evaluación** (formulario de escenario, comprobación de Ollama, selector de modelo instalado y botón de cancelación vía `AbortController`), **02 · Resultados** (ficha del reporte, valoración usuario vs. IA, riesgos, controles ISO con estado SoA, artículos legales, citas RAG con enlaces de cotejo y alertas), **03 · Tratamiento de riesgos** (tabla buscable, diálogo modal de edición de plan con actividades, bitácora de cambios y bloqueo optimista HTTP 409) y **04 · Historial y comparación** (recuperación de evaluaciones guardadas, descargas TXT/CSV/Base y vista de impresión HTML/PDF). Todo el contenido dinámico se inserta mediante `textContent` para prevenir XSS.

## 5.10. Integración con el orquestador

El agente se integra mediante interfaz HTTP/JSON desacoplada sin dependencias de librerías del orquestador. `POST /api/evaluar` y `GET /api/status` mantienen su contrato estable y pueden ser consumidos por `pims-orquestador` configurando la URL local del servicio (`RIESGOS_URL=http://127.0.0.1:8180` o el puerto asignado). Además, el paquete `mantenimiento/metricas.py` ofrece instrumentación optativa basada en `ContextVar` que mide tiempos por etapa cuando se invoca explícitamente (`mantenimiento/medir_evaluacion.py`) sin alterar las respuestas de la API pública.

---

# 6. TECNOLOGÍAS UTILIZADAS

Todas las tecnologías detalladas a continuación han sido verificadas directamente en el repositorio `agente-riesgos-pims` (`requirements.txt`, `requirements-rag.txt`, `requirements-validacion.txt`, `.github/workflows/pruebas-v3.yml` y entorno local de ejecución). No se incluyen herramientas ni frameworks ajenos al proyecto.

| Tecnología | Versión verificada | Función en el proyecto | Justificación de elección |
|---|---|---|---|
| **Python** | 3.10.12 | Lenguaje principal del backend, cálculo determinista, RAG, validadores y pruebas | Ecosistema consolidado para procesamiento textual, pruebas unitarias (`unittest`) e integración con PostgreSQL y APIs HTTP |
| **Flask** | 3.1.2 | Servidor web, enrutamiento API REST y motor de plantillas Jinja2 | Microframework ligero, transparente y adecuado para exponer endpoints limpios sin sobrecarga innecesaria |
| **PostgreSQL** | 14.24 | Repositorio documental versionado, almacenamiento de vectores y persistencia de evaluaciones/planes | Garantiza integridad ACID, RLS, `jsonb`, `bytea`, restricciones `CHECK`/`UNIQUE` y permisos mínimos por rol; elimina la necesidad de una base vectorial paralela |
| **psycopg (binary)** | >=3.2, <4 | Controlador PostgreSQL moderno con soporte nativo de `jsonb` y transacciones | Consultas parametrizadas seguras contra inyección SQL y gestión limpia de transacciones con `rollback` |
| **pgAdmin 4** | 9.10 | Visor web local de inspección de esquemas, tablas y consultas SQL (`http://127.0.0.1:5050`) | Permite auditar visualmente el corpus y el historial sin alterar el código de Flask; se ejecuta en un entorno virtual aislado (`datos/pgadmin/venv`) |
| **Ollama** | Servicio local (`127.0.0.1:11434`) | Motor de ejecución local de modelos de lenguaje y generación de embeddings | Preserva la privacidad de los escenarios y de la norma ISO privada al evitar APIs externas de terceros |
| **qwen3.5:4b-q4_K_M** | 4.2B parámetros, cuantización Q4_K_M | Modelo de lenguaje local para análisis contextual estructurado en JSON | Ofrece soporte nativo de salidas estructuradas, contexto amplio (`32.768` tokens configurados) y viabilidad de ejecución en equipo local |
| **embeddinggemma** | 307.58M parámetros, 768 dimensiones | Modelo local de embeddings para recuperación semántica RAG | Produce representaciones vectoriales compactas con prefijos diferenciados para consulta y documento, compatible con ejecución local en Ollama |
| **PyMuPDF (`pymupdf`)** | >=1.24, <2 | Extracción de texto página por página desde PDFs institucionales | Alto rendimiento en extracción ordenada y compatibilidad con el caché OCR de documentos escaneados |
| **python-dotenv / requests** | `>=1,<2` / `>=2.32.4,<3` | Carga controlada de `.env` local y cliente HTTP seguro hacia Ollama | Permiten aislar credenciales fuera de Git y controlar *timeouts*, redirecciones y proxies |
| **HTML5 / CSS3 / JavaScript** | Estándar web nativo | Interfaz de usuario de cuatro pestañas y plantilla imprimible A4 (`reporte.html`) | Evita dependencias de compilación frontend y facilita accesibilidad, prevención XSS y salida PDF nativa del navegador |
| **Git / GitHub / GitHub Actions** | Workflow `pruebas-v3.yml` (Python 3.10) | Control de versiones, revisión por Pull Requests e integración continua | Trazabilidad de cambios por rama y ejecución automatizada de sintaxis y pruebas unitarias deterministas sin servicios externos |
| **python-docx / Playwright** *(opcionales)* | 1.2.0 / 1.65.2 (`requirements-validacion.txt`) | Utilidades opcionales de mantenimiento de DOCX y verificación visual/PDF en Chromium | Separadas de las dependencias de ejecución normal para mantener ligero el despliegue operativo del agente |

---

# 7. CREACIÓN Y ADAPTACIÓN DE DOCUMENTOS PIMS

La construcción y adaptación del paquete documental del módulo de riesgos constituye uno de los aportes centrales de esta entrega. En lugar de limitarse a depositar documentos estáticos en una carpeta, el proyecto concibió el expediente como una estructura coherente de diez documentos originales en formato editable (`.docx`), codificados bajo el esquema `PIMS-RIE-XX`, diseñados para ser leídos directamente por el agente, versionados en PostgreSQL y citados con trazabilidad verificable durante las evaluaciones.

## 7.1. Proceso metodológico de elaboración y adaptación

El desarrollo de los diez documentos siguió nueve etapas ordenadas:

1. **Identificación de formatos necesarios:** se definieron los artefactos documentales mínimos exigidos para sostener un ciclo completo de gestión de riesgos de privacidad: alcance (`07`), inventario de activos (`05A`), registro de tratamientos (`05B`), evaluación preliminar de impacto (`21`), metodología (`01`), matriz de riesgos (`02`), plan de tratamiento (`03`), cuadro de tratamiento y riesgo residual (`03A`), Declaración de Aplicabilidad (`04`) y estructura del informe (`06`).
2. **Revisión de referencias asociadas a ISO/IEC 27001:2013:** como se documenta en `PIMS-RIE-01` §7, las referencias legadas de ISO/IEC 27001:2013 empleaban una escala de 0 a 2 con agregación aditiva. *Constancia de verificabilidad:* las plantillas originales licenciadas de terceros no se encuentran en el repositorio (se excluyen deliberadamente mediante `.gitignore` para respetar derechos de autor); por tanto, no se afirma una comparación archivo-a-archivo verificable en Git, sino la creación desde cero de formatos propios que superan el enfoque heredado.
3. **Adecuación al enfoque ISO/IEC 27701:2025:** se reorientó cada formato desde la seguridad centrada en activos hacia la privacidad centrada en tratamientos de datos personales y daño a los titulares (cláusulas 4.3, 6.1.2, 6.1.3, 8.2 y 8.3), incorporando explícitamente la diferenciación de roles (responsable y encargado) y el universo de 78 controles del Anexo A y orientaciones del Anexo B.
4. **Elaboración de formatos propios:** los diez documentos se redactaron con tablas de metadatos controlados (`Código`, `Versión`, `Fecha`, `Responsable`/`Elaboración`, `Aprobación`, `Clasificación` y `Referencias`), historial de cambios y advertencias explícitas de simulación académica.
5. **Llenado con información simulada:** se completaron los campos operativos utilizando tres tratamientos hipotéticos representativos de la UNSA (`TRA-001` matrícula, `TRA-002` bienestar universitario y `TRA-003` biblioteca), sin emplear datos personales reales ni atribuir decisiones oficiales a la universidad.
6. **Uso de inteligencia artificial como apoyo:** la inteligencia artificial apoyó la redacción inicial, la verificación de consistencia de resúmenes de controles frente al Anexo B y la generación de pruebas de coherencia; todas las decisiones de aplicabilidad, exclusiones y límites de evidencia fueron revisadas y acotadas bajo criterio humano, rechazando declaraciones no sustentadas.
7. **Revisión de coherencia y auditoría documental:** durante las fases de consolidación y auditoría independiente se corrigieron discrepancias concretas entre documentos: se armonizaron las bandas de `PIMS-RIE-01`, `02`, `03A` y `06` con el motor V3 (`1–5 Bajo`, `6–11 Medio`, `12–19 Alto`, `20–25 Crítico`), se corrigió el cálculo residual de `RIE-002` (`2×5=10 Medio`), se incorporaron en `PIMS-RIE-02` los controles propuestos faltantes (`A.3.25` para `RIE-001` y `A.1.2.6` para `RIE-002`), se corrigieron en `PIMS-RIE-04` los encabezados de secciones (`4.1`, `4.2`, `4.3`) y el resumen del control `A.3.16`, se reubicó `Revisión y firmas` al cierre de `PIMS-RIE-06` (después de la sección 8) y se retiraron los textos auxiliares no documentales de la carpeta `pims_unsa/`.
8. **Control de versiones:** únicamente los documentos que sufrieron modificaciones sustantivas incrementaron su revisión (`PIMS-RIE-01` a `0.3`, `PIMS-RIE-02` a `0.3`, `PIMS-RIE-04` a `0.4` y `PIMS-RIE-06` a `0.4`), conservando respaldos locales de versiones previas en `datos/documentos_antes/` y archivado automático en PostgreSQL.
9. **Incorporación a PostgreSQL:** mediante `python -m db.migrar` y `python -m rag.indexar`, los diez DOCX fueron procesados sin conversión previa a PDF, conservando tablas, localizadores XML, metadatos estructurados, huellas SHA-256 y 254 fragmentos vectorizados.

## 7.2. Descripción detallada de los diez documentos PIMS

### PIMS-RIE-01 — Metodología de evaluación y tratamiento de riesgos de privacidad (`v0.3`)
- **Objetivo:** establecer un método reproducible para identificar, valorar, priorizar, tratar y revisar riesgos de privacidad en los tratamientos simulados `TRA-001` a `TRA-003`.
- **Contenido principal:** proceso en 8 pasos, escalas descriptivas de probabilidad e impacto (1–5), fórmula `P × I` (1–25), bandas académicas (`1–5 Bajo`, `6–11 Medio`, `12–19 Alto`, `20–25 Crítico`), alternativas de tratamiento, regla que distingue residual previsto de residual verificado y justificación del reemplazo de la escala legada 0–2 (§7).
- **Relación normativa:** ISO/IEC 27701:2025 cláusulas `6.1.2`, `6.1.3`, `8.2` y `8.3`.
- **Papel dentro del agente:** `rag/recuperar_contexto.py` reserva automáticamente su sección 4 (criterios y bandas) en cada evaluación para que Ollama fundamente prioridades sin inventar umbrales.
- **Vinculación:** constituye el marco metodológico que rige a `PIMS-RIE-02`, `03`, `03A`, `04` y `06`, y consume el contexto de `07`, `05A`, `05B` y `21`.

### PIMS-RIE-02 — Matriz de evaluación de riesgos (`v0.3`)
- **Objetivo:** documentar los tres escenarios hipotéticos de riesgo (`RIE-001`, `RIE-002` y `RIE-003`), sus consecuencias sobre los titulares, su valoración inherente y sus controles propuestos.
- **Contenido principal:** tabla matriz que relaciona `RIE-001` (`TRA-001`, `ACT-001`, `3×4=12 Alto`, controles `A.3.8; A.3.9; A.3.25`), `RIE-002` (`TRA-002`, `ACT-002`, `3×5=15 Alto`, controles `A.3.5; A.3.9; A.1.2.6`) y `RIE-003` (`TRA-003`, `ACT-003`, `3×3=9 Medio`, controles `A.1.4.8; A.1.4.9`), junto con propietarios simulados, calidad de evidencia y vinculación explícita con `ACC-001` a `ACC-005` y `PIMS-RIE-04`.
- **Relación normativa:** ISO/IEC 27701:2025 cláusulas `6.1.2` y `8.2`.
- **Papel dentro del agente:** sus filas sirven tanto para recuperación RAG como para el filtro `filtrar_alcance_pims()`, que extrae directamente las relaciones reales `RIE | TRA | ACT` de la matriz para impedir que una consulta sobre un tratamiento mezcle filas de otros casos.
- **Vinculación:** recibe tratamientos y activos de `05A`/`05B` y alimenta directamente al plan `03`, al cuadro residual `03A`, a la SoA `04` y al informe `06`.

### PIMS-RIE-03 — Plan de tratamiento y seguimiento de riesgos (`v0.1`)
- **Objetivo:** programar las acciones propuestas (`ACC-001` a `ACC-005`) para tratar los riesgos identificados, definiendo responsables simulados, plazos relativos, evidencias de finalización e indicadores de seguimiento.
- **Contenido principal:** tabla de cinco acciones (`ACC-001` revisión de perfiles, `ACC-002` registro y revisión de accesos, `ACC-003` clasificación y restricción de bienestar, `ACC-004` decisión EIPD, `ACC-005` política y ensayo de retención/eliminación), recursos y formación prevista, estado `PENDIENTE` de aprobaciones e indicadores con valores iniciales `NO MEDIDOS`.
- **Relación normativa:** ISO/IEC 27701:2025 cláusulas `6.1.3 f)–g)` y `8.3`.
- **Papel dentro del agente:** proporciona referencia documental de acciones concretas y criterios de evidencia cuando el escenario se relaciona con `TRA-001/002/003` o con controles de acceso, clasificación, EIPD o retención.
- **Vinculación:** deriva de `PIMS-RIE-02`, se proyecta en `PIMS-RIE-03A` y se enlaza por código `ACC-xxx` con `PIMS-RIE-04`.

### PIMS-RIE-03A — Cuadro de tratamiento y evaluación residual (`v0.2`)
- **Objetivo:** relacionar las acciones planeadas con proyecciones hipotéticas de riesgo residual posterior a la implantación, separando explícitamente la hipótesis del resultado verificado.
- **Contenido principal:** tabla comparativa de riesgo inicial vs. residual propuesto (`RIE-001`: `12 Alto → 2×4=8 Medio`; `RIE-002`: `15 Alto → 2×5=10 Medio`, no aceptado / revisar opciones; `RIE-003`: `9 Medio → 2×3=6 Medio`) y criterios estrictos de cierre (evidencia operativa, fecha, verificador y decisión del propietario).
- **Relación normativa:** ISO/IEC 27701:2025 cláusulas `6.1.3` y `8.3`.
- **Papel dentro del agente:** respalda el principio implementado en `experimento.py` y `skills/reporte.py` de no asumir reducción residual automática antes de verificar la medida.
- **Vinculación:** anexa `PIMS-RIE-03` y aporta los criterios de cierre reflejados en `PIMS-RIE-01` y `06`.

### PIMS-RIE-04 — Declaración de Aplicabilidad (`v0.4`)
- **Objetivo:** documentar la revisión sistemática de los 78 controles de referencia de ISO/IEC 27701:2025 frente al alcance simulado y los riesgos registrados.
- **Contenido principal:** tres tablas organizadas en secciones `4.1 Revisión A.1` (31 controles), `4.2 Revisión A.2` (18 controles) y `4.3 Revisión A.3` (29 controles), con diez columnas por control (código, nombre resumido propio, aplicabilidad, justificación, riesgos, implementación, evidencia, acciones, observaciones y localizador de fuente ISO OCR con SHA-256). Registra 11 inclusiones propuestas, 49 decisiones pendientes y 18 casos pendientes de rol encargado, además de advertencias OCR explícitas.
- **Relación normativa:** ISO/IEC 27701:2025 cláusula `6.1.3`, tablas `A.1/A.2/A.3` y guías del Anexo B.
- **Papel dentro del agente:** `knowledge/documento_pims.py` extrae sus 78 registros como arreglo estructurado `controles_soa` en PostgreSQL; durante cada evaluación, `db/repositorio.py:leer_soa()` inyecta la decisión SoA real de los controles candidatos en el contexto de Ollama y enriquece las tablas de resultados y reportes.
- **Vinculación:** integra todos los riesgos `RIE-001/002/003`, acciones `ACC-001..005` y decisiones de `PIMS-RIE-02`, `03`, `05A`, `05B`, `07` y `21`.

### PIMS-RIE-05A — Inventario de activos de información y flujos (`v0.1`)
- **Objetivo:** identificar los activos informacionales hipotéticos y sus flujos de tratamiento vinculados a `TRA-001` a `TRA-003`.
- **Contenido principal:** inventario de `ACT-001` (Registro académico), `ACT-002` (Expediente de bienestar) y `ACT-003` (Registro de préstamos), clasificación preliminar (destacando posibles datos sensibles en `TRA-002`) y responsables simulados.
- **Relación normativa:** ISO/IEC 27701:2025 `6.1.2`, `A.3.5` y `A.3.7`.
- **Papel dentro del agente:** aporta contexto sobre activos y flujos esperados cuando el RAG recupera evidencia para escenarios de matrícula, bienestar o biblioteca.
- **Vinculación:** enlaza uno a uno con `PIMS-RIE-05B` (`TRA`) y `PIMS-RIE-02` (`RIE`).

### PIMS-RIE-05B — Registro de tratamientos de datos personales (`v0.1`)
- **Objetivo:** mantener el inventario ilustrativo de tratamientos de datos personales en alcance, identificando finalidades simuladas, categorías de titulares/datos, rol supuesto y campos exigibles antes de un uso real.
- **Contenido principal:** tabla de `TRA-001`, `TRA-002` y `TRA-003` con rol `Responsable (por confirmar)`, plazos y destinatarios declarados como pendientes de determinación legal, y listado de campos obligatorios faltantes (base jurídica, transferencias, sistemas y evidencias).
- **Relación normativa:** ISO/IEC 27701:2025 `4.1`, `4.3`, `A.1.2.9` / `A.2.2.7`.
- **Papel dentro del agente:** fundamenta las advertencias sobre rol por confirmar, ausencia de base jurídica documentada y datos faltantes que el agente traslada a `datos_faltantes` y a la sección 3 del reporte.
- **Vinculación:** núcleo referencial de `TRA-001..003` para todo el expediente (`01`, `02`, `04`, `05A`, `07`, `21`).

### PIMS-RIE-06 — Informe de evaluación y tratamiento de riesgos (`v0.4`)
- **Objetivo:** presentar la consolidación documental de la demostración académica y definir el contrato estructural de 26 campos para los reportes dinámicos generados por el agente.
- **Contenido principal:** resumen de resultados (`RIE-001` a `RIE-003` con acciones explícitas `ACC-001; ACC-002`, `ACC-003; ACC-004` y `ACC-005`), interpretación, estado de evidencia, anexos actualizados, tabla normativa propia de 26 campos del reporte dinámico (`PIMS-RIE-06 / 1.0`) y cierre de `Revisión y firmas`.
- **Relación normativa:** ISO/IEC 27701:2025 cláusulas `6.1.2`, `6.1.3`, `8.2` y `8.3`.
- **Papel dentro del agente:** actúa como especificación directa implementada por `skills/reporte.py` y `templates/reporte.html` para estructurar los informes exportables.
- **Vinculación:** sintetiza el conjunto del paquete (`01`, `02`, `03`, `03A`, `04`, `05A`, `05B`, `07`, `21`).

### PIMS-RIE-07 — Alcance propuesto del PIMS simulado (`v0.1`)
- **Objetivo:** delimitar formalmente qué procesos universitarios entran en el ejercicio académico y qué actividades quedan excluidas.
- **Contenido principal:** inclusión de matrícula (`TRA-001`), bienestar (`TRA-002`) y biblioteca (`TRA-003`); exclusión explícita de cambios reales en sistemas, datos personales auténticos, auditorías oficiales y certificación; aclaración normativa de que las exclusiones del ejercicio no equivalen a exclusiones de controles en la SoA; y partes interesadas hipotéticas.
- **Relación normativa:** ISO/IEC 27701:2025 cláusula `4.3` (en relación con `4.1`, `4.2` y `4.4`).
- **Papel dentro del agente:** fundamenta los límites de alcance incluidos en la sección 2 de los reportes generados para evitar extrapolaciones indebidas a toda la universidad.
- **Vinculación:** delimita el universo sobre el que operan `01`, `04`, `05A`, `05B` y `21`.

### PIMS-RIE-21 — Evaluación preliminar de necesidad e impacto en privacidad (`v0.1`)
- **Objetivo:** registrar el cribado inicial sobre la procedencia de realizar una Evaluación de Impacto en la Privacidad (EIPD) para los tres tratamientos simulados.
- **Contenido principal:** tabla preliminar para `TRA-001` (analizar necesidad), `TRA-002` (**priorizar evaluación detallada** si se confirman datos socioeconómicos o de salud) y `TRA-003` (analizar proporcionalidad y plazos), junto con la información faltante requerida antes de puntuar o dictaminar.
- **Relación normativa:** ISO/IEC 27701:2025 `A.1.2.6` (vínculo con `6.1.2` y `8.2`).
- **Papel dentro del agente:** orienta las recomendaciones relacionadas con EIPD y se vincula directamente con `ACC-004` y el control `A.1.2.6` en `PIMS-RIE-02` y `PIMS-RIE-04`.
- **Vinculación:** conecta `TRA-002` / `RIE-002` con `PIMS-RIE-02`, `03` (`ACC-004`) y `04` (`A.1.2.6`).

## 7.3. Tabla resumen de los diez documentos PIMS vigentes

| Código | Documento | Versión vigente | Fecha | Frag. / Vectores | SHA-256 (prefijo 12) | Relación ISO/IEC 27701:2025 | Función principal en el agente |
|---|---|---|---:|---:|---|---|---|
| `PIMS-RIE-01` | Metodología de riesgos | `0.3` | 29/11/2026 | 22 / 22 | `5edb6fb75407` | 6.1.2, 6.1.3, 8.2, 8.3 | Criterios y bandas fijados en RAG |
| `PIMS-RIE-02` | Matriz de evaluación de riesgos | `0.3` | 29/11/2026 | 14 / 14 | `bace534fcdcb` | 6.1.2, 8.2 | Riesgos base y mapa `RIE/TRA/ACT` |
| `PIMS-RIE-03` | Plan de tratamiento de riesgos | `0.1` | 23/11/2026 | 16 / 16 | `e8de9d36ddc0` | 6.1.3 f)–g), 8.3 | Acciones `ACC-001..005` e indicadores |
| `PIMS-RIE-03A` | Cuadro de tratamiento y residual | `0.2` | 23/11/2026 | 10 / 10 | `a64b49bb00ab` | 6.1.3, 8.3 | Residuales previstos vs. cierre verificado |
| `PIMS-RIE-04` | Declaración de Aplicabilidad | `0.4` | 29/11/2026 | 95 / 95 | `de96b55e63e2` | 6.1.3, Anexos A y B | Catálogo estructurado de 78 controles |
| `PIMS-RIE-05A` | Inventario de activos y flujos | `0.1` | 23/11/2026 | 12 / 12 | `283d543cd9e3` | 6.1.2, A.3.5, A.3.7 | Activos `ACT-001..003` y clasificación |
| `PIMS-RIE-05B` | Registro de tratamientos | `0.1` | 23/11/2026 | 12 / 12 | `7710a1b07dfd` | 4.1, 4.3, A.1.2.9/A.2.2.7 | Tratamientos `TRA-001..003` y roles |
| `PIMS-RIE-06` | Informe de evaluación y tratamiento | `0.4` | 29/11/2026 | 49 / 49 | `9c7e40cb7cb2` | 6.1.2, 6.1.3, 8.2, 8.3 | Contrato de 26 campos del reporte |
| `PIMS-RIE-07` | Alcance del PIMS | `0.1` | 23/11/2026 | 12 / 12 | `4ea996f02155` | 4.3 (4.1, 4.2, 4.4) | Límites del ejercicio académico |
| `PIMS-RIE-21` | Necesidad de impacto (EIPD) | `0.1` | 23/11/2026 | 12 / 12 | `8109f1196772` | A.1.2.6, 6.1.2, 8.2 | Cribado preliminar de EIPD |
| **Total** | **10 documentos DOCX** | — | — | **254 / 254** | — | — | **100 % indexados y recuperables** |

---

# 8. IMPLEMENTACIÓN SIMULADA DEL PIMS EN LA UNSA

Para dotar de realismo técnico a la evaluación sin exponer información personal auténtica ni comprometer sistemas productivos, se definió una **implementación académica simulada** contextualizada en tres procesos representativos de la Universidad Nacional de San Agustín de Arequipa (UNSA). Todos los casos, responsables propuestos, fechas relativas, estados y volúmenes son supuestos académicos claramente marcados como `SIMULADO`.

La cadena de trazabilidad del expediente vincula cada tratamiento con su activo, escenario de riesgo, controles propuestos, acciones planificadas y criterios de evidencia:

| Tratamiento (`05B`) | Activo (`05A`) | Escenario de riesgo (`02`) | Valoración inherente | Controles propuestos (`02` y `04`) | Acciones (`03`) | Residual previsto (`03A`) | Evidencia requerida para cierre |
|---|---|---|---|---|---|---|---|
| **`TRA-001`** Gestión de matrícula y expediente académico | **`ACT-001`** Registro académico | **`RIE-001`** Acceso a expedientes por permisos excesivos | `3 × 4 = 12` (**Alto**) | `A.3.8`, `A.3.9`, `A.3.25` (+ transversales `A.1.2.2`, `A.1.2.3`, `A.1.2.9`, `A.3.3`) | **`ACC-001`** (revisión de perfiles, 4 sem.) y **`ACC-002`** (registro y revisión de accesos, 6 sem.) | `2 × 4 = 8` (**Medio**, pendiente de verificar y aceptar) | Matriz de roles aprobada, revisión de permisos, logs de prueba y acta de revisión |
| **`TRA-002`** Evaluación de apoyos y bienestar universitario | **`ACT-002`** Expediente de bienestar (posibles datos sensibles/salud) | **`RIE-002`** Acceso injustificado a datos socioeconómicos o de salud | `3 × 5 = 15` (**Alto**) | `A.3.5`, `A.3.9`, `A.1.2.6` (+ transversales) | **`ACC-003`** (clasificación y restricción por rol, 4 sem.) y **`ACC-004`** (decisión EIPD, 3 sem.) | `2 × 5 = 10` (**Medio**, no aceptado; revisar opciones) | Lista de permisos, evidencia de control de acceso e informe EIPD o decisión fundada |
| **`TRA-003`** Préstamo y circulación bibliotecaria | **`ACT-003`** Registro de préstamos | **`RIE-003`** Conservación prolongada del historial de préstamos | `3 × 3 = 9` (**Medio**) | `A.1.4.8`, `A.1.4.9` (+ transversales) | **`ACC-005`** (definir y validar retención y eliminación, 8 sem.) | `2 × 3 = 6` (**Medio**, pendiente de verificar y aceptar) | Política de retención y ensayo de eliminación verificable |

**Decisiones metodológicas de la simulación:** (a) el rol de la universidad en los tres procesos se modela como `Responsable (por confirmar)`, sin asumir operaciones como encargado; (b) los plazos se expresan en semanas relativas desde una eventual autorización institucional inexistente; (c) los documentos institucionales públicos/de referencia incorporados en el corpus (`estatuto_unsa.pdf`, `mapa_procesos_unsa.pdf`, `MOF-2005-TOMO-I/II.pdf`, `RCU-0306-2022-ROF-Organigrama-1.pdf`, `RCU-0103-2026-1.pdf`, `plan_tratamiento_riesgos.pdf` y `politica_privacidad_unsa.md`) aportan contexto organizativo, pero su inclusión en PostgreSQL no acredita vigencia jurídica ni autorización oficial del proyecto.

---

# 9. IMPLEMENTACIÓN DE POSTGRESQL Y GESTIÓN DOCUMENTAL

PostgreSQL 14.24 actúa como única fuente de verdad persistente del Agente PIMS V3. La instancia opera sobre un clúster privado dedicado (`agente_riesgos_pims_v3/datos/postgres_demo`), comunicado exclusivamente por socket Unix (`datos/socket_demo`, puerto lógico `55440`, `listen_addresses=''`), evitando exponer la base de datos por TCP. La base de datos conserva el nombre histórico `pims_riesgos_experimental` para preservar la compatibilidad con el historial acumulado.

## 9.1. Esquemas, tablas y seguridad en base de datos

La arquitectura de datos separa la custodia documental inmutable para la aplicación (`pims_riesgos`) de la gestión operativa de evaluaciones y seguimiento (`gestitel_experimental`):

| Esquema | Tabla | Propósito | Restricciones e integridad clave | Privilegios rol app (`pims_experimental_app`) |
|---|---|---|---|---|
| `pims_riesgos` *(RLS activo)* | `documentos` | Documentos vigentes (texto extraído, bytes `original`, `sha256` y `metadatos` JSONB) | `UNIQUE(clave)`, `CHECK(length(sha256)=64)`, índice único parcial `documentos_codigo_pims` sobre `metadatos->>'codigo_documental'` | Solo `SELECT` |
| `pims_riesgos` *(RLS activo)* | `fragmentos` | Unidades consultables (`tipo` en `iso`, `ley`, `rag`), `datos` JSONB, `embedding` (`double precision[]`) y `modelo_embedding` | `FK documento_id ON DELETE CASCADE`, `UNIQUE(documento_id, tipo, codigo)`, índice `fragmentos_tipo` | Solo `SELECT` |
| `pims_riesgos` *(RLS activo)* | `versiones_documentales` | Archivo histórico inmutable de versiones sustituidas (original, metadatos y fragmentos JSONB) | `PRIMARY KEY(clave, sha256)` | Solo `SELECT` |
| `gestitel_experimental` | `evaluaciones` | Resultado JSON íntegro y `reporte_base` original inmutable por UUID | `PRIMARY KEY(id uuid)` | `SELECT`, `INSERT` (sin `UPDATE`/`DELETE`) |
| `gestitel_experimental` | `tratamientos` | Planes editables por riesgo (`R-01`, `R-02`...), responsables, plazos, estado, verificación, residual y `version` | `FK evaluacion_id`, `UNIQUE(evaluacion_id, codigo)`, `CHECK` de estados, fechas coherentes y par residual 1–5 | `SELECT`, `INSERT`, `UPDATE` |
| `gestitel_experimental` | `actividades` | Tareas concretas de cada plan con orden, responsable, plazo y estado booleano | `FK tratamiento_id`, índice `actividades_tratamiento_id_idx` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` |
| `gestitel_experimental` | `cambios` | Bitácora auditable (`antes` y `despues` JSONB) creada en cada actualización de plan | `FK tratamiento_id` | `SELECT`, `INSERT` (sin `UPDATE`/`DELETE`) |

## 9.2. Ingesta de DOCX y trazabilidad criptográfica

Los diez DOCX se importan directamente sin conversión mediante `knowledge/documento_pims.py` y `db/migrar.py`. El lector analiza `word/document.xml` extrayendo párrafos y tablas con sus cabeceras repetidas por fila, valida que el `Código` interno coincida con el prefijo del archivo (`PIMS-RIE-XX`), calcula el `SHA-256` sobre los bytes originales y asigna un **localizador XML** (por ejemplo `cuerpo/11/tabla/3/fila/2/parte/1`) que identifica de forma determinista el párrafo o fila origen. Cuando un documento se actualiza y se ejecuta `db.migrar --solo <codigo>`, PostgreSQL archiva automáticamente la versión sustituida (incluidos sus bytes y fragmentos) en `versiones_documentales` antes de actualizar `documentos`, preserva los embeddings de fragmentos sin cambios y marca `embedding = NULL` únicamente en los fragmentos cuyo contenido varió para su reindexación selectiva con `rag.indexar`. De este modo, los enlaces históricos `/api/fuente-rag/<sha256>/<fragmento>` y `/api/fuente-iso/<codigo>?sha256=<huella>` continúan resolviendo tanto fuentes vigentes como archivadas.

## 9.3. Cifras finales verificadas del repositorio

La verificación directa en transacción de solo lectura realizada el 29 de noviembre de 2026 (`docs/entrega_final/VERIFICACION_FINAL_PGADMIN.md` y auditoría de consolidación) confirmó las siguientes cifras exactas:

| Indicador de PostgreSQL | Valor verificado | Detalle técnico |
|---|---:|---|
| Documentos vigentes (`pims_riesgos.documentos`) | **29** | 3 normativa (`ISO_IEC_27701_2025.md`, `Ley-29733.md`, `ley_29733.md`), 8 institucionales, 10 DOCX PIMS y 8 documentos de proyecto (0 fragmentos RAG) |
| Fragmentos totales (`pims_riesgos.fragmentos`) | **2.428** | **2.302** de tipo `rag` + **86** de tipo `iso` + **40** de tipo `ley` |
| Embeddings almacenados (`embeddinggemma`, 768 dims) | **2.302** | **100 % de los fragmentos `rag`** (0 pendientes); 1.877 institucionales, 171 normativos (120 ISO + 51 Ley RAG) y 254 PIMS |
| Fragmentos sin vector (recuperación especializada) | **126** | **86 secciones ISO** (`4.3`, `6.1.2`, `6.1.3`, `8.2`, `8.3`, tablas `A.1–A.3`, 78 guías `B`) + **40 artículos Ley N.º 29733**. No son fallos de indexación: se consultan por código/artículo |
| Versiones documentales archivadas | **16** | Historial completo de revisiones previas de `PIMS-RIE-01`, `02`, `03A`, `04` y `06` |
| Integridad SHA-256 (`sha256 = encode(sha256(original),'hex')`) | **29/29** | 0 discrepancias entre bytes originales y huellas registradas; 0 relaciones huérfanas |
| Evaluaciones / Tratamientos / Actividades / Cambios | **29 / 85 / 85 / 6** | 1 evaluación de demostración + 28 generadas con Ollama; 100 % conservadas tras la consolidación |

*Nota sobre duplicación heredada:* `Ley-29733.md` y `knowledge/documentos/ley_29733.md` comparten huella SHA-256 (`491b1e2b...`) porque sostienen simultáneamente los 40 artículos de recuperación legal especializada (`tipo='ley'`) y los 51 fragmentos de búsqueda semántica (`tipo='rag'`); se conserva deliberadamente para no romper enlaces históricos.

## 9.4. Visualización e inspección mediante pgAdmin 4

Para facilitar la auditoría visual y la sustentación académica se configuró **pgAdmin 4 versión 9.10** en un entorno virtual independiente (`datos/pgadmin/venv`), invocado con `.venv/bin/python scripts/visualizar_bd.py` exclusivamente sobre `http://127.0.0.1:5050` (`SERVER_MODE=False`, sin exposición a red). La conexión utiliza el mismo socket Unix y el rol `pims_experimental_app` sin modificar `.env`. En el panel izquierdo (`PIMS UNSA → PIMS V3 — PostgreSQL → Databases → pims_riesgos_experimental → Schemas`) pueden inspeccionarse las siete tablas de ambos esquemas y ejecutarse las once consultas verificadas de solo lectura documentadas en `docs/entrega_final/CONSULTAS_PGADMIN.md`.

- **[INSERTAR CAPTURA: Explorador de objetos de pgAdmin 4 mostrando los esquemas `pims_riesgos` y `gestitel_experimental` con sus siete tablas.]**
- **[INSERTAR CAPTURA: Resultado en Query Tool de pgAdmin 4 de los diez documentos PIMS (`codigo`, `version`, `sha256`) y de la cobertura de embeddings (2.302/2.302 RAG).]**

---

# 10. FUNCIONAMIENTO DEL SISTEMA RAG

El sistema de Recuperación Aumentada por Generación (RAG) constituye el mecanismo técnico mediante el cual los documentos del PIMS, la normativa y el contexto institucional dejan de ser archivos aislados y fundamentan de forma verificable cada evaluación.

## 10.1. Preparación de documentos

El módulo `db/migrar.py` opera sobre una lista cerrada de rutas dentro del propio repositorio, rechazando enlaces simbólicos y rutas externas. Separa explícitamente las fuentes por categoría: `normativa` (`ISO_IEC_27701_2025.md` y `Ley-29733.md`), `institucional` (ocho documentos UNSA en `knowledge/documentos/`) y `proyecto` (los diez DOCX de `knowledge/documentos/pims_unsa/`). Los archivos auxiliares no evidenciales quedan excluidos de la ingesta.

## 10.2. Extracción de contenido

Cada formato utiliza un extractor especializado: los DOCX se procesan con `knowledge/documento_pims.py` preservando encabezados de sección (`1.`, `4.1`, `4.2`, `4.3`...), filas de tabla con su fila de cabecera y metadatos estructurados; los PDFs se extraen página por página con `PyMuPDF`, recurriendo al caché OCR verificado (`knowledge/.ocr_cache/*.json`) para páginas escaneadas (`MOF-2005-TOMO-I/II`, `RCU-0103-2026-1`, `RCU-0306-2022-ROF-Organigrama-1`); y los Markdown preservan sus encabezados de sección o artículo. En paralelo, `knowledge/documento_iso.py` extrae las 86 secciones normativas de `ISO_IEC_27701_2025.md` (anotando la corrección derivada `B.14.4 → B.1.4.4` sin alterar el archivo original) y `knowledge/documento_ley.py` extrae los 40 artículos de la Ley N.º 29733 omitiendo concordancias históricas de 2013.

## 10.3. Fragmentación

La función `dividir()` de `rag/documentos.py` segmenta textos largos con un tamaño máximo de 1.400 caracteres y paso de 1.150 caracteres (solapamiento de 250 caracteres), cortando en finales de oración o palabra para no truncar términos ni crear colas residuales menores de 180 caracteres. En los DOCX PIMS cada bloque incorpora como prefijo su código documental, nombre de sección y cabecera de tabla, garantizando que cada fila recuperada sea comprensible por sí sola y conserve su localizador XML (`/parte/N`).

## 10.4. Generación de embeddings

El módulo `rag/embeddings.py` envía lotes de fragmentos a `http://127.0.0.1:11434/api/embed` utilizando `embeddinggemma` (768 dimensiones), desactivando redirecciones HTTP y proxies del entorno. Aplica los prefijos documentados para este modelo: `title: none | text: ` durante la indexación de documentos y `task: search result | query: ` al vectorizar la consulta del usuario, maximizando la alineación semántica asimétrica.

## 10.5. Indexación

El comando `python -m rag.indexar` consulta en PostgreSQL los fragmentos `tipo='rag'` cuyo campo `embedding` sea `NULL` o pertenezca a otro modelo, solicita los vectores a Ollama en lotes y los persiste en la columna `embedding double precision[]` de `pims_riesgos.fragmentos`. Al ser incremental, actualizar cuatro DOCX tras la auditoría únicamente requirió reindexar los 180 fragmentos modificados, manteniendo intactos los 2.122 vectores restantes.

## 10.6. Recuperación híbrida

Ante una consulta, `rag/recuperar_contexto.py` amplía temáticamente el texto de búsqueda (`ampliar_consulta()`), obtiene los fragmentos y vectores desde PostgreSQL y ejecuta dos recuperadores en paralelo:
- **Ranking léxico BM25 (`puntajes_lexicos()`):** calcula pesos TF-IDF normalizados por longitud sobre raíces normalizadas e identificadores exactos (`pims-rie-XX`, `tra-XXX`, `act-XXX`, `rie-XXX`, `acc-XXX`), reteniendo los 30 mejores candidatos con puntaje positivo.
- **Ranking semántico:** calcula la similitud coseno entre el vector de la consulta ampliada y los 2.302 vectores almacenados, reteniendo los 30 mejores candidatos. Si Ollama embeddings no está disponible, el sistema degrada explícitamente a modo BM25 informándolo en el campo `estado_rag`.

Ambos rankings se combinan mediante fusión recíproca de rangos: `puntaje(i) = 1/(20 + rango_sem(i)) + 1/(20 + rango_lex(i))`.

## 10.7. Selección de contexto

Antes de construir los 12 fragmentos finales (`k = 12`), la función `seleccionar()` aplica cuatro reglas de calidad documental: (1) `filtrar_alcance_pims()` detecta si la consulta declara identificadores explícitos (`TRA-001`, `RIE-002`, etc.), consulta las filas de `PIMS-RIE-02` para resolver sus vínculos reales y excluye fragmentos de otros tratamientos para evitar contaminación cruzada; (2) cuando `incluir_metodologia=True`, reserva en posiciones iniciales los criterios metodológicos de `PIMS-RIE-01` (§4) y la cláusula `6.1.3` de ISO/IEC 27701:2025; (3) descarta fragmentos sin señal suficiente (`lexico < 1` y `similitud < 0.45`) y limita la redundancia mediante índice de Jaccard (`> 0.8`); y (4) restringe a un máximo de dos fragmentos por archivo para garantizar diversidad documental.

## 10.8. Incorporación del contexto a Ollama

`prompts/riesgo_prompt.py` ensambla el mensaje de usuario con cuatro bloques de datos etiquetados como información —nunca como instrucciones—: `contexto_documental` (hasta 8 guías ISO recuperadas por `documento_iso.py` filtradas por rol), `contexto_legal` (hasta 8 artículos de la Ley N.º 29733 recuperados por `documento_ley.py` con límites de palabra `\b` para evitar falsos positivos), `contexto_rag` (hasta 12 fragmentos `F1`..`F12` con código documental, versión, sección y advertencias de simulación/OCR) y `contexto_soa` (decisiones vigentes de `PIMS-RIE-04` para los controles candidatos). Paralelamente, `construir_esquema()` genera dinámicamente un JSON Schema con `anyOf` que restringe cada `fuente_id`, `control` o `articulo` a sus propios extractos literales (`citas_disponibles()`), y los hechos a `hechos_citables()` de la descripción.

## 10.9. Generación de recomendaciones

Con este contexto acotado, Ollama identifica los riesgos sustentados en el escenario, redacta la cadena hecho → amenaza → vulnerabilidad → daño → medida concreta → criterio de verificación, propone indicadores medibles y vincula cada riesgo con controles ISO, artículos legales y fragmentos RAG (`F1..F12`), explicando en `aplicacion` cómo la fuente orienta la medida y qué queda por confirmar.

## 10.10. Validación de citas

Al recibirse el JSON de Ollama, los validadores en Python verifican que cada cita tenga longitud válida (20–240 caracteres en RAG; 20–160 en ISO y Ley), aparezca literalmente en el texto normalizado de la fuente declarada, esté asociada a un nombre de riesgo existente y cite una evidencia literal del escenario. Si falla una referencia, `ollama_client.py` solicita una única reparación; cualquier referencia no verificable que persista se elimina tanto del reporte como del JSON devuelto por la API, dejando constancia en `avisos_revision`.

## 10.11. Trazabilidad documental y evidencia real de uso de los documentos PIMS

Para evaluar rigurosamente el uso documental del agente, el proyecto distingue cinco niveles que no deben confundirse:

1. **Documento almacenado:** los 10 DOCX existen en `pims_riesgos.documentos` con sus bytes y 254 fragmentos vectorizados.
2. **Documento recuperado:** la prueba real con `rag.recuperar_contexto_rag()` demostró recuperación **10/10** de todos los documentos PIMS (`PIMS-RIE-01` a `PIMS-RIE-21`) mediante búsqueda híbrida (`semántica + términos sobre PostgreSQL`), así como la consulta `TRA-002 bienestar permisos excesivos`.
3. **Documento incorporado al contexto:** en cada evaluación, los fragmentos seleccionados (`fuentes_rag`, hasta 12) y los controles pertinentes de `PIMS-RIE-04` (`contexto_soa`) se entregan al modelo y se registran en el resultado.
4. **Documento citado:** solo ingresan a `referencias_rag` las fuentes que el modelo vinculó con cita literal verificada y explicación de aplicación.
5. **Documento utilizado para fundamentar una recomendación:** cada evaluación utiliza únicamente los documentos pertinentes a su escenario —no los diez simultáneamente—.

**Evidencias verificables en el repositorio y PostgreSQL:**
- En la verificación sobre PostgreSQL (`VERIFICACION_FINAL_PGADMIN.md`), la consulta 11 sobre las 28 evaluaciones históricas generadas con Ollama comprobó **55 citas PIMS literales válidas**, correspondientes a `PIMS-RIE-01`, `02`, `03`, `05A`, `05B` y `21`, todas cotejables contra las tablas `documentos` o `versiones_documentales` y presentes en sus reportes originales.
- En el **Caso 3 (`8a76b494-4976-4c9a-bf77-b9460e137e11`, bienestar universitario `TRA-002/RIE-002`)**, el agente recuperó los documentos del expediente y citó efectivamente `PIMS-RIE-01` (criterios de prioridad), `ISO_IEC_27701_2025.md` (`6.1.3`), `PIMS-RIE-02` (fila de `RIE-002`) y `PIMS-RIE-05A` (activo `ACT-002` expediente de bienestar), fundamentando la restricción de accesos y la evaluación de impacto.
- En el **Caso 1 post-consolidación (`55ce044c-2759-469b-a8f1-54b585bdb7c5`, matrícula `TRA-001/RIE-001`)**, el agente consultó automáticamente `PIMS-RIE-04` v0.4 y enlazó cuatro controles ISO verificados (`A.3.9`, `A.3.25`, `A.3.8` y `A.3.31`) junto con su decisión exacta en la SoA (`Incluido propuesto` para los tres primeros y `Pendiente de decisión` para `A.3.31`), más los artículos 9 y 16 de la Ley N.º 29733 con huella SHA-256 verificada.

---

# 11. EVALUACIÓN Y GESTIÓN DE RIESGOS

## 11.1. Fórmula, matriz académica y separación entre Python y Ollama

El motor de cálculo implementado en `skills/evaluacion_riesgo.py` opera bajo la fórmula determinista adoptada en `PIMS-RIE-01` v0.3:

$$\text{Riesgo inherente} = \text{Probabilidad} \times \text{Impacto} \quad (\text{con } P, I \in \{1, 2, 3, 4, 5\})$$

| Rango de puntaje (`P × I`) | Nivel de riesgo | Acción metodológica adoptada en el proyecto |
|---:|---|---|
| 1 – 5 | **Bajo** | Seguimiento proporcional y revisión periódica |
| 6 – 11 | **Medio** | Decisión razonada de tratamiento o aceptación documentada |
| 12 – 19 | **Alto** | Plan de tratamiento obligatorio y prioridad `alta` fijada por Python |
| 20 – 25 | **Crítico** | Plan de tratamiento inmediato y prioridad `alta` fijada por Python |

La separación arquitectónica responde a un criterio de confiabilidad auditable: **Python garantiza reproducibilidad matemática**, conservando inalterables la probabilidad e impacto ingresados por el usuario, el producto `P × I`, la clasificación y la prioridad alta en escenarios Altos/Críticos. **Ollama aporta interpretación contextual**, emitiendo además una valoración independiente (`opinion_llm`) con justificación de probabilidad e impacto, confianza declarada y `datos_faltantes` (admitiendo abstención `null` cuando falta información); Python calcula la discrepancia sin sobrescribir jamás la valoración principal del usuario.

## 11.2. Seguimiento, control de concurrencia y riesgo residual

Al concluir una evaluación válida con IA, `experimento.py` persiste el resultado inmutable en `gestitel_experimental.evaluaciones` y crea un plan editable por cada riesgo (`R-01`, `R-02`...) en `tratamientos` con su actividad inicial en `actividades`. El ciclo de estados (`propuesto → en_revision → aprobado → en_curso → verificado` o `descartado`) aplica reglas estrictas en `validar_plan()`:
- No permite `aprobado`, `en_curso` o `verificado` sin responsable asignado.
- No permite `fecha_fin < fecha_inicio` ni `fecha_verificacion` futura.
- No permite registrar valoración residual (`probabilidad_residual`, `impacto_residual`) hasta que el plan alcance el estado `verificado`.
- No permite marcar `verificado` sin evidencia de verificación, nombre del verificador, fecha y **al menos una actividad registrada y completada** (cierre endurecido tras la auditoría `AUD-07`).
- Protege la edición concurrente mediante bloqueo optimista (`SELECT ... FOR UPDATE` y comparación de `version`), devolviendo **HTTP 409** si otro usuario modificó el plan previamente, y registra cada cambio (`antes` y `despues`) en `gestitel_experimental.cambios`.

## 11.3. Recorrido completo sobre un caso documentado real

Para ilustrar el flujo extremo a extremo se toma el **Caso 1 (`RIE-001`, matrícula académica)** ejecutado tras la consolidación (`datos/consolidacion/post_auditoria/caso_1_post.json`, UUID `55ce044c-2759-469b-a8f1-54b585bdb7c5`):

1. **Entrada:** *"Caso ficticio TRA-001 / ACT-001 / RIE-001: el sistema de matrícula permite acceso a expedientes académicos por permisos excesivos de cuentas de prueba. No consta revisión de permisos."* Parámetros: `P = 3`, `I = 4`, categorías `["Datos ficticios"]`, rol `responsable`.
2. **Cálculo determinista:** Python fija `puntaje = 12`, `nivel = Alto` y prioridad mínima `alta`.
3. **Recuperación documental (1,72 s en total):** PostgreSQL devuelve 7 controles ISO pertinentes (`A.3.9`, `A.3.31`, `A.1.4.2`, `A.3.25`, `A.3.8`, `A.1.3.7`, `A.3.15`), 3 artículos de la Ley N.º 29733 (`9`, `7`, `16`), 12 fragmentos RAG híbridos (incluyendo `PIMS-RIE-01`, `ISO 6.1.3` y los documentos del caso `TRA-001`) y las decisiones de la SoA `0.4`.
4. **Análisis contextual en Ollama (165,66 s):** `qwen3.5:4b-q4_K_M` coincide con la valoración (`12 Alto`), identifica 4 riesgos específicos (exposición por permisos excesivos, falta de trazabilidad de accesos, gestión inadecuada del ciclo de vida de identidades y uso de datos personales en entornos de prueba), propone medidas y criterios de cierre, 2 indicadores observables, 4 controles ISO (`A.3.9`, `A.3.25`, `A.3.8`, `A.3.31`), 2 artículos legales (`9` y `16`) y citas RAG.
5. **Validación y alertas (< 0,01 s):** todas las citas pasan el cotejo literal; Python enriquece cada control con su estado SoA `0.4` y propaga el `sha256` legal; `revisar_contenido()` conserva 4 alertas advirtiendo al revisor humano que *"No consta revisión de permisos"* es información faltante y no prueba definitiva de ausencia de otros controles.
6. **Reporte y seguimiento:** se construye el informe `PIMS-RIE-06 / 1.0`, manteniéndose el riesgo residual como **no confirmado** y la aceptación residual como **pendiente de decisión humana**.

---

# 12. DECLARACIÓN DE APLICABILIDAD

La Declaración de Aplicabilidad (`PIMS-RIE-04`, versión `0.4`, respaldada programáticamente por `knowledge/revision_soa.py` y `knowledge/controles_iso.py`) constituye el puente normativo entre el catálogo completo de ISO/IEC 27701:2025 y los escenarios evaluados por el agente.

## 12.1. Cobertura verificada del catálogo de 78 controles

Se verificó la correspondencia íntegra entre el catálogo del agente, las tablas de `PIMS-RIE-04` v0.4 y las 78 guías del Anexo B presentes en la copia local de ISO/IEC 27701:2025:

| Sección Anexo A | Dominio / Rol | Total controles | `Incluido propuesto` | `Pendiente de decisión` | `Pendiente de rol` | `Implementado` | `Excluido definitivo` |
|---|---|---:|---:|---:|---:|---:|---:|
| **A.1** (`A.1.2.2–A.1.5.5`) | Responsable de PII (*PII controller*) | 31 | 6 | 25 | 0 | 0 | 0 |
| **A.2** (`A.2.2.2–A.2.5.9`) | Encargado de PII (*PII processor*) | 18 | 0 | 0 | 18 | 0 | 0 |
| **A.3** (`A.3.3–A.3.31`) | Controles comunes de seguridad y privacidad | 29 | 5 | 24 | 0 | 0 | 0 |
| **Total** | **Universo ISO/IEC 27701:2025** | **78** | **11** | **49** | **18** | **0** | **0** |

## 12.2. Controles incluidos como propuestos y justificación de decisiones abiertas

Las **11 inclusiones propuestas** cuentan con sustento explícito en el expediente simulado:
- **Vinculados a acciones programadas (`ACC-001` a `ACC-005`):** `A.3.8` (gestión de identidades — `RIE-001/ACC-001`), `A.3.9` (permisos de acceso — `RIE-001; RIE-002 / ACC-001; ACC-003`), `A.3.25` (registro de eventos — `RIE-001/ACC-002`), `A.3.5` (clasificación de información — `RIE-002/ACC-003`), `A.1.2.6` (evaluación de impacto — `RIE-002/ACC-004`), `A.1.4.8` (conservación — `RIE-003/ACC-005`) y `A.1.4.9` (disposición — `RIE-003/ACC-005`).
- **Vinculados a brechas transversales de documentación y gobernanza (programación pendiente):** `A.1.2.2` (finalidad del tratamiento), `A.1.2.3` (base de legitimación), `A.1.2.9` (registro de tratamientos `PIMS-RIE-05B`) y `A.3.3` (políticas y programa de seguridad).

Mantener **67 decisiones abiertas** (`49` pendientes de decisión y `18` pendientes de rol encargado) y **cero controles declarados como implementados** es una decisión deliberada de rigor normativo. En una simulación académica sin auditoría de campo ni inventarios técnicos institucionales reales, declarar controles como implementados sería falso y excluir controles sin evidencia de no aplicabilidad (por ejemplo, transferencias internacionales `A.1.5.*`, decisiones automatizadas `A.1.3.11` o contratos con encargados `A.1.2.7`) contravendría la cláusula 6.1.3 e). Asimismo, los 18 controles de `A.2` solo podrían excluirse formalmente si la UNSA confirmara que ninguno de los procesos en alcance actúa como encargado de datos por cuenta de terceros.

## 12.3. Relación con SoA Studio

Dentro del ecosistema multiagente, `PIMS-RIE-04` cumple la función de **insumo y extracto del módulo de riesgos** (entrada a los literales `6.1.3 b)` y `d)` de la norma). La administración consolidada de la Declaración de Aplicabilidad a nivel institucional —incluyendo la armonización con otras ediciones ISO que pudieran emplear otros módulos— corresponde al agente **SoA Studio**, evitando duplicar la autoridad documental.

---

# 13. GENERACIÓN DE REPORTES

El subsistema de reportes (`skills/reporte.py`, `experimento.py` y `templates/reporte.html`) implementa directamente el contrato de 26 campos especificado en **`PIMS-RIE-06` versión 0.4**, generando reportes con versión de formato `PIMS-RIE-06 / 1.0` a partir del análisis validado sin realizar llamadas adicionales al LLM.

## 13.1. Formatos disponibles y coherencia estructural

El endpoint `GET /api/experimento/evaluaciones/<evaluacion>/reporte?formato=<formato>` soporta cuatro salidas complementarias que preservan el mismo UUID, la misma valoración y la misma trazabilidad documental:

| Formato | Tipo de contenido | Contenido principal | Uso previsto |
|---|---|---|---|
| `base` | `text/plain; charset=utf-8` | Reporte original inmutable (`reporte_base` en SQL): 11 secciones ejecutivas + anexo técnico completo | Evidencia auditable sin modificaciones posteriores |
| `txt` | `text/plain; charset=utf-8` | Reporte original + sección `PLAN DE TRATAMIENTO PIMS V3` con responsables, plazos, estados, actividades, verificación y residual vigente | Revisión documental integral en texto plano |
| `csv` | `text/csv; charset=utf-8` (BOM) | Tabla de 21 columnas por riesgo (hecho, amenaza, vulnerabilidad, medida, verificación, prioridad, fuentes, responsable, plazo, estado, actividades, residual, evidencia, versión, UUID y trazabilidad SHA-256) con escape `'` contra inyección de fórmulas (`=`, `+`, `-`, `@`, `\t`, `\r`) | Integración con hojas de cálculo y seguimiento tabular |
| `html` / **PDF** | `text/html` con `@page { size: A4 }` y `@media print` | Documento profesional con cabecera configurable, ficha UUID/UTC, 11 secciones, opinión IA, tarjetas de riesgo (`.riesgo { break-inside: avoid }`), tabla de controles/SoA, tabla de plan vigente con actividades y verificación, tabla de indicadores propuestos y referencias agrupadas (normativa, institucional, PIMS) con `Artículo X — Título` y `SHA-256` | Visualización ejecutiva e impresión/guardado PDF directo desde el navegador |

## 13.2. Papel de `PIMS-RIE-06` y verificación real de PDF

`PIMS-RIE-06` v0.4 fija los 26 criterios obligatorios de presentación (encabezado académico, UUID único, fecha UTC, estado de borrador, resumen ejecutivo, alcance, tratamiento, activos, cadena de riesgo, consecuencias diferenciadas, cálculo determinista, controles contextuales, decisión SoA, implementación no acreditada, plan separado, responsables/plazos pendientes, residual estimado vs. confirmado, aceptación pendiente, evidencias con SHA-256/localizador, referencias, conclusiones, recomendaciones y limitaciones).

La calidad visual y de paginación no se asumió por un código HTTP 200: se generó y auditó un PDF real mediante Chromium/Playwright (`datos/consolidacion/post_auditoria/reporte_caso1_post.pdf` y `datos/cierre_final/`, 63.885 bytes para `b482a17f-...`), comprobando mediante extracción página por página e inspección de imágenes renderizadas que: (a) las 11 comprobaciones estructurales pasan; (b) la tabla de **Indicadores propuestos** y el **Plan vigente** se renderizan legibles y sin superposiciones; (c) las referencias legales muestran título completo (`Artículo 9 — Principio de seguridad`) y huella SHA-256; (d) los enlaces relativos `/api/...` se ocultan en impresión para no dejar texto inerte en papel; y (e) la vista móvil cumple ancho `390/390` sin desbordamiento horizontal.

- **[INSERTAR CAPTURA: Primera página del reporte HTML/PDF `PIMS-RIE-06 / 1.0` mostrando encabezado académico simulado, UUID, ficha técnica y resumen ejecutivo.]**
- **[INSERTAR CAPTURA: Página de Plan vigente e Indicadores propuestos del reporte PDF impreso mediante Chromium.]**

---

# 14. INTEGRACIÓN MULTIAGENTE

El ecosistema general del proyecto está concebido como un sistema compuesto por **ocho agentes especializados** coordinados externamente por el repositorio `pims-orquestador`. El Agente de Evaluación y Gestión de Riesgos de Privacidad (PIMS V3) fue diseñado bajo dos principios esenciales de arquitectura distribuida: **independencia operativa** (funciona de principio a fin aunque los otros siete agentes estén inactivos) y **estabilidad de contrato HTTP/JSON**.

## 14.1. Contrato API expuesto

| Endpoint | Método | Función | Códigos HTTP |
|---|---|---|---|
| `/api/status` | `GET` | Reporta disponibilidad del servicio Ollama, modelo configurado, modelos instalados, `skill: "evaluar_riesgo"` y `timeout_segundos` | `200` |
| `/api/evaluar` | `POST` | Ejecuta evaluación determinista + RAG + Ollama y persiste evaluación/planes si hay IA válida | `200`, `400` (entrada inválida), `413` (>1 MB), `503` (IA exigida no disponible o fallo SQL) |
| `/api/documentos`, `/api/fuente-rag/...`, `/api/fuente-iso/...`, `/api/fuente-ley/...` | `GET` | Consulta de inventario y cotejo literal de fuentes en PostgreSQL (protegidos por `@acceso_documental`: loopback local o `Authorization: Bearer`) | `200`, `400`, `401`, `404`, `503` |
| `/api/experimento/evaluaciones`, `/planes/<id>`, `/planes/<id>/cambios`, `/reporte` | `GET`/`PUT` | Historial, edición optimista de planes, bitácora y exportación (`base`/`txt`/`csv`/`html`) | `200`, `400`, `404`, `409`, `503` |

**Ejemplo resumido de contrato `POST /api/evaluar`:**
- **Entrada JSON:** `{"descripcion": "...", "probabilidad": 3, "impacto": 4, "categorias": ["Datos ficticios"], "rol_privacidad": "responsable", "modelo": null, "exigir_ia": true}`.
- **Salida JSON clave:** `agente`, `skill`, `evaluacion_id`, `experimento_id`, `fecha_evaluacion`, `version_reporte`, `probabilidad`, `impacto`, `puntaje`, `nivel`, `riesgos_identificados`, `justificacion`, `recomendaciones`, `analisis_ia`, `valoracion_ia`, `referencias_iso`, `referencias_ley`, `referencias_rag`, `documentacion_soa`, `indicadores_riesgo`, `alertas_contenido`, `estado_revision`, `llm_disponible`, `modo`, `modelo`, `reporte_ia_generado`, `reporte_texto`.

## 14.2. Separación entre compatibilidad de contrato e integración distribuida

En estricta transparencia técnica, deben distinguirse tres niveles:
1. **Contrato implementado en el agente:** totalmente operativo y protegido por pruebas de regresión (`test_api.py`, `test_mantenimiento.py`).
2. **Verificación del adaptador del orquestador:** conforme a `docs/MANTENIMIENTO_FINAL_PIMS_V3.md` §11, se inspeccionó en modo lectura `app/adapters.py` de `pims-orquestador` (revisión `434f5abaae0e2f8bead538e6695dcac350877487`), confirmando que el adaptador invoca `POST /api/evaluar` con el payload JSON esperado (admitiendo cabecera `Authorization: Bearer`) y no llama a las rutas documentales protegidas. Se añadió además una prueba que simula una petición remota a `/api/evaluar` verificando todo el contrato de salida sin romper la integración.
3. **Prueba distribuida con los ocho agentes activos:** **no se ha ejecutado una prueba integrada en vivo con los ocho agentes y el orquestador funcionando simultáneamente.** En consecuencia, no se afirma coordinación operativa probada entre los ocho servicios, sino compatibilidad técnica de contrato y preparación arquitectónica.

Asimismo, se preserva la frontera metodológica entre agentes: Riesgos mantiene su **matriz 5×5** sin confundirla con la **matriz 4×4** del agente de Terceros, y mantiene `PIMS-RIE-04` como insumo de riesgos sin sustituir la gestión corporativa de **SoA Studio**.

---

# 15. PRUEBAS Y VALIDACIÓN

La estrategia de validación combinó pruebas unitarias deterministas (sin dependencias externas), pruebas de integración real sobre PostgreSQL, verificación híbrida de RAG, evaluaciones reales con Ollama, inspección de reportes en Chromium/Playwright y comprobaciones de seguridad. Se distingue explícitamente entre **ejecuciones locales verificadas** y **ejecuciones en GitHub Actions remoto**, así como entre **resultados actuales (29/11/2026)** y **resultados históricos (23–24/11/2026)**.

| Tipo de prueba | Objetivo | Resultado | Evidencia verificable |
|---|---|---|---|
| **Sintaxis Python y JS** | Verificar ausencia de errores sintácticos en módulos Python y scripts frontend | **Aprobado (exit 0)** | `compileall` (exclusión `.venv`/`datos`) y `node --check static/js/app.js experimento.js` (29/11/2026) |
| **Runner determinista CI** (`tests/run_unitarias.py`) | Reproducir localmente el comando exacto de `.github/workflows/pruebas-v3.yml` bloqueando SQL y HTTP reales | **153 descubiertas: 140 aprobadas, 13 omitidas (SQL), 0 fallos (0,473 s)** | Ejecución local Python 3.10.12 (29/11/2026). *Nota:* valida el mismo script de CI; la ejecución remota depende del push en GitHub |
| **Suite completa + PostgreSQL real** (`PIMS_TEST_*=1`) | Validar esquemas actual e histórico, 10 DOCX indexados, migración idempotente con rollback, ISO 86 secciones, SoA 78, persistencia, concurrencia 409, permisos y CSV | **153/153 aprobadas (95,188 s, 0 omitidas, 0 fallos)** | `unittest discover -s tests` sobre `pims_riesgos_experimental` real (29/11/2026); transacciones sintéticas revertidas |
| **Integración seleccionada en cierre pgAdmin** | Reconfirmar lectura SQL, 10 DOCX vectorizados y persistencia sin ejecutar migraciones | **12/12 aprobadas** + 11 consultas SQL en `READ ONLY` + `pip check` limpio | `docs/entrega_final/VERIFICACION_FINAL_PGADMIN.md` (29/11/2026) |
| **Recuperación RAG híbrida real** | Comprobar indexación (`180/180` tras actualización DOCX) y recuperación semántica + léxica de los 10 DOCX | **10/10 DOCX recuperados; 2.302/2.302 embeddings** | `rag.indexar` + `rag.recuperar_contexto_rag` y `TRA-002 bienestar permisos excesivos` (29/11/2026) |
| **Evaluaciones reales Ollama (históricas)** | Comprobar 5 escenarios ficticios por HTTP con IA obligatoria (`validar_pims.py`) | **5/5 HTTP 200** (77,88–154,69 s); 9 citas ISO, 11 Ley y 14 RAG cotejadas | `docs/VALIDACION_DOCUMENTAL_PIMS_27701.md` y `datos/consolidacion/funcional/` (23/11/2026) |
| **Medición instrumentada por etapas** | Identificar el cuello de botella real de latencia (`mantenimiento/medir_evaluacion.py`) | **110,34 s totales** (Ollama HTTP: 102,74 s = 93,1 %; RAG: 7,54 s; persistencia: 0,035 s) | `docs/MANTENIMIENTO_FINAL_PIMS_V3.md` §9, UUID `eaaed2c3-...` (24/11/2026) |
| **Evaluaciones Ollama post-consolidación** | Medir impacto de SoA 0.4, fix `AUD-05` y ajuste de prompt en Casos 1 y 5 | **2/2 OK** — Caso 1: 4 controles ISO (`A.3.9, A.3.25, A.3.8, A.3.31`), 167,4 s; Caso 5: 0 alertas, sin falso positivo Art. 18, 135,5 s | `datos/consolidacion/post_auditoria/caso_1_post.json` y `caso_5_post.json` (29/11/2026) |
| **Reportes HTML y PDF real en Chromium** | Verificar estructura `PIMS-RIE-06 / 1.0`, indicadores, `sha256` legal, tablas, saltos de página y móvil `390/390` | **11/11 verificaciones + inspección visual PNG aprobadas**; PDF cierre 63.885 bytes sin errores JS | `datos/consolidacion/post_auditoria/reporte_caso1_post.pdf` y `VERIFICACION_FINAL_PGADMIN.md` (29/11/2026) |
| **Seguridad y contratos API** | Verificar rechazo 401 remoto sin token, acceso local y Bearer, cabeceras `no-store`/`nosniff`/`no-referrer`, escape XSS, CSV injection, límite 1 MB y 400/409/503 | **Aprobado en `test_mantenimiento.py`, `test_auditoria_regresion.py` y `test_api.py`** | Ejecutado en ambas suites (29/11/2026) |

---

# 16. RESULTADOS OBTENIDOS

## 16.1. Síntesis cuantitativa de logros verificados

La consolidación final del Agente PIMS V3 permitió alcanzar resultados medibles en cada eslabón de la cadena documental-operativa:
- **Integración documental completa:** los 10 documentos PIMS (`01` a `21`) residen en PostgreSQL junto con la copia local de ISO/IEC 27701:2025, la Ley N.º 29733 y 8 documentos institucionales (29 documentos, 2.428 fragmentos, 2.302 vectores, 16 versiones archivadas y 0 errores de integridad SHA-256).
- **Uso documental comprobado:** 10/10 documentos PIMS recuperables en búsqueda híbrida real y **55 citas PIMS literales verificadas** en 28 evaluaciones históricas, además de integración automática de los 78 controles de la SoA (`PIMS-RIE-04` v0.4) en las evaluaciones y reportes.
- **Trazabilidad y reportes profesionales:** el paso del formato heredado al formato propio `PIMS-RIE-06 / 1.0` elevó de `0/5` a `5/5` la presencia de identificador UUID, versión de formato, encabezado académico, resumen ejecutivo, alcance y conclusiones sobre el mismo análisis congelado, completado en la consolidación final con indicadores propuestos, títulos completos y `sha256` de citas legales y exportación PDF verificada en Chromium.
- **Calidad y seguridad endurecidas:** tras la auditoría independiente se resolvieron 9 hallazgos críticos/altos (`AUD-01` a `AUD-09`), alcanzando 153/153 pruebas aprobadas en integración local y verificando la operación visual de las siete tablas en pgAdmin 4 v9.10.

## 16.2. Correspondencia con las diez indicaciones académicas de la tercera entrega

| # | Indicación académica | Nivel de cumplimiento | Evidencia concreta en el proyecto |
|---|---|---|---|
| 1 | Adaptación de formatos de referencia ISO/IEC 27001:2013 | **Cumplido** *(sin plantillas licenciadas en Git)* | 10 DOCX redactados desde cero; `PIMS-RIE-01` §7 justifica sustitución de escala 0–2 suma por 1–5 `P × I` |
| 2 | Alineación con ISO/IEC 27701:2025 | **Cumplido con limitación OCR explícita** | 86 secciones ISO en PG, catálogo de 78 controles A/B, SoA `PIMS-RIE-04` v0.4; cotejo con PDF oficial registrado como pendiente |
| 3 | Creación de documentos propios del PIMS | **Cumplido** | 10 documentos originales `PIMS-RIE-01` a `PIMS-RIE-21` con control de versiones (`0.1` a `0.4`) |
| 4 | Llenado con ayuda de inteligencia artificial | **Cumplido con revisión humana** | Redacción asistida y verificación programática de coherencia/controles sin aceptar afirmaciones no sustentadas |
| 5 | Simulación de implementación PIMS en la UNSA | **Cumplido** | Escenarios `TRA-001` matrícula, `TRA-002` bienestar y `TRA-003` biblioteca, etiquetados explícitamente como simulación académica |
| 6 | Incorporación al repositorio documental | **Cumplido** | 29 documentos, 2.428 fragmentos, 2.302 embeddings, 16 versiones archivadas e inspección en pgAdmin 4 v9.10 |
| 7 | Utilización efectiva de documentos por el agente | **Cumplido** | 10/10 DOCX recuperables en RAG híbrido, 55 citas PIMS literales cotejadas en historial, SoA 0.4 inyectada en evaluaciones |
| 8 | Coordinación entre grupos responsables de los agentes | **Parcial (contrato preparado)** | Contrato `POST /api/evaluar` y `GET /api/status` preservado, lectura del adaptador `pims-orquestador` (`434f5ab`), frontera con Terceros (4×4) y SoA Studio; sin prueba distribuida conjunta |
| 9 | Justificación normativa y técnica | **Cumplido** | Informes `MEJORAS_IMPLEMENTACION_PIMS_27701.md`, `VALIDACION_DOCUMENTAL_PIMS_27701.md`, `MANTENIMIENTO_FINAL_PIMS_V3.md` y `AUDITORIA_INDEPENDIENTE_FINAL.md` |
| 10 | Presentación de resultados verificables | **Cumplido** | 153/153 pruebas aprobadas, 29 evaluaciones persistidas, mediciones por etapa, PDF real verificado y consultas reproducibles en pgAdmin |

---

# 17. DISCUSIÓN

Los resultados obtenidos permiten formular un análisis crítico equilibrado sobre las fortalezas y los límites de la arquitectura construida:

1. **Aporte real de la documentación PIMS y del RAG híbrido:** incorporar los diez documentos PIMS en PostgreSQL y recuperarlos mediante BM25 más embeddings (`embeddinggemma`) transforma cualitativamente la utilidad del agente. En lugar de emitir recomendaciones abstractas, el sistema ancla la evaluación a las bandas de `PIMS-RIE-01`, identifica filas concretas de `PIMS-RIE-02` y `05A/05B` sin mezclar tratamientos distintos (`filtrar_alcance_pims`) y contextualiza cada control ISO con su estado real en `PIMS-RIE-04`. No obstante, la trazabilidad literal demuestra procedencia textual, no validez semántica automática: un fragmento bien recuperado puede seguir siendo interpretado parcialmente por el modelo.
2. **Beneficios y compromisos de PostgreSQL como repositorio único:** unificar originales binarios, metadatos JSONB, versiones archivadas, vectores de embeddings y planes de tratamiento en PostgreSQL simplificó la operación y fortaleció la auditabilidad (transacciones ACID, RLS y rol de aplicación sin capacidad de borrar evaluaciones). Al volumen actual (2.302 fragmentos), la similitud coseno en Python toma menos de un segundo; sin embargo, un crecimiento a decenas de miles de fragmentos requeriría indexación vectorial nativa (`pgvector`).
3. **Límites observados en el modelo local (`qwen3.5:4b-q4_K_M`):** las mediciones instrumentadas confirman que entre el **93 % y el 99 %** del tiempo total de evaluación (102–165 segundos) corresponde a la inferencia local en Ollama, mientras PostgreSQL y los validadores consumen menos de 2 segundos. Además, las pruebas comparables post-consolidación evidenciaron que, pese a los guardarraíles de JSON Schema y *prompt*, un modelo cuantizado de 4B parámetros sigue propenso a dos limitaciones: sobre-inferir riesgos secundarios a partir de información faltante (activando alertas de `revision_contenido.py`) y repetir una misma fuente RAG o elegir un artículo presente en el `enum` (como el Art. 14 de la Ley N.º 29733). Esto confirma que el control determinista en Python y la revisión humana son insustituibles.
4. **Dependencia de la calidad documental y del OCR:** el desempeño normativo del agente depende directamente de la integridad de sus fuentes. Los defectos OCR detectados en la copia privada de ISO/IEC 27701:2025 (tablas A deterioradas, `B.14.4`, `6.1.2/6.1.3`, `7.8.1`) impiden dar por definitiva cualquier verificación textual hasta contrastar con el PDF oficial.
5. **Integración multiagente y alcance académico:** aunque la compatibilidad de contrato con `pims-orquestador` y la independencia de ejecución están comprobadas, la ausencia de una ejecución conjunta de los ocho agentes impide declarar validada la orquestación completa en producción. Igualmente, las latencias superiores a dos minutos representan un factor crítico a considerar al configurar tiempos de espera en el orquestador.

---

# 18. CONCLUSIONES

1. **Se consolidó un agente de riesgos auditable y reproducible alineado con ISO/IEC 27701:2025:** el Agente PIMS V3 cumple el objetivo general integrando cálculo determinista `P × I` en Python, repositorio documental versionado en PostgreSQL, recuperación híbrida RAG, inferencia local con Ollama y seguimiento de planes con control de concurrencia, manteniendo separación estricta entre cálculo, interpretación IA y decisión humana.
2. **La cadena documental PIMS se integró efectivamente en la operación del agente:** los diez documentos originales (`PIMS-RIE-01` a `PIMS-RIE-21`) fueron adaptados al enfoque de privacidad centrado en titulares, completados para la simulación UNSA (`TRA-001` a `TRA-003`), depurados tras auditoría independiente (`01` y `02` v0.3; `04` y `06` v0.4), incorporados a PostgreSQL (254 fragmentos vectorizados al 100 %) y utilizados realmente por el agente, acreditándose recuperación 10/10 y 55 citas PIMS literales verificadas en el historial.
3. **PostgreSQL demostró solidez como repositorio documental y operativo unificado:** la verificación en transacción de solo lectura confirmó 29 documentos, 2.428 fragmentos, 2.302 embeddings completos, 16 versiones archivadas, 0 discrepancias SHA-256 y 29 evaluaciones históricas preservadas bajo controles de privilegios mínimos y RLS, inspeccionables visualmente mediante pgAdmin 4 v9.10.
4. **La revisión sistemática de la SoA (`PIMS-RIE-04` v0.4) equilibra cobertura y rigor normativo:** cubrir los 78 controles del Anexo A con 11 inclusiones propuestas, 49 decisiones pendientes y 18 casos pendientes de rol encargado —sin inventar implementaciones ni exclusiones infundadas— refleja fielmente los límites de una simulación académica y respeta la frontera de responsabilidades frente a SoA Studio.
5. **La calidad de reportes y la cobertura de pruebas respaldan la entrega técnica:** el contrato `PIMS-RIE-06 / 1.0` garantiza coherencia entre TXT, CSV, HTML y PDF A4 (verificado visualmente en Chromium con indicadores, títulos y SHA-256 de citas legales), mientras que la suite consolidada aprueba **153/153 pruebas** con PostgreSQL real y **140/140 pruebas deterministas** en el runner exacto de GitHub Actions.
6. **El componente mantiene compatibilidad de contrato multiagente con limitaciones transparentes:** `POST /api/evaluar` y `GET /api/status` conservan su especificación sin acoplamiento a los otros siete agentes ni mezcla de matrices (5×5 frente a 4×4 de Terceros), dejando claramente identificadas las tareas pendientes: cotejo OCR con PDF oficial, prueba distribuida real con `pims-orquestador` y endurecimiento de autenticación global si llegara a desplegarse fuera de bucle local.

---

# 19. RECOMENDACIONES

1. **Validación normativa con el PDF oficial autorizado de ISO/IEC 27701:2025:** realizar el cotejo manual de la cláusula `6.1.3`, la cláusula `6.1.2`, la sección `7.5.1` y las tablas `A.1`, `A.2` y `A.3` para levantar las advertencias OCR actuales, y ampliar en `documento_iso.py` la extracción a las cláusulas `4.1`, `4.2`, `4.4`, `5.3`, `7.5`, `9` y `10`.
2. **Mejora de la calidad de inferencias y control de latencia:** evaluar en hardware adecuado un modelo local de mayor capacidad de seguimiento de instrucciones (por ejemplo de 7B–14B parámetros) y excluir programáticamente el `Art. 14` del `enum` de posibles brechas legales (conservándolo únicamente como nota contextual), midiendo de forma controlada la reducción de alertas y repeticiones RAG.
3. **Ejecución de pruebas distribuidas con `pims-orquestador` y los demás agentes:** coordinar una sesión integrada que valide en vivo el flujo desde el orquestador hacia `POST /api/evaluar` (con *timeout* HTTP superior a 180 segundos y soporte Bearer si aplica) y la exportación estructurada de propuestas de controles hacia **SoA Studio**.
4. **Fortalecimiento de seguridad para un eventual despliegue compartido:** ante cualquier publicación fuera de `127.0.0.1`, anteponer un proxy inverso TLS con autenticación y autorización global sobre todas las rutas (incluidos historial, edición de planes y `/api/evaluar`), activar `PIMS_DOCUMENTOS_LOCAL=0` y configurar `PIMS_DOCUMENTOS_TOKEN` mediante secreto rotativo.
5. **Mantenimiento documental y evolutivo del repositorio:** confirmar con el equipo académico el rol institucional (para cerrar o justificar formalmente los 18 controles `A.2.*`), revisar la coherencia de puntaje 12 frente a la semilla de referencia de Gestitel, añadir un índice en `gestitel_experimental.cambios(tratamiento_id)` y considerar `pgvector` únicamente cuando el corpus supere escalas donde el cálculo en memoria deje de ser subsegundo.

---

# 20. REFERENCIAS BIBLIOGRÁFICAS

[1] International Organization for Standardization, *Information security, cybersecurity and privacy protection — Privacy information management systems — Requirements and guidance*, ISO/IEC 27701:2025, 2025.

[2] International Organization for Standardization, *Information security, cybersecurity and privacy protection — Information security management systems — Requirements*, ISO/IEC 27001:2022, 2022.

[3] International Organization for Standardization, *Information security, cybersecurity and privacy protection — Information security controls*, ISO/IEC 27002:2022, 2022.

[4] Congreso de la República del Perú, *Ley N.º 29733 — Ley de Protección de Datos Personales*, Diario Oficial El Peruano, Lima, Perú, 3 de julio de 2011.

[5] Pallets Projects, *Flask Documentation (Version 3.1.x)*, 2025. Disponible en: https://flask.palletsprojects.com/

[6] The PostgreSQL Global Development Group, *PostgreSQL 14 Documentation*, 2025. Disponible en: https://www.postgresql.org/docs/14/

[7] pgAdmin Development Team, *pgAdmin 4 Documentation (Version 9.10)*, 2025. Disponible en: https://www.pgadmin.org/docs/

[8] Ollama, *Ollama API and Local Model Execution Documentation*, 2025. Disponible en: https://ollama.com/

[9] P. Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks," en *Advances in Neural Information Processing Systems (NeurIPS)*, vol. 33, pp. 9459–9474, 2020.

[10] S. Robertson y H. Zaragoza, "The Probabilistic Relevance Framework: BM25 and Beyond," *Foundations and Trends in Information Retrieval*, vol. 3, n.º 4, pp. 333–389, 2009.

[11] M. Wooldridge, *An Introduction to MultiAgent Systems*, 2.ª ed. Chichester, Reino Unido: John Wiley & Sons, 2009.

[12] I. Sommerville, *Software Engineering*, 10.ª ed. Harlow, Reino Unido: Pearson Education, 2016.

[13] D. R. Yauli Merma, *Repositorio del Agente de Evaluación y Gestión de Riesgos de Privacidad — PIMS V3 (`agente-riesgos-pims`)*, GitHub, rama `main` (revisión `9a408f5`), 2026. Disponible en: https://github.com/DieguitoBot/agente-riesgos-pims

[14] Equipo Proyecto PIMS Multiagente, *Repositorio del Orquestador PIMS (`pims-orquestador`)*, GitHub (revisión consultada `434f5ab`), 2026. Disponible en: https://github.com/DieguitoBot/pims-orquestador

---

# 21. ANEXOS

## ANEXO A. Arquitectura del agente

El diagrama arquitectónico y el flujo de datos (`Usuario/Orquestador → Flask → Evaluación determinista → PostgreSQL → RAG híbrido → Ollama → Validación de citas y coherencia → Reporte PIMS-RIE-06 → Persistencia`) se detallan en la Sección 5 (Figura 1).

**[INSERTAR CAPTURA: Diagrama gráfico de arquitectura del Agente PIMS V3 (versión visual exportada para presentación).]**

## ANEXO B. Inventario de documentos PIMS

Los diez documentos vigentes del expediente `agente_riesgos_pims_v3/knowledge/documentos/pims_unsa/` (verificados el 29/11/2026 en `origin/main` `9a408f5`):

1. `PIMS-RIE-01_Metodologia_Riesgos_27701.docx` — v0.3 (`5edb6fb754079cea`, 22 fragmentos)
2. `PIMS-RIE-02_Matriz_Evaluacion_Riesgos.docx` — v0.3 (`bace534fcdcb3661`, 14 fragmentos)
3. `PIMS-RIE-03_Plan_Tratamiento_Riesgos.docx` — v0.1 (`e8de9d36ddc02dbc`, 16 fragmentos)
4. `PIMS-RIE-03A_Cuadro_Tratamiento_Residual.docx` — v0.2 (`a64b49bb00abba41`, 10 fragmentos)
5. `PIMS-RIE-04_SoA_Extracto.docx` — v0.4 (`de96b55e63e261b1`, 95 fragmentos, 78 controles)
6. `PIMS-RIE-05A_Inventario_Activos.docx` — v0.1 (`283d543cd9e3c81e`, 12 fragmentos)
7. `PIMS-RIE-05B_Registro_Tratamientos.docx` — v0.1 (`7710a1b07dfd3b8a`, 12 fragmentos)
8. `PIMS-RIE-06_Informe_Evaluacion_Tratamiento.docx` — v0.4 (`9c7e40cb7cb2d623`, 49 fragmentos)
9. `PIMS-RIE-07_Alcance_PIMS.docx` — v0.1 (`4ea996f021552e60`, 12 fragmentos)
10. `PIMS-RIE-21_Necesidad_Impacto.docx` — v0.1 (`8109f11967726b3c`, 12 fragmentos)

**[INSERTAR CAPTURA: Vista de la carpeta `knowledge/documentos/pims_unsa/` y muestra de la tabla de controles en `PIMS-RIE-04` v0.4.]**

## ANEXO C. Capturas de PostgreSQL mediante pgAdmin 4

Consultas reproducibles disponibles en `docs/entrega_final/CONSULTAS_PGADMIN.md` (bloques 1 a 11 ejecutados en transacción `BEGIN READ ONLY`).

- **[INSERTAR CAPTURA: Árbol de pgAdmin 4 v9.10 desplegando `pims_riesgos_experimental` → esquemas `pims_riesgos` (3 tablas) y `gestitel_experimental` (4 tablas).]**
- **[INSERTAR CAPTURA: Cuadrícula de `pims_riesgos.documentos` mostrando los 10 documentos PIMS, sus versiones y SHA-256 (sin exponer contenido íntegro de la norma privada).]**
- **[INSERTAR CAPTURA: Cuadrícula de `gestitel_experimental.evaluaciones` y `tratamientos` mostrando las 29 evaluaciones y 85 planes conservados.]**

## ANEXO D. Ejemplo de consulta RAG

Consulta ejecutada sobre PostgreSQL real con búsqueda híbrida (`semántica + términos sobre PostgreSQL`):

```bash
.venv/bin/python -m rag.probar "TRA-002 bienestar permisos excesivos"
```

Resultado verificado: recuperación efectiva de fragmentos de `PIMS-RIE-02` (fila `RIE-002 | TRA-002 | ACT-002`), `PIMS-RIE-05A` (`ACT-002`), `PIMS-RIE-05B` (`TRA-002`), `PIMS-RIE-03` (`ACC-003/ACC-004`), `PIMS-RIE-04` (`A.3.5`, `A.3.9`, `A.1.2.6`), `PIMS-RIE-21` y `PIMS-RIE-01`, filtrando automáticamente filas pertenecientes a `TRA-001` y `TRA-003`, y preservando código documental, versión, localizador XML, similitud coseno y SHA-256.

**[INSERTAR CAPTURA: Salida de terminal de `.venv/bin/python -m rag.probar "TRA-002 bienestar permisos excesivos"` mostrando método híbrido y metadatos de trazabilidad.]**

## ANEXO E. Evaluación de riesgos

Ejemplo real persistido en el historial: UUID `b482a17f-8c39-4365-804f-ac2c2d714289` (y corrida post-consolidación `55ce044c-2759-469b-a8f1-54b585bdb7c5`), correspondiente al Caso 1 (`TRA-001 / ACT-001 / RIE-001`, `P=3`, `I=4`, `Puntaje=12/25`, `Nivel=Alto`).

- **[INSERTAR CAPTURA: Pestaña `01 · Evaluación` y `02 · Resultados` de la interfaz web mostrando el Caso 1, valoración Python vs. IA, controles ISO con estado SoA y alertas de coherencia.]**
- **[INSERTAR CAPTURA: Pestaña `03 · Tratamiento de riesgos` y diálogo modal de edición de plan con actividades e historial de cambios.]**

## ANEXO F. Reporte HTML/PDF

Artefactos generados y verificados con Chromium/Playwright en `agente_riesgos_pims_v3/datos/consolidacion/post_auditoria/reporte_caso1_post.pdf` y `agente_riesgos_pims_v3/datos/cierre_final/`.

- **[INSERTAR CAPTURA: Vista de impresión HTML / página 1 del PDF `PIMS-RIE-06 / 1.0` (`pdf_pag_1.png`).]**
- **[INSERTAR CAPTURA: Página 6 del PDF mostrando las tablas de Plan vigente e Indicadores propuestos (`pdf_pag_6.png`).]**
- **[INSERTAR CAPTURA: Página 8 del PDF mostrando referencias de Ley N.º 29733 con título completo y SHA-256.]**

## ANEXO G. Resultados de pruebas

Resumen literal de las ejecuciones verificadas el 29/11/2026:

```text
# Comando exacto de GitHub Actions (.github/workflows/pruebas-v3.yml)
.venv/bin/python tests/run_unitarias.py
----------------------------------------------------------------------
Ran 153 tests in 0.473s
OK (skipped=13)

# Suite completa con PostgreSQL real (transacciones sintéticas revertidas)
PIMS_TEST_CONSOLIDACION=1 PIMS_TEST_DOCUMENTAL=1 PIMS_TEST_LECTURA=1 PIMS_TEST_EXPERIMENTO=1 \
  .venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
----------------------------------------------------------------------
Ran 153 tests in 95.188s
OK
```

**[INSERTAR CAPTURA: Terminal mostrando la aprobación de `tests/run_unitarias.py` y la suite completa de 153 pruebas, más estado del workflow en GitHub Actions tras su publicación.]**

## ANEXO H. Contrato API

Ejemplo mínimo de invocación y respuesta del contrato conservado para `pims-orquestador`:

```json
// Solicitud POST /api/evaluar
{
  "descripcion": "Caso ficticio TRA-001 / ACT-001 / RIE-001: permisos excesivos en cuentas de prueba.",
  "probabilidad": 3,
  "impacto": 4,
  "categorias": ["Datos ficticios"],
  "rol_privacidad": "responsable",
  "exigir_ia": true
}

// Respuesta HTTP 200 (campos principales)
{
  "agente": "Agente de Evaluación de Riesgos de Privacidad",
  "skill": "evaluar_riesgo",
  "evaluacion_id": "55ce044c-2759-469b-a8f1-54b585bdb7c5",
  "version_reporte": "PIMS-RIE-06 / 1.0",
  "probabilidad": 3,
  "impacto": 4,
  "puntaje": 12,
  "nivel": "Alto",
  "llm_disponible": true,
  "modo": "ollama",
  "modelo": "qwen3.5:4b-q4_K_M",
  "reporte_ia_generado": true
}
```

## ANEXO I. Trazabilidad documental

Cada cita verificada conserva la cadena completa de procedencia hasta la fuente en PostgreSQL:

| Tipo de fuente | Campos de trazabilidad conservados | Ruta de cotejo HTTP |
|---|---|---|
| **Documento PIMS (`DOCX`)** | `codigo_documental`, `version`, `sha256`, `fragmento`, `localizador` XML, `seccion`, `simulado`, `aprobacion`, `relevancia`, `similitud` | `/api/fuente-rag/<sha256>/<fragmento>` |
| **ISO/IEC 27701:2025 (OCR)** | `codigo`, `guia`, `version`, `sha256`, `pagina` OCR, `linea`, `estado_ocr`, `correccion_ocr`, `decision_soa`, `version_soa` | `/api/fuente-iso/<codigo>?sha256=<sha256>` |
| **Ley N.º 29733** | `articulo`, `titulo`, `archivo`, `linea`, `sha256` | `/api/fuente-ley/<numero>` |

**[INSERTAR CAPTURA: Respuesta de `/api/fuente-rag/<sha256>/<fragmento>` y consulta 11 en pgAdmin 4 mostrando las 55 citas PIMS verificadas en el historial.]**

## ANEXO J. Evidencia de integración multiagente

- **Evidencia disponible:** lectura verificada del adaptador de riesgos en `pims-orquestador` (`app/adapters.py`, revisión `434f5abaae0e2f8bead538e6695dcac350877487`, documentada en `docs/MANTENIMIENTO_FINAL_PIMS_V3.md` §11) y prueba automatizada de contrato remoto `TestContratoMantenimiento.test_api_remota_conserva_entrada_salida_identidad_y_persistencia` en `tests/test_mantenimiento.py`.
- **Evidencia pendiente:** ejecución distribuida real con el orquestador y los ocho agentes activos simultáneamente.

**[INSERTAR CAPTURA: Evidencia de prueba integrada con `pims-orquestador` (incorporar cuando se ejecute la prueba distribuida conjunta con los demás equipos).]**
