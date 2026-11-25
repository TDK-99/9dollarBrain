-- Update and delete templates (psycopg2 named parameters, bound by the driver).
-- Run each with its audit row in the same transaction.

-- name: update_info
UPDATE info
SET category = %(category)s,
    title = %(title)s,
    info = %(info)s,
    updated_at = CURRENT_TIMESTAMP AT TIME ZONE 'UTC'
WHERE id = %(id)s;

-- name: update_contact
UPDATE contact
SET category = %(category)s,
    name = %(name)s,
    attributes = %(attributes)s,
    info = %(info)s,
    updated_at = CURRENT_TIMESTAMP AT TIME ZONE 'UTC'
WHERE id = %(id)s;

-- name: delete_info
DELETE FROM info WHERE id = %(id)s;

-- name: delete_contact
DELETE FROM contact WHERE id = %(id)s;

-- name: insert_audit_change
INSERT INTO audit_log (table_name, record_id, action, old_value, new_value)
VALUES (%(table_name)s, %(record_id)s, %(action)s, %(old_value)s, %(new_value)s);
