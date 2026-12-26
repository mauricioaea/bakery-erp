-- ============================================================
-- Migracion: llaves foraneas faltantes en tenants antiguos
-- Fecha: 2026-12-26
-- Aplica a: TODOS los schemas tenant_<id> existentes (se detectan solos)
--
-- Causa: tenant_1 (11 de 79) y tenant_27 (76 de 79) se crearon antes de
-- que crear_tablas_en_orden() definiera las llaves foraneas. Sin ellas la
-- base acepta datos huerfanos (p. ej. detalle_venta de ventas borradas).
-- Los tenants creados con crear_tenant_saas() ya nacen con las 79.
--
-- La lista es la de un tenant nuevo (tenant_34). Solo agrega las que
-- faltan: si la columna ya tiene una llave foranea, o la tabla/columna no
-- existe en ese tenant, no hace nada (lo avisa con NOTICE).
--
-- Cada llave se crea NOT VALID (protege los datos nuevos desde ya) y luego
-- se valida contra los datos existentes. Si hay datos viejos huerfanos
-- (servidor de produccion), la llave queda activa para lo nuevo, se avisa
-- con NOTICE y NO se borra ningun dato.
--
-- Idempotente y atomica: si algo inesperado falla, no se aplica en ninguno.
-- Uso: psql -U postgres -p 5433 -h localhost -d panaderia_master -f migrations/sql/2026-12-26_llaves_foraneas.sql
-- ============================================================
DO $$
DECLARE
    esq TEXT;
    r RECORD;
    agregadas INTEGER := 0;
    sin_validar INTEGER := 0;
