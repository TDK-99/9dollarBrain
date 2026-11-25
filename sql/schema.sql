-- Tables of the second_brain database. Run once per environment.
-- Timestamps are stored in UTC.

-- INFO domain -> category : title : info
CREATE TABLE info (
    id          BIGSERIAL PRIMARY KEY,
    category    TEXT NOT NULL,
    title       TEXT NOT NULL,
    info        TEXT NOT NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'UTC'),
    updated_at  TIMESTAMP NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'UTC'),
    UNIQUE (category, title)
);

-- CRM domain -> category : attributes : info
CREATE TABLE contact (
    id          BIGSERIAL PRIMARY KEY,
    category    TEXT NOT NULL,
    name        TEXT NOT NULL,
    attributes  TEXT,
    info        TEXT,
    created_at  TIMESTAMP NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'UTC'),
    updated_at  TIMESTAMP NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'UTC'),
    UNIQUE (category, name)
);

-- One row per write/edit/delete
CREATE TABLE audit_log (
    id          BIGSERIAL PRIMARY KEY,
    table_name  TEXT NOT NULL CHECK (table_name IN ('info', 'contact')),
    record_id   BIGINT NOT NULL,
    action      TEXT NOT NULL CHECK (action IN ('write', 'edit', 'delete')),
    old_value   TEXT,
    new_value   TEXT,                   -- NULL for delete
    changed_at  TIMESTAMP NOT NULL DEFAULT (CURRENT_TIMESTAMP AT TIME ZONE 'UTC')
);
