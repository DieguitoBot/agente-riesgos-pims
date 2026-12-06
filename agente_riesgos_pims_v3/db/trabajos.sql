-- Migración incremental v2: trabajos asíncronos de evaluación de riesgos.
-- Ejecutar solo mediante mantenimiento explícito (db.vps); nunca desde rutas HTTP.
-- En VPS, sql_entorno sustituye gestitel_experimental por riesgos.

CREATE TABLE gestitel_experimental.trabajos_evaluacion (
    id uuid PRIMARY KEY,
    evaluacion_objetivo_id uuid NOT NULL UNIQUE,
    evaluacion_id uuid UNIQUE REFERENCES gestitel_experimental.evaluaciones(id),
    estado text NOT NULL CHECK (estado IN (
        'pendiente', 'en_curso', 'completado', 'fallido', 'interrumpido', 'cancelado'
    )),
    actor text NOT NULL CHECK (length(trim(actor)) > 0 AND length(actor) <= 200),
    clave_idempotencia_hash text CHECK (clave_idempotencia_hash IS NULL OR length(clave_idempotencia_hash) = 64),
    huella_entrada text NOT NULL CHECK (length(huella_entrada) = 64),
    entrada jsonb NOT NULL,
    trazabilidad jsonb NOT NULL DEFAULT '{}',
    request_id uuid,
    correlation_id uuid,
    execution_id uuid,
    creado_en timestamptz NOT NULL DEFAULT now(),
    actualizado_en timestamptz NOT NULL DEFAULT now(),
    iniciado_en timestamptz,
    finalizado_en timestamptz,
    latido_en timestamptz,
    expira_en timestamptz,
    worker_id text,
    intentos integer NOT NULL DEFAULT 0 CHECK (intentos >= 0),
    max_intentos integer NOT NULL DEFAULT 1 CHECK (max_intentos BETWEEN 1 AND 3),
    tiempo_maximo_segundos integer NOT NULL DEFAULT 1800 CHECK (tiempo_maximo_segundos BETWEEN 30 AND 7200),
    duracion_segundos double precision CHECK (duracion_segundos IS NULL OR duracion_segundos >= 0),
    cancelacion_solicitada boolean NOT NULL DEFAULT false,
    cancelacion_solicitada_en timestamptz,
    codigo_error text,
    error text,
    detalle_estado text,
    resultado_respaldo jsonb,
    CHECK (evaluacion_id IS NULL OR evaluacion_id = evaluacion_objetivo_id),
    CHECK (estado <> 'en_curso' OR (worker_id IS NOT NULL AND iniciado_en IS NOT NULL AND expira_en IS NOT NULL)),
    CHECK (estado NOT IN ('completado', 'fallido', 'interrumpido', 'cancelado') OR finalizado_en IS NOT NULL),
    CHECK (estado <> 'completado' OR evaluacion_id IS NOT NULL OR resultado_respaldo IS NOT NULL)
);

-- A lo sumo una evaluación asíncrona activa (en_curso) en todo el sistema.
CREATE UNIQUE INDEX trabajos_evaluacion_unico_en_curso
    ON gestitel_experimental.trabajos_evaluacion ((1))
    WHERE estado = 'en_curso';

-- Idempotencia durable asociada a la identidad autorizada y clave de solicitud.
CREATE UNIQUE INDEX trabajos_evaluacion_idempotencia_unica
    ON gestitel_experimental.trabajos_evaluacion (actor, clave_idempotencia_hash)
    WHERE clave_idempotencia_hash IS NOT NULL;

-- Orden FIFO para reclamación del worker.
CREATE INDEX trabajos_evaluacion_pendientes_idx
    ON gestitel_experimental.trabajos_evaluacion (creado_en ASC, id ASC)
    WHERE estado = 'pendiente';

-- Listado reciente y purga de historial terminal.
CREATE INDEX trabajos_evaluacion_creado_idx
    ON gestitel_experimental.trabajos_evaluacion (creado_en DESC);

-- Búsqueda por correlación de trazabilidad.
CREATE INDEX trabajos_evaluacion_correlation_idx
    ON gestitel_experimental.trabajos_evaluacion (correlation_id)
    WHERE correlation_id IS NOT NULL;

CREATE TABLE gestitel_experimental.trabajos_evaluacion_eventos (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trabajo_id uuid NOT NULL REFERENCES gestitel_experimental.trabajos_evaluacion(id) ON DELETE CASCADE,
    estado text NOT NULL CHECK (estado IN (
        'pendiente', 'en_curso', 'completado', 'fallido', 'interrumpido', 'cancelado',
        'cancelacion_solicitada', 'conciliado_completado'
    )),
    creado_en timestamptz NOT NULL DEFAULT now(),
    worker_id text,
    detalle text NOT NULL DEFAULT ''
);

CREATE INDEX trabajos_evaluacion_eventos_trabajo_idx
    ON gestitel_experimental.trabajos_evaluacion_eventos (trabajo_id, id ASC);
