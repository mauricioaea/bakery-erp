-- ============================================================
-- Migracion: un cierre de caja repetido no debe duplicar el saldo
-- Fecha: 2026-12-10
-- Aplica a: TODOS los schemas tenant_<id> existentes (se detectan solos)
-- Tenants nuevos: ya nacen con esto (crear_tablas_en_orden en app.py)
--
-- monto_aplicado_saldo: cuanto sumo ese cierre al saldo bancario.
--   NULL = cierre anterior a esta migracion (no se conoce el dato).
-- Indice unico: un solo cierre por panaderia y fecha.
--
-- Idempotente y atomica: si un tenant falla, no se aplica en ninguno.
-- ============================================================
DO $$
DECLARE
    esquema TEXT;
BEGIN
    FOR esquema IN
        SELECT n.nspname
        FROM pg_namespace n
        JOIN pg_class c ON c.relnamespace = n.oid
        WHERE n.nspname ~ '^tenant_[0-9]+$'
          AND c.relname = 'registros_diarios'
          AND c.relkind = 'r'
        ORDER BY n.nspname
    LOOP
        EXECUTE format(
            'ALTER TABLE %I.registros_diarios ADD COLUMN IF NOT EXISTS monto_aplicado_saldo FLOAT',
            esquema);
        EXECUTE format(
            'CREATE UNIQUE INDEX IF NOT EXISTS uq_registros_diarios_panaderia_fecha ON %I.registros_diarios (panaderia_id, fecha)',
            esquema);
        RAISE NOTICE 'OK: %', esquema;
    END LOOP;
END $$;
