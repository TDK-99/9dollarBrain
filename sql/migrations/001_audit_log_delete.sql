-- Allow recording deletions in audit_log: new 'delete' action, no new value.
ALTER TABLE audit_log DROP CONSTRAINT audit_log_action_check;
ALTER TABLE audit_log ADD CONSTRAINT audit_log_action_check
    CHECK (action IN ('write', 'edit', 'delete'));
ALTER TABLE audit_log ALTER COLUMN new_value DROP NOT NULL;
