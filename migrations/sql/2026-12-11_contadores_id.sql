-- ============================================================
-- Migracion: poner al dia los contadores de ID (secuencias) atrasados
-- Fecha: 2026-12-11
-- Aplica a: TODOS los schemas tenant_<id> existentes (se detectan solos)
--
-- Causa: los datos antiguos de tenant_1 se copiaron con sus ID ya puestos
-- y los contadores no se movieron. PostgreSQL entregaba un ID ya usado y
-- el INSERT fallaba por llave duplicada.
--
-- Solo adelanta contadores atrasados; nunca los retrocede ni toca datos.
-- Idempotente y atomica: si algo falla, no se aplica en ninguno.
-- ============================================================
DO $$
DECLARE
    r RECORD;
    maximo BIGINT;
    siguiente BIGINT;
    corregidos INTEGER := 0;
BEGIN
    FOR r IN
        SELECT n.nspname AS esquema, t.relname AS tabla, a.attname AS columna,
               sn.nspname AS seq_esquema, s.relname AS seq
        FROM pg_attrdef d
        JOIN pg_class t ON t.oid = d.adrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = d.adnum
        JOIN pg_depend dep ON dep.classid = 'pg_attrdef'::regclass AND dep.objid = d.oid
                          AND dep.refclassid = 'pg_class'::regclass
        JOIN pg_class s ON s.oid = dep.refobjid AND s.relkind = 'S'
        JOIN pg_namespace sn ON sn.oid = s.relnamespace
        WHERE n.nspname ~ '^tenant_[0-9]+$'
          AND sn.nspname = n.nspname
        ORDER BY 1, 2
    LOOP
        -- Nadie inserta mientras se compara y corrige esta tabla
        EXECUTE format('LOCK TABLE %I.%I IN SHARE ROW EXCLUSIVE MODE', r.esquema, r.tabla);
        EXECUTE format('SELECT COALESCE(MAX(%I), 0) FROM %I.%I', r.columna, r.esquema, r.tabla) INTO maximo;
        EXECUTE format('SELECT CASE WHEN is_called THEN last_value + 1 ELSE last_value END FROM %I.%I',
                       r.seq_esquema, r.seq) INTO siguiente;
        IF siguiente <= maximo THEN
            EXECUTE format('ALTER SEQUENCE %I.%I RESTART WITH %s', r.seq_esquema, r.seq, maximo + 1);
            corregidos := corregidos + 1;
            RAISE NOTICE 'CORREGIDO: %.% (% -> %)', r.esquema, r.tabla, siguiente, maximo + 1;
        END IF;
    END LOOP;
    RAISE NOTICE 'Total contadores corregidos: %', corregidos;
END $$;
