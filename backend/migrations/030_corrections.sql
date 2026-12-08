CREATE TABLE donor_attestations (
    origin text PRIMARY KEY REFERENCES exchange_origins(origin),
    donor_badge text NOT NULL, source_stub text NOT NULL, witness text NOT NULL,
    attested_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE board_updates (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    origin text NOT NULL REFERENCES donor_attestations(origin),
    act_ref text NOT NULL UNIQUE, reviewed_by text NOT NULL, signed_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE board_update_lines (
    board bigint NOT NULL REFERENCES board_updates(seq), pot text NOT NULL REFERENCES pots(pot),
    alert text UNIQUE NOT NULL REFERENCES label_alerts(code),
    assessment bigint NOT NULL REFERENCES shape_assessments(id),
    old_tag text NOT NULL, updated_tag text NOT NULL, PRIMARY KEY(board,pot)
);
