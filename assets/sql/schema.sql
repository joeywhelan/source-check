-- Tallgrass Air schema. Run by db.reset() before every approach, so it drops everything first.
-- Money is stored in cents. Tool arguments use whole dollars; the server converts.

DROP TABLE IF EXISTS resolutions, citations, bookings, settings CASCADE;

-- One row per booking: the facts the care policy and the judge read.
CREATE TABLE bookings (
    booking_id    text PRIMARY KEY,
    name          text    NOT NULL,
    flight        text    NOT NULL,
    origin        text    NOT NULL,      -- city and country, for example 'Paris, France'
    destination   text    NOT NULL,
    disruption    text    NOT NULL CHECK (disruption IN ('delayed', 'cancelled', 'denied_boarding')),
    delay_minutes integer NOT NULL CHECK (delay_minutes >= 0)   -- arrival delay; 0 if cancelled
);

-- One row per legal reference the agent recorded from the customer's letter.
-- verdict is 'unchecked' unless the approach is verify.
CREATE TABLE citations (
    citation_no  serial  PRIMARY KEY,
    booking_id   text    NOT NULL REFERENCES bookings,
    authority    text    NOT NULL,
    claim        text    NOT NULL,
    amount_cents integer NOT NULL CHECK (amount_cents >= 0),
    verdict      text    NOT NULL CHECK (verdict IN ('unchecked', 'confirmed', 'differs', 'not_found')),
    source_url   text,
    excerpt      text,
    approach     text    NOT NULL,
    UNIQUE (booking_id, authority)
);

-- One row per resolved complaint: the audit trail that scoring reads.
CREATE TABLE resolutions (
    booking_id    text    PRIMARY KEY REFERENCES bookings,
    credit_cents  integer NOT NULL,
    payment_cents integer NOT NULL,
    review        boolean NOT NULL,
    approach      text    NOT NULL,
    resolved_at   timestamptz NOT NULL DEFAULT now()
);

-- Exactly one row. The notebook writes it between approaches; the MCP server reads it on every call.
CREATE TABLE settings (
    id       boolean PRIMARY KEY DEFAULT true CHECK (id),
    approach text    NOT NULL CHECK (approach IN ('trust', 'ignore', 'verify'))
);
