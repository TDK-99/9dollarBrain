-- Read templates (psycopg2 named parameters, bound by the driver).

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
WHERE id = ANY(%(ids)s)
ORDER BY category, title;

-- name: contact_by_ids
SELECT id, category, name, attributes, info
FROM contact
WHERE id = ANY(%(ids)s)
ORDER BY category, name;
