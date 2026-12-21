-- ============================================================
-- Migracion: porciones de torta ("Partir torta")
-- Fecha: 2026-12-21
-- Aplica a: TODOS los schemas tenant_<id> existentes (se detectan solos)
--
-- torta_id:             en el producto "Porcion de ...", de que torta sale. NULL en los demas
-- porciones_habituales: en cuantas porciones se partio la ultima vez (se propone la siguiente)
--
-- Solo agrega columnas vacias: ningun producto, precio ni inventario cambia.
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
        WHERE n.nspname ~ '^tenant_[0-9]+$' AND t.relname = 'productos' AND t.relkind = 'r'
        ORDER BY 1
    LOOP
        EXECUTE format('ALTER TABLE %I.productos
            ADD COLUMN IF NOT EXISTS torta_id INTEGER REFERENCES %I.productos(id),
            ADD COLUMN IF NOT EXISTS porciones_habituales INTEGER', r.esquema, r.esquema);
        RAISE NOTICE 'OK: %', r.esquema;
    END LOOP;
END $$;
