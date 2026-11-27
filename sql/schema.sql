-- Tables of the second_brain database (TiDB, MySQL-compatible). Run once per
-- environment, one statement at a time. Sessions run in UTC (see src/db.py).
-- CHECK constraints are documentation only: TiDB does not enforce them unless
-- tidb_enable_check_constraint is ON, so the code restricts these values.

-- INFO domain -> category : title : info
CREATE TABLE IF NOT EXISTS info (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    category    VARCHAR(50) NOT NULL,
    title       VARCHAR(255) NOT NULL,
    info        TEXT NOT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_info_category_title (category, title)
);

-- CRM domain -> category : attributes : info
CREATE TABLE IF NOT EXISTS contact (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    category    VARCHAR(50) NOT NULL,
    name        VARCHAR(255) NOT NULL,
    attributes  TEXT,
    info        TEXT,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_contact_category_name (category, name)
);

-- One row per write/edit/delete
CREATE TABLE IF NOT EXISTS audit_log (
    id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    table_name  VARCHAR(20) NOT NULL CHECK (table_name IN ('info', 'contact')),
    record_id   BIGINT NOT NULL,
    action      VARCHAR(10) NOT NULL CHECK (action IN ('write', 'edit', 'delete')),
    old_value   MEDIUMTEXT,
    new_value   MEDIUMTEXT,             -- NULL for delete
    changed_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
