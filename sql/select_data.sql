-- Read templates (pymysql named parameters, bound by the driver).
-- %(ids)s must be a non-empty list: pymysql expands it to (1, 2, ...).

-- name: info_catalog
SELECT id, category, title, info
FROM info
ORDER BY category, title;

-- name: contact_catalog
SELECT id, category, name, attributes, info
FROM contact
ORDER BY category, name;

-- name: info_by_ids
SELECT id, category, title, info
FROM info
WHERE id IN %(ids)s
ORDER BY category, title;

-- name: contact_by_ids
SELECT id, category, name, attributes, info
FROM contact
WHERE id IN %(ids)s
ORDER BY category, name;
