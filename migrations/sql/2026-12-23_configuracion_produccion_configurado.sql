-- ============================================================
-- Migracion: saber si el panadero ya puso el minimo de un producto
-- Fecha: 2026-12-23
-- Aplica a: TODOS los schemas tenant_<id> existentes (se detectan solos)
--
-- configurado: TRUE cuando el panadero guardo el minimo en "Configurar".
-- Los productos con el minimo, objetivo y maximo que pone el sistema (10 / 50 / 100)
-- quedan "sin configurar"; los que tienen otros valores, configurados.
-- (La rotacion diaria no cuenta: el sistema la recalcula solo con las ventas.)
--
-- Idempotente y atomica: si algo falla, no se aplica en ninguno.
-- ============================================================
DO $$
DECLARE
    r RECORD;
BEGIN
    FOR r IN
        SELECT n.nspname AS esquema
        FROM pg_class t
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname ~ '^tenant_[0-9]+$' AND t.relname = 'configuracion_produccion' AND t.relkind = 'r'
        ORDER BY 1
    LOOP
        EXECUTE format('ALTER TABLE %I.configuracion_produccion
            ADD COLUMN IF NOT EXISTS configurado BOOLEAN NOT NULL DEFAULT FALSE', r.esquema);
        EXECUTE format('UPDATE %I.configuracion_produccion SET configurado = TRUE
            WHERE NOT configurado AND (stock_minimo IS DISTINCT FROM 10 OR stock_maximo IS DISTINCT FROM 100
               OR stock_objetivo IS DISTINCT FROM 50)', r.esquema);
        RAISE NOTICE 'OK: %', r.esquema;
    END LOOP;
END $$;
