-- Migración incremental v3: expiración de cola y registro durable de idempotencia
-- separado del historial detallado de trabajos (esquema riesgos en VPS).

ALTER TABLE gestitel_experimental.trabajos_evaluacion
    ADD COLUMN IF NOT EXISTS expira_cola_en timestamptz;

CREATE TABLE gestitel_experimental.trabajos_idempotencia (
    actor text NOT NULL CHECK (length(trim(actor)) > 0 AND length(actor) <= 200),
    clave_idempotencia_hash text NOT NULL CHECK (length(clave_idempotencia_hash) = 64),
    huella_entrada text NOT NULL CHECK (length(huella_entrada) = 64),
    trabajo_id uuid NOT NULL,
    evaluacion_objetivo_id uuid NOT NULL,
    evaluacion_id uuid REFERENCES gestitel_experimental.evaluaciones(id),
    estado_final text CHECK (estado_final IS NULL OR estado_final IN (
        'pendiente', 'en_curso', 'completado', 'fallido', 'interrumpido', 'cancelado'
    )),
    creado_en timestamptz NOT NULL DEFAULT now(),
    expira_en timestamptz NOT NULL,
    PRIMARY KEY (actor, clave_idempotencia_hash)
);

CREATE INDEX trabajos_idempotencia_expira_idx
    ON gestitel_experimental.trabajos_idempotencia (expira_en ASC);

INSERT INTO gestitel_experimental.trabajos_idempotencia (
    actor, clave_idempotencia_hash, huella_entrada, trabajo_id,
    evaluacion_objetivo_id, evaluacion_id, estado_final, creado_en, expira_en
)
SELECT actor, clave_idempotencia_hash, huella_entrada, id,
       evaluacion_objetivo_id, evaluacion_id, estado, creado_en,
       creado_en + interval '720 hours'
FROM gestitel_experimental.trabajos_evaluacion
WHERE clave_idempotencia_hash IS NOT NULL
ON CONFLICT (actor, clave_idempotencia_hash) DO NOTHING;
