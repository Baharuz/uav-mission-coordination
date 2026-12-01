\set ON_ERROR_STOP on
BEGIN;
-- Serializes cooperating migration runners; all pending migrations commit together.
SELECT pg_advisory_xact_lock(824061209);
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
SELECT EXISTS (SELECT 1 FROM schema_migrations WHERE version = 1) AS applied \gset
\if :applied
\echo '001 already applied'
\else
\ir 001_init.sql
INSERT INTO schema_migrations(version) VALUES (1);
\endif
SELECT EXISTS (SELECT 1 FROM schema_migrations WHERE version = 2) AS applied \gset
\if :applied
\echo '002 already applied'
\else
\ir 002_mission_schema.sql
INSERT INTO schema_migrations(version) VALUES (2);
\endif
COMMIT;
