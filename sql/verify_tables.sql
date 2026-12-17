-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 01 | Schema inspection (auxiliary)
-- PURPOSE: List public base tables to verify schema installation.
-- REQUIRES: 01; read-only.
-- ============================================================================

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
	AND table_type = 'BASE TABLE'
ORDER BY table_name;