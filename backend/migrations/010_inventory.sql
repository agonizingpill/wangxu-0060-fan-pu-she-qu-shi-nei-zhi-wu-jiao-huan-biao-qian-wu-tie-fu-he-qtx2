CREATE TABLE exchange_origins (
    origin text PRIMARY KEY, donor_badge text NOT NULL, source_stub text NOT NULL UNIQUE,
    growth_form text NOT NULL CHECK(growth_form IN ('fern','succulent','trailing'))
);
CREATE TABLE pots (
    pot text PRIMARY KEY, origin text NOT NULL REFERENCES exchange_origins(origin),
    location text NOT NULL, tag text NOT NULL UNIQUE,
    CHECK(length(tag)>=3)
);
