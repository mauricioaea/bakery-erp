-- ============================================================
-- Migracion: conciliar un deposito suma su monto al saldo bancario
-- Fecha: 2026-12-11
-- Aplica a: TODOS los schemas tenant_<id> existentes (se detectan solos)
-- Tenants nuevos: ya nacen con esto (crear_tablas_en_orden en app.py)
--
-- monto_aplicado_saldo: cuanto sumo ese deposito al saldo bancario.
--   NULL = sin conciliar, o conciliado antes de esta migracion (no sumo).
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
          AND c.relname = 'depositos_bancarios'
          AND c.relkind = 'r'
        ORDER BY n.nspname
    LOOP
        EXECUTE format(
            'ALTER TABLE %I.depositos_bancarios ADD COLUMN IF NOT EXISTS monto_aplicado_saldo FLOAT',
            esquema);
        RAISE NOTICE 'OK: %', esquema;
    END LOOP;
END $$;
