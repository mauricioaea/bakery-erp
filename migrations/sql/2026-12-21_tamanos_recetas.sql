-- ============================================================
-- Migracion: varios tamanos de una misma torta
-- Fecha: 2026-12-21
-- Aplica a: TODOS los schemas tenant_<id> existentes (se detectan solos)
--
-- tamano_de_id: en la receta de un tamano, cual es la receta principal. NULL en las demas
-- tamano_parte: cuanta mezcla lleva frente a UNA torta de la principal (0.5 = la mitad)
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
            ADD COLUMN IF NOT EXISTS tamano_de_id INTEGER REFERENCES %I.recetas(id),
            ADD COLUMN IF NOT EXISTS tamano_parte FLOAT', r.esquema, r.esquema);
        RAISE NOTICE 'OK: %', r.esquema;
    END LOOP;
END $$;
