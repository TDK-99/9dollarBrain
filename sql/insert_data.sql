-- Insert templates (pymysql named parameters: values are bound by the driver,
-- never formatted into the text). Execute one block at a time, then audit_log in
-- the same transaction. The new id comes from cursor.lastrowid. A duplicate
-- raises IntegrityError 1062.

-- name: insert_info
INSERT INTO info (category, title, info)
VALUES (%(category)s, %(title)s, %(info)s);

-- name: insert_contact
INSERT INTO contact (category, name, attributes, info)
VALUES (%(category)s, %(name)s, %(attributes)s, %(info)s);

-- name: insert_audit_log
INSERT INTO audit_log (table_name, record_id, action, old_value, new_value)
VALUES (%(table_name)s, %(record_id)s, 'write', NULL, %(new_value)s);
