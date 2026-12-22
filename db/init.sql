-- Smart Transit database schema.
-- Runs automatically the first time the PostgreSQL data volume is created.
-- Keep in sync with k8s/02-postgres-init-configmap.yaml.

CREATE TABLE IF NOT EXISTS bookings (
    id             SERIAL PRIMARY KEY,
    passenger_name VARCHAR(100) NOT NULL,
    origin         VARCHAR(100) NOT NULL,
    destination    VARCHAR(100) NOT NULL,
    travel_date    DATE         NOT NULL,
    ticket_code    UUID         NOT NULL UNIQUE,
    used           BOOLEAN      NOT NULL DEFAULT FALSE,
    used_at        TIMESTAMPTZ,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS validations (
    id           SERIAL PRIMARY KEY,
    ticket_code  VARCHAR(64)  NOT NULL,
    result       VARCHAR(16)  NOT NULL CHECK (result IN ('ACCEPTED', 'REJECTED', 'INVALID')),
    validated_at TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_validations_ticket ON validations (ticket_code);
