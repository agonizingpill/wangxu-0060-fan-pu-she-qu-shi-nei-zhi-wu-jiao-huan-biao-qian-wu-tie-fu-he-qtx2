CREATE TABLE reference_shapes (
    ref text PRIMARY KEY, growth_form text NOT NULL CHECK(growth_form IN('fern','succulent','trailing')),
    leaflet_ratio real NOT NULL CHECK(leaflet_ratio BETWEEN 0 AND 1),
    thickness real NOT NULL CHECK(thickness BETWEEN 0 AND 1),
    edge_variation real NOT NULL CHECK(edge_variation BETWEEN 0 AND 1)
);
CREATE TABLE label_alerts (
    code text PRIMARY KEY, pot text NOT NULL REFERENCES pots(pot),
    observed_tag text NOT NULL, reader text NOT NULL,
    leaflet_ratio real NOT NULL CHECK(leaflet_ratio BETWEEN 0 AND 1),
    thickness real NOT NULL CHECK(thickness BETWEEN 0 AND 1),
    edge_variation real NOT NULL CHECK(edge_variation BETWEEN 0 AND 1),
    status text NOT NULL DEFAULT 'open' CHECK(status IN ('open','replaced'))
);
CREATE UNIQUE INDEX one_open_alert_per_pot ON label_alerts(pot) WHERE status='open';
CREATE TABLE shape_assessments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, alert text NOT NULL REFERENCES label_alerts(code),
    options jsonb NOT NULL, captures int NOT NULL CHECK(captures>=24), sample_hash char(64) NOT NULL
);