BEGIN
    FOR esq IN
        SELECT nspname FROM pg_namespace WHERE nspname ~ '^tenant_[0-9]+$' ORDER BY 1
    LOOP
        FOR r IN
            SELECT * FROM (VALUES
        ('activos_fijos', 'panaderia_id', 'panaderias', 'id', 'activos_fijos_panaderia_id_fkey', ''),
        ('bajas_inventario', 'panaderia_id', 'panaderias', 'id', 'bajas_inventario_panaderia_id_fkey', ''),
        ('bajas_inventario', 'producto_id', 'productos', 'id', 'bajas_inventario_producto_id_fkey', ''),
        ('bajas_inventario', 'usuario_id', 'usuarios', 'id', 'bajas_inventario_usuario_id_fkey', ''),
        ('categorias', 'panaderia_id', 'panaderias', 'id', 'categorias_panaderia_id_fkey', ''),
        ('clientes', 'panaderia_id', 'panaderias', 'id', 'clientes_panaderia_id_fkey', ''),
        ('compras', 'panaderia_id', 'panaderias', 'id', 'compras_panaderia_id_fkey', ''),
        ('compras_externas', 'panaderia_id', 'panaderias', 'id', 'compras_externas_panaderia_id_fkey', ''),
        ('compras_externas', 'producto_externo_id', 'productos_externos', 'id', 'compras_externas_producto_externo_id_fkey', ''),
        ('compras_externas', 'proveedor_id', 'proveedor', 'id', 'compras_externas_proveedor_id_fkey', ''),
        ('compras_externas', 'usuario_id', 'usuarios', 'id', 'compras_externas_usuario_id_fkey', ''),
        ('configuracion_panaderia', 'panaderia_id', 'panaderias', 'id', 'configuracion_panaderia_panaderia_id_fkey', ''),
        ('configuracion_produccion', 'panaderia_id', 'panaderias', 'id', 'configuracion_produccion_panaderia_id_fkey', ''),
        ('configuracion_sistema', 'panaderia_id', 'panaderias', 'id', 'configuracion_sistema_panaderia_id_fkey', ''),
        ('consecutivos_pos', 'panaderia_id', 'panaderias', 'id', 'consecutivos_pos_panaderia_id_fkey', ''),
        ('control_vida_util', 'panaderia_id', 'panaderias', 'id', 'control_vida_util_panaderia_id_fkey', ''),
        ('control_vida_util', 'producto_id', 'productos', 'id', 'control_vida_util_producto_id_fkey', ''),
        ('depositos_bancarios', 'panaderia_id', 'panaderias', 'id', 'depositos_bancarios_panaderia_id_fkey', ''),
        ('depositos_bancarios', 'usuario_id', 'usuarios', 'id', 'depositos_bancarios_usuario_id_fkey', ''),
        ('detalle_compras', 'compra_id', 'compras', 'id', 'detalle_compras_compra_id_fkey', ''),
        ('detalle_compras', 'panaderia_id', 'panaderias', 'id', 'detalle_compras_panaderia_id_fkey', ''),
        ('detalle_venta', 'panaderia_id', 'panaderias', 'id', 'detalle_venta_panaderia_id_fkey', ''),
        ('detalle_venta', 'producto_externo_id', 'productos_externos', 'id', 'detalle_venta_producto_externo_id_fkey', ''),
        ('detalle_venta', 'producto_id', 'productos', 'id', 'detalle_venta_producto_id_fkey', ''),
        ('detalle_venta', 'venta_id', 'ventas', 'id', 'detalle_venta_venta_id_fkey', ''),
        ('facturas', 'panaderia_id', 'panaderias', 'id', 'facturas_panaderia_id_fkey', ''),
        ('facturas', 'venta_id', 'ventas', 'id', 'facturas_venta_id_fkey', ''),
        ('gastos', 'panaderia_id', 'panaderias', 'id', 'gastos_panaderia_id_fkey', ''),
        ('gastos', 'usuario_id', 'usuarios', 'id', 'gastos_usuario_id_fkey', ''),
        ('historial_compras', 'materia_prima_id', 'materias_primas', 'id', 'historial_compras_materia_prima_id_fkey', ''),
        ('historial_compras', 'panaderia_id', 'panaderias', 'id', 'historial_compras_panaderia_id_fkey', ''),
        ('historial_compras', 'usuario_id', 'usuarios', 'id', 'historial_compras_usuario_id_fkey', ''),
        ('historial_inventario', 'orden_produccion_id', 'ordenes_produccion', 'id', 'fk_historial_inventario_orden_produccion', ''),
        ('historial_inventario', 'materia_prima_id', 'materias_primas', 'id', 'historial_inventario_materia_prima_id_fkey', ''),
        ('historial_inventario', 'panaderia_id', 'panaderias', 'id', 'historial_inventario_panaderia_id_fkey', ''),
        ('historial_inventario', 'producto_id', 'productos', 'id', 'historial_inventario_producto_id_fkey', ''),
        ('historial_inventario', 'usuario_id', 'usuarios', 'id', 'historial_inventario_usuario_id_fkey', ''),
        ('historial_mantenimientos', 'activo_fijo_id', 'activos_fijos', 'id', 'historial_mantenimientos_activo_fijo_id_fkey', ''),
        ('historial_mantenimientos', 'panaderia_id', 'panaderias', 'id', 'historial_mantenimientos_panaderia_id_fkey', ''),
        ('historial_precios_recetas', 'receta_id', 'recetas', 'id', 'historial_precios_recetas_receta_id_fkey', ''),
        ('historial_precios_recetas', 'usuario_id', 'usuarios', 'id', 'historial_precios_recetas_usuario_id_fkey', ''),
        ('historial_rotacion_producto', 'panaderia_id', 'panaderias', 'id', 'historial_rotacion_producto_panaderia_id_fkey', ''),
        ('historial_rotacion_producto', 'producto_id', 'productos', 'id', 'historial_rotacion_producto_producto_id_fkey', ''),
        ('jornadas_ventas', 'panaderia_id', 'panaderias', 'id', 'jornadas_ventas_panaderia_id_fkey', ''),
        ('logs_sistema', 'panaderia_id', 'panaderias', 'id', 'logs_sistema_panaderia_id_fkey', ''),
        ('logs_sistema', 'usuario_id', 'usuarios', 'id', 'logs_sistema_usuario_id_fkey', ''),
        ('materias_primas', 'panaderia_id', 'panaderias', 'id', 'materias_primas_panaderia_id_fkey', ''),
        ('ordenes_produccion', 'panaderia_id', 'panaderias', 'id', 'ordenes_produccion_panaderia_id_fkey', ''),
        ('ordenes_produccion', 'receta_id', 'recetas', 'id', 'ordenes_produccion_receta_id_fkey', ''),
        ('ordenes_produccion', 'usuario_creacion_id', 'usuarios', 'id', 'ordenes_produccion_usuario_creacion_id_fkey', ''),
        ('pagos_individuales', 'panaderia_id', 'panaderias', 'id', 'pagos_individuales_panaderia_id_fkey', ''),
        ('pagos_individuales', 'proveedor_id', 'proveedor', 'id', 'pagos_individuales_proveedor_id_fkey', ''),
        ('pagos_individuales', 'usuario_id', 'usuarios', 'id', 'pagos_individuales_usuario_id_fkey', ''),
        ('permisos_usuario', 'panaderia_id', 'panaderias', 'id', 'permisos_usuario_panaderia_id_fkey', ''),
        ('permisos_usuario', 'usuario_id', 'usuarios', 'id', 'permisos_usuario_usuario_id_fkey', ''),
        ('productos', 'categoria_id', 'categorias', 'id', 'productos_categoria_id_fkey', ''),
        ('productos', 'panaderia_id', 'panaderias', 'id', 'productos_panaderia_id_fkey', ''),
        ('productos', 'torta_id', 'productos', 'id', 'productos_torta_id_fkey', ''),
        ('productos_externos', 'panaderia_id', 'panaderias', 'id', 'productos_externos_panaderia_id_fkey', ''),
        ('proveedor', 'panaderia_id', 'panaderias', 'id', 'proveedor_panaderia_id_fkey', ''),
        ('receta_ingredientes', 'materia_prima_id', 'materias_primas', 'id', 'receta_ingredientes_materia_prima_id_fkey', ''),
        ('receta_ingredientes', 'panaderia_id', 'panaderias', 'id', 'receta_ingredientes_panaderia_id_fkey', ''),
        ('receta_ingredientes', 'receta_id', 'recetas', 'id', 'receta_ingredientes_receta_id_fkey', ''),
        ('receta_toppings', 'materia_prima_id', 'materias_primas', 'id', 'receta_toppings_materia_prima_id_fkey', ''),
        ('receta_toppings', 'panaderia_id', 'panaderias', 'id', 'receta_toppings_panaderia_id_fkey', ''),
        ('receta_toppings', 'receta_id', 'recetas', 'id', 'receta_toppings_receta_id_fkey', 'ON DELETE CASCADE'),
        ('receta_toppings', 'sub_receta_id', 'recetas', 'id', 'receta_toppings_sub_receta_id_fkey', ''),
        ('recetas', 'panaderia_id', 'panaderias', 'id', 'recetas_panaderia_id_fkey', ''),
        ('recetas', 'tamano_de_id', 'recetas', 'id', 'recetas_tamano_de_id_fkey', ''),
        ('registros_diarios', 'panaderia_id', 'panaderias', 'id', 'registros_diarios_panaderia_id_fkey', ''),
        ('registros_financieros', 'panaderia_id', 'panaderias', 'id', 'registros_financieros_panaderia_id_fkey', ''),
        ('saldos_banco', 'panaderia_id', 'panaderias', 'id', 'saldos_banco_panaderia_id_fkey', ''),
        ('stock_productos', 'panaderia_id', 'panaderias', 'id', 'stock_productos_panaderia_id_fkey', ''),
        ('stock_productos', 'producto_id', 'productos', 'id', 'stock_productos_producto_id_fkey', ''),
        ('sucursales', 'panaderia_id', 'panaderias', 'id', 'sucursales_panaderia_id_fkey', ''),
        ('usuarios', 'panaderia_id', 'panaderias', 'id', 'usuarios_panaderia_id_fkey', ''),
        ('ventas', 'cliente_id', 'clientes', 'id', 'ventas_cliente_id_fkey', ''),
        ('ventas', 'panaderia_id', 'panaderias', 'id', 'ventas_panaderia_id_fkey', ''),
        ('ventas', 'usuario_id', 'usuarios', 'id', 'ventas_usuario_id_fkey', '')
            ) AS l(tabla, columna, ref_tabla, ref_columna, nombre, extra)
        LOOP
            -- Tabla, columna y tabla referida deben existir en este tenant
            IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_schema = esq AND table_name = r.tabla AND column_name = r.columna)
               OR NOT EXISTS (SELECT 1 FROM information_schema.columns
                              WHERE table_schema = esq AND table_name = r.ref_tabla AND column_name = r.ref_columna) THEN
                RAISE NOTICE '%: no aplica %.% (tabla o columna inexistente)', esq, r.tabla, r.columna;
                CONTINUE;
            END IF;

            -- Ya hay una llave foranea sobre esa columna: no tocar
            IF EXISTS (
                SELECT 1 FROM pg_constraint c
                JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey)
                WHERE c.contype = 'f'
                  AND c.conrelid = format('%I.%I', esq, r.tabla)::regclass
                  AND array_length(c.conkey, 1) = 1
                  AND a.attname = r.columna
            ) THEN
                CONTINUE;
            END IF;

            IF EXISTS (SELECT 1 FROM pg_constraint
                       WHERE conrelid = format('%I.%I', esq, r.tabla)::regclass AND conname = r.nombre) THEN
                RAISE NOTICE '%: el nombre % ya existe en %, se omite', esq, r.nombre, r.tabla;
                CONTINUE;
            END IF;

            EXECUTE format('ALTER TABLE %I.%I ADD CONSTRAINT %I FOREIGN KEY (%I) REFERENCES %I.%I(%I) %s NOT VALID',
                           esq, r.tabla, r.nombre, r.columna, esq, r.ref_tabla, r.ref_columna, r.extra);
            agregadas := agregadas + 1;

            BEGIN
                EXECUTE format('ALTER TABLE %I.%I VALIDATE CONSTRAINT %I', esq, r.tabla, r.nombre);
            EXCEPTION WHEN foreign_key_violation THEN
                sin_validar := sin_validar + 1;
                RAISE NOTICE '%: % agregada para datos nuevos; hay datos viejos en %.% que no cumplen (revisar, no se borro nada)',
                             esq, r.nombre, r.tabla, r.columna;
            END;
        END LOOP;
    END LOOP;

    RAISE NOTICE 'Llaves foraneas agregadas: % (sin validar por datos viejos: %)', agregadas, sin_validar;
END
$$;
