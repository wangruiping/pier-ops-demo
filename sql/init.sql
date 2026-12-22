CREATE TABLE IF NOT EXISTS stations (
    space text NOT NULL, id text NOT NULL, name text NOT NULL, area text NOT NULL,
    lat float8 NOT NULL, lng float8 NOT NULL, capacity int NOT NULL CHECK(capacity >= 0),
    open_quota int NOT NULL CHECK (open_quota BETWEEN 0 AND capacity),
    PRIMARY KEY(space,id)
);
CREATE TABLE IF NOT EXISTS slots (
    space text NOT NULL, station_id text NOT NULL, slot_start timestamptz NOT NULL,
    capacity integer NOT NULL CHECK (capacity > 0), reserved integer NOT NULL DEFAULT 0,
    PRIMARY KEY(space,station_id,slot_start),
    CHECK (reserved BETWEEN 0 AND capacity),
    FOREIGN KEY (space,station_id) REFERENCES stations(space,id)
);
CREATE TABLE IF NOT EXISTS candidates (
    space text NOT NULL, id uuid NOT NULL, serial int NOT NULL,
    name_token text NOT NULL, phone_token text NOT NULL, birth_ym text NOT NULL,
    area_text text NOT NULL, job_type text NOT NULL, has_ebike boolean,
    start_text text NOT NULL, experience_text text NOT NULL, health_cert text NOT NULL,
    source_channel text NOT NULL, station_id text NOT NULL, assignee text NOT NULL,
    status text NOT NULL CHECK (status IN ('new','collecting','complete','booked','interviewed','hired','rejected','handoff')),
    consent_version text NOT NULL, consent_at timestamptz NOT NULL DEFAULT now(),
    retention_until timestamptz NOT NULL DEFAULT now()+interval '30 days',
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(space,id), UNIQUE(space,phone_token), UNIQUE(space,serial),
    FOREIGN KEY (space,station_id) REFERENCES stations(space,id)
);
CREATE TABLE IF NOT EXISTS interviews (
    space text NOT NULL, id uuid NOT NULL, candidate_id uuid NOT NULL,
    station_id text NOT NULL, slot_start timestamptz NOT NULL,
    status text NOT NULL CHECK(status IN ('booked','cancelled','done','no_show')),
    PRIMARY KEY(space,id),
    FOREIGN KEY(space,candidate_id) REFERENCES candidates(space,id),
    FOREIGN KEY(space,station_id,slot_start) REFERENCES slots(space,station_id,slot_start)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_candidate ON interviews(space,candidate_id) WHERE status='booked';
CREATE TABLE IF NOT EXISTS history (
    position bigserial PRIMARY KEY, space text NOT NULL, subject text NOT NULL,
    actor text NOT NULL, category text NOT NULL, details jsonb NOT NULL,
    stamp timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS outbox (
    seq bigserial PRIMARY KEY, id uuid UNIQUE NOT NULL, space text NOT NULL, message text NOT NULL,
    attempts integer NOT NULL DEFAULT 0, sent_at timestamptz, last_status int,
    next_attempt timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS inbox (
    id uuid PRIMARY KEY, space text NOT NULL, kind text NOT NULL, received_at timestamptz NOT NULL DEFAULT now()
);
