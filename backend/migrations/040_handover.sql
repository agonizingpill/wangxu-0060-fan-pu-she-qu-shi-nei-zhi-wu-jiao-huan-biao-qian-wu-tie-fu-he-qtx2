-- Shift handover sheets: immutable snapshots of pending alerts with the
-- QDA triage score, the physical-verification list (<=45 pots) and the
-- supplementary-signing list (evidence ready for the existing board entry).

ALTER TABLE label_alerts
    ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();

CREATE TABLE handover_batches (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ref text NOT NULL UNIQUE,
    idempotency_key text UNIQUE,
    fingerprint text NOT NULL UNIQUE,
    scope_origin text REFERENCES exchange_origins(origin),
    status text NOT NULL DEFAULT 'sealed' CHECK (status IN ('sealed')),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    cutoff_at timestamptz NOT NULL DEFAULT now(),
    verify_limit int NOT NULL CHECK (verify_limit BETWEEN 1 AND 45),
    total_alerts int NOT NULL CHECK (total_alerts >= 0),
    verify_count int NOT NULL CHECK (verify_count >= 0),
    supplement_count int NOT NULL CHECK (supplement_count >= 0),
    scoring jsonb NOT NULL
);

CREATE TABLE handover_items (
    batch bigint NOT NULL REFERENCES handover_batches(seq) ON DELETE CASCADE,
    alert text NOT NULL REFERENCES label_alerts(code),
    origin text NOT NULL REFERENCES exchange_origins(origin),
    pot text NOT NULL REFERENCES pots(pot),
    rank int NOT NULL CHECK (rank >= 1),
    score real NOT NULL CHECK (score BETWEEN 0 AND 1),
    origin_probability real NOT NULL CHECK (origin_probability BETWEEN 0 AND 1),
    top_probability real NOT NULL CHECK (top_probability BETWEEN 0 AND 1),
    margin real NOT NULL CHECK (margin BETWEEN 0 AND 1),
    top_form text NOT NULL CHECK (top_form IN ('fern','succulent','trailing')),
    lineage_match boolean NOT NULL,
    signable boolean NOT NULL,
    in_verification boolean NOT NULL,
    in_supplement boolean NOT NULL,
    assessment bigint REFERENCES shape_assessments(id),
    payload jsonb NOT NULL,
    PRIMARY KEY (batch, alert),
    UNIQUE (batch, rank)
);

CREATE INDEX handover_items_batch_rank ON handover_items(batch, rank);
CREATE INDEX handover_items_origin_rank ON handover_items(batch, origin, rank);
CREATE INDEX handover_batches_created ON handover_batches(seq DESC);
