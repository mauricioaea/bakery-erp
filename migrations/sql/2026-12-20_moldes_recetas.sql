-- ============================================================
-- Migracion: moldes en las recetas (tortas, ponques, pan de molde)
-- Fecha: 2026-12-20
-- Aplica a: TODOS los schemas tenant_<id> existentes (se detectan solos)
--
-- moldes_por_mezcla: cuantos moldes llena la mezcla. NULL = se divide por peso (como siempre)
-- molde_libras:      tamano comercial del molde (0.25 a 2). NULL con moldes = "Otro"
-- molde_nombre:      como llama el panadero a su molde cuando elige "Otro"
--
-- Solo agrega columnas vacias: ninguna receta existente cambia.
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
        WHERE n.nspname ~ '^tenant_[0-9]+$' AND t.relname = 'recetas' AND t.relkind = 'r'
        ORDER BY 1
    LOOP
        EXECUTE format('ALTER TABLE %I.recetas
            ADD COLUMN IF NOT EXISTS moldes_por_mezcla INTEGER,
            ADD COLUMN IF NOT EXISTS molde_libras FLOAT,
            ADD COLUMN IF NOT EXISTS molde_nombre VARCHAR(50)', r.esquema);
        RAISE NOTICE 'OK: %', r.esquema;
    END LOOP;
END $$;
