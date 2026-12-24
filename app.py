import os
import re
import math
import unicodedata
import uuid
import json
import logging
from logging.handlers import RotatingFileHandler
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, Response, make_response, g
from werkzeug.security import generate_password_hash, check_password_hash


def crear_tablas_en_orden(schema_name):
    """
    Crea las tablas en el orden correcto de dependencias.
    Esto resuelve el problema de que db.create_all() falla por orden alfabético.
    """
    from sqlalchemy import text
    
    logger.info(f"   📝 Creando tablas en orden para {schema_name}...")
    
    # =============================================
    # 1. panaderias (no depende de nadie)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.panaderias (
            id INTEGER PRIMARY KEY,
            nombre VARCHAR(100) NOT NULL,
            direccion VARCHAR(200),
            telefono VARCHAR(20),
            email VARCHAR(100),
            ruc VARCHAR(20),
            propietario VARCHAR(100),
            moneda VARCHAR(10) DEFAULT 'USD',
            impuesto FLOAT DEFAULT 0.0,
            logo VARCHAR(200),
            activa BOOLEAN DEFAULT TRUE,
            fecha_creacion TIMESTAMP DEFAULT NOW(),
            fecha_actualizacion TIMESTAMP DEFAULT NOW()
        )
    '''))
    
    # =============================================
    # 2. categorias (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.categorias (
            id SERIAL PRIMARY KEY,
            nombre VARCHAR(100) NOT NULL,
            descripcion TEXT,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 3. usuarios (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.usuarios (
            id SERIAL PRIMARY KEY,
            username VARCHAR(80) UNIQUE NOT NULL,
            password_hash VARCHAR(200) NOT NULL,
            nombre_completo VARCHAR(100) NOT NULL,
            email VARCHAR(120),
            telefono VARCHAR(20),
            rol VARCHAR(20) DEFAULT 'cajero',
            activo BOOLEAN DEFAULT TRUE,
            fecha_creacion TIMESTAMP DEFAULT NOW(),
            fecha_ultimo_acceso TIMESTAMP,
            sucursal_id INTEGER,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            tenant_id INTEGER DEFAULT 1
        )
    '''))
    
    # =============================================
    # 4. configuracion_panaderia (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.configuracion_panaderia (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            tenant_id INTEGER,
            activo BOOLEAN DEFAULT TRUE,
            nombre_panaderia VARCHAR(200) DEFAULT 'Mi Panadería' NOT NULL,
            telefono_contacto VARCHAR(20),
            direccion TEXT,
            tipo_licencia VARCHAR(20) DEFAULT 'local',
            max_usuarios INTEGER DEFAULT 3,
            ventas_ilimitadas BOOLEAN DEFAULT TRUE,
            fecha_expiracion DATE,
            estado_suscripcion VARCHAR(20) DEFAULT 'activa',
            dias_gracia INTEGER DEFAULT 7,
            ultima_notificacion TIMESTAMP,
            notificaciones_pendientes INTEGER DEFAULT 0,
            razon_social VARCHAR(200),
            nit VARCHAR(20),
            email_facturacion VARCHAR(120),
            telefono_facturacion VARCHAR(20),
            metodo_pago VARCHAR(50) DEFAULT 'transferencia',
            referencia_pago VARCHAR(100),
            fecha_creacion TIMESTAMP DEFAULT NOW(),
            fecha_actualizacion TIMESTAMP DEFAULT NOW(),
            ultimo_cierre DATE,
            sistema_activo BOOLEAN DEFAULT TRUE
        )
    '''))
    
    # =============================================
    # 5. consecutivos_pos (depende de panaderias)
    # =============================================
    # Lee el DDL desde db/schema_tenant_canonical.sql (fuente única de verdad).
    # Reemplaza {schema_name} por el schema real.
    _ruta_sql = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'db', 'schema_tenant_canonical.sql')
    with open(_ruta_sql, 'r', encoding='utf-8') as f:
        _ddl_canonico = f.read()
    _ddl_canonico = _ddl_canonico.replace('{schema_name}', schema_name)
    db.session.execute(text(_ddl_canonico))
    
    # =============================================
    # 6. sucursal (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.sucursales (
            id SERIAL PRIMARY KEY,
            nombre VARCHAR(100) NOT NULL,
            direccion TEXT,
            telefono VARCHAR(20),
            email VARCHAR(100),
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 7. proveedor (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.proveedor (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            nombre VARCHAR(100) NOT NULL,
            contacto VARCHAR(100),
            telefono VARCHAR(20),
            email VARCHAR(100),
            direccion TEXT,
            productos_que_suministra TEXT,
            tiempo_entrega_dias INTEGER,
            evaluacion INTEGER,
            activo BOOLEAN DEFAULT TRUE,
            fecha_registro TIMESTAMP DEFAULT NOW()
        )
    '''))
    
    # =============================================
    # 8. materias_primas (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.materias_primas (
            id SERIAL PRIMARY KEY,
            nombre VARCHAR(100) NOT NULL,
            proveedor_id INTEGER,
            unidad_medida VARCHAR(20) NOT NULL,
            costo_promedio FLOAT DEFAULT 0,
            stock_actual FLOAT DEFAULT 0,
            stock_minimo FLOAT DEFAULT 0,
            fecha_ultima_actualizacion TIMESTAMP DEFAULT NOW(),
            fecha_vencimiento DATE,
            activo BOOLEAN DEFAULT TRUE,
            unidad_compra VARCHAR(20),
            gramos_por_empaque FLOAT,
            stock_minimo_empaques INTEGER DEFAULT 0,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 9. productos (depende de categorias y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.productos (
            id SERIAL PRIMARY KEY,
            nombre VARCHAR(100) NOT NULL,
            descripcion TEXT,
            categoria_id INTEGER NOT NULL REFERENCES {schema_name}.categorias(id),
            stock_actual INTEGER DEFAULT 0,
            stock_minimo INTEGER DEFAULT 10,
            precio_venta FLOAT NOT NULL,
            codigo_barras VARCHAR(50) UNIQUE,
            activo BOOLEAN DEFAULT TRUE,
            vida_util_dias INTEGER DEFAULT 3,
            es_pan BOOLEAN DEFAULT TRUE,
            fecha_creacion TIMESTAMP DEFAULT NOW(),
            tipo_producto VARCHAR(20) DEFAULT 'produccion',
            costo_compra FLOAT DEFAULT 0,
            proveedor_externo VARCHAR(100),
            receta_id INTEGER,
            torta_id INTEGER REFERENCES {schema_name}.productos(id),
            porciones_habituales INTEGER,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 10. stock_productos (depende de productos y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.stock_productos (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            producto_id INTEGER NOT NULL REFERENCES {schema_name}.productos(id),
            stock_actual INTEGER DEFAULT 0,
            stock_minimo INTEGER DEFAULT 0,
            stock_maximo INTEGER DEFAULT 0,
            fecha_actualizacion TIMESTAMP DEFAULT NOW()
        )
    '''))
    
    # =============================================
    # 11. historial_inventario (depende de productos, usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.historial_inventario (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            producto_id INTEGER REFERENCES {schema_name}.productos(id),
            cantidad_anterior INTEGER DEFAULT 0,
            cantidad_nueva INTEGER DEFAULT 0,
            tipo_movimiento VARCHAR(50),
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id),
            fecha_movimiento TIMESTAMP DEFAULT NOW(),
            observaciones TEXT,
            materia_prima_id INTEGER REFERENCES {schema_name}.materias_primas(id),
            orden_produccion_id INTEGER,  -- ⚠️ FK diferida (ver ALTER TABLE después de ordenes_produccion)
            cantidad_utilizada FLOAT DEFAULT 0
        )
    '''))
    
        
    # =============================================
    # 11.1. bajas_inventario (Feature Baja de Inventario — 28 Oct 2026)
    # depende de: productos, usuarios, panaderias
    # Registra pérdidas de productos de vitrina por VENCIMIENTO o ROTURA.
    # ⚠️ NO confundir con Consumo Interno/Donaciones (flujo POS) ni con merma de fórmulas.
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.bajas_inventario (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            producto_id INTEGER NOT NULL REFERENCES {schema_name}.productos(id),
            cantidad INTEGER NOT NULL CHECK (cantidad > 0),
            motivo VARCHAR(20) NOT NULL CHECK (motivo IN ('VENCIMIENTO', 'ROTURA')),
            costo_unitario FLOAT NOT NULL DEFAULT 0,
            costo_total FLOAT NOT NULL DEFAULT 0,
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id),
            fecha_baja TIMESTAMP NOT NULL DEFAULT NOW(),
            observaciones TEXT,
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        )
    '''))
    
    # =============================================
    # 12. historial_rotacion_producto (depende de productos y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.historial_rotacion_producto (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            producto_id INTEGER NOT NULL REFERENCES {schema_name}.productos(id)
            
        )
    '''))
    
    # =============================================
    # 13. control_vida_util (depende de productos y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.control_vida_util (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            producto_id INTEGER NOT NULL REFERENCES {schema_name}.productos(id)       
        )
    '''))
    
    # =============================================
    # 14. compras (depende de proveedor y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.compras (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),         
            total FLOAT DEFAULT 0 
        )
    '''))
    
    # =============================================
    # 15. detalles_compra (depende de compras y productos)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.detalle_compras (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            compra_id INTEGER NOT NULL REFERENCES {schema_name}.compras(id),
            cantidad INTEGER NOT NULL DEFAULT 0,
            precio_unitario FLOAT DEFAULT 0 
        )
    '''))
    
    # =============================================
    # 16. historial_compras (depende de materias_primas y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.historial_compras (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            materia_prima_id INTEGER NOT NULL REFERENCES {schema_name}.materias_primas(id),
            fecha_compra TIMESTAMP DEFAULT NOW(),
            cantidad_empaques INTEGER NOT NULL DEFAULT 0,
            precio_total FLOAT DEFAULT 0,
            precio_unitario_empaque FLOAT DEFAULT 0,
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id)
        )
    '''))
    
        # =============================================
    # 17. productos_externos (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.productos_externos (
            id SERIAL PRIMARY KEY,
            codigo_barras VARCHAR(100) UNIQUE,
            nombre VARCHAR(200) NOT NULL,
            descripcion TEXT,
            categoria VARCHAR(100),
            marca VARCHAR(100),
            proveedor_id INTEGER,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            stock_actual INTEGER DEFAULT 0,
            stock_minimo INTEGER DEFAULT 5,
            fecha_vencimiento DATE,
            precio_compra FLOAT DEFAULT 0,
            precio_venta FLOAT DEFAULT 0,
            total_ventas INTEGER DEFAULT 0,
            total_ingresos FLOAT DEFAULT 0.0,
            utilidad_total FLOAT DEFAULT 0.0,
            activo BOOLEAN DEFAULT TRUE,
            fecha_creacion TIMESTAMP DEFAULT NOW(),
            fecha_ultima_compra TIMESTAMP,
            fecha_ultima_venta TIMESTAMP
        )
    '''))
    
    # =============================================
    # 18. compras_externas (depende de productos_externos, proveedor y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.compras_externas (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            producto_externo_id INTEGER NOT NULL REFERENCES {schema_name}.productos_externos(id),
            proveedor_id INTEGER REFERENCES {schema_name}.proveedor(id),
            fecha_compra TIMESTAMP DEFAULT NOW(),
            cantidad INTEGER NOT NULL DEFAULT 0,
            precio_unitario FLOAT DEFAULT 0,
            total FLOAT DEFAULT 0,
            factura VARCHAR(50),
            observaciones TEXT,
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id)
        )
    '''))
    
    
    # =============================================
    # 19 recetas (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.recetas (
            id SERIAL PRIMARY KEY,
            nombre VARCHAR(255) NOT NULL,
            descripcion TEXT,
            categoria VARCHAR(100),
            peso_unidad_gramos FLOAT DEFAULT 0,
            porcentaje_perdida FLOAT DEFAULT 10.0,
            porcentaje_merma_manejo FLOAT DEFAULT 0.0,
            porcentaje_cif FLOAT DEFAULT 45.0, 
            margen_deseado FLOAT DEFAULT 30.0,
            costo_total FLOAT DEFAULT 0,
            precio_venta FLOAT DEFAULT 0,
            activo BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP DEFAULT NOW(),
            precio_venta_real FLOAT DEFAULT 0,
            precio_venta_unitario FLOAT DEFAULT 0,
            precio_por_gramo FLOAT DEFAULT 0,
            peso_total_masa FLOAT DEFAULT 0,
            unidades_obtenidas INTEGER DEFAULT 0,
            peso_horneado_unidad FLOAT DEFAULT 0,
            costo_materias_primas FLOAT DEFAULT 0,
            costo_indirecto FLOAT DEFAULT 0,
            margen_ganancia FLOAT DEFAULT 0,
            moldes_por_mezcla INTEGER,
            molde_libras FLOAT,
            molde_nombre VARCHAR(50),
            tamano_de_id INTEGER REFERENCES {schema_name}.recetas(id),
            tamano_parte FLOAT,
            producto_id INTEGER,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
        # =============================================
        # =============================================
        # =============================================
    # receta_ingredientes (depende de recetas y materias_primas)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.receta_ingredientes (
            id SERIAL PRIMARY KEY,
            receta_id INTEGER NOT NULL REFERENCES {schema_name}.recetas(id),
            materia_prima_id INTEGER NOT NULL REFERENCES {schema_name}.materias_primas(id),
            cantidad FLOAT DEFAULT 0,
            porcentaje_aplicado FLOAT DEFAULT 0,
            cantidad_gramos FLOAT DEFAULT 0,
            costo_ingrediente FLOAT DEFAULT 0,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            unidad_medida VARCHAR(20),
            costo_unitario FLOAT DEFAULT 0,
            costo_total FLOAT DEFAULT 0
        )
    '''))
    # =============================================
    # 20b. receta_toppings (depende de recetas, materias_primas y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.receta_toppings (
            id SERIAL PRIMARY KEY,
            receta_id INTEGER NOT NULL REFERENCES {schema_name}.recetas(id) ON DELETE CASCADE,
            materia_prima_id INTEGER REFERENCES {schema_name}.materias_primas(id),
            sub_receta_id INTEGER REFERENCES {schema_name}.recetas(id),
            cantidad_por_unidad FLOAT NOT NULL DEFAULT 0,
            unidad_medida VARCHAR(20),
            costo_unitario FLOAT DEFAULT 0,
            costo_total FLOAT DEFAULT 0,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            activo BOOLEAN DEFAULT TRUE,
            CONSTRAINT chk_topping_tipo CHECK (
                (materia_prima_id IS NOT NULL AND sub_receta_id IS NULL) OR
                (materia_prima_id IS NULL AND sub_receta_id IS NOT NULL)
            )
        )
    '''))
    # =============================================
    # 21. historial_precios_receta (depende de recetas y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.historial_precios_recetas (
            id SERIAL PRIMARY KEY,
            receta_id INTEGER NOT NULL REFERENCES {schema_name}.recetas(id),
            precio_anterior FLOAT DEFAULT 0,
            precio_nuevo FLOAT DEFAULT 0,
            fecha_cambio TIMESTAMP DEFAULT NOW(),
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id)
        )
    '''))
    
    # =============================================
    # 22. clientes (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.clientes (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            documento VARCHAR(20) NOT NULL,
            nombre VARCHAR(200) NOT NULL,
            tipo_documento VARCHAR(2) DEFAULT '31',
            tipo_persona VARCHAR(1) DEFAULT 'J',
            direccion TEXT,
            telefono VARCHAR(20),
            email VARCHAR(100),
            ciudad VARCHAR(100),
            departamento VARCHAR(100),
            regimen VARCHAR(50),
            responsabilidades TEXT,
            activo BOOLEAN DEFAULT TRUE,
            fecha_registro TIMESTAMP DEFAULT NOW(),
            fecha_actualizacion TIMESTAMP DEFAULT NOW()
        )
    '''))
    
    # =============================================
    # 23. ventas (depende de clientes, usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.ventas (
            id SERIAL PRIMARY KEY,
            cliente_id INTEGER REFERENCES {schema_name}.clientes(id),
            usuario_id INTEGER NOT NULL REFERENCES {schema_name}.usuarios(id),
            fecha_hora TIMESTAMP DEFAULT NOW(),
            total FLOAT NOT NULL DEFAULT 0,
            metodo_pago VARCHAR(50) NOT NULL,
            estado VARCHAR(20) DEFAULT 'completada',
            tipo_documento VARCHAR(20) DEFAULT 'POS',
            consecutivo_pos INTEGER,
            cufe VARCHAR(100),
            estado_dian VARCHAR(50) DEFAULT 'NO_APLICA',
            qr_factura TEXT,
            respuesta_dian TEXT,
            texto_legal TEXT DEFAULT 'Documento equivalente POS – No válido como factura electrónica de venta',
            es_donacion BOOLEAN DEFAULT FALSE,
            motivo_donacion VARCHAR(200),
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 24. facturas (depende de ventas)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.facturas (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            venta_id INTEGER NOT NULL REFERENCES {schema_name}.ventas(id),
            numero_factura VARCHAR(50) UNIQUE NOT NULL,
            fecha_emision TIMESTAMP DEFAULT NOW(),
            subtotal FLOAT NOT NULL,
            iva FLOAT DEFAULT 0.0,
            total FLOAT NOT NULL,
            nombre_panaderia VARCHAR(200),
            nit_panaderia VARCHAR(50),
            direccion_panaderia TEXT,
            telefono_panaderia VARCHAR(20)
        )
    '''))
   
    # =============================================
    # 24. detalles_venta (depende de ventas y productos)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.detalle_venta (
            id SERIAL PRIMARY KEY,
            venta_id INTEGER NOT NULL REFERENCES {schema_name}.ventas(id),
            producto_id INTEGER REFERENCES {schema_name}.productos(id),
            producto_externo_id INTEGER REFERENCES {schema_name}.productos_externos(id),
            cantidad INTEGER NOT NULL,
            precio_unitario FLOAT NOT NULL,
            subtotal FLOAT NOT NULL,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 25. jornada_ventas (depende de usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.jornadas_ventas (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            fecha DATE NOT NULL UNIQUE,
            estado VARCHAR(20) DEFAULT 'ACTIVA',
            total_ventas FLOAT DEFAULT 0,
            total_efectivo FLOAT DEFAULT 0,
            total_transferencia FLOAT DEFAULT 0,
            total_tarjeta FLOAT DEFAULT 0,
            created_at TIMESTAMP DEFAULT NOW(),
            cerrada_at TIMESTAMP
        )
    '''))
    
    # =============================================
    # 26. registros_diarios (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.registros_diarios (
            id SERIAL PRIMARY KEY,
            fecha DATE NOT NULL,         
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            monto_aplicado_saldo FLOAT
        )
    '''))
    
    # =============================================
    # 27. ordenes_produccion (depende de recetas, usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.ordenes_produccion (
            id SERIAL PRIMARY KEY,
            receta_id INTEGER NOT NULL REFERENCES {schema_name}.recetas(id),
            cantidad_producir INTEGER NOT NULL DEFAULT 0,
            cantidad_real INTEGER DEFAULT 0,
            fecha_orden TIMESTAMP DEFAULT NOW(),
            fecha_produccion DATE,
            estado VARCHAR(20) DEFAULT 'PENDIENTE',
            observaciones TEXT,
            usuario_creacion_id INTEGER REFERENCES {schema_name}.usuarios(id),
            usuario_id INTEGER,
            fecha_inicio TIMESTAMP,
            fecha_fin TIMESTAMP,
            costo_real FLOAT DEFAULT 0,
            stock_generado BOOLEAN DEFAULT FALSE,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    # =============================================
    # 27.1. FK DIFERIDA: historial_inventario → ordenes_produccion
    # ✅ Fix 31 Oct 2026: No se puede crear la FK inline en historial_inventario
    # porque ordenes_produccion se crea después. Se difiere hasta acá.
    # Patrón estándar de migraciones PostgreSQL (evita dependencia circular).
    # =============================================
    db.session.execute(text(f'''
        ALTER TABLE {schema_name}.historial_inventario
            ADD CONSTRAINT fk_historial_inventario_orden_produccion
            FOREIGN KEY (orden_produccion_id) REFERENCES {schema_name}.ordenes_produccion(id)
    '''))
    # =============================================
    # 28. activos_fijos (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.activos_fijos (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            nombre VARCHAR(200) NOT NULL,
            categoria VARCHAR(100) NOT NULL,
            descripcion TEXT,
            numero_serie VARCHAR(100),
            fecha_compra DATE NOT NULL,
            proveedor VARCHAR(200),
            valor_compra FLOAT NOT NULL,
            metodo_pago VARCHAR(100),
            vida_util INTEGER,
            valor_residual FLOAT DEFAULT 0,
            metodo_depreciacion VARCHAR(50) DEFAULT 'LINEAL',
            ubicacion VARCHAR(200),
            estado VARCHAR(50) DEFAULT 'ACTIVO',
            responsable VARCHAR(200),
            fecha_registro TIMESTAMP DEFAULT NOW(),
            fecha_baja DATE
        )
    '''))
    
    # =============================================
    # 29. historial_mantenimientos (depende de activos_fijos y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.historial_mantenimientos (
            id SERIAL PRIMARY KEY,
            activo_fijo_id INTEGER NOT NULL REFERENCES {schema_name}.activos_fijos(id),
            fecha_mantenimiento DATE NOT NULL,
            descripcion TEXT,
            costo FLOAT DEFAULT 0,
            tipo VARCHAR(50) DEFAULT 'correctivo',
            tecnico VARCHAR(100),
            notas TEXT,
            fecha_registro TIMESTAMP DEFAULT NOW(),
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 30. depositos_bancarios (depende de usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.depositos_bancarios (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            banco VARCHAR(100),
            fecha_deposito DATE NOT NULL,
            monto FLOAT NOT NULL,
            descripcion VARCHAR(200),
            referencia VARCHAR(50),
            cuenta_bancaria VARCHAR(100),
            metodo_deposito VARCHAR(50),
            estado VARCHAR(20) DEFAULT 'REGISTRADO',
            fecha_conciliacion DATE,
            monto_aplicado_saldo FLOAT,
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id),
            fecha_creacion TIMESTAMP DEFAULT NOW(),
            fecha_actualizacion TIMESTAMP DEFAULT NOW()
        )
    '''))
    
    # =============================================
    # 31. saldos_banco (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.saldos_banco (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            banco VARCHAR(100) DEFAULT 'Principal',
            saldo_actual FLOAT DEFAULT 0,
            comentario VARCHAR(200),
            fecha_actualizacion TIMESTAMP DEFAULT NOW()
        )
    '''))
    
    # =============================================
    # 32. pagos_individuales (depende de usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.pagos_individuales (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            concepto VARCHAR(100) NOT NULL,
            categoria VARCHAR(50),
            proveedor_id INTEGER REFERENCES {schema_name}.proveedor(id),
            monto FLOAT NOT NULL,
            fecha_pago TIMESTAMP DEFAULT NOW(),
            fecha_registro TIMESTAMP DEFAULT NOW(),
            metodo_pago VARCHAR(50),
            referencia VARCHAR(100),
            observaciones TEXT,
            descripcion VARCHAR(300),
            numero_factura VARCHAR(100),
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id)
        )
    '''))
    
    # =============================================
    # 33. configuracion_produccion (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.configuracion_produccion (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            receta_id INTEGER,
            stock_objetivo INTEGER DEFAULT 50,
            stock_minimo INTEGER DEFAULT 10,
            stock_maximo INTEGER DEFAULT 100,
            porcentaje_critico FLOAT DEFAULT 20.0,
            porcentaje_bajo FLOAT DEFAULT 50.0,
            porcentaje_medio FLOAT DEFAULT 80.0,
            tendencia_ventas FLOAT DEFAULT 1.0,
            rotacion_diaria_esperada FLOAT DEFAULT 10.0,
            activo BOOLEAN DEFAULT TRUE,
            fecha_actualizacion TIMESTAMP DEFAULT NOW(),
            configurado BOOLEAN NOT NULL DEFAULT FALSE
        )
    '''))
    
   
    # =============================================
    # 34. configuracion_sistema (depende de panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.configuracion_sistema (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            tipo_facturacion VARCHAR(20) DEFAULT 'POS',
            nombre_empresa VARCHAR(200) DEFAULT 'Mi Panadería',
            nit_empresa VARCHAR(20) DEFAULT '',
            direccion_empresa VARCHAR(300) DEFAULT '',
            telefono_empresa VARCHAR(20) DEFAULT '',
            ciudad_empresa VARCHAR(100) DEFAULT '',
            regimen_empresa VARCHAR(100) DEFAULT 'Simplificado',
            moneda VARCHAR(3) DEFAULT 'COP',
            usa_centavos BOOLEAN DEFAULT FALSE,
            simbolo_moneda VARCHAR(5) DEFAULT '$',
            idioma VARCHAR(5) NOT NULL DEFAULT 'es',
            nombre_sistema VARCHAR(100) DEFAULT 'PanaderíaPro',
            version VARCHAR(20) DEFAULT '1.0.0',
            modo_mantenimiento BOOLEAN DEFAULT FALSE,
            ultima_actualizacion TIMESTAMP DEFAULT NOW(),
            created_at TIMESTAMP DEFAULT NOW()
        )
    '''))
    
    # =============================================
    
    
    # =============================================
    # 36. gastos (depende de usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.gastos (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id),
            concepto VARCHAR(100) NOT NULL,
            monto FLOAT NOT NULL,
            fecha_gasto TIMESTAMP DEFAULT NOW(),
            categoria VARCHAR(50),
            observaciones TEXT,
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id)
        )
    '''))
    
    # =============================================
    # 37. registro_financiero (depende de usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.registros_financieros (
            id SERIAL PRIMARY KEY,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 38. permisos_usuarios (depende de usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.permisos_usuario (
            id SERIAL PRIMARY KEY,
            usuario_id INTEGER NOT NULL REFERENCES {schema_name}.usuarios(id),
            modulo VARCHAR(50) NOT NULL,
            accion VARCHAR(50) NOT NULL,
            permitido BOOLEAN DEFAULT TRUE,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # 39. logs_sistema (depende de usuarios y panaderias)
    # =============================================
    db.session.execute(text(f'''
        CREATE TABLE IF NOT EXISTS {schema_name}.logs_sistema (
            id SERIAL PRIMARY KEY,
            usuario_id INTEGER REFERENCES {schema_name}.usuarios(id),
            accion VARCHAR(100) NOT NULL,
            descripcion TEXT,
            panaderia_id INTEGER NOT NULL REFERENCES {schema_name}.panaderias(id)
        )
    '''))
    
    # =============================================
    # ÍNDICES ADICIONALES PARA MEJORAR RENDIMIENTO
    # =============================================
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_materias_primas_panaderia 
        ON {schema_name}.materias_primas(panaderia_id)
    '''))
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_productos_panaderia 
        ON {schema_name}.productos(panaderia_id)
    '''))
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_recetas_panaderia 
        ON {schema_name}.recetas(panaderia_id)
    '''))
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_ventas_panaderia 
        ON {schema_name}.ventas(panaderia_id)
    '''))
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_clientes_panaderia 
        ON {schema_name}.clientes(panaderia_id)
    '''))
    
    # Un solo cierre de caja por panadería y fecha
    db.session.execute(text(f'''
        CREATE UNIQUE INDEX IF NOT EXISTS uq_registros_diarios_panaderia_fecha 
        ON {schema_name}.registros_diarios(panaderia_id, fecha)
    '''))
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_activos_fijos_panaderia 
        ON {schema_name}.activos_fijos(panaderia_id)
    '''))
    
   
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_receta_ingredientes_receta 
        ON {schema_name}.receta_ingredientes(receta_id)
    '''))
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_detalle_venta_venta
        ON {schema_name}.detalle_venta(venta_id)
    '''))
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_ordenes_produccion_receta 
        ON {schema_name}.ordenes_produccion(receta_id)
    '''))
    
    db.session.execute(text(f'''
        CREATE INDEX IF NOT EXISTS idx_historial_mantenimientos_activo 
        ON {schema_name}.historial_mantenimientos(activo_fijo_id)
    '''))
    
    db.session.commit()
    logger.info(f"   ✅ Tablas creadas en {schema_name}")
    

# =============================================
# 🆕 FUNCIÓN HELPER PARA OBTENER CONFIGURACIÓN DE PANADERÍA
# =============================================
def obtener_configuracion_panaderia_segura(panaderia_id):
    """
    Obtiene la configuración de una panadería asegurando que se use el schema correcto.
    SOLO busca en el schema del tenant, NO crea configuraciones en public.
    ✅ Respeta g.search_path_override si está seteado.
    """
    from sqlalchemy import text
    
    # ✅ VERIFICACIÓN CRÍTICA: Si panaderia_id es None, retornar None
    if panaderia_id is None:
        return None
    
    try:
        schema_name = f"tenant_{panaderia_id}"
        
        # ✅ USAR SQL DIRECTO CALIFICADO (NO cambia search_path, NO hace commit)
        result = db.session.execute(
            text(f"""
                SELECT id, panaderia_id, tipo_licencia, max_usuarios, fecha_expiracion,
                       nombre_panaderia, estado_suscripcion, dias_gracia, activo
                FROM {schema_name}.configuracion_panaderia
                WHERE panaderia_id = :pid
                LIMIT 1
            """),
            {'pid': panaderia_id}
        ).fetchone()
        
        if not result:
            return None
        
        # ✅ Crear objeto config DETACHED (no se persiste, solo se usa para leer)
        config = ConfiguracionPanaderia(
            id=result[0],
            panaderia_id=result[1],
            tipo_licencia=result[2],
            max_usuarios=result[3],
            fecha_expiracion=result[4],
            nombre_panaderia=result[5],
            estado_suscripcion=result[6],
            dias_gracia=result[7],
            activo=result[8]
        )
        # ✅ NO hacer db.session.add() - solo se usa para leer
        
        return config
        
    except Exception as e:
        # ✅ Silenciar errores para evitar mensajes en inicio
        logger.warning(f"⚠️ Error en obtener_configuracion_panaderia_segura: {e}")
        return None
# =============================================
# 🆕 FUNCIÓN SAAS - CREAR TENANT AUTOMÁTICAMENTE
# =============================================

def crear_tenant_saas(nombre_panaderia, subdominio, email_contacto=None, max_usuarios=1, fecha_expiracion=None, contrasena_temp=None, tipo_licencia='local'):
    """
    Crear un nuevo tenant SaaS cuando se crea un cliente
    Usando PostgreSQL (en lugar de SQLite)
    """
    try:
        # ✅ IMPORTACIONES NECESARIAS
        import secrets
        import string
        from sqlalchemy import text
        from datetime import datetime
        from werkzeug.security import generate_password_hash
        
        # 1. VERIFICAR SI EL SUBDOMINIO YA EXISTE
        tenant_existente = Tenant.query.filter_by(subdominio=subdominio).first()
        if tenant_existente:
            return False, f"El subdominio '{subdominio}' ya existe", None
        
        # 2. CREAR EL TENANT EN POSTGRESQL
        nuevo_tenant = Tenant(
            nombre=nombre_panaderia,
            subdominio=subdominio,
            base_datos=f"tenant_{subdominio}",
            plan='premium' if tipo_licencia in ['nube_premium', 'premium'] else 'basico',
            activo=True,
            fecha_expiracion=fecha_expiracion
        )
        db.session.add(nuevo_tenant)
        db.session.flush()
        tenant_id = nuevo_tenant.id
        
        # 🆕 CRÍTICA-2: Alinear base_datos con el schema real (tenant_{id}, no tenant_{subdominio})
        nuevo_tenant.base_datos = f"tenant_{tenant_id}"
        
        # 3. CREAR EL SCHEMA EN POSTGRESQL
        schema_name = f"tenant_{tenant_id}"
        db.session.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema_name}"))
        # ⚠️ NO commit aquí. El commit final (después de crear tablas) persiste
        # tenant + schema + tablas atómicamente. Evita tenants fantasma si algo falla.
        
        
        # 4. CREAR LAS TABLAS DENTRO DEL SCHEMA
        logger.info(f"   📝 Creando tablas en schema {schema_name}...")

        # ✅ FORZAR LA CREACIÓN DE TABLAS EN EL SCHEMA
        db.session.execute(text(f"SET search_path TO {schema_name}"))

        # ✅ CREAR TABLAS EN ORDEN
        crear_tablas_en_orden(schema_name)

        # ✅ NUEVO: SINCRONIZAR COLUMNAS FALTANTES
        # Asegura que el nuevo tenant tenga TODAS las columnas que los modelos ORM definen,
        # incluso si el CREATE TABLE está desactualizado.
        try:
            columnas_agregadas, errores = _sincronizar_columnas_tenant(schema_name)
            if columnas_agregadas > 0:
                logger.info(f"   ✅ {columnas_agregadas} columnas sincronizadas en {schema_name}")
            if errores > 0:
                logger.warning(f"   ⚠️ {errores} errores al sincronizar {schema_name}")
        except Exception as e:
            logger.warning(f"   ⚠️ Error sincronizando columnas de {schema_name}: {e}")
            import traceback
            traceback.print_exc()
            # NO relanzar: la creación del tenant debe continuar

        db.session.execute(text(f"SET search_path TO public"))
        db.session.commit()

        logger.info(f"   ✅ Tablas creadas en schema {schema_name}")
        
        # 5. USAR CONTRASEÑA RECIBIDA
        if not contrasena_temp:
            # ✅ Sin caracteres ambiguos: I, l, 1, O, 0
            caracteres = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789!@#$%"
            contrasena_temp = ''.join(secrets.choice(caracteres) for _ in range(10))
        else:
            logger.info("   🔑 Usando contraseña proporcionada (no se registra)")
        
        # Configurar el schema para la sesión
        db.session.execute(text(f"SET search_path TO {schema_name}"))
        
        # =============================================
        # ✅ PASO 6: CREAR PANADERÍA EN EL SCHEMA (PRIMERO)
        # =============================================
        db.session.execute(
            text(f"""
                INSERT INTO {schema_name}.panaderias 
                (id, nombre, direccion, telefono, email, moneda, impuesto, activa)
                VALUES (:id, :nombre, :direccion, :telefono, :email, :moneda, :impuesto, :activa)
            """),
            {
                'id': tenant_id,
                'nombre': nombre_panaderia,
                'direccion': '',
                'telefono': '',
                'email': email_contacto or '',
                'moneda': 'USD',
                'impuesto': 0.0,
                'activa': True
            }
        )
        logger.info(f"   ✅ Panadería creada en schema para tenant_id: {tenant_id}")
        
        # =============================================
        # ✅ PASO 7: CREAR CONFIGURACIÓN EN EL SCHEMA CON TIPO DE LICENCIA
        # =============================================
        db.session.execute(
            text(f"""
                INSERT INTO {schema_name}.configuracion_panaderia 
                (panaderia_id, nombre_panaderia, fecha_creacion, activo, max_usuarios, fecha_expiracion, tipo_licencia)
                VALUES (:panaderia_id, :nombre_panaderia, NOW(), true, :max_usuarios, :fecha_expiracion, :tipo_licencia)
            """),
            {
                'panaderia_id': tenant_id,
                'nombre_panaderia': nombre_panaderia,
                'max_usuarios': max_usuarios,
                'fecha_expiracion': fecha_expiracion,
                'tipo_licencia': tipo_licencia  # ✅ AGREGADO
            }
        )
        logger.info(f"   ✅ Configuración en schema creada para tenant_id: {tenant_id} (Licencia: {tipo_licencia})")
        
        # =============================================
        # ✅ PASO 8: CREAR USUARIOS EN EL SCHEMA
        # =============================================
        hashed_password = generate_password_hash(contrasena_temp)
        
        # Usuario Administrador
        db.session.execute(
            text(f"""
                INSERT INTO {schema_name}.usuarios 
                (username, password_hash, nombre_completo, rol, panaderia_id, tenant_id, activo)
                VALUES (:username, :password_hash, :nombre_completo, :rol, :panaderia_id, :tenant_id, true)
            """),
            {
                'username': f'admin_{tenant_id}',
                'password_hash': hashed_password,
                'nombre_completo': f'Administrador {nombre_panaderia}',
                'rol': 'admin_cliente',
                'panaderia_id': tenant_id,
                'tenant_id': tenant_id
            }
        )
        
        # Usuario Supervisor
        db.session.execute(
            text(f"""
                INSERT INTO {schema_name}.usuarios 
                (username, password_hash, nombre_completo, rol, panaderia_id, tenant_id, activo)
                VALUES (:username, :password_hash, :nombre_completo, :rol, :panaderia_id, :tenant_id, true)
            """),
            {
                'username': f'super_{tenant_id}',
                'password_hash': hashed_password,
                'nombre_completo': f'Supervisor {nombre_panaderia}',
                'rol': 'supervisor',
                'panaderia_id': tenant_id,
                'tenant_id': tenant_id
            }
        )
        
        # Usuario Cajero
        db.session.execute(
            text(f"""
                INSERT INTO {schema_name}.usuarios 
                (username, password_hash, nombre_completo, rol, panaderia_id, tenant_id, activo)
                VALUES (:username, :password_hash, :nombre_completo, :rol, :panaderia_id, :tenant_id, true)
            """),
            {
                'username': f'cajero_{tenant_id}',
                'password_hash': hashed_password,
                'nombre_completo': f'Cajero {nombre_panaderia}',
                'rol': 'cajero',
                'panaderia_id': tenant_id,
                'tenant_id': tenant_id
            }
        )
        
        logger.info(f"   ✅ Usuarios creados en schema para tenant_id: {tenant_id}")
        
        # =============================================
        # ✅ PASO 9: CONFIGURAR CONSECUTIVO POS
        # =============================================
        db.session.execute(
            text(f"""
                INSERT INTO {schema_name}.consecutivos_pos 
                (panaderia_id, numero_actual)
                VALUES (:panaderia_id, :numero_actual)
            """),
            {
                'panaderia_id': tenant_id,
                'numero_actual': 0
            }
        )
        logger.info(f"   ✅ Consecutivo POS creado para tenant_id: {tenant_id}")
        
        # =============================================
        # ✅ PASO 10: CREAR CATEGORÍAS Y PRODUCTOS DE PRUEBA
        # =============================================
        try:
            # Cambiar al schema del tenant
            db.session.execute(text(f"SET search_path TO {schema_name}"))
            
            # Crear categorías
            db.session.execute(
                text(f"""
                    INSERT INTO {schema_name}.categorias 
                    (nombre, panaderia_id)
                    VALUES 
                        ('Panadería', :panaderia_id),
                        ('Pastelería', :panaderia_id),
                        ('Bebidas', :panaderia_id)
                """),
                {'panaderia_id': tenant_id}
            )
            logger.info(f"   ✅ Categorías creadas para tenant_id: {tenant_id}")
            
            # Obtener IDs de las categorías recién creadas
            categorias = db.session.execute(
                text(f"""
                    SELECT id, nombre FROM {schema_name}.categorias 
                    WHERE panaderia_id = :panaderia_id
                """),
                {'panaderia_id': tenant_id}
            ).fetchall()
            
                       # Crear diccionario con los IDs
            cat_ids = {}
            for cat in categorias:
                cat_ids[cat[1]] = cat[0]
            
            # ✅ NUEVO: NO crear productos de prueba automáticamente
            # Los productos se crean cuando el usuario los registra
            db.session.commit()
            logger.info(f"   ✅ Categorías creadas para tenant_id: {tenant_id} (sin productos de prueba)")
            
        except Exception as e:
            logger.warning(f"   ⚠️ Error creando categorías/productos: {e}")
            # No fallar, solo mostrar advertencia
        
        # =============================================
        # ✅ PASO 11: COMMIT FINAL
        # =============================================
        db.session.commit()
        
        logger.info(f"🎉 Nuevo tenant SaaS creado: {nombre_panaderia} (ID: {tenant_id})")
        logger.info(f"   📁 Schema: {schema_name}")
        logger.info("   🔑 Contraseña temporal generada (se muestra en pantalla, no se registra)")
        logger.info(f"   👤 Usuarios: admin_{tenant_id}, super_{tenant_id}, cajero_{tenant_id}")
        logger.info(f"   📅 Fecha expiración: {fecha_expiracion}")
        logger.info(f"   🏷️  Tipo Licencia: {tipo_licencia}")
                
        
        
        return True, f"Tenant {nombre_panaderia} creado exitosamente. Contraseña temporal: {contrasena_temp}", tenant_id
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error creando tenant SaaS: {e}")
        import traceback
        traceback.print_exc()
        return False, f"Error creando tenant: {str(e)}", None
    
# =============================================
# ✅ FUNCIÓN LEGADO SQLITE ELIMINADA (2026-09-16)
# =============================================
# crear_usuarios_tenant_siempre() escribía usuarios en un archivo SQLite
# que nadie leía. Los usuarios se crean SOLO en PostgreSQL (schemas por tenant).
# Eliminada durante la migración completa a PostgreSQL multi-tenant.

from tenant_decorators import tenant_required, with_tenant_context, tenant_query, get_current_tenant_id, es_super_admin
from tenant_context import TenantContext
from security_utils import validate_tenant_access, safe_tenant_query, check_tenant_ownership

# SAAS MIDDLEWARE - Arquitectura Multi-Tenant
from middleware_saas import init_tenants_app, gestor_tenants

from flask_login import LoginManager, login_required, current_user, login_user, logout_user
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect

from datetime import datetime, timedelta, date, timezone
from sqlalchemy import func, extract, text
from reportes import GeneradorReportes
from io import BytesIO
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('Agg')

# 🆕 IMPORTAR MIDDLEWARE MULTICLIENTE PRIMERO
from multicliente_middleware import (
    obtener_panaderia_usuario,
    filtrar_por_panaderia, 
    requiere_panaderia,
    get_panaderia_actual
)

# =============================================
# CONFIGURACIÓN INICIAL DE LA APP
# =============================================

# 🆕 OBTENER LA RUTA BASE DEL PROYECTO
basedir = os.path.abspath(os.path.dirname(__file__))
# 🆕 CREAR APLICACIÓN FLASK
app = Flask(__name__)
# ✅ DT-25: TenantContext.initialize_app() ELIMINADO.
# Su before_request duplicaba trabajo del @app.before_request de app.py
# (línea ~1736). La clase TenantContext sigue disponible para
# get_current_tenant_id(), is_super_admin(), ensure_tenant_context().
# INICIALIZAR SISTEMA SAAS MULTI-TENANT
init_tenants_app(app)
# print("🚀 Middleware SaaS - Sistema multi-tenant activado")

# =============================================
# 🗄️ CONFIGURACIÓN DE VARIABLES DE ENTORNO (.env)
# =============================================
# ✅ DT-14 fix: cargar .env ANTES de usar variables (secret_key, DATABASE_URL).
from dotenv import load_dotenv
import os

# Cargar variables de entorno
load_dotenv()

# =============================================
# 🔐 SECRET KEY (firma de sesiones Flask)
# =============================================
# ✅ DT-14 fix: leer SECRET_KEY del .env (no hardcodeada en el código).
# Fallback: clave de desarrollo (NO usar en producción).
app.secret_key = os.getenv('SECRET_KEY')
if not app.secret_key:
    import warnings
    warnings.warn(
        "SECRET_KEY no está seteada en .env. Usando clave de desarrollo insegura. "
        "En producción, generá una con: python -c \"import secrets; print(secrets.token_hex(32))\"",
        RuntimeWarning
    )
    app.secret_key = 'dev-only-insecure-key-cambiar-en-produccion'

app.config['SESSION_PERMANENT'] = False
app.config['PERMANENT_SESSION_LIFETIME'] = 3600

# =============================================
# 🛡️ DT-19: PROTECCIÓN CSRF CON FLASK-WTF
# =============================================
# Tokens CSRF firmados. Complementa la validación por Origin/Referer
# existente en _validar_origen_csrf() (defensa en profundidad).
csrf = CSRFProtect(app)
# app.config['WTF_CSRF_ENABLED'] = False  # <-- Comentado: CSRF reactivado

# =============================================
# =============================================
# 🌐 DT-37: FLASK-BABEL (i18n reportes)
# =============================================
# Soporte multi-idioma. El locale se resuelve por request
# a partir de g.idioma_tenant (cargado en antes_de_cada_peticion).
# La carpeta de traducciones se pasa DIRECTAMENTE al constructor
# (aplicar app.config['BABEL_TRANSLATION_DIRECTORIES'] después
# de Babel(app) es demasiado tarde: Babel ya leyó la config).
from flask_babel import Babel
from flask_babel import Babel, gettext as _

def _get_locale():
    """Devuelve el idioma del tenant actual (fallback: 'es')."""
    return getattr(g, 'idioma_tenant', None) or 'es'

babel = Babel(
    app,
    locale_selector=_get_locale,
    default_translation_directories=os.path.join(app.root_path, 'locales')
)

# =============================================
# 📝 DT-47: CONFIGURACIÓN DE LOGGING CENTRALIZADO
# =============================================
# Nivel: DEBUG en desarrollo, INFO en producción.
# Salida: consola + archivo rotativo (logs/panaderia.log).
# El archivo rota al alcanzar 5MB, conservando hasta 5 backups.
# 🆕 Prioridad: LOG_LEVEL en .env si existe, si no lógica FLASK_ENV (retrocompatible)
_env_log_level = os.getenv('LOG_LEVEL', '').strip().upper()
if _env_log_level in ('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'):
    _log_level = getattr(logging, _env_log_level)
elif os.getenv('FLASK_ENV') == 'development':
    _log_level = logging.DEBUG
else:
    _log_level = logging.INFO

logger = logging.getLogger('panaderia')
logger.setLevel(_log_level)

# Evitar handlers duplicados (Flask debug reload ejecuta el módulo 2 veces)
if not logger.handlers:
    _formatter = logging.Formatter(
        '[%(asctime)s] %(levelname)s [%(name)s] %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Handler 1: consola
    _console_handler = logging.StreamHandler()
    _console_handler.setLevel(_log_level)
    _console_handler.setFormatter(_formatter)
    logger.addHandler(_console_handler)
    
    # Handler 2: archivo rotativo
    try:
        os.makedirs('logs', exist_ok=True)
        _file_handler = RotatingFileHandler(
            'logs/panaderia.log',
            maxBytes=5 * 1024 * 1024,  # 5 MB
            backupCount=5,
            encoding='utf-8'
        )
        _file_handler.setLevel(_log_level)
        _file_handler.setFormatter(_formatter)
        logger.addHandler(_file_handler)
    except Exception as e:
        # Si no se puede crear el archivo, al menos funciona la consola
        logger.warning(f"⚠️ No se pudo crear el archivo de log: {e}")

# =============================================
# 🗄️ CONFIGURACIÓN DE BASE DE DATOS (POSTGRESQL)
# =============================================
# Usar PostgreSQL para la base de datos maestra
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL')
if not app.config['SQLALCHEMY_DATABASE_URI']:
    raise RuntimeError("DATABASE_URL no está definida en el entorno. Verificá tu archivo .env")
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# =============================================
# IMPORTAR DB PRIMERO, LUEGO MODELOS

# =============================================

# 🆕 SOLO IMPORTAR db PRIMERO
from models import db, MODULOS_SISTEMA, ROLES_PERMISOS

# 🆕 AHORA IMPORTAR TODOS LOS MODELOS GLOBALMENTE (ORDEN CORREGIDO)
# 🔴 CRÍTICO: ConfiguracionPanaderia y Tenant DEBEN estar PRIMERO
from models import ConfiguracionPanaderia, Tenant
from models import Usuario, Producto, Venta, DetalleVenta, MateriaPrima, Receta, MOLDES_USUALES, RecetaIngrediente, RecetaTopping, Panaderia, HistorialPrecioReceta
from models import OrdenProduccion, Categoria, Proveedor, HistorialCompra, HistorialInventario, BajaInventario
from models import ConfiguracionProduccion, HistorialRotacionProducto, ControlVidaUtil, Factura
from models import ProductoExterno, CompraExterna, RegistroDiario, SaldoBanco, PagoIndividual, DepositoBancario
from models import ESTADOS_DEPOSITO_VALIDOS
from models import JornadaVentas, obtener_jornada_activa
from models import ConsecutivoPOS, ConfiguracionSistema, Cliente
from models import calcular_rotacion_automatica, actualizar_rotaciones_automaticas
from models import analizar_productos_periodo
from models import calcular_proyeccion_ventas, generar_alertas_inteligentes
from models import LogSistema, RegistroFinanciero
from models import obtener_productos_sin_ventas_recientes, ActivoFijo, HistorialMantenimiento, CATEGORIAS_ACTIVOS, VIDA_UTIL_SUGERIDA
from facturacion import facturacion_electronica_disponible
from facturacion.generador_xml import generar_xml_ubl_21


# =============================================
# ✅ FORZAR REGISTRO DE MODELOS EN METADATA
# =============================================
# Esto asegura que todos los modelos estén en el metadata de SQLAlchemy
from sqlalchemy import MetaData
# ✅ Comentado para limpiar la terminal
# print("📋 Verificando modelos registrados en metadata...")
# for table in db.metadata.tables.values():
#     if table.schema is None or table.schema == 'public':
#         print(f"   ✅ Tabla registrada: {table.name}")
# print("📋 Verificación completada.")

# =============================================
# CONFIGURACIÓN FLASK-LOGIN
# =============================================

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Inicializar db con la app
db.init_app(app)
migrate = Migrate(app, db)

# =============================================
# ✅ EVENT LISTENER: GARANTIZAR search_path EN CADA CONEXIÓN DEL POOL
# =============================================
# Se ejecuta CADA VEZ que SQLAlchemy toma una conexión del pool.
# Garantiza que el search_path apunte al schema del tenant actual
# ANTES de cualquier consulta. Soluciona el bug multi-tenant de raíz.
from sqlalchemy import event
from sqlalchemy.engine import Engine
@event.listens_for(Engine, "checkout")
def configurar_search_path_en_checkout(dbapi_connection, connection_record, connection_proxy):
    """
    Se ejecuta en cada checkout de conexión del pool.
    Configura el search_path según el tenant actual del request.

    DT-11 fix v4: NUNCA acceder a current_user desde aquí. current_user es un
    LocalProxy de Flask-Login que dispara load_user al primer acceso. Como
    load_user a su vez hace db.session.execute() → checkout → este listener,
    se crea una recursión infinita que SQLAlchemy 2.0 aborta con
    "This session is provisioning a new connection; concurrent operations
    are not permitted" (isce).

    Solución: leer SOLO de flask.session (que es un dict, no dispara load_user).
    El before_request propio de la app (línea ~1758) ya setea session['tenant_id']
    durante el login, así que está disponible en todos los requests autenticados.

    ✅ PRIORIDAD:
    1. Si g.search_path_override está seteado → usarlo (permite cambiar schema explícitamente)
    2. Si no → usar session.get('tenant_id')
    """
    try:
        from flask import g, session, has_request_context

        # Solo actuar dentro del contexto de un request
        if not has_request_context():
            return

        # ✅ PRIORIDAD 1: Override explícito desde la ruta
        if hasattr(g, 'search_path_override') and g.search_path_override:
            search_path_final = g.search_path_override
        else:
            # ✅ PRIORIDAD 2: tenant_id desde session (NUNCA desde current_user)
            tenant_id = session.get('tenant_id')

            # Si no hay tenant identificado, no tocar el search_path
            if not tenant_id:
                return

            search_path_final = f"tenant_{tenant_id}, public"

        # Aplicar SET search_path directamente en la conexión DBAPI
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(f'SET search_path TO {search_path_final}')
        finally:
            cursor.close()

    except Exception as e:
        # Silenciar errores para no romper requests
        logger.warning(f"⚠️ [EVENT] Error configurando search_path en checkout: {e}")

@login_manager.user_loader
def load_user(user_id):
    """
    🎯 CARGA PROFESIONAL DE USUARIOS - ARQUITECTURA MULTI-TENANT
    Busca al usuario en el schema del tenant usando el tenant_id de la sesión.

    DT-11 fix v3: cachear el usuario en flask.g para evitar que Flask-Login
    dispare múltiples queries por request (una por cada current_user.<attr>).
    Esto reduce N queries por request a 1 sola, eliminando el error
    "This session is provisioning a new connection; concurrent operations
    are not permitted" causado por el event listener de search_path.

    Bitácora de intentos:
      v1: reducir queries en load_user → no resolvió (era concurrencia, no cantidad).
      v2: usar db.engine.connect() → PEOR (agotó el pool).
      v3: cache con flask.g → correcto (esta versión).
    """
    from sqlalchemy import text
    from flask import session, g

    # ✅ CACHE: si ya cargamos este usuario en el request actual, devolverlo sin query
    cached = getattr(g, '_load_user_cache', None)
    if cached is not None and str(cached.id) == str(user_id):
        return cached

    user = None
    try:
        tenant_id = session.get('tenant_id')

        # =============================================
        # 1. SI HAY tenant_id, BUSCAR EN ESE SCHEMA
        # =============================================
        if tenant_id:
            schema_name = f"tenant_{tenant_id}"
            result = db.session.execute(
                text(
                    f"SELECT id, username, password_hash, panaderia_id, rol, "
                    f"nombre_completo, email, telefono, activo, fecha_creacion "
                    f"FROM {schema_name}.usuarios WHERE id = :id"
                ),
                {'id': user_id}
            )
            user_data = result.fetchone()

            if user_data:
                user = Usuario()
                user.id = user_data[0]
                user.username = user_data[1]
                user.password_hash = user_data[2]
                user.panaderia_id = user_data[3]
                user.rol = user_data[4]
                user.nombre_completo = user_data[5]
                user.email = user_data[6]
                user.telefono = user_data[7]
                user.activo = user_data[8] if user_data[8] is not None else True
                user.fecha_creacion = user_data[9]
                user.tenant_id = tenant_id
                # ✅ FIX DE RAÍZ (1 Nov 2026): re-attachear a la db.session.
                # Sin esto, current_user es detached y db.session.commit() NO
                # persiste cambios en current_user (ver DT-nueva-CRÍTICA-3).
                # merge() busca por PK y devuelve una copia attached del objeto.
                user = db.session.merge(user)

        # =============================================
        # 2. FALLBACK: BUSCAR EN PUBLIC (solo para dev_master)
        # =============================================
        if user is None:
            result = db.session.execute(
                text(
                    "SELECT id, username, password_hash, panaderia_id, rol, "
                    "nombre_completo, email, telefono "
                    "FROM public.usuarios WHERE id = :id"
                ),
                {'id': user_id}
            )
            user_data = result.fetchone()

            if user_data:
                user = Usuario()
                user.id = user_data[0]
                user.username = user_data[1]
                user.password_hash = user_data[2]
                user.panaderia_id = user_data[3]
                user.rol = user_data[4]
                user.nombre_completo = user_data[5]
                user.email = user_data[6]
                user.telefono = user_data[7]
                user.tenant_id = 1
                # ✅ FIX DE RAÍZ (1 Nov 2026): re-attachear a la db.session.
                # Mismo motivo que en el branch tenant de arriba.
                user = db.session.merge(user)

    except Exception as e:
        # Rollback defensivo: si una query falla, liberamos la sesión para
        # que el siguiente request no herede un estado inconsistente.
        try:
            db.session.rollback()
        except Exception:
            pass
        logger.warning(f"⚠️ Error en user_loader: {e}")

    # ✅ Guardar en cache del request (incluso si es None, para no reintentar)
    g._load_user_cache = user
    return user

# =============================================
# 🆕 DEFINICIÓN DE MÓDULOS DEL SISTEMA
# =============================================


# =============================================
# 🆕 DECORADORES PARA CONTROL DE ACCESO
# =============================================

from functools import wraps

def permisos_requeridos(modulo, accion):
    """Decorador para verificar permisos en rutas.
    ✅ super_admin tiene acceso a TODO (consistente con modulo_requerido).
    ✅ Si la petición es AJAX (fetch), devuelve JSON 403 en vez de redirect."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            from flask import jsonify, request
            
            # Detectar si es una petición AJAX/Fetch
            is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json
            
            if not current_user.is_authenticated:
                if is_ajax:
                    return jsonify({'success': False, 'error': 'No autenticado. Inicia sesión.'}), 401
                return redirect(url_for('login'))
            
            # ✅ SUPER_ADMIN tiene acceso a TODO
            if current_user.rol == 'super_admin':
                return f(*args, **kwargs)
            
            if not current_user.tiene_permiso(modulo, accion):
                if is_ajax:
                    return jsonify({'success': False, 'error': 'No tienes permisos para realizar esta acción.'}), 403
                flash('❌ No tienes permisos para realizar esta acción', 'error')
                return redirect(url_for('dashboard'))
            
            return f(*args, **kwargs)
        
        return decorated_function
    return decorator

def modulo_requerido(modulo):
    """Decorador para verificar acceso al módulo completo - VERSIÓN MEJORADA"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))
            
            # ✅ SUPER_ADMIN tiene acceso a TODO (incluyendo gestión de clientes)
            if current_user.rol == 'super_admin':
                return f(*args, **kwargs)
            
            # ✅ ADMIN_CLIENTE NO puede acceder a gestión de clientes de otros
            if modulo == 'gestion_clientes' and current_user.rol == 'admin_cliente':
                flash('❌ Solo el soporte técnico puede acceder a la gestión de clientes', 'error')
                return redirect(url_for('dashboard'))
            
            if not current_user.puede_acceder_modulo(modulo):
                flash(f'❌ No tienes acceso al módulo {MODULOS_SISTEMA.get(modulo, modulo)}', 'error')
                return redirect(url_for('acceso_denegado'))
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def solo_super_admin(f):
    """Rutas de Gestión de Clientes (tenants): exclusivas de super_admin (dev_master).
    No depende de permisos: el permiso 'clientes' también lo usan los clientes
    del POS, y admin_cliente tiene todos los permisos de su tenant.
    ✅ Si la petición es AJAX/JSON, devuelve JSON 403 en vez de redirect."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        from flask import jsonify, request
        if not current_user.is_authenticated:
            return redirect(url_for('login'))
        if getattr(current_user, 'rol', None) != 'super_admin':
            logger.warning(f"🚫 [SOLO_SUPER_ADMIN] Acceso denegado a {request.path} - usuario: {current_user.username} (rol: {getattr(current_user, 'rol', None)})")
            is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json
            if is_ajax or request.method != 'GET':
                return jsonify({'success': False, 'error': 'No autorizado'}), 403
            flash('❌ Solo el soporte técnico puede acceder a la gestión de clientes', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

# =============================================
# 🆕 DECORADOR PARA VERIFICAR LICENCIA PREMIUM
# =============================================
def licencia_premium_requerida():
    """
    Decorador para verificar que el tenant tenga licencia Premium.
    Si es Básica o Local, redirige a página de upgrade.
    ✅ Si la petición es AJAX, devuelve JSON 403 en vez de redirect.
    """
    from functools import wraps
    from flask import flash, redirect, url_for, jsonify, request
    from flask_login import current_user
    
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Detectar si es una petición AJAX/Fetch
            is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.is_json
            
            if not current_user.is_authenticated:
                if is_ajax:
                    return jsonify({'success': False, 'error': 'No autenticado. Inicia sesión.'}), 401
                flash('Debes iniciar sesión', 'warning')
                return redirect(url_for('login'))
            
            # ✅ Obtener panaderia_id del usuario
            panaderia_id = current_user.panaderia_id
            
            # ✅ Usar la función helper para obtener configuración del schema correcto
            config = obtener_configuracion_panaderia_segura(panaderia_id)
            
            # ✅ Si no hay configuración, bloquear acceso
            if not config:
                if is_ajax:
                    return jsonify({'success': False, 'error': 'Configuración de licencia no encontrada.'}), 403
                flash('⚠️ Configuración de licencia no encontrada. Contacta al administrador.', 'error')
                return redirect(url_for('dashboard'))
            
            # ✅ Tipos de licencia que NO son premium
            tipos_no_premium = ['local', 'basico', 'nube_basica']
            
            # ✅ Verificar si tiene licencia Premium
            if config.tipo_licencia in tipos_no_premium:
                if is_ajax:
                    return jsonify({'success': False, 'error': 'Esta funcionalidad está disponible solo en el plan Premium.'}), 403
                flash('🔒 Esta funcionalidad está disponible solo en el plan Premium. ¡Mejora tu plan!', 'warning')
                return redirect(url_for('dashboard'))
            
            # ✅ Si es Premium, permitir acceso
            return f(*args, **kwargs)
        
        return decorated_function
    return decorator

# =============================================
# 🆕 CONTEXT PROCESSOR PARA PERMISOS EN TEMPLATES
# =============================================

@app.context_processor
def inject_user_permissions():
    """
    Inyecta funciones y variables globales en todos los templates.
    ✅ CORREGIDO: Manejo seguro de current_user cuando no hay sesión.
    """
    from flask_login import current_user
    
    # ✅ Helper interno para verificar autenticación de forma segura
    def _esta_autenticado():
        """Verifica autenticación sin explotar si current_user es None o LocalProxy sin resolver."""
        try:
            return (
                current_user is not None
                and hasattr(current_user, 'is_authenticated')
                and current_user.is_authenticated
            )
        except Exception:
            return False
    
    def usuario_puede(modulo, accion):
        if not _esta_autenticado():
            return False
        try:
            return current_user.tiene_permiso(modulo, accion)
        except Exception:
            return False
    
    def usuario_tiene_acceso(modulo):
        if not _esta_autenticado():
            return False
        try:
            return current_user.puede_acceder_modulo(modulo)
        except Exception:
            return False
    
    def modulos_permitidos():
        if not _esta_autenticado():
            return []
        try:
            return current_user.obtener_modulos_permitidos()
        except Exception:
            return []
    
    def modulos_con_acceso_completo():
        if not _esta_autenticado():
            return []
        try:
            return current_user.modulos_con_acceso_completo()
        except Exception:
            return []
    
    # ✅ Obtener configuración del tenant actual de forma segura
    config = None
    dias_restantes = None
    try:
        if _esta_autenticado():
            panaderia_id = getattr(current_user, 'panaderia_id', None)
            if panaderia_id:
                config = obtener_configuracion_panaderia_segura(panaderia_id)
                
                # ✅ Calcular días restantes de la licencia
                if config and getattr(config, 'fecha_expiracion', None):
                    try:
                        from datetime import date
                        fecha_exp = config.fecha_expiracion
                        # Normalizar a date si viene como datetime
                        if hasattr(fecha_exp, 'date'):
                            fecha_exp = fecha_exp.date()
                        dias_restantes = (fecha_exp - date.today()).days
                    except Exception:
                        dias_restantes = None
    except Exception:
        # ✅ Silenciar errores durante el arranque o requests sin sesión
        pass
    
    return dict(
        usuario_puede=usuario_puede,
        usuario_tiene_acceso=usuario_tiene_acceso,
        modulos_permitidos=modulos_permitidos,
        modulos_con_acceso_completo=modulos_con_acceso_completo,
        MODULOS_SISTEMA=MODULOS_SISTEMA,
        config=config,
        dias_restantes=dias_restantes
    )

# =============================================
# 🆕 FUNCIONES AUXILIARES PARA TENANT
# =============================================

def set_tenant_schema(tenant_id):
    """Establece el schema de PostgreSQL para el tenant"""
    from sqlalchemy import text
    schema_name = f"tenant_{tenant_id}"
    try:
        # ✅ Cambiar al schema del tenant usando text()
        db.session.execute(text(f'SET search_path TO {schema_name}, public'))
        db.session.commit()
        # print(f"🔧 PostgreSQL - Schema configurado: {schema_name}")
        return True
    except Exception as e:
        logger.error(f"❌ Error cambiando a schema {schema_name}: {e}")
        # ✅ Fallback al schema public
        try:
            db.session.execute(text('SET search_path TO public'))
            db.session.commit()
        except:
            pass
        return False

def verificar_y_crear_datos_tenant(tenant_id):
    from models import db, Panaderia, Categoria, Producto, RecetaTopping
    from sqlalchemy import text
    
    try:
        # ✅ Asegurar que estamos en el schema correcto
        db.session.execute(text(f'SET search_path TO tenant_{tenant_id}, public'))
        db.session.commit()
        
        # ✅ Verificar si existe Panadería para este tenant
        panaderia = Panaderia.query.filter_by(id=tenant_id).first()
        
        if not panaderia:
            # ✅ Crear panadería si no existe
            panaderia = Panaderia(
                id=tenant_id,
                nombre=f"Panadería {tenant_id}",
                direccion="Dirección por defecto",
                telefono="00000000"
            )
            db.session.add(panaderia)
            db.session.commit()
            logger.info(f"✅ Panadería creada para tenant {tenant_id}")
        
        # ✅ Verificar categorías - FORZAR RECARGA
        categorias = Categoria.query.filter_by(panaderia_id=tenant_id).all()
        
        
        if not categorias:
            logger.warning(f"⚠️ No se encontraron categorías para tenant {tenant_id}. Creando...")
            
            categorias_default = [
                Categoria(nombre="Panadería", panaderia_id=tenant_id),
                Categoria(nombre="Pastelería", panaderia_id=tenant_id),
                Categoria(nombre="Bebidas", panaderia_id=tenant_id)
            ]
            
            for cat in categorias_default:
                db.session.add(cat)
            
            db.session.commit()
            
            # ✅ REFRESCAR: Obtener IDs de las categorías recién creadas
            categorias = Categoria.query.filter_by(panaderia_id=tenant_id).all()
            logger.info(f"   ✅ Categorías creadas para tenant {tenant_id}")
        
            
        
                # ✅ NUEVO: NO crear productos de prueba automáticamente
        # Los productos se crean cuando el usuario los registra
        logger.info(f"   ℹ️ Tenant {tenant_id}: Sin productos de prueba (se crearán por el usuario)")
        
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Error en verificar_y_crear_datos_tenant para tenant {tenant_id}: {e}")
        db.session.rollback()
        return False

# =============================================
# ✅ DT-25: MIDDLEWARE ÚNICO - ANTES DE CADA PETICIÓN
# =============================================
# Refactor: reemplaza 2 before_request duplicados por uno solo.
# - Salta rutas públicas (static, login, logout, suscripcion_vencida)
# - CSRF por Origin (rápido, sin BD)
# - Detección de tenant por ORM (no psycopg2 raw)
# - Setea g.tenant + g.panaderia_id (contrato con security_utils)
# - Configura schema UNA vez
# - Verifica suscripción
# =============================================

_RUTAS_PUBLICAS = {'static', 'login', 'logout', 'suscripcion_vencida'}


def _validar_origen_csrf():
    """Valida Origin/Referer para POST/PUT/DELETE/PATCH. Retorna None si OK, response si falla."""
    from urllib.parse import urlparse
    _origen = request.headers.get('Origin') or request.headers.get('Referer')
    if not _origen:
        logger.warning(f"⚠️ POST sin Origin/Referer: {request.method} {request.path}")
        return None
    try:
        _origen_host = urlparse(_origen).netloc
        if _origen_host and _origen_host != request.host:
            logger.info(f"🚨 CSRF bloqueado: origen={_origen_host} host={request.host} path={request.path}")
            return jsonify({'success': False, 'error': 'Origen no autorizado.'}), 403
    except Exception as e:
        logger.warning(f"⚠️ Error validando origen: {e}")
        return jsonify({'success': False, 'error': 'Error validando origen.'}), 403
    return None


def _detectar_tenant():
    """
    Detecta el tenant del request actual.
    Orden: current_user > session > subdominio.
    Retorna dict con {id, nombre, subdominio, base_datos} o None.
    """
    from models import Tenant
    tenant_id = None

    # 1. Usuario autenticado (prioridad máxima)
    try:
        if current_user and current_user.is_authenticated:
            if hasattr(current_user, 'panaderia_id') and current_user.panaderia_id:
                tenant_id = current_user.panaderia_id
    except Exception:
        pass

    # 2. Sesión
    if not tenant_id and 'tenant_id' in session:
        tenant_id = session.get('tenant_id')

    # 3. Subdominio (producción)
    if not tenant_id:
        td = gestor_tenants.obtener_tenant_desde_request()
        if td:
            return td  # ya es dict completo

    # 4. Sin tenant → None (redirigir a login)
    if not tenant_id:
        return None

    # 5. Buscar por ORM (usa pool SQLAlchemy, no psycopg2 raw)
    tenant = Tenant.query.filter_by(id=tenant_id, activo=True).first()
    if not tenant:
        return None

    return {
        'id': tenant.id,
        'nombre': tenant.nombre,
        'subdominio': tenant.subdominio,
        'base_datos': tenant.base_datos,
    }


def _verificar_suscripcion(tenant_id):
    """Verifica vigencia de suscripción. Retorna redirect si vencida, None si OK."""
    from models import obtener_configuracion_panaderia
    try:
        config = obtener_configuracion_panaderia(tenant_id)
        if config is None:
            return None
        config.actualizar_estado_suscripcion()
        if config.tipo_licencia != 'local' and not config.suscripcion_activa:
            if request.endpoint and request.endpoint not in _RUTAS_PUBLICAS:
                return redirect(url_for('suscripcion_vencida'))
    except Exception as e:
        logger.warning(f"⚠️ Error verificando suscripción: {e}")
        try:
            db.session.rollback()
        except Exception:
            pass
        return None


@app.context_processor
def inject_csrf_token():
    """
    DT-19: Inyecta csrf_token() en el contexto de TODOS los templates.
    Permite usar {{ csrf_token() }} sin necesidad de importar flask_wtf.
    """
    from flask_wtf.csrf import generate_csrf
    return dict(csrf_token=generate_csrf)


@app.before_request
def antes_de_cada_peticion():
    # 1. Rutas públicas: no requieren tenant ni CSRF
    if request.endpoint in _RUTAS_PUBLICAS:
        return

    # 2. CSRF por Origin (solo POST/PUT/DELETE/PATCH)
    if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
        error_response = _validar_origen_csrf()
        if error_response is not None:
            return error_response

    # 3. Detectar tenant
    tenant = _detectar_tenant()
    if not tenant:
        # 🛡️ EXCEPCIÓN: No limpiar la sesión en el POST del login (para no romper el CSRF)
        if request.path == '/' and request.method == 'POST':
            # Es el login. Dejamos pasar para que Flask-WTF valide el CSRF.
            return None
        
        session.clear()
        logger.warning("⚠️ Sin tenant válido en request. Sesión limpiada. Redirigiendo a login.")
        return redirect(url_for('login'))

    # 4. Setear contexto en g (contrato con security_utils)
    g.tenant = tenant
    g.panaderia_id = tenant['id']
    g.current_tenant = f"tenant_{tenant['id']}"

    # 5. Marcar super admin
    try:
        g.es_super_admin = bool(current_user and current_user.is_authenticated and es_super_admin())
    except Exception:
        g.es_super_admin = False

        # 6. Configurar schema PostgreSQL (UNA sola vez)
    try:
        set_tenant_schema(tenant['id'])
    except Exception as e:
        logger.warning(f"⚠️ Error configurando schema para tenant {tenant['id']}: {e}")

    # 6b. 🌐 DT-37: Cargar idioma del tenant (para Flask-Babel)
    try:
        from models import ConfiguracionSistema
        _config_idioma = ConfiguracionSistema.query.filter_by(
            panaderia_id=tenant['id']
        ).first()
        g.idioma_tenant = (_config_idioma.idioma if _config_idioma else None) or 'es'
    except Exception as e:
        logger.warning(f"⚠️ Error leyendo idioma del tenant {tenant['id']}: {e}")
        g.idioma_tenant = 'es'

    # 7. Verificar suscripción
    response = _verificar_suscripcion(tenant['id'])
    if response is not None:
        return response
    
# =============================================
# 🆕 RUTA DE SUSCRIPCIÓN VENCIDA
# =============================================

@app.route('/suscripcion_vencida')
@login_required
def suscripcion_vencida():
    """Página que se muestra cuando la suscripción está vencida"""
    from models import obtener_configuracion_panaderia
    config = obtener_configuracion_panaderia(current_user.panaderia_id)
    return render_template('suscripcion_vencida.html', 
                         config=config,
                         dias_restantes=config.dias_para_expiracion)

# =============================================
# RUTAS PRINCIPALES DEL SISTEMA - SIN DUPLICADOS
# =============================================

# Ruta para el login - SOLO UNA VEZ
# =============================================
# RUTAS PRINCIPALES DEL SISTEMA - SIN DUPLICADOS
# =============================================

def es_super_usuario():
    """Verifica si el usuario actual es super usuario (dev_master)"""
    user_id = session.get('user_id')
    if not user_id:
        return False
    
    usuario = db.session.get(Usuario, user_id)
    
    # Identificar por nombre de usuario (dev_master)
    if usuario and usuario.username == 'dev_master':
        return True
    
    return False

def diagnosticar_recetas(panaderia_id):
    """Diagnóstico para ver qué recetas existen"""
    logger.debug(f"🔍 DIAGNÓSTICO RECETAS - Panadería {panaderia_id}:")
    
    # Ver todas las recetas de esta panadería
    todas_recetas = Receta.query.filter_by(panaderia_id=panaderia_id).all()
    logger.debug(f"   Total recetas en BD: {len(todas_recetas)}")
    
    for receta in todas_recetas:
        logger.debug(f"   - '{receta.nombre}' (ID: {receta.id}, Activo: {receta.activo})")
    
    # Ver recetas activas
    recetas_activas = Receta.query.filter_by(panaderia_id=panaderia_id, activo=True).all()
    logger.debug(f"   Recetas activas: {len(recetas_activas)}")
    
    return len(recetas_activas)


def obtener_panaderia_actual():
    """Obtener panadería actual del usuario logueado"""
    return session.get('panaderia_id')


# Ruta para el login - SOLO UNA VEZ
@app.route('/', methods=['GET', 'POST'])
def login():
    """🎯 SISTEMA DE LOGIN PROFESIONAL - ARQUITECTURA EXTENSIBLE"""
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        logger.debug(f"🔍 [LOGIN] Buscando usuario: {username}")
        # ✅ DT-16 fix: no imprimir la URI completa (contiene password).
        # Mostrar solo el host y el nombre de la BD para diagnóstico.
        _uri = app.config.get('SQLALCHEMY_DATABASE_URI', '')
        _uri_safe = _uri.split('@')[-1] if '@' in _uri else _uri
        logger.debug(f"🔍 [LOGIN] BD destino: ...@{_uri_safe}")
        
        # 🔧 CORREGIDO: Buscar usuario en PostgreSQL usando SQLAlchemy
        from sqlalchemy import text
        import re
        
        # =============================================
        # ✅ AGREGADO: BUSCAR EN SCHEMAS DE TENANTS
        # =============================================
        user_data = None
        user = None
        schema_actual = None  # ✅ Guardar el schema donde se encontró el usuario
        
        # 1. Primero, buscar en los schemas de tenants (para usuarios como admin_XX)
        try:
            # Obtener lista de schemas de tenants
            schemas_result = db.session.execute(
                text("SELECT schema_name FROM information_schema.schemata WHERE schema_name LIKE 'tenant_%' ORDER BY schema_name")
            )
            schemas = [row[0] for row in schemas_result]
            
            for schema in schemas:
                # Verificar si la tabla usuarios existe en este schema
                table_check = db.session.execute(
                    text(f"SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = :schema AND table_name = 'usuarios')"),
                    {'schema': schema}
                ).fetchone()[0]
                
                if table_check:
                    # Buscar usuario en este schema
                    result = db.session.execute(
                        text(f"SELECT id, username, password_hash, panaderia_id, rol, nombre_completo, email, telefono FROM {schema}.usuarios WHERE username = :username"),
                        {'username': username}
                    )
                    user_data = result.fetchone()
                    if user_data:
                        schema_actual = schema  # ✅ Guardar el schema
                        logger.info(f"✅ [LOGIN] Usuario encontrado en schema: {schema}")
                        break
        except Exception as e:
            logger.warning(f"⚠️ Error buscando en schemas: {e}")
        
        # 2. Si no se encontró en schemas, buscar en public (para dev_master y otros)
        if not user_data:
            try:
                # Ejecutar consulta directa en PostgreSQL
                result = db.session.execute(
                    text("SELECT id, username, password_hash, panaderia_id, rol, nombre_completo, email, telefono FROM public.usuarios WHERE username = :username"),
                    {'username': username}
                )
                user_data = result.fetchone()
                
                if user_data:
                    schema_actual = 'public'  # ✅ Guardar schema
                    logger.info(f"✅ [LOGIN] Usuario encontrado en public")
            except Exception as e:
                logger.warning(f"⚠️ Error en consulta PostgreSQL: {e}")
                user_data = None
        
        if user_data:
            # Crear objeto Usuario a partir de los datos
            user = Usuario()
            user.id = user_data[0]
            user.username = user_data[1]
            user.password_hash = user_data[2]
            user.panaderia_id = user_data[3]
            user.rol = user_data[4]
            user.nombre_completo = user_data[5]
            user.email = user_data[6]
            user.telefono = user_data[7]
            
            # ✅ EXTRAER tenant_id DEL SCHEMA DONDE SE ENCONTRÓ EL USUARIO
            tenant_id = 1  # Valor por defecto
            if schema_actual and schema_actual != 'public':
                match = re.search(r'tenant_(\d+)', schema_actual)
                if match:
                    tenant_id = int(match.group(1))
                    logger.info(f"🏪 [LOGIN] Tenant ID extraído del schema: {tenant_id}")
            
            user.tenant_id = tenant_id
            
            logger.info(f"✅ [LOGIN] USUARIO ENCONTRADO: {user.username}")
            # ✅ SEGURIDAD: hash truncado + debug (nunca hash completo en INFO)
            logger.debug(f"📦 [LOGIN] Hash en BD (preview): {user.password_hash[:20] if user.password_hash else 'N/A'}...")
            logger.info(f"🏪 [LOGIN] Panadería ID: {user.panaderia_id}")
            logger.info(f"🏪 [LOGIN] Tenant ID: {user.tenant_id}")
            
            # =============================================
            # ✅ CORREGIDO: Guardar tenant en sesión usando tenant_id REAL
            # =============================================
            schema_name = f"tenant_{tenant_id}"
            session['tenant_id'] = tenant_id
            session['tenant_schema'] = schema_name
            logger.info(f"🏪 [LOGIN] Tenant asignado: {schema_name} (tenant_id: {tenant_id})")
            
            # 🎯 ARQUITECTURA PROFESIONAL - MÚLTIPLES MÉTODOS DE VERIFICACIÓN
            login_exitoso, metodo_usado = verificar_credenciales(user, password)
            
            if login_exitoso:
                logger.info(f"✅ [LOGIN] Verificación exitosa con método: {metodo_usado}")
                
                # 🔐 REGISTRO DE ACTIVIDAD (PREPARACIÓN PARA AUDITORÍA)
                registrar_intento_login(user.id, True, metodo_usado)
                
                # =============================================
                # 🆕 VERIFICAR FECHA DE EXPIRACIÓN DE LICENCIA
                # =============================================
                from models import ConfiguracionPanaderia
                from datetime import datetime
                
                # Obtener configuración de la panadería del usuario
                config = ConfiguracionPanaderia.query.filter_by(
                    tenant_id=user.panaderia_id
                ).first()
                
                # Si no encuentra por tenant_id, buscar por panaderia_id
                if not config:
                    config = ConfiguracionPanaderia.query.filter_by(
                        panaderia_id=user.panaderia_id
                    ).first()
                
                                # ✅ FIX: super_admin NUNCA es bloqueado por verificación de licencia
                # Solo verificamos licencia para usuarios clientes (admin_cliente, supervisor, cajero)
                es_super_admin = (user.rol == 'super_admin')
                
                # Verificar si la licencia es de tipo local (permanente) o tiene fecha de expiración
                if not es_super_admin and config and config.tipo_licencia != 'local' and config.fecha_expiracion:
                    hoy = datetime.now().date()
                    
                    # ✅ CORREGIDO: Convertir a date si es datetime
                    if isinstance(config.fecha_expiracion, datetime):
                        fecha_exp = config.fecha_expiracion.date()
                    else:
                        fecha_exp = config.fecha_expiracion
                    
                    dias_restantes = (fecha_exp - hoy).days
                    
                    if dias_restantes < 0:
                        # Licencia expirada - redirigir a licencia_expirada
                        flash('🔴 ¡ATENCIÓN! Tu licencia ha expirado. No podrás acceder al sistema hasta que renueves. 📞 Contáctanos: 3102482881 o ✉️ mauricioandreserazo@outlook.com', 'error')
                        return redirect(url_for('licencia_expirada'))
                    
                    # Opcional: mostrar alerta si está por vencer (7 días o menos)
                    elif dias_restantes <= 7 and dias_restantes >= 0:
                        flash(f'⚠️ Tu licencia vence en {dias_restantes} días. Renueva pronto.', 'warning')
                # =============================================
                # FIN DE VERIFICACIÓN
                # =============================================
                
                login_user(user)
                session['user_id'] = user.id
                session['username'] = user.username
                session['rol'] = user.rol
                session['panaderia_id'] = user.panaderia_id
                
                logger.info(f"✅ [LOGIN] Login exitoso: {username}")
                flash('Inicio de sesión exitoso!', 'success')
                return redirect(url_for('dashboard'))
            else:
                # 🔐 REGISTRO DE INTENTO FALLIDO
                registrar_intento_login(user.id, False, 'fallido')
                logger.error(f"❌ [LOGIN] Todas las verificaciones fallaron")
        
        else:
            logger.error(f"❌ [LOGIN] USUARIO NO ENCONTRADO en PostgreSQL")
            # 🔐 REGISTRO DE INTENTO FALLIDO (usuario no existe)
            registrar_intento_login(None, False, 'usuario_no_existe')
        
        flash('Usuario o contraseña incorrectos', 'error')
        logger.error(f"❌ [LOGIN] Login fallido para: {username}")
    
    # =============================================
    # 🔍 OBTENER TENANT PARA MOSTRAR EN EL LOGIN
    # =============================================
    # Obtener nombre del tenant para mostrarlo en el login
    tenant_actual = "Panadería Principal"
    tenant_id = session.get('tenant_id', 1)
    
    # Si hay un tenant en sesión, obtener su nombre
    if 'tenant_id' in session:
        try:
            from models import Tenant
            # ✅ DT: SQLAlchemy 2.0 — usar db.session.get() en lugar de Query.get() (deprecado)
            tenant = db.session.get(Tenant, session['tenant_id'])
            if tenant:
                tenant_actual = tenant.nombre
        except Exception as e:
            logger.warning(f"⚠️ Error obteniendo tenant para login: {e}")
    
    # Si el usuario está autenticado, usar su panadería
    if hasattr(current_user, 'is_authenticated') and current_user.is_authenticated:
        try:
            if hasattr(current_user, 'panaderia_id') and current_user.panaderia_id:
                from models import Tenant
                # ✅ DT: SQLAlchemy 2.0 — usar db.session.get() en lugar de Query.get() (deprecado)
                tenant = db.session.get(Tenant, current_user.panaderia_id)
                if tenant:
                    tenant_actual = tenant.nombre
                    tenant_id = current_user.panaderia_id
        except Exception as e:
            logger.warning(f"⚠️ Error obteniendo tenant del usuario: {e}")
    
    return render_template('login.html', 
                         tenant_actual=tenant_actual,
                         tenant_id=tenant_id)

def verificar_credenciales(user, password):
    """
    🎯 VERIFICACIÓN PROFESIONAL DE CREDENCIALES
    Usa check_password_hash de werkzeug para verificar contraseñas
    Retorna: (éxito, método_usado)
    """
    # 1. VERIFICACIÓN CON HASH SEGURO (werkzeug) - PARA TODOS LOS USUARIOS
    try:
        # ✅ Usar check_password_hash (importado globalmente)
        if check_password_hash(user.password_hash, password):
            return True, 'hash_seguro'
        else:
            logger.error(f"❌ [VERIFICACIÓN] Hash no coincide")
            return False, 'fallido'
    except Exception as e:
        logger.warning(f"⚠️ [VERIFICACIÓN] Error: {e}")
        return False, 'error'
    
    # 🆕 ESPACIO RESERVADO PARA MÉTODOS FUTUROS
    # - Verificación con OTP (One-Time Password)
    # - Verificación con API externa (SSO)
    # - Verificación con biometrics
    # - Verificación con tokens JWT

def registrar_intento_login(user_id, exitoso, metodo):
    """
    🎯 PREPARACIÓN PARA SISTEMA DE AUDITORÍA PROFESIONAL
    En FASE 2, esto se migrará a tabla de auditoría en base de datos
    """
    try:
        # 📊 LOG TEMPORAL - EN FASE 2 SE MIGRA A BASE DE DATOS
        logger.info(f"📊 [AUDITORÍA] Login - UserID: {user_id}, Exitoso: {exitoso}, Método: {metodo}")
        
        # 🆕 CÓDIGO PREPARADO PARA FASE 2 (ACTUALMENTE COMENTADO)
        # from datetime import datetime
        # from models import AuditoriaLogin  # 🎯 TABLA POR CREAR EN FASE 2
        # 
        # auditoria = AuditoriaLogin(
        #     usuario_id=user_id,
        #     exitoso=exitoso,
        #     metodo_autenticacion=metodo,
        #     ip_address=request.remote_addr,
        #     user_agent=request.headers.get('User-Agent'),
        #     fecha_hora=datetime.now()
        # )
        # db.session.add(auditoria)
        # db.session.commit()
        
    except Exception as e:
        logger.warning(f"⚠️ [AUDITORÍA] Error registrando intento: {e}")

# Ruta de fallback segura
@app.route('/acceso_denegado')
@login_required
def acceso_denegado():
    return render_template('acceso_denegado.html')

# =============================================
# 🆕 NUEVA RUTA PARA LICENCIA EXPIRADA
# =============================================
@app.route('/licencia_expirada')
def licencia_expirada():
    """Página específica para licencia expirada"""
    return render_template('licencia_expirada.html')

# Ruta para el dashboard - SOLO UNA VEZ
@app.route('/dashboard')
@login_required
def dashboard():
    # ✅ VERIFICACIÓN SEGURA
    try:
        if hasattr(current_user, 'is_authenticated') and current_user.is_authenticated:
            logger.debug(f"🔍 [DEBUG] Usuario: {current_user.username}, Rol: {current_user.rol}, Authenticated: {current_user.is_authenticated}")
        else:
            logger.debug("🔍 [DEBUG] Usuario: No autenticado")
    except Exception as e:
        logger.debug(f"🔍 [DEBUG] Error obteniendo usuario: {e}")
    return render_template('dashboard.html', username=session.get('username', 'Usuario'))

@app.route('/recuperar_password')
def recuperar_password():
    """Página de recuperación de contraseña - Fase actual: Contacto con administrador"""
    return render_template('recuperar_password.html')

@app.route('/solicitar_demo')
def solicitar_demo():
    """Página para solicitar demo del sistema"""
    return render_template('solicitar_demo.html')

# Ruta para el punto de venta
@app.route('/punto_venta')
@login_required
@tenant_required
@modulo_requerido('punto_venta')
def punto_venta():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # ✅ OBTENER panaderia_id DE LA SESIÓN (CON ACCESO REMOTO)
    panaderia_actual = obtener_panaderia_actual()  # ← ÚNICO CAMBIO AQUÍ
    
    # ✅ BLOQUE SUPER USUARIO: redirigir a gestión de clientes
    if es_super_usuario():
        flash("🔧 Como super usuario, esta función es para clientes. Ve a 'Gestión de Clientes'.", "info")
        return redirect(url_for('gestion_clientes'))
    
    # ✅ OBTENER PRODUCTOS FILTRADOS POR PANADERÍA
    productos_internos = Producto.query.filter_by(panaderia_id=panaderia_actual, activo=True).all()
    
    productos_externos = ProductoExterno.query.filter_by(panaderia_id=panaderia_actual, activo=True).all()
    
    # ✅ OBTENER CATEGORÍAS PARA ORGANIZAR PRODUCTOS
    categorias = Categoria.query.filter_by(panaderia_id=panaderia_actual).all()
    
    # ✅ OBTENER CLIENTES PARA EL SELECT
    clientes = Cliente.query.filter_by(activo=True, panaderia_id=current_user.panaderia_id).all()
    
    # Debug temporal para verificar
    logger.debug(f"DEBUG PUNTO VENTA: Panadería {panaderia_actual}")
    logger.debug(f"DEBUG: {len(productos_internos)} productos internos")
    logger.debug(f"DEBUG: {len(productos_externos)} productos externos")
    logger.debug(f"DEBUG: {len(categorias)} categorías")
    
    return render_template('punto_venta.html',
                         productos_internos=productos_internos,
                         productos_externos=productos_externos,
                         categorias=categorias,
                         clientes=clientes)

# EN app.py - AGREGAR ESTA RUTA DE DIAGNÓSTICO URGENTE
@app.route('/debug_punto_venta')
@login_required
@modulo_requerido('punto_venta')
def debug_punto_venta():
    """Diagnóstico urgente del punto de venta"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 1. Verificar todos los productos
    todos_productos = Producto.query.filter_by(panaderia_id=current_user.panaderia_id).all()
    
    # 2. Productos que deberían aparecer en búsqueda
    productos_busqueda = Producto.query.filter(
        Producto.activo == True,
        Producto.stock_actual > 0
    ).all()
    
    # 3. Productos de producción específicamente
    productos_produccion = Producto.query.filter_by(tipo_producto="produccion", panaderia_id=current_user.panaderia_id).all()
    
    # 4. Recetas con productos asociados
    recetas_con_producto = Receta.query.filter(Receta.producto_id.isnot(None), Receta.panaderia_id == current_user.panaderia_id).all()
    
    debug_info = {
        'total_productos': len(todos_productos),
        'productos_activos_con_stock': len(productos_busqueda),
        'productos_produccion': len(productos_produccion),
        'recetas_con_producto': len(recetas_con_producto),
        'detalle_productos': [],
        'detalle_recetas': []
    }
    
    for producto in todos_productos:
        debug_info['detalle_productos'].append({
            'id': producto.id,
            'nombre': producto.nombre,
            'tipo': producto.tipo_producto,
            'activo': producto.activo,
            'stock_actual': producto.stock_actual,
            'precio': producto.precio_venta,
            'tiene_receta': producto.receta_id is not None,
            'aparece_en_busqueda': producto.activo and producto.stock_actual > 0
        })
    
    for receta in recetas_con_producto:
        debug_info['detalle_recetas'].append({
            'id': receta.id,
            'nombre': receta.nombre,
            'producto_id': receta.producto_id,
            'producto_nombre': receta.producto.nombre if receta.producto else 'NO',
            'producto_stock': receta.producto.stock_actual if receta.producto else 0
        })
    
    return render_template('debug_punto_venta.html', debug=debug_info)

# Ruta para buscar productos (API)
@app.route('/buscar_producto')
@login_required
@modulo_requerido('punto_venta')
@tenant_required
def buscar_producto():
    """Búsqueda unificada de productos (panadería + externos) - VERSIÓN FUNCIONAL"""
    query = request.args.get('q', '').lower()
        # 🔍 DIAGNÓSTICO COMPLETO
    user_id = session.get('user_id')
    panaderia_id = obtener_panaderia_actual()
    logger.debug(f"🔍 DIAGNÓSTICO buscar_producto:")
    logger.debug(f"   👤 User ID: {user_id}")
    logger.debug(f"   🏪 Panadería ID: {panaderia_id}")
    logger.debug(f"   👑 Es super usuario: {es_super_usuario()}")
    logger.debug(f"   🔍 Query: '{query}'")
    
    # ✅ ✅ ✅ NUEVO: BLOQUE SUPER USUARIO (AGREGA ESTO) ✅ ✅ ✅
    if es_super_usuario():
        logger.debug("🔍 Super usuario realizando búsqueda - retornando vacío")
        return jsonify([])  # Super usuario no ve productos en búsqueda
    # ✅ ✅ ✅ FIN BLOQUE SUPER USUARIO ✅ ✅ ✅
    
    try:
        resultados = []
        
        logger.debug(f"🔍 Iniciando búsqueda con query: '{query}'")
        
        # PRODUCTOS DE PANADERÍA
        from utilidades.consultas_filtradas import productos_activos_con_stock
        productos_panaderia = productos_activos_con_stock().all()
        logger.debug(f"🍞 Productos panadería encontrados: {len(productos_panaderia)}")
        
        # PRODUCTOS EXTERNOS
        from utilidades.consultas_filtradas import productos_externos_activos_con_stock
        productos_externos = productos_externos_activos_con_stock().all()
        logger.debug(f"🥤 Productos externos encontrados: {len(productos_externos)}")
        
        # AGREGAR PRODUCTOS DE PANADERÍA
        for producto in productos_panaderia:
            nombre_lower = producto.nombre.lower()
            if query in nombre_lower or query == '':
                resultados.append({
                    'id': producto.id,
                    'nombre': producto.nombre,
                    'precio': float(producto.precio_venta),
                    'stock_actual': producto.stock_actual,
                    'categoria': getattr(producto.categoria, 'nombre', 'Panadería') if hasattr(producto, 'categoria') and producto.categoria else 'Panadería',
                    'tipo_producto': getattr(producto, 'tipo_producto', 'produccion'),
                    'es_externo': False
                })
                logger.debug(f"✅ Agregado panadería: {producto.nombre}")
        
        # AGREGAR PRODUCTOS EXTERNOS
        for producto in productos_externos:
            nombre_lower = producto.nombre.lower()
            if query in nombre_lower or query == '':
                resultados.append({
                    'id': producto.id + 10000,  # Offset para evitar conflictos
                    'nombre': producto.nombre,
                    'precio': float(producto.precio_venta),
                    'stock_actual': producto.stock_actual,
                    'categoria': producto.categoria,
                    'tipo_producto': 'produccion',  # Mismo tipo para compatibilidad
                    'es_externo': True,
                    'producto_externo_id': producto.id
                })
                logger.debug(f"✅ Agregado externo: {producto.nombre}")
        
        logger.debug(f"🎯 Total resultados: {len(resultados)}")
        
        # DEBUG: Mostrar primeros resultados (nivel DEBUG, no INFO)
        for i, r in enumerate(resultados[:3]):
            logger.debug(f"  {i+1}. {r['nombre']} (ID: {r['id']}, Precio: {r['precio']})")
        
        return jsonify(resultados)
        
    except Exception as e:
        logger.error(f"❌ Error en búsqueda de productos: {e}")
        import traceback
        traceback.print_exc()
        return jsonify([])

@app.route('/debug_productos_punto_venta')
@login_required
@modulo_requerido('punto_venta')
def debug_productos_punto_venta():
    """Debug: Verificar qué productos están disponibles para punto de venta"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Productos de panadería
    from utilidades.consultas_filtradas import productos_activos_con_stock
    productos_panaderia = productos_activos_con_stock().all()
    
    # Productos externos
    from utilidades.consultas_filtradas import productos_externos_activos_con_stock
    productos_externos = productos_externos_activos_con_stock().all()
    
    resultado = {
        'panaderia_count': len(productos_panaderia),
        'externos_count': len(productos_externos),
        'panaderia': [{'id': p.id, 'nombre': p.nombre, 'stock': p.stock_actual} for p in productos_panaderia],
        'externos': [{'id': p.id, 'nombre': p.nombre, 'stock': p.stock_actual} for p in productos_externos]
    }
    
    return jsonify(resultado)
    
# === 🆕 FUNCIONES PARA MANEJO DE CONSECUTIVOS POS ===


def obtener_consecutivo_pos():
    """Obtiene y incrementa el consecutivo POS desde PostgreSQL (multi-tenant)"""
    try:
        from sqlalchemy import text as sql_text
        
        # 1. Obtener panaderia_id
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        logger.info(f"🔢 [CONSECUTIVO] Panadería ID: {panaderia_id} (schema: {schema_name})")
        
        # 2. Verificar si existe la tabla consecutivos_pos en el schema
        check_table = db.session.execute(
            sql_text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = :schema AND table_name = 'consecutivos_pos'
                )
            """),
            {"schema": schema_name}
        ).scalar()
        
        # 3. Verificar tabla (fuente de verdad: db/schema_tenant_canonical.sql)
        #    La tabla DEBE existir (crear_tenant_saas() la crea). Si no existe,
        #    es un error de infraestructura: NO se auto-repara en runtime.
        if not check_table:
            logger.error(f"❌ [CONSECUTIVO] Tabla consecutivos_pos no existe en {schema_name}. "
                         f"Ejecutar crear_tenant_saas() para crearla.")
            return 1  # Fallback seguro, pero loguea el error
        
        # 4. Obtener el consecutivo actual
        result = db.session.execute(
            sql_text(f"""
                SELECT id, numero_actual 
                FROM {schema_name}.consecutivos_pos 
                WHERE panaderia_id = :panaderia_id
                LIMIT 1
            """),
            {"panaderia_id": panaderia_id}
        ).fetchone()
        
        if result:
            # Existe: incrementar
            nuevo_numero = (result[1] or 0) + 1
            db.session.execute(
                sql_text(f"""
                    UPDATE {schema_name}.consecutivos_pos 
                    SET numero_actual = :numero, updated_at = NOW()
                    WHERE id = :id
                """),
                {"numero": nuevo_numero, "id": result[0]}
            )
        else:
            # No existe: crear con numero 1
            nuevo_numero = 1
            db.session.execute(
                sql_text(f"""
                    INSERT INTO {schema_name}.consecutivos_pos (panaderia_id, numero_actual)
                    VALUES (:panaderia_id, :numero)
                """),
                {"panaderia_id": panaderia_id, "numero": nuevo_numero}
            )
        
        db.session.commit()
        logger.info(f"✅ [CONSECUTIVO] Nuevo: {nuevo_numero}")
        return nuevo_numero
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ [CONSECUTIVO] Error: {e}")
        import traceback
        traceback.print_exc()
        return 1  # Fallback seguro


def tipo_facturacion_vigente(config):
    """'ELECTRONICA' solo si la panadería la eligió y el sistema ya puede enviar a la DIAN"""
    if config.tipo_facturacion == 'ELECTRONICA' and facturacion_electronica_disponible():
        return 'ELECTRONICA'
    return 'POS'


def obtener_configuracion_sistema():
    """
    Obtiene la configuración del sistema para la panadería actual.
    Si no existe, crea una con datos reales de configuracion_panaderia.
    """
    from models import ConfiguracionSistema
    
    
    from sqlalchemy import text as sql_text
    
    try:
        panaderia_id = current_user.panaderia_id if hasattr(current_user, 'panaderia_id') else 1
        
        # ✅ FIX MULTI-TENANT: Forzar search_path al schema del tenant actual
        # Esto evita que se consulte por error public.configuracion_sistema (tabla vieja sin columnas nuevas)
        schema_name = f"tenant_{panaderia_id}"
        try:
            db.session.execute(sql_text(f'SET search_path TO {schema_name}, public'))
        except Exception as e:
            logger.warning(f"⚠️ [CONFIG] No se pudo configurar search_path a {schema_name}: {e}")
        
        config = ConfiguracionSistema.query.filter_by(panaderia_id=panaderia_id).first()
        
        if not config:
            # ✅ OBTENER DATOS REALES DESDE configuracion_panaderia
            nombre_real = f'Panadería {panaderia_id}'
            nit_real = ''
            direccion_real = ''
            telefono_real = ''
            
            try:
                from sqlalchemy import text as sql_text
                schema_name = f"tenant_{panaderia_id}"
                result = db.session.execute(
                    sql_text(f"""
                        SELECT nombre_panaderia, nit, direccion, telefono_contacto
                        FROM {schema_name}.configuracion_panaderia 
                        WHERE panaderia_id = :panaderia_id LIMIT 1
                    """),
                    {"panaderia_id": panaderia_id}
                ).fetchone()
                
                if result:
                    nombre_real = result[0] or nombre_real
                    nit_real = result[1] or ''
                    direccion_real = result[2] or ''
                    telefono_real = result[3] or ''
                    logger.info(f"✅ [CONFIG] Datos obtenidos: {nombre_real}")
            except Exception as e:
                logger.warning(f"⚠️ [CONFIG] No se pudo obtener configuracion_panaderia: {e}")
            
            config = ConfiguracionSistema(
                panaderia_id=panaderia_id,
                tipo_facturacion='POS',
                nombre_empresa=nombre_real,
                nit_empresa=nit_real,
                direccion_empresa=direccion_real,
                telefono_empresa=telefono_real,
                ciudad_empresa='',
                regimen_empresa='Simplificado'
            )
            db.session.add(config)
            db.session.commit()
            logger.info(f"✅ Configuración creada para panadería {panaderia_id}")
        
        return config
        
    except Exception as e:
        logger.info(f"Error obteniendo configuración: {e}")
        # Retornar objeto por defecto en caso de error
        return type('ConfigDefault', (), {
            'panaderia_id': 1,
            'nit_empresa': '',
            'nombre_empresa': 'Panadería',
            'direccion_empresa': '',
            'telefono_empresa': '',
            'ciudad_empresa': '',
            'regimen_empresa': 'Simplificado',
            'tipo_facturacion': 'POS'
        })()
        
def obtener_configuracion_moneda():
    """
    Obtiene la configuración de moneda del tenant actual
    Retorna: dict con moneda, usa_centavos, simbolo, decimales
    """
    try:
        config = obtener_configuracion_sistema()
        
        # ✅ Mapeo de monedas
        MONEDAS = {
            'COP': {'simbolo': '$', 'decimales': 0, 'pais': 'Colombia'},
            'MXN': {'simbolo': '$', 'decimales': 2, 'pais': 'México'},
            'USD': {'simbolo': '$', 'decimales': 2, 'pais': 'Estados Unidos'},
            'EUR': {'simbolo': '€', 'decimales': 2, 'pais': 'España'},
            'ARS': {'simbolo': '$', 'decimales': 2, 'pais': 'Argentina'},
            'CLP': {'simbolo': '$', 'decimales': 0, 'pais': 'Chile'},
            'BRL': {'simbolo': 'R$', 'decimales': 2, 'pais': 'Brasil'},
            'PEN': {'simbolo': 'S/', 'decimales': 2, 'pais': 'Perú'},
            'ANG': {'simbolo': 'ƒ', 'decimales': 2, 'pais': 'Antillas Holandesas'},
        }
        
        moneda_code = config.moneda if config.moneda else 'COP'
        usa_centavos = config.usa_centavos if config.usa_centavos is not None else False
        
        # ✅ Si usa_centavos es False, forzar 0 decimales
        decimales = MONEDAS.get(moneda_code, MONEDAS['COP'])['decimales'] if usa_centavos else 0
        simbolo = config.simbolo_moneda if config.simbolo_moneda else MONEDAS.get(moneda_code, MONEDAS['COP'])['simbolo']
        
        return {
            'moneda': moneda_code,
            'usa_centavos': usa_centavos,
            'simbolo': simbolo,
            'decimales': decimales,
            'pais': MONEDAS.get(moneda_code, MONEDAS['COP'])['pais']
        }
    except Exception as e:
        logger.warning(f"⚠️ Error obteniendo config moneda: {e}")
        return {
            'moneda': 'COP',
            'usa_centavos': False,
            'simbolo': '$',
            'decimales': 0,
            'pais': 'Colombia'
        }

def reiniciar_consecutivo_pos():
    """
    ⚠️ SOLO PARA PRUEBAS: Reinicia el consecutivo a 0
    """
    try:
        consecutivo = ConsecutivoPOS.query.filter_by(panaderia_id=current_user.panaderia_id).first()
        if consecutivo:
            consecutivo.numero_actual = 0
            db.session.commit()
            logger.info("✅ Consecutivo POS reiniciado a 0")
        return True
    except Exception as e:
        logger.error(f"❌ Error reiniciando consecutivo: {e}")
        return False
    
# =============================================
# 🆕 APIs PARA GESTIÓN DEL CONSECUTIVO POS
# =============================================

@app.route('/api/consecutivo-pos/estado', methods=['GET'])
@login_required
@modulo_requerido('configuracion')
@tenant_required
def api_consecutivo_pos_estado():
    """API para obtener el estado actual del consecutivo POS"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    try:
        from sqlalchemy import text as sql_text
        
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        # Verificar si existe la tabla
        check_table = db.session.execute(
            sql_text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = :schema AND table_name = 'consecutivos_pos'
                )
            """),
            {"schema": schema_name}
        ).scalar()
        
        if not check_table:
            # La tabla DEBE existir (crear_tenant_saas() la crea).
            # Si no existe, error de infraestructura. NO auto-reparar en runtime.
            logger.error(f"❌ [CONSECUTIVO-ESTADO] Tabla consecutivos_pos no existe en {schema_name}.")
            return jsonify({
                'success': False,
                'error': 'La tabla de consecutivos no existe. Ejecutar crear_tenant_saas().'
            }), 500
        
        # Obtener el consecutivo actual
        result = db.session.execute(
            sql_text(f"""
                SELECT numero_actual, updated_at 
                FROM {schema_name}.consecutivos_pos 
                WHERE panaderia_id = :panaderia_id
                LIMIT 1
            """),
            {"panaderia_id": panaderia_id}
        ).fetchone()
        
        if result:
            return jsonify({
                'success': True,
                'numero_actual': result[0] or 0,
                'updated_at': result[1].isoformat() if result[1] else None
            })
        else:
            return jsonify({
                'success': True,
                'numero_actual': 0,
                'updated_at': None
            })
        
    except Exception as e:
        logger.error(f"❌ Error obteniendo estado consecutivo: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/consecutivo-pos/reiniciar', methods=['POST'])
@login_required
@solo_super_admin
@tenant_required
def api_consecutivo_pos_reiniciar():
    """⚠️ SOLO PARA PRUEBAS: Reinicia el consecutivo POS a 0"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    try:
        from sqlalchemy import text as sql_text
        
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        # Verificar si existe la tabla
        check_table = db.session.execute(
            sql_text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = :schema AND table_name = 'consecutivos_pos'
                )
            """),
            {"schema": schema_name}
        ).scalar()
        
        if not check_table:
            # La tabla DEBE existir (crear_tenant_saas() la crea).
            # Si no existe, error de infraestructura. NO auto-reparar en runtime.
            logger.error(f"❌ [CONSECUTIVO-REINICIAR] Tabla consecutivos_pos no existe en {schema_name}.")
            return jsonify({
                'success': False,
                'error': 'La tabla de consecutivos no existe. Ejecutar crear_tenant_saas().'
            }), 500
        
        # Verificar si existe registro
        result = db.session.execute(
            sql_text(f"""
                SELECT id FROM {schema_name}.consecutivos_pos 
                WHERE panaderia_id = :panaderia_id
                LIMIT 1
            """),
            {"panaderia_id": panaderia_id}
        ).fetchone()
        
        if result:
            # Actualizar a 0
            db.session.execute(
                sql_text(f"""
                    UPDATE {schema_name}.consecutivos_pos 
                    SET numero_actual = 0, updated_at = NOW()
                    WHERE id = :id
                """),
                {"id": result[0]}
            )
        else:
            # Crear con 0
            db.session.execute(
                sql_text(f"""
                    INSERT INTO {schema_name}.consecutivos_pos (panaderia_id, numero_actual)
                    VALUES (:panaderia_id, 0)
                """),
                {"panaderia_id": panaderia_id}
            )
        
        db.session.commit()
        logger.info(f"✅ [CONSECUTIVO] Reiniciado a 0 para panadería {panaderia_id}")
        
        return jsonify({
            'success': True,
            'mensaje': 'Consecutivo reiniciado a 0'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error reiniciando consecutivo: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
    
# =============================================
# 🆕 API PARA MÉTRICAS DEL DASHBOARD (TIEMPO REAL)
# =============================================

@app.route('/api/dashboard/metricas-hoy', methods=['GET'])
@login_required
@modulo_requerido('punto_venta')
@tenant_required
def api_dashboard_metricas_hoy():
    """API para obtener las métricas del día actual (usada por el POS)"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    try:
        from datetime import datetime
        from sqlalchemy import func
        
        panaderia_id = current_user.panaderia_id
        hoy = datetime.now().date()
        
        # ✅ Contar ventas del día
        inicio_dia = datetime.combine(hoy, datetime.min.time())
        fin_dia = datetime.combine(hoy, datetime.max.time())
        
        ventas_hoy = Venta.query.filter(
            Venta.panaderia_id == panaderia_id,
            Venta.fecha_hora >= inicio_dia,
            Venta.fecha_hora <= fin_dia,
            Venta.estado == 'COMPLETADA'  # 🆕 Excluir anuladas
        ).all()
        
        # ✅ Calcular total del día
        total_ventas_hoy = sum(
            venta.total for venta in ventas_hoy 
            if not venta.es_donacion
        )
        
        # ✅ Contar transacciones
        total_transacciones = len([v for v in ventas_hoy if not v.es_donacion])
        
        return jsonify({
            'success': True,
            'ventas_hoy': total_transacciones,  # ← Lo que espera el frontend
            'total_ventas_hoy': total_ventas_hoy,
            'total_transacciones': total_transacciones,
            'fecha': hoy.isoformat()
        })
        
    except Exception as e:
        logger.error(f"❌ Error obteniendo métricas del dashboard: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e),
            'ventas_hoy': 0
        }), 500
    


# ✅ RUTA ACTUALIZADA: /registrar_venta con aprendizaje automático
    
@app.route('/registrar_venta', methods=['POST'])
@login_required
@modulo_requerido('punto_venta')
@tenant_required
def registrar_venta():
    """Registrar venta - VERSIÓN CORREGIDA MULTI-TENANT (PostgreSQL)"""
    logger.debug("🛒 DEBUG - INICIANDO REGISTRO DE VENTA")
    logger.info(f"👤 User ID en sesión: {session.get('user_id')}")
    
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'No autorizado'})
    
    try:
        # 🎯 OBTENER USUARIO ACTUAL PARA panaderia_id
        usuario_actual = db.session.get(Usuario, session["user_id"])
        panaderia_id = usuario_actual.panaderia_id
        logger.debug(f"🏪 DEBUG - Panadería ID del usuario: {panaderia_id}")
        
        data = request.get_json()
        carrito = data.get('carrito', [])
        metodo_pago = data.get('metodo_pago', 'efectivo')
        cliente_id = data.get('cliente_id')
        tipo_documento_solicitado = data.get('tipo_documento')
        
        # 🎁 CAPTURAR DATOS DE DONACIÓN
        es_donacion = data.get('es_donacion', False)
        motivo_donacion = data.get('motivo_donacion', '')
        
        logger.info(f'🛒 Datos de venta recibidos - Cliente: {cliente_id}, Tipo: {tipo_documento_solicitado}, Donación: {es_donacion}')
        
        # 🆕 OBTENER CONFIGURACIÓN DEL SISTEMA
        config = obtener_configuracion_sistema()
        
        # 🆕 VALIDACIÓN PARA FACTURA ELECTRÓNICA
        if tipo_documento_solicitado == 'ELECTRONICA':
            if not cliente_id:
                return jsonify({
                    'success': False, 
                    'error': 'Para factura electrónica se requiere seleccionar un cliente'
                })
            
            if tipo_facturacion_vigente(config) != 'ELECTRONICA':
                return jsonify({
                    'success': False,
                    'error': 'El sistema no está configurado para facturación electrónica'
                })
        
        # 🆕 DETERMINAR TIPO DE DOCUMENTO FINAL
        if tipo_documento_solicitado == 'ELECTRONICA' and tipo_facturacion_vigente(config) == 'ELECTRONICA':
            tipo_documento = 'ELECTRONICA'
            consecutivo_pos = None
            texto_legal = "Factura electrónica de venta - Régimen simplificado"
        else:
            tipo_documento = 'POS'
            consecutivo_pos = obtener_consecutivo_pos()
            texto_legal = "Documento equivalente POS – No válido como factura electrónica de venta"
        
        # 🎁 CALCULAR TOTAL (CERO SI ES DONACIÓN)
        total_venta = 0
        if not es_donacion:
            for item in carrito:
                producto_id = item['id']
                cantidad = item['cantidad']
                
                if producto_id > 10000:
                    producto_externo_id = producto_id - 10000
                    producto = ProductoExterno.query.filter_by(id=producto_externo_id, panaderia_id=current_user.panaderia_id).first()
                    if producto:
                        total_venta += cantidad * producto.precio_venta
                else:
                    producto = Producto.query.filter_by(id=producto_id, panaderia_id=current_user.panaderia_id).first()
                    if producto:
                        total_venta += cantidad * producto.precio_venta
        else:
            total_venta = 0
            logger.info(f"🎁 REGISTRANDO DONACIÓN - Motivo: {motivo_donacion}")
        
        # 🎯 FECHA/HORA CON TIMEZONE CORRECTO (Colombia UTC-5)
        tz_colombia = timezone(timedelta(hours=-5))
        fecha_hora = datetime.now(tz_colombia)
        
        # 🆕 CREAR VENTA
        nueva_venta = Venta(
            usuario_id=session['user_id'],
            total=total_venta,
            metodo_pago=metodo_pago,
            cliente_id=cliente_id,
            panaderia_id=panaderia_id,
            tipo_documento=tipo_documento,
            consecutivo_pos=consecutivo_pos,
            texto_legal=texto_legal,
            es_donacion=es_donacion,
            motivo_donacion=motivo_donacion,
            fecha_hora=fecha_hora
        )
        db.session.add(nueva_venta)
        db.session.flush()
        
        logger.info(f"✅ Venta creada con panaderia_id: {nueva_venta.panaderia_id}")
        logger.info(f"📅 Fecha registrada: {fecha_hora}")
        
        # ⭐⭐⭐ CORRECCIÓN: OBTENER DATOS DE PANADERÍA DESDE POSTGRESQL ⭐⭐⭐
        nombre_panaderia = f"Panadería {panaderia_id}"
        nit_panaderia = "NIT_NO_REGISTRADO"
        direccion_panaderia = "Dirección no registrada"
        telefono_panaderia = "Teléfono no registrado"
        
        try:
            # ✅ CONSULTAR DIRECTAMENTE EN POSTGRESQL (schema del tenant)
            from sqlalchemy import text as sql_text
            
            # Obtener schema del tenant
            schema_name = f"tenant_{panaderia_id}"
            
            # Consultar configuración de la panadería en el schema del tenant
            result = db.session.execute(
                sql_text(f"""
                    SELECT nombre_panaderia, nit, direccion, telefono_contacto 
                    FROM {schema_name}.configuracion_panaderia 
                    WHERE panaderia_id = :panaderia_id
                    LIMIT 1
                """),
                {"panaderia_id": panaderia_id}
            ).fetchone()
            
            if result:
                nombre_panaderia = result[0] or f"Panadería {panaderia_id}"
                nit_panaderia = result[1] or "NIT_NO_REGISTRADO"
                direccion_panaderia = result[2] or "Dirección no registrada"
                telefono_panaderia = result[3] or "Teléfono no registrado"
                logger.info(f"🏪 Datos obtenidos desde PostgreSQL: {nombre_panaderia}")
            else:
                logger.warning(f"⚠️ No hay configuración para panadería_id {panaderia_id}")
                
        except Exception as e:
            logger.warning(f"⚠️ Error obteniendo datos del tenant: {e}")
        
        detalles_venta = []
        
        # 🎁 PROCESAR CADA PRODUCTO DEL CARRITO
        for item in carrito:
            producto_id = item['id']
            cantidad = item['cantidad']
            
            if producto_id > 10000:
                producto_externo_id = producto_id - 10000
                producto = ProductoExterno.query.filter_by(id=producto_externo_id, panaderia_id=current_user.panaderia_id).first()
                
                if not producto or producto.stock_actual < cantidad:
                    return jsonify({
                        'success': False, 
                        'error': f'Stock insuficiente: {producto.nombre if producto else "Producto"}'
                    })
                
                producto.stock_actual -= cantidad
                
                if not es_donacion:
                    producto.total_ventas += cantidad
                    producto.total_ingresos += cantidad * producto.precio_venta
                    producto.utilidad_total += cantidad * (producto.precio_venta - producto.precio_compra)
                    producto.fecha_ultima_venta = datetime.now()
                
                precio_unitario = producto.precio_venta
                
                detalle = DetalleVenta(
                    venta_id=nueva_venta.id,
                    producto_id=None,
                    producto_externo_id=producto_externo_id,
                    cantidad=cantidad,
                    precio_unitario=precio_unitario,
                    subtotal=cantidad * precio_unitario,
                    panaderia_id=panaderia_id
                )
                detalles_venta.append(detalle)
                
            else:
                producto = Producto.query.filter_by(id=producto_id, panaderia_id=current_user.panaderia_id).first()
                
                if not producto or producto.stock_actual < cantidad:
                    return jsonify({
                        'success': False, 
                        'error': f'Stock insuficiente: {producto.nombre if producto else "Producto"}'
                    })
                
                producto.stock_actual -= cantidad
                precio_unitario = producto.precio_venta
                
                detalle = DetalleVenta(
                    venta_id=nueva_venta.id,
                    producto_id=producto_id,
                    producto_externo_id=None,
                    cantidad=cantidad,
                    precio_unitario=precio_unitario,
                    subtotal=cantidad * precio_unitario,
                    panaderia_id=panaderia_id
                )
                detalles_venta.append(detalle)
        
        for detalle in detalles_venta:
            db.session.add(detalle)
        
        # 🆕 DEFINIR NUMERO_FACTURA
        if tipo_documento == 'ELECTRONICA':
            numero_factura = f"FE{datetime.now().strftime('%Y%m%d')}{nueva_venta.id:04d}"
            mensaje_exito = f'Factura electrónica #{numero_factura} generada'
        else:
            if hasattr(consecutivo_pos, 'numero_actual'):
                num_consecutivo = consecutivo_pos.numero_actual
            else:
                num_consecutivo = consecutivo_pos
            num_consecutivo = int(num_consecutivo) if num_consecutivo else 0
            numero_factura = f"POS-{panaderia_id}-{num_consecutivo:06d}"
            mensaje_exito = f'Recibo POS #{numero_factura} generado correctamente'
        
        if es_donacion:
            mensaje_exito = f'Donación registrada - {mensaje_exito}'
        
        # ✅ GUARDAR VENTA Y DETALLES EN POSTGRESQL
        db.session.commit()
        logger.info(f"✅ Venta guardada en PostgreSQL - ID: {nueva_venta.id}")
        
        # ✅ CREAR RESPUESTA (sin tabla facturas separada, ya está en Venta)
        respuesta = {
            'success': True,
            'venta_id': nueva_venta.id,
            'factura_id': nueva_venta.id,  # Mismo ID que la venta
            'numero_factura': numero_factura,
            'consecutivo_pos': consecutivo_pos,
            'tipo_documento': tipo_documento,
            'total': total_venta,
            'mensaje': mensaje_exito,
            'panaderia_id': panaderia_id,
            'nombre_panaderia': nombre_panaderia,
            'nit_panaderia': nit_panaderia,
            'direccion_panaderia': direccion_panaderia,
            'telefono_panaderia': telefono_panaderia,
            'es_donacion': es_donacion,
            'motivo_donacion': motivo_donacion
        }
        
        if cliente_id:
            cliente = Cliente.query.filter_by(id=cliente_id, panaderia_id=current_user.panaderia_id).first()
            if cliente:
                respuesta['cliente'] = cliente.to_dict()
                logger.info(f'✅ Cliente incluido: {cliente.nombre}')
        
        if 'carrito' in session:
            session.pop('carrito')
            session.modified = True
        
        if es_donacion:
            logger.info(f'🎁 DONACIÓN REGISTRADA - ID: {nueva_venta.id}')
        else:
            logger.info(f'✅ Venta registrada - ID: {nueva_venta.id}, Total: ${total_venta}')
        
        return jsonify(respuesta)
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error al registrar venta: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})


# ============================================================
# FEATURE ANULACIÓN POS (DT-Anulación, Bloque 3)
# ============================================================
@app.route('/anular_venta/<int:venta_id>', methods=['POST'])
@login_required
@modulo_requerido('punto_venta')
def anular_venta(venta_id):
    """
    Anula un recibo POS (soft-delete) y revierte stock + métricas.
    
    Reglas (ver Venta.puede_anularse en models.py):
      - Solo estado COMPLETADA.
      - Solo dentro de 24h desde fecha_hora.
      - No si hay cierre diario confirmado para el día de la venta.
      - Cajero solo anula sus propias ventas.
      - NUNCA se anulan ventas ELECTRONICA (requieren nota crédito DIAN).
    
    Efectos (transaccionales):
      - Venta.estado = 'ANULADA' + auditoría (motivo, observación, fecha, usuario).
      - Producto.stock_actual += cantidad (por cada detalle interno).
      - ProductoExterno.stock_actual += cantidad + revertir métricas.
      - HistorialInventario: 1 registro por producto con tipo='anulacion_venta'.
    """
    # Import local para evitar tocar imports globales de app.py
    from models import HistorialInventario
    
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    try:
        panaderia_id = current_user.panaderia_id
        
        # 1) Buscar la venta (multi-tenant)
        venta = Venta.query.filter_by(
            id=venta_id,
            panaderia_id=panaderia_id
        ).first()
        if not venta:
            return jsonify({'success': False, 'error': 'Venta no encontrada'}), 404
        
        # 2) Bloqueo de facturas electrónicas (SIEMPRE, por seguridad legal DIAN)
        if venta.tipo_documento == 'ELECTRONICA':
            return jsonify({
                'success': False,
                'error': 'No se pueden anular facturas electrónicas. Use nota crédito según normativa DIAN.'
            }), 403
            
        # 2b) Donaciones: solo admin_cliente o super_admin pueden anularlas
        if venta.es_donacion:
            rol_actual = (current_user.rol or '').strip().lower()
            if rol_actual not in ('admin_cliente', 'super_admin'):
                return jsonify({
                    'success': False,
                    'error': 'Solo un administrador puede anular una donación. Contacta a tu administrador.'
                }), 403
        
        # 3) Validaciones de negocio (helper centralizado)
        puede, motivo_rechazo = venta.puede_anularse(current_user)
        if not puede:
            return jsonify({'success': False, 'error': motivo_rechazo}), 403
        
        # 4) Validar payload JSON
        data = request.get_json(silent=True) or {}
        motivo = (data.get('motivo') or '').strip()
        observacion = (data.get('observacion') or '').strip()
        
        if motivo not in Venta.MOTIVOS_ANULACION:
            return jsonify({
                'success': False,
                'error': f'Motivo inválido. Debe ser uno de: {", ".join(Venta.MOTIVOS_ANULACION)}'
            }), 400
        
        if len(observacion) < 10:
            return jsonify({
                'success': False,
                'error': 'La observación es obligatoria y debe tener al menos 10 caracteres'
            }), 400
        
        # 5) Obtener detalles de la venta
        detalles = DetalleVenta.query.filter_by(
            venta_id=venta_id,
            panaderia_id=panaderia_id
        ).all()
        
        if not detalles:
            return jsonify({
                'success': False,
                'error': 'La venta no tiene detalles registrados, no se puede anular'
            }), 400
        
        # 6) Revertir stock + métricas + registrar historial (por cada detalle)
        for detalle in detalles:
            if detalle.producto_externo_id:
                # --- Producto externo ---
                pe = ProductoExterno.query.filter_by(
                    id=detalle.producto_externo_id,
                    panaderia_id=panaderia_id
                ).first()
                if pe:
                    stock_anterior = pe.stock_actual or 0
                    pe.stock_actual = stock_anterior + detalle.cantidad
                    
                    # Revertir métricas acumuladas (no bajar de 0)
                    pe.total_ventas = max(0, (pe.total_ventas or 0) - detalle.cantidad)
                    pe.total_ingresos = max(0.0, (pe.total_ingresos or 0.0) - (detalle.subtotal or 0.0))
                    margen = (pe.precio_venta or 0) - (pe.precio_compra or 0)
                    pe.utilidad_total = max(0.0, (pe.utilidad_total or 0.0) - (detalle.cantidad * margen))
                    
                    # Historial: externos van con producto_id=None
                    hist = HistorialInventario(
                        panaderia_id=panaderia_id,
                        producto_id=None,
                        materia_prima_id=None,
                        cantidad_anterior=stock_anterior,
                        cantidad_nueva=pe.stock_actual,
                        tipo_movimiento='anulacion_venta',
                        usuario_id=current_user.id,
                        observaciones=(
                            f"Anulación venta #{venta_id} — externo #{detalle.producto_externo_id} "
                            f"— motivo: {motivo} — {observacion}"
                        )
                    )
                    db.session.add(hist)
            else:
                # --- Producto interno ---
                p = Producto.query.filter_by(
                    id=detalle.producto_id,
                    panaderia_id=panaderia_id
                ).first()
                if p:
                    stock_anterior = p.stock_actual or 0
                    p.stock_actual = stock_anterior + detalle.cantidad
                    
                    hist = HistorialInventario(
                        panaderia_id=panaderia_id,
                        producto_id=detalle.producto_id,
                        materia_prima_id=None,
                        cantidad_anterior=stock_anterior,
                        cantidad_nueva=p.stock_actual,
                        tipo_movimiento='anulacion_venta',
                        usuario_id=current_user.id,
                        observaciones=(
                            f"Anulación venta #{venta_id} — motivo: {motivo} — {observacion}"
                        )
                    )
                    db.session.add(hist)
        
        # 7) Marcar la venta como anulada con auditoría
        venta.estado = 'ANULADA'
        venta.motivo_anulacion = motivo
        venta.observacion_anulacion = observacion
        venta.fecha_anulacion = datetime.now()
        venta.usuario_anulacion_id = current_user.id
        
        db.session.commit()
        
        logger.info(
            f"✅ Venta #{venta_id} ANULADA por usuario {current_user.id} "
            f"(motivo={motivo}) — stock revertido en {len(detalles)} productos"
        )
        
        return jsonify({
            'success': True,
            'venta_id': venta_id,
            'estado': 'ANULADA',
            'mensaje': f'Venta #{venta_id} anulada correctamente. Stock revertido.'
        })
    
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error al anular venta #{venta_id}: {str(e)}", exc_info=True)
        return jsonify({
            'success': False,
            'error': f'Error interno al anular la venta: {str(e)}'
        }), 500


# =============================================
# 🆕 RUTAS API PARA GESTIÓN DE CLIENTES
# =============================================

@app.route('/api/guardar-cliente', methods=['POST'])
    
    
# =============================================
# 🆕 RUTAS API PARA GESTIÓN DE CLIENTES
# =============================================

@app.route('/api/guardar-cliente', methods=['POST'])
@login_required
@modulo_requerido('clientes')
def guardar_cliente():
    """
    Guarda o actualiza un cliente para facturación electrónica
    """
    try:
        data = request.get_json()
        logger.info('📝 Datos del cliente recibidos:', data)
        
        # ✅ VALIDAR DATOS OBLIGATORIOS
        if not data.get('documento') or not data.get('nombre'):
            return jsonify({
                'success': False,
                'error': 'Documento y nombre son obligatorios'
            }), 400
        
        # ✅ BUSCAR CLIENTE EXISTENTE POR DOCUMENTO
        cliente_existente = Cliente.query.filter_by(documento=data["documento"], panaderia_id=current_user.panaderia_id).first()
        
        if cliente_existente:
            # ✅ ACTUALIZAR CLIENTE EXISTENTE
            cliente_existente.nombre = data['nombre']
            cliente_existente.tipo_documento = data.get('tipo_documento', '31')
            cliente_existente.tipo_persona = data.get('tipo_persona', 'J')
            cliente_existente.direccion = data.get('direccion', '')
            cliente_existente.telefono = data.get('telefono', '')
            cliente_existente.email = data.get('email', '')
            cliente_existente.ciudad = data.get('ciudad', '')
            cliente_existente.departamento = data.get('departamento', '')
            cliente_existente.regimen = data.get('regimen', '')
            cliente_existente.responsabilidades = data.get('responsabilidades', '')
            cliente_existente.fecha_actualizacion = datetime.now()
            
            cliente = cliente_existente
            accion = 'actualizado'
            
        else:
            # ✅ CREAR NUEVO CLIENTE
            cliente = Cliente(
                panaderia_id=current_user.panaderia_id,  # ✅ FIX DT-20: multi-tenant
                documento=data['documento'],
                nombre=data['nombre'],
                tipo_documento=data.get('tipo_documento', '31'),
                tipo_persona=data.get('tipo_persona', 'J'),
                direccion=data.get('direccion', ''),
                telefono=data.get('telefono', ''),
                email=data.get('email', ''),
                ciudad=data.get('ciudad', ''),
                departamento=data.get('departamento', ''),
                regimen=data.get('regimen', ''),
                responsabilidades=data.get('responsabilidades', ''),
                activo=True
            )
            db.session.add(cliente)
            accion = 'creado'
        
        db.session.commit()
        
        logger.info(f'✅ Cliente {accion} exitosamente:', cliente.id)
        
        return jsonify({
            'success': True,
            'cliente': cliente.to_dict(),
            'mensaje': f'Cliente {accion} correctamente'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f'❌ Error guardando cliente: {str(e)}')
        return jsonify({
            'success': False,
            'error': f'Error al guardar cliente: {str(e)}'
        }), 500

@app.route('/api/clientes-recientes', methods=['GET'])
@login_required
@modulo_requerido('clientes')
def obtener_clientes_recientes():
    """
    Obtiene la lista de clientes recientes para selección rápida
    """
    try:
        # ✅ OBTENER LOS ÚLTIMOS 10 CLIENTES ACTIVOS
        clientes = Cliente.query.filter_by(activo=True, panaderia_id=current_user.panaderia_id)\
                               .order_by(Cliente.fecha_actualizacion.desc())\
                               .limit(10)\
                               .all()
        
        clientes_data = [cliente.to_dict() for cliente in clientes]
        
        logger.info(f'✅ Clientes recientes encontrados: {len(clientes_data)}')
        
        return jsonify(clientes_data)
        
    except Exception as e:
        logger.error(f'❌ Error obteniendo clientes recientes: {str(e)}')
        return jsonify([])

@app.route('/api/buscar-cliente/<string:documento>', methods=['GET'])
@login_required
@modulo_requerido('clientes')
def buscar_cliente(documento):
    """
    Busca un cliente por número de documento
    """
    try:
        cliente = Cliente.query.filter_by(documento=documento, activo=True, panaderia_id=current_user.panaderia_id).first()
        
        if cliente:
            return jsonify({
                'success': True,
                'cliente': cliente.to_dict()
            })
        else:
            return jsonify({
                'success': False,
                'mensaje': 'Cliente no encontrado'
            })
            
    except Exception as e:
        logger.error(f'❌ Error buscando cliente: {str(e)}')
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/configuracion-sistema', methods=['GET'])
@login_required
@modulo_requerido('configuracion')
def obtener_configuracion_sistema_api():
    """
    API para obtener la configuración del sistema (usada por JavaScript)
    """
    try:
        config = obtener_configuracion_sistema()
        
        return jsonify({
            'tipo_facturacion': tipo_facturacion_vigente(config),
            'nombre_empresa': config.nombre_empresa,
            'nit_empresa': config.nit_empresa
        })
        
    except Exception as e:
        logger.error(f'❌ Error obteniendo configuración: {str(e)}')
        return jsonify({
            'tipo_facturacion': 'POS',
            'nombre_empresa': 'Mi Empresa',
            'nit_empresa': '000000000'
        })
        


# =============================================
# 🆕 NUEVA RUTA: CARGAR DATOS DESDE configuracion_panaderia
# =============================================
@app.route('/api/cargar-datos-panaderia')
@login_required
@modulo_requerido('configuracion')
@tenant_required
def api_cargar_datos_panaderia():
    """API para obtener datos reales desde configuracion_panaderia"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'No autorizado'}), 401
    
    try:
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        from sqlalchemy import text as sql_text
        result = db.session.execute(
            sql_text(f"""
                SELECT nombre_panaderia, nit, direccion, telefono_contacto
                FROM {schema_name}.configuracion_panaderia 
                WHERE panaderia_id = :panaderia_id LIMIT 1
            """),
            {"panaderia_id": panaderia_id}
        ).fetchone()
        
        if result:
            return jsonify({
                'success': True,
                'nombre_panaderia': result[0] or '',
                'nit': result[1] or '',
                'direccion': result[2] or '',
                'telefono_contacto': result[3] or ''
            })
        else:
            return jsonify({
                'success': False,
                'error': 'No se encontró configuración de panadería'
            })
            
    except Exception as e:
        logger.error(f"❌ Error cargando datos de panadería: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

# ✅ FUNCIÓN AUXILIAR INDEPENDIENTE
def obtener_texto_legal(tipo_documento):
    """
    Retorna el texto legal apropiado según el tipo de documento
    """
    if tipo_documento == 'ELECTRONICA':
        return "Factura electrónica de venta - Régimen simplificado"
    else:
        return "Documento equivalente POS – No válido como factura electrónica de venta"

# ✅ FUNCIÓN AUXILIAR INDEPENDIENTE
def obtener_texto_legal(tipo_documento):
    """
    Retorna el texto legal apropiado según el tipo de documento
    """
    if tipo_documento == 'ELECTRONICA':
        return "Factura electrónica de venta - Régimen simplificado"
    else:
        return "Documento equivalente POS – No válido como factura electrónica de venta"

# =============================================
# FIN RUTAS API CLIENTES
# =============================================

@app.route('/configuracion/facturacion', methods=['GET', 'POST'])
@login_required
@modulo_requerido('configuracion')
def configuracion_facturacion():
    """
    Configuración del tipo de facturación (POS vs Electrónica)
    """
    config = obtener_configuracion_sistema()
    
    if request.method == 'POST':
        try:
            # Actualizar configuración
            config.tipo_facturacion = request.form.get('tipo_facturacion', 'POS')
            if config.tipo_facturacion != 'POS' and not facturacion_electronica_disponible():
                config.tipo_facturacion = 'POS'
                flash('La factura electrónica estará disponible próximamente. Se mantiene el recibo POS.', 'info')
            config.nombre_empresa = request.form.get('nombre_empresa', '')
            config.nit_empresa = request.form.get('nit_empresa', '')
            config.direccion_empresa = request.form.get('direccion_empresa', '')
            config.telefono_empresa = request.form.get('telefono_empresa', '')
            config.ciudad_empresa = request.form.get('ciudad_empresa', '')
            config.regimen_empresa = request.form.get('regimen_empresa', 'Simplificado')
            
            # 🆕 GUARDAR CONFIGURACIÓN DE MONEDA
            config.moneda = request.form.get('moneda', 'COP')
            config.usa_centavos = request.form.get('usa_centavos', 'false').lower() == 'true'
            
            # 🆕 GUARDAR CONFIGURACIÓN DE IDIOMA (DT-37)
            config.idioma = request.form.get('idioma', 'es')
            
            # ✅ Actualizar símbolo según moneda
            simbolos = {
                'COP': '$', 'MXN': '$', 'USD': '$', 'EUR': '€',
                'ARS': '$', 'CLP': '$', 'BRL': 'R$', 'PEN': 'S/', 'ANG': 'ƒ'
            }
            config.simbolo_moneda = simbolos.get(config.moneda, '$')
            
            db.session.commit()
            
            flash('✅ Configuración actualizada correctamente', 'success')
            
        except Exception as e:
            flash(f'❌ Error actualizando configuración: {str(e)}', 'error')
    
    return render_template('configuracion_facturacion.html', config=config,
                           electronica_disponible=facturacion_electronica_disponible())

@app.route('/api/exportar-xml/<int:venta_id>')
@login_required
@modulo_requerido('punto_venta')
def exportar_xml_venta(venta_id):
    """
    Exporta una venta a formato XML UBL 2.1 - VERSIÓN CORREGIDA
    """
    try:
        venta = Venta.query.filter_by(id=venta_id, panaderia_id=current_user.panaderia_id).first_or_404()
        detalles = DetalleVenta.query.filter_by(venta_id=venta_id, panaderia_id=current_user.panaderia_id).all()
        
        # Verificar que existan detalles
        if not detalles:
            flash('❌ No hay detalles de venta para generar el XML', 'error')
            return redirect(request.referrer or url_for('ventas'))
        
        # Obtener configuración del sistema
        config = obtener_configuracion_sistema()
        
        # Generar XML
        xml_content = generar_xml_ubl_21(venta, config, detalles)
        
        if not xml_content:
            flash('❌ No se pudo generar el contenido XML', 'error')
            return redirect(request.referrer or url_for('ventas'))
        
        # 🆕 CREAR RESPUESTA CON HEADERS CORRECTOS PARA XML
        response = make_response(xml_content)
        response.headers['Content-Type'] = 'application/xml; charset=utf-8'
        response.headers['Content-Disposition'] = f'attachment; filename="Factura_{venta_id}_{venta.fecha_hora.strftime("%Y%m%d_%H%M%S")}.xml"'
        
        # 🆕 EVITAR QUE EL NAVEGADOR INTERPRETE COMO HTML
        response.headers['X-Content-Type-Options'] = 'nosniff'
        
        return response
        
    except Exception as e:
        flash(f'❌ Error generando XML: {str(e)}', 'error')
        return redirect(request.referrer or url_for('ventas'))

# Función temporal para debug del XML
@app.route('/api/debug-xml/<int:venta_id>')
@login_required
@modulo_requerido('punto_venta')
def debug_xml(venta_id):
    """Debug del XML generado"""
    try:
        venta = Venta.query.filter_by(id=venta_id, panaderia_id=current_user.panaderia_id).first_or_404()
        detalles = DetalleVenta.query.filter_by(venta_id=venta_id, panaderia_id=current_user.panaderia_id).all()
        config = obtener_configuracion_sistema()
        
        xml_content = generar_xml_ubl_21(venta, config, detalles)
        
        # Verificar si el XML es válido
        try:
            import xml.etree.ElementTree as ET
            ET.fromstring(xml_content)
            xml_valid = "✅ XML VÁLIDO"
        except Exception as e:
            xml_valid = f"❌ XML INVÁLIDO: {str(e)}"
        
        return f"""
        <h1>Debug XML - Venta {venta_id}</h1>
        <p>{xml_valid}</p>
        <h3>Contenido XML:</h3>
        <pre>{xml_content}</pre>
        <h3>Headers que debería tener:</h3>
        <ul>
            <li>Content-Type: application/xml; charset=utf-8</li>
            <li>Content-Disposition: attachment; filename=...</li>
        </ul>
        """
    except Exception as e:
        return f"Error en debug: {str(e)}"
    
@app.route('/api/imprimir-factura/<int:venta_id>')
@login_required
@modulo_requerido('punto_venta')
def imprimir_factura_electronica(venta_id):
    """Genera la representación impresa de la factura electrónica"""
    try:
        venta = Venta.query.filter_by(id=venta_id, panaderia_id=current_user.panaderia_id).first_or_404()
        detalles = DetalleVenta.query.filter_by(venta_id=venta_id, panaderia_id=current_user.panaderia_id).all()
        config = obtener_configuracion_sistema()
        
        # 🆕 DEBUG: Verificar datos del cliente
        logger.debug(f"🔍 DEBUG Factura Electrónica - Venta ID: {venta_id}")
        logger.debug(f"🔍 DEBUG Cliente ID: {venta.cliente_id}")
        if venta.cliente:
            logger.debug(f"🔍 DEBUG Datos Cliente: {venta.cliente.nombre}, {venta.cliente.documento}")
        else:
            logger.debug("🔍 DEBUG: No hay cliente asociado a esta venta")
        
        # Verificar si es factura electrónica
        if venta.tipo_documento != 'ELECTRONICA':
            flash('⚠️ Esta venta no es una factura electrónica', 'warning')
            return redirect(request.referrer or url_for('ventas'))
        
        return render_template(
            'factura_electronica.html',
            venta=venta,
            detalles=detalles,
            config=config,
            config_moneda=obtener_configuracion_moneda(),
            ahora=datetime.now()
        )
        
    except Exception as e:
        flash(f'❌ Error generando factura: {str(e)}', 'error')
        return redirect(request.referrer or url_for('ventas'))
    
@app.route('/recibo-pos/<int:venta_id>')
@login_required
@modulo_requerido('punto_venta')
def recibo_pos(venta_id):
    """
    Genera el recibo POS desde PostgreSQL (multi-tenant)
    """
    try:
        from datetime import datetime
        
        panaderia_id = current_user.panaderia_id
        logger.debug(f"🔍 [RECIBO] Panadería ID: {panaderia_id}")
        logger.debug(f"🔍 [RECIBO] Venta ID: {venta_id}")
        
        # ✅ BUSCAR VENTA EN POSTGRESQL (multi-tenant automático)
        venta = Venta.query.filter_by(
            id=venta_id, 
            panaderia_id=panaderia_id
        ).first()
        
        if not venta:
            logger.error(f"❌ [RECIBO] Venta {venta_id} no encontrada")
            flash('Venta no encontrada', 'error')
            return redirect(url_for('punto_venta'))
        
        logger.info(f"✅ [RECIBO] Venta encontrada - Total: ${venta.total}")
        
        # Las facturas electrónicas no tienen consecutivo POS: usan su propio documento
        if venta.tipo_documento == 'ELECTRONICA':
            return redirect(url_for('imprimir_factura_electronica', venta_id=venta.id))
        
        # ✅ OBTENER DETALLES DE LA VENTA
        detalles = DetalleVenta.query.filter_by(venta_id=venta_id).all()
        
        logger.info(f"📋 [RECIBO] Detalles encontrados: {len(detalles)}")
        
        # ✅ OBTENER CONFIGURACIÓN
        config = obtener_configuracion_sistema()
        
        # ✅ Obtener configuración de moneda (símbolo, decimales, usa_centavos)
        config_moneda = obtener_configuracion_moneda()
        return render_template('recibo_pos.html',
                             venta=venta,
                             detalles=detalles,
                             config=config,
                             config_moneda=config_moneda)
                             
    except Exception as e:
        logger.error(f"❌ [RECIBO] Error: {e}")
        import traceback
        traceback.print_exc()
        flash(f'Error al generar recibo: {str(e)}', 'error')
        return redirect(url_for('punto_venta'))
    
# ============================================================
# PANTALLA DE VENTAS DEL DÍA (Para anulaciones manuales)
# ============================================================
@app.route('/ventas_del_dia')
@login_required
@modulo_requerido('punto_venta')
def ventas_del_dia():
    """Muestra las ventas de hoy para permitir anulaciones."""
    panaderia_id = current_user.panaderia_id
    hoy = datetime.now().date()
    
    ventas = Venta.query.filter(
        Venta.panaderia_id == panaderia_id,
        func.date(Venta.fecha_hora) == hoy
    ).order_by(Venta.id.desc()).all()
    
    return render_template('ventas_del_dia.html', ventas=ventas, hoy=hoy)

@app.route('/baja_inventario')
@login_required
@modulo_requerido('punto_venta')
def baja_inventario():
    """
    Pantalla para registrar Bajas de Inventario (pérdidas de productos de vitrina
    por VENCIMIENTO o ROTURA).
    
    Soporta filtro por fecha (?fecha=YYYY-MM-DD) o ver todo (?ver=todo).
    """
    panaderia_id = current_user.panaderia_id
    hoy = datetime.now().date()
    
    # ---- Filtro de fecha ----
    filtro_fecha = request.args.get('fecha')
    ver_todo = request.args.get('ver') == 'todo'
    
    query = db.session.query(BajaInventario, Producto.nombre).join(
        Producto, BajaInventario.producto_id == Producto.id
    ).filter(BajaInventario.panaderia_id == panaderia_id)

    if ver_todo:
        # Ver todo el historial (últimos 100 registros)
        query = query.order_by(BajaInventario.fecha_baja.desc()).limit(100)
        fecha_actual_str = "Todo el Historial"
    elif filtro_fecha:
        try:
            fecha_dt = datetime.strptime(filtro_fecha, '%Y-%m-%d').date()
            query = query.filter(func.date(BajaInventario.fecha_baja) == fecha_dt)
            fecha_actual_str = fecha_dt.strftime('%d/%m/%Y')
        except ValueError:
            query = query.filter(func.date(BajaInventario.fecha_baja) == hoy)
            fecha_actual_str = hoy.strftime('%d/%m/%Y')
    else:
        # Por defecto: hoy
        query = query.filter(func.date(BajaInventario.fecha_baja) == hoy)
        fecha_actual_str = hoy.strftime('%d/%m/%Y')
        filtro_fecha = hoy.strftime('%Y-%m-%d')

    resultados = query.all()
    
    # Formatear lista para el template (incluyendo nombre del producto)
    bajas_hoy = []
    total_bajas_hoy = 0
    for baja, prod_nombre in resultados:
        # Adjuntamos el nombre al objeto en memoria para usarlo en el template
        baja._nombre_producto = prod_nombre
        bajas_hoy.append(baja)
        total_bajas_hoy += (baja.costo_total or 0)

    return render_template(
        'baja_inventario.html',
        bajas_hoy=bajas_hoy,
        total_bajas_hoy=total_bajas_hoy,
        cantidad_bajas_hoy=len(bajas_hoy),
        hoy=hoy,
        fecha_actual_str=fecha_actual_str,
        filtro_fecha=filtro_fecha,
        ver_todo=ver_todo
    )
        
@app.route('/agregar_al_carrito', methods=['POST'])
@login_required
@modulo_requerido('punto_venta')
def agregar_al_carrito():
    try:
        data = request.get_json()
        producto_id = data['producto_id']
        cantidad = data['cantidad']
        
        # Validar que la cantidad sea positiva
        if cantidad <= 0:
            return jsonify({'success': False, 'message': 'La cantidad debe ser mayor a 0'})
        
        # Inicializar carrito en sesión si no existe
        if 'carrito' not in session:
            session['carrito'] = {}
        
        # Convertir a string porque las claves de session deben ser strings
        producto_id_str = str(producto_id)
        
        # Agregar o actualizar producto en carrito
        carrito = session['carrito']
        if producto_id_str in carrito:
            carrito[producto_id_str] += cantidad
        else:
            carrito[producto_id_str] = cantidad
        
        session['carrito'] = carrito
        session.modified = True
        
        logger.debug(f"Carrito actualizado: {session['carrito']}")  # Para debug
        
        return jsonify({
            'success': True, 
            'message': f'Producto agregado al carrito ({cantidad} unidades)',
            'carrito': session['carrito']
        })
    
    except Exception as e:
        logger.warning(f"Error: {e}")  # Para debug
        return jsonify({'success': False, 'message': 'Error interno del servidor'})

# Ruta para cerrar sesión
@app.route('/logout')
def logout():
    session.clear()
    flash('Has cerrado sesión', 'info')
    return redirect(url_for('login'))

# =============================================
# RUTAS DE PROVEEDORES - CORREGIDAS MULTI-TENANT
# =============================================

@app.route('/proveedores')
@login_required
@modulo_requerido('proveedores')
@permisos_requeridos('proveedores', 'ver')
@permisos_requeridos('proveedores', 'ver')
def proveedores():
    """Lista de proveedores - Multi-tenant"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    panaderia_id = current_user.panaderia_id
    todos_proveedores = Proveedor.query.filter_by(panaderia_id=panaderia_id).all()
    return render_template('proveedores.html', proveedores=todos_proveedores)
@app.route('/agregar_proveedor', methods=['GET', 'POST'])
@login_required
@modulo_requerido('proveedores')
@permisos_requeridos('proveedores', 'gestionar')
def agregar_proveedor():
    """Agregar nuevo proveedor - Multi-tenant"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    panaderia_id = current_user.panaderia_id
    
    if request.method == 'POST':
        try:
            nuevo_proveedor = Proveedor(
                panaderia_id=panaderia_id,
                nombre=request.form['nombre'],
                contacto=request.form.get('contacto', ''),
                telefono=request.form.get('telefono', ''),
                email=request.form.get('email', ''),
                direccion=request.form.get('direccion', ''),
                productos_que_suministra=request.form.get('productos_que_suministra', ''),
                tiempo_entrega_dias=int(request.form.get('tiempo_entrega_dias', 1)),
                evaluacion=int(request.form.get('evaluacion', 5)),
                activo=True
            )
            
            db.session.add(nuevo_proveedor)
            db.session.commit()
            
            flash(f'✅ Proveedor "{nuevo_proveedor.nombre}" agregado correctamente', 'success')
            return redirect(url_for('proveedores'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'❌ Error al agregar el proveedor: {str(e)}', 'error')
            return redirect(url_for('agregar_proveedor'))
    
    return render_template('agregar_proveedor.html')

@app.route('/editar_proveedor/<int:id>', methods=['GET', 'POST'])
@login_required
@modulo_requerido('proveedores')
def editar_proveedor(id):
    """Editar proveedor - Multi-tenant"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    panaderia_id = current_user.panaderia_id
    proveedor = Proveedor.query.filter_by(panaderia_id=panaderia_id, id=id).first_or_404()
    
    if request.method == 'POST':
        try:
            proveedor.nombre = request.form['nombre']
            proveedor.contacto = request.form.get('contacto', '')
            proveedor.telefono = request.form.get('telefono', '')
            proveedor.email = request.form.get('email', '')
            proveedor.direccion = request.form.get('direccion', '')
            proveedor.productos_que_suministra = request.form.get('productos_que_suministra', '')
            proveedor.tiempo_entrega_dias = int(request.form.get('tiempo_entrega_dias', 1))
            proveedor.evaluacion = int(request.form.get('evaluacion', 5))
            
            db.session.commit()
            flash(f'✅ Proveedor "{proveedor.nombre}" actualizado correctamente', 'success')
            return redirect(url_for('proveedores'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'❌ Error al actualizar el proveedor: {str(e)}', 'error')
            return redirect(url_for('editar_proveedor', id=id))
    
    return render_template('editar_proveedor.html', proveedor=proveedor)

@app.route('/toggle_proveedor/<int:id>')
@login_required
@modulo_requerido('proveedores')
def toggle_proveedor(id):
    """Activar/Desactivar proveedor - Multi-tenant"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    panaderia_id = current_user.panaderia_id
    proveedor = Proveedor.query.filter_by(panaderia_id=panaderia_id, id=id).first_or_404()
    proveedor.activo = not proveedor.activo
    db.session.commit()
    
    estado = "activado" if proveedor.activo else "desactivado"
    flash(f'✅ Proveedor "{proveedor.nombre}" {estado} correctamente', 'success')
    return redirect(url_for('proveedores'))

@app.route('/productos_externos')
@login_required
@modulo_requerido('productos')
@tenant_required
@permisos_requeridos('productos', 'ver')
def productos_externos():
    """Gestión de productos externos (bebidas, helados) - SOLO de esta panadería"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    from datetime import datetime, timedelta
    hoy = datetime.now().date()
    
    # FILTRO CLAVE: Solo productos de ESTA panadería
    productos_activos = ProductoExterno.query.filter_by(
        activo=True, 
        panaderia_id=current_user.panaderia_id
    ).all()
    
    proveedores = Proveedor.query.filter_by(
        panaderia_id=current_user.panaderia_id, 
        activo=True
    ).all()
    
    # Calcular métricas adicionales para cada producto
    for producto in productos_activos:
        producto.utilidad_unitaria = producto.precio_venta - producto.precio_compra
        producto.margen_ganancia = (producto.utilidad_unitaria / producto.precio_compra * 100) if producto.precio_compra > 0 else 0
    
    return render_template('productos_externos.html',
                         productos=productos_activos,
                         proveedores=proveedores,
                         hoy=hoy)
    
# RUTA PARA CREAR PRODUCTO EXTERNO
@app.route('/crear_producto_externo', methods=['POST'])
@login_required
@modulo_requerido('productos')
@tenant_required  # ← DECORADOR AGREGADO
@permisos_requeridos('productos', 'gestionar')
def crear_producto_externo():
    """Crear nuevo producto externo - Asigna automáticamente la panadería actual"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # ✅ FIX: Normalizar codigo_barras y validar duplicado ANTES del try
    codigo_barras = request.form.get('codigo_barras', '').strip()
    
    try:
        from datetime import datetime
        from sqlalchemy.exc import IntegrityError
        
        # ✅ FIX BUG 2: Validar duplicado de código de barras en este tenant
        if codigo_barras:
            existente = ProductoExterno.query.filter_by(
                codigo_barras=codigo_barras,
                panaderia_id=current_user.panaderia_id
            ).first()
            if existente:
                flash(
                    f'⚠️ Ya existe un producto con el código de barras "{codigo_barras}": '
                    f'"{existente.nombre}". Usa un código diferente.',
                    'error'
                )
                return redirect(url_for('productos_externos'))
        
        # ✅ FIX BUG 1: Convertir proveedor_id vacío a None (evita error integer)
        proveedor_id_str = request.form.get('proveedor_id', '').strip()
        proveedor_id = int(proveedor_id_str) if proveedor_id_str else None
        
        # Obtener fecha de vencimiento si se proporcionó
        fecha_vencimiento_str = request.form.get('fecha_vencimiento', '').strip()
        fecha_vencimiento = None
        if fecha_vencimiento_str:
            fecha_vencimiento = datetime.strptime(fecha_vencimiento_str, '%Y-%m-%d').date()
        
        nuevo_producto = ProductoExterno(
            nombre=request.form['nombre'].strip(),
            descripcion=request.form.get('descripcion', '').strip(),
            categoria=request.form['categoria'],
            marca=request.form.get('marca', '').strip(),
            codigo_barras=codigo_barras or None,  # ✅ None permite múltiples productos sin código
            proveedor_id=proveedor_id,             # ✅ None si está vacío
            precio_compra=float(request.form['precio_compra']),
            precio_venta=float(request.form['precio_venta']),
            stock_actual=int(request.form.get('stock_actual', 0)),
            stock_minimo=int(request.form.get('stock_minimo', 5)),
            fecha_vencimiento=fecha_vencimiento,
            panaderia_id=current_user.panaderia_id
        )
        
        db.session.add(nuevo_producto)
        db.session.commit()
        
        flash('✅ Producto externo creado exitosamente', 'success')
    
    except IntegrityError as e:
        # ✅ FIX BUG 2 (respaldo): Manejo amigable de códigos duplicados
        db.session.rollback()
        error_msg = str(e.orig) if hasattr(e, 'orig') else str(e)
        
        if 'codigo_barras' in error_msg.lower() or 'unique' in error_msg.lower():
            flash(
                f'⚠️ El código de barras "{codigo_barras}" ya está en uso '
                f'en esta panadería. Usa un código diferente.',
                'error'
            )
        else:
            flash(f'❌ Error de integridad al crear producto: {error_msg}', 'error')
    
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error creando producto externo: {e}")
        import traceback
        traceback.print_exc()
        flash(f'❌ Error al crear producto: {str(e)}', 'error')
    
    return redirect(url_for('productos_externos'))


# RUTA PARA EDITAR PRODUCTO EXTERNO
@app.route('/editar_producto_externo/<int:id>', methods=['POST'])
@login_required
@modulo_requerido('productos')
@tenant_required
def editar_producto_externo(id):
    """Editar producto externo - Solo si pertenece a esta panadería"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    try:
        from datetime import datetime
        
        # ✅ CORREGIDO: Usar current_user.panaderia_id
        panaderia_id = current_user.panaderia_id
        
        # ✅ CORREGIDO: Filtro por tenant
        producto = ProductoExterno.query.filter_by(
            id=id, 
            panaderia_id=panaderia_id
        ).first()
        
        if not producto:
            flash('❌ Producto no encontrado o no tienes permisos', 'error')
            return redirect(url_for('productos_externos'))
        
        # Obtener fecha de vencimiento si se proporcionó
        fecha_vencimiento_str = request.form.get('fecha_vencimiento', '')
        fecha_vencimiento = None
        if fecha_vencimiento_str:
            fecha_vencimiento = datetime.strptime(fecha_vencimiento_str, '%Y-%m-%d').date()
        
        # Actualizar campos
        producto.nombre = request.form['nombre']
        producto.descripcion = request.form.get('descripcion', '')
        producto.categoria = request.form['categoria']
        producto.marca = request.form.get('marca', '')
        producto.codigo_barras = request.form.get('codigo_barras', '')
        producto.proveedor_id = request.form.get('proveedor_id')
        producto.precio_compra = float(request.form['precio_compra'])
        producto.precio_venta = float(request.form['precio_venta'])
        producto.stock_actual = int(request.form.get('stock_actual', 0))
        producto.stock_minimo = int(request.form.get('stock_minimo', 5))
        producto.fecha_vencimiento = fecha_vencimiento  # 🆕 NUEVO CAMPO
        
        db.session.commit()
        flash('✅ Producto actualizado exitosamente', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Error al actualizar producto: {str(e)}', 'error')
    
    return redirect(url_for('productos_externos'))


# RUTA PARA ELIMINAR PRODUCTO EXTERNO (Borrado lógico)
@app.route('/eliminar_producto_externo/<int:id>', methods=['POST'])
@login_required
@modulo_requerido('productos')
@tenant_required
def eliminar_producto_externo(id):
    """Eliminar producto externo (borrado lógico) - Solo si pertenece a esta panadería"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    try:
        # ✅ CORREGIDO: Usar current_user.panaderia_id
        panaderia_id = current_user.panaderia_id
        
        # ✅ CORREGIDO: Filtro por tenant
        producto = ProductoExterno.query.filter_by(
            id=id, 
            panaderia_id=panaderia_id
        ).first()
        
        if not producto:
            flash('❌ Producto no encontrado o no tienes permisos', 'error')
            return redirect(url_for('productos_externos'))
        
        producto.activo = False
        db.session.commit()
        
        flash('✅ Producto eliminado exitosamente', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Error al eliminar producto: {str(e)}', 'error')
    
    return redirect(url_for('productos_externos'))


@app.route('/registrar_compra_externa', methods=['POST'])
@login_required
@modulo_requerido('productos')
@tenant_required
def registrar_compra_externa():
    """Registrar compra de productos externos y actualizar stock"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'No autorizado'})
    
    try:
        from datetime import datetime
        
        producto_id = request.form['producto_id']
        proveedor_id = request.form.get('proveedor_id', '')  # Puede ser vacío
        cantidad = int(request.form['cantidad'])
        precio_compra = float(request.form['precio_compra'])
        notas = request.form.get('notas', '')
        
        # ✅ Obtener datos del usuario y producto
        panaderia_id = current_user.panaderia_id
        producto = ProductoExterno.query.filter_by(
            id=producto_id,
            panaderia_id=panaderia_id
        ).first()
        
        if not producto:
            return jsonify({'success': False, 'message': 'Producto no encontrado'})
        
        # ✅ Validar proveedor (si se proporcionó)
        proveedor_id_final = None
        if proveedor_id and str(proveedor_id).strip():
            try:
                proveedor_id_int = int(proveedor_id)
                # Verificar que el proveedor existe en este tenant
                from sqlalchemy import text as sql_text
                schema_name = f"tenant_{panaderia_id}"
                result = db.session.execute(
                    sql_text(f"""
                        SELECT id FROM {schema_name}.proveedor 
                        WHERE id = :id AND panaderia_id = :panaderia_id
                    """),
                    {"id": proveedor_id_int, "panaderia_id": panaderia_id}
                ).fetchone()
                if result:
                    proveedor_id_final = proveedor_id_int
                else:
                    logger.warning(f"⚠️ Proveedor {proveedor_id_int} no encontrado, se guardará NULL")
            except (ValueError, TypeError) as e:
                logger.warning(f"⚠️ Error convirtiendo proveedor_id: {e}")
        
        # ✅ Registrar la compra con los nombres CORRECTOS de columnas
        compra = CompraExterna(
            producto_externo_id=producto_id,
            proveedor_id=proveedor_id_final,  # ← ID (o None si no se proporcionó)
            cantidad=cantidad,
            precio_unitario=precio_compra,
            total=cantidad * precio_compra,
            observaciones=notas,
            usuario_id=session['user_id'],
            panaderia_id=panaderia_id
        )
        
        # ✅ Actualizar stock y precios del producto
        producto.stock_actual += cantidad
        producto.precio_compra = precio_compra
        producto.fecha_ultima_compra = datetime.now()
        
        db.session.add(compra)
        db.session.commit()
        
        return jsonify({
            'success': True, 
            'message': f'Compra registrada: {cantidad} unidades de {producto.nombre}'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error al registrar compra externa: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': f'Error: {str(e)}'})


# =============================================
# 🆕 FUNCIÓN PARA OBTENER PRODUCTOS PRÓXIMOS A VENCER
# =============================================
def obtener_productos_proximos_a_vencer(panaderia_id, dias=10):
    """Obtiene productos externos con fecha de vencimiento próxima"""
    from datetime import datetime, timedelta
    
    fecha_actual = datetime.now().date()
    fecha_limite = fecha_actual + timedelta(days=dias)
    
    productos = ProductoExterno.query.filter(
        ProductoExterno.panaderia_id == panaderia_id,
        ProductoExterno.fecha_vencimiento.isnot(None),
        ProductoExterno.fecha_vencimiento <= fecha_limite,
        ProductoExterno.fecha_vencimiento >= fecha_actual,
        ProductoExterno.activo == True
    ).order_by(ProductoExterno.fecha_vencimiento.asc()).all()
    
    return productos


@app.route('/productos_proximos_vencer')
@login_required
@modulo_requerido('productos')
@tenant_required
def productos_proximos_vencer():
    """Vista de productos próximos a vencer"""
    from datetime import datetime, timedelta
    
    panaderia_id = current_user.panaderia_id
    dias = request.args.get('dias', 10, type=int)
    
    productos = obtener_productos_proximos_a_vencer(panaderia_id, dias)
    fecha_actual = datetime.now().date()
    
    return render_template('productos_proximos_vencer.html',
                         productos=productos,
                         dias=dias,
                         fecha_actual=fecha_actual)

    
    # Obtener todas las materias primas (activas e inactivas)
    materias = MateriaPrima.query.filter_by(panaderia_id=current_user.panaderia_id).all()
    
    # CALCULAR FECHAS PARA ALERTAS DE VENCIMIENTO
    hoy = datetime.now().date()
    hoy_mas_15 = hoy + timedelta(days=15)
    
    return render_template('materias_primas.html', 
                         materias_primas=materias,
                         hoy=hoy,
                         hoy_mas_15=hoy_mas_15)
    
@app.route('/materias_primas')
@permisos_requeridos('materias_primas', 'ver')
@permisos_requeridos('materias_primas', 'ver')
@login_required
@tenant_required
def materias_primas():
    """Gestión de materias primas - SOLO de esta panadería"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    materias = MateriaPrima.query.filter_by(panaderia_id=current_user.panaderia_id).all()
    proveedores = Proveedor.query.filter_by(panaderia_id=current_user.panaderia_id, activo=True).all()
    
    from datetime import datetime, timedelta
    hoy = datetime.now().date()
    hoy_mas_15 = hoy + timedelta(days=15)
    
    return render_template('materias_primas.html', 
                         materias_primas=materias,
                         proveedores=proveedores,
                         hoy=hoy,
                         hoy_mas_15=hoy_mas_15)


@app.route('/agregar_materia_prima', methods=['GET', 'POST'])
@permisos_requeridos('materias_primas', 'gestionar')
@login_required
@tenant_required
def agregar_materia_prima():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    proveedores = Proveedor.query.filter_by(panaderia_id=current_user.panaderia_id, activo=True).all()
    
    if request.method == 'POST':
        try:
            nombre = request.form['nombre']
            proveedor_id = request.form.get('proveedor_id', type=int)
            unidad_medida = request.form['unidad_medida']
            stock_minimo = float(request.form.get('stock_minimo', 0))
            
            # NUEVOS CAMPOS CONFIGURACIÓN EMPAQUES
            unidad_compra = request.form['unidad_compra']
            gramos_por_empaque = float(request.form['gramos_por_empaque'])
            stock_minimo_empaques = int(request.form['stock_minimo_empaques'])
            
            # NUEVOS CAMPOS COMPRA INICIAL
            cantidad_empaques_comprados = int(request.form['cantidad_empaques_comprados'])
            precio_total_compra = float(request.form['precio_total_compra'])
            
            # OBTENER FECHA DE VENCIMIENTO
            fecha_vencimiento_str = request.form.get('fecha_vencimiento', '').strip()
            fecha_vencimiento = None
            if fecha_vencimiento_str:
                from datetime import datetime
                fecha_vencimiento = datetime.strptime(fecha_vencimiento_str, '%Y-%m-%d').date()
            
            # VALIDACIONES
            if not proveedor_id:
                flash('Debe seleccionar un proveedor', 'error')
                return redirect(url_for('agregar_materia_prima'))
            
            # =============================================
            # 🔍 INVESTIGACIÓN: LOGS DE DEPURACIÓN
            # =============================================
            logger.info("=" * 70)
            logger.debug("🔍 [INVESTIGACIÓN] AGREGAR MATERIA PRIMA")
            logger.info("=" * 70)
            
            # 1. Verificar el ID del proveedor recibido
            logger.info(f"📌 proveedor_id recibido: {proveedor_id}")
            logger.info(f"📌 panaderia_id actual: {current_user.panaderia_id}")
            logger.info(f"📌 session['user_id']: {session.get('user_id')}")
            
            # 2. Verificar si el proveedor existe en la base de datos
            from sqlalchemy import text
            proveedor_check = db.session.execute(
                text(f"SELECT id, nombre, activo, panaderia_id FROM proveedor WHERE id = :id AND panaderia_id = :panaderia_id"),
                {'id': proveedor_id, 'panaderia_id': current_user.panaderia_id}
            ).fetchone()
            
            if proveedor_check:
                logger.info(f"✅ [DB] Proveedor encontrado en BD:")
                logger.info(f"   - ID: {proveedor_check[0]}")
                logger.info(f"   - Nombre: {proveedor_check[1]}")
                logger.info(f"   - Activo: {proveedor_check[2]}")
                logger.info(f"   - panaderia_id: {proveedor_check[3]}")
            else:
                logger.error(f"❌ [DB] Proveedor NO encontrado en BD con ID: {proveedor_id}")
            
            # 3. Verificar el objeto Proveedor en la sesión de SQLAlchemy
            try:
                proveedor_obj = Proveedor.query.get(proveedor_id)
                if proveedor_obj:
                    logger.info(f"✅ [ORM] Proveedor encontrado en ORM:")
                    logger.info(f"   - ID: {proveedor_obj.id}")
                    logger.info(f"   - Nombre: {proveedor_obj.nombre}")
                    logger.info(f"   - ¿Está en sesión? {db.session.object_session(proveedor_obj) is not None}")
                else:
                    logger.error(f"❌ [ORM] Proveedor NO encontrado en ORM con ID: {proveedor_id}")
            except Exception as e:
                logger.warning(f"⚠️ [ORM] Error al obtener proveedor: {e}")
            
            # 4. Verificar el estado de la sesión
            logger.info(f"📌 Estado de la sesión: {db.session.is_active}")
            # 4. Verificar el estado de la sesión
            logger.info(f"📌 Estado de la sesión: {db.session.is_active}")
            logger.debug(f"📌 Transacción activa: {db.session.is_active}")  # ✅ CORREGIDO
            
            logger.info("=" * 70)
            # =============================================
            # FIN DE LOGS DE DEPURACIÓN
            # =============================================
                
            if gramos_por_empaque <= 0:
                flash('El peso por empaque debe ser mayor a 0', 'error')
                return redirect(url_for('agregar_materia_prima'))
                
            if stock_minimo_empaques < 1:
                flash('El stock mínimo de empaques debe ser al menos 1', 'error')
                return redirect(url_for('agregar_materia_prima'))
            
            if cantidad_empaques_comprados < 1:
                flash('La cantidad de empaques debe ser al menos 1', 'error')
                return redirect(url_for('agregar_materia_prima'))
                
            if precio_total_compra <= 0:
                flash('El precio total debe ser mayor a 0', 'error')
                return redirect(url_for('agregar_materia_prima'))
            
            # CALCULAR STOCK INICIAL Y COSTOS
            stock_inicial = cantidad_empaques_comprados * gramos_por_empaque
            costo_unitario = precio_total_compra / stock_inicial
            precio_unitario_empaque = precio_total_compra / cantidad_empaques_comprados
            
            # Crear materia prima
            nueva_materia = MateriaPrima(
                nombre=nombre,
                proveedor_id=proveedor_id,
                unidad_medida=unidad_medida,
                costo_promedio=costo_unitario,
                stock_actual=stock_inicial,
                stock_minimo=stock_minimo,
                unidad_compra=unidad_compra,
                gramos_por_empaque=gramos_por_empaque,
                stock_minimo_empaques=stock_minimo_empaques,
                panaderia_id=current_user.panaderia_id,
                fecha_vencimiento=fecha_vencimiento,
                activo=True
            )
            
            db.session.add(nueva_materia)
            db.session.flush()
            
            # REGISTRAR COMPRA INICIAL EN HISTORIAL
            nueva_compra = HistorialCompra(
                materia_prima_id=nueva_materia.id,
                cantidad_empaques=cantidad_empaques_comprados,
                precio_total=precio_total_compra,
                precio_unitario_empaque=precio_unitario_empaque,
                usuario_id=session['user_id'],
                panaderia_id=current_user.panaderia_id 
            )
            db.session.add(nueva_compra)
            db.session.commit()
            
            # ✅ Forzar refresco de la sesión para evitar objetos "detached"
            db.session.refresh(nueva_materia)
            
            flash(f'Materia prima "{nombre}" agregada con {stock_inicial} {unidad_medida} de stock inicial', 'success')
            return redirect(url_for('materias_primas'))
            
        except ValueError as e:
            flash('Error: Los campos numéricos deben contener valores válidos', 'error')
            return redirect(url_for('agregar_materia_prima'))
        except Exception as e:
            flash(f'Error inesperado al agregar la materia prima: {str(e)}', 'error')
            return redirect(url_for('agregar_materia_prima'))
    
    return render_template('agregar_materia_prima.html', proveedores=proveedores)


@app.route('/editar_materia_prima/<int:id>', methods=['GET', 'POST'])
@login_required
@permisos_requeridos('materias_primas', 'gestionar')
@tenant_required
def editar_materia_prima(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    panaderia_id = current_user.panaderia_id
    materia = MateriaPrima.query.filter_by(panaderia_id=panaderia_id, id=id).first_or_404()
    proveedores = Proveedor.query.filter_by(panaderia_id=panaderia_id, activo=True).all()
    
    if request.method == 'POST':
        try:
            # VERIFICAR SI ES UNA NUEVA COMPRA
            if 'nueva_compra_cantidad' in request.form and request.form['nueva_compra_cantidad']:
                cantidad_empaques = int(request.form['nueva_compra_cantidad'])
                precio_total = float(request.form['nueva_compra_precio'])
                
                if cantidad_empaques <= 0 or precio_total <= 0:
                    flash('Cantidad y precio deben ser mayores a 0', 'error')
                    return redirect(url_for('editar_materia_prima', id=id))
                
                # ✅ CORRECCIÓN: leer gramos_por_empaque del FORMULARIO (no del ORM)
                # porque el ORM puede tener un valor distinto si el usuario lo cambió en el mismo submit
                gramos_por_empaque_form = float(request.form.get('gramos_por_empaque', materia.gramos_por_empaque) or materia.gramos_por_empaque)
                
                # CALCULAR NUEVO STOCK Y COSTO PROMEDIO
                nuevo_stock_gramos = cantidad_empaques * gramos_por_empaque_form
                precio_unitario_empaque = precio_total / cantidad_empaques
                
                # CALCULAR NUEVO COSTO PROMEDIO PONDERADO
                stock_actual_valor = materia.stock_actual * materia.costo_promedio
                nuevo_stock_valor = precio_total
                total_stock = materia.stock_actual + nuevo_stock_gramos
                
                if total_stock > 0:
                    nuevo_costo_promedio = (stock_actual_valor + nuevo_stock_valor) / total_stock
                else:
                    nuevo_costo_promedio = precio_total / nuevo_stock_gramos if nuevo_stock_gramos > 0 else 0
                
                # ✅ CORRECCIÓN: usar SQL directo con UPDATE para forzar la persistencia
                from sqlalchemy import text
                nuevo_stock_total = materia.stock_actual + nuevo_stock_gramos
                
                db.session.execute(text(f"""
                    UPDATE tenant_{panaderia_id}.materias_primas
                    SET stock_actual = :stock_actual,
                        costo_promedio = :costo_promedio,
                        fecha_ultima_actualizacion = :fecha
                    WHERE id = :id AND panaderia_id = :panaderia_id
                """), {
                    'stock_actual': nuevo_stock_total,
                    'costo_promedio': nuevo_costo_promedio,
                    'fecha': datetime.now(),
                    'id': id,
                    'panaderia_id': panaderia_id,
                })
                
                # Actualizar también el objeto en memoria (para el render del template)
                materia.stock_actual = nuevo_stock_total
                materia.costo_promedio = nuevo_costo_promedio
                materia.fecha_ultima_actualizacion = datetime.now()
                
                # El costo y el precio teórico de las recetas siguen al nuevo costo.
                # El precio real y el del Punto de Venta no cambian.
                recetas_con_materia = Receta.query.filter(
                    Receta.panaderia_id == panaderia_id,
                    db.or_(
                        Receta.ingredientes.any(RecetaIngrediente.materia_prima_id == id),
                        Receta.toppings.any(db.and_(RecetaTopping.materia_prima_id == id, RecetaTopping.activo == True))
                    )
                ).all()
                for receta in recetas_con_materia:
                    receta.actualizar_costos()
                
                # REGISTRAR EN HISTORIAL
                nueva_compra = HistorialCompra(
                    materia_prima_id=materia.id,
                    cantidad_empaques=cantidad_empaques,
                    precio_total=precio_total,
                    precio_unitario_empaque=precio_unitario_empaque,
                    usuario_id=session['user_id'],
                    panaderia_id=panaderia_id
                )
                db.session.add(nueva_compra)
                
                flash(f'✅ Se agregaron {nuevo_stock_gramos:,.0f} g al stock. Nuevo costo promedio: ${nuevo_costo_promedio:.2f}/g', 'success')
                if recetas_con_materia:
                    flash(f'📊 Se actualizó el costo y el precio teórico de {len(recetas_con_materia)} receta(s). Los precios de venta no cambiaron.', 'info')
            
            # ACTUALIZAR DATOS BÁSICOS (solo los que NO se actualizaron arriba)
            materia.nombre = request.form['nombre']
            materia.proveedor_id = request.form.get('proveedor_id', type=int)
            materia.unidad_medida = request.form['unidad_medida']
            materia.stock_minimo = float(request.form.get('stock_minimo', 0))
            materia.stock_minimo_empaques = int(request.form.get('stock_minimo_empaques', 1))
            materia.gramos_por_empaque = float(request.form.get('gramos_por_empaque', 1.0))
            materia.unidad_compra = request.form.get('unidad_compra', 'Unidad')
            
            # MANEJAR FECHA DE VENCIMIENTO
            fecha_vencimiento_str = request.form.get('fecha_vencimiento', '').strip()
            if fecha_vencimiento_str:
                materia.fecha_vencimiento = datetime.strptime(fecha_vencimiento_str, '%Y-%m-%d').date()
            else:
                materia.fecha_vencimiento = None
            
            # VALIDACIONES
            if not materia.proveedor_id:
                flash('Debe seleccionar un proveedor', 'error')
                db.session.rollback()
                return redirect(url_for('editar_materia_prima', id=id))
                
            if materia.stock_minimo < 0:
                flash('El stock mínimo no puede ser negativo', 'error')
                db.session.rollback()
                return redirect(url_for('editar_materia_prima', id=id))
            
            db.session.commit()
            flash(f'Materia prima "{materia.nombre}" actualizada correctamente', 'success')
            return redirect(url_for('materias_primas'))
            
        except ValueError as e:
            db.session.rollback()
            flash('Error: Los campos numéricos deben contener valores válidos', 'error')
            return redirect(url_for('editar_materia_prima', id=id))
        except Exception as e:
            db.session.rollback()
            logger.error(f"❌ Error en editar_materia_prima: {e}")
            import traceback
            traceback.print_exc()
            flash(f'Error inesperado al actualizar la materia prima: {str(e)}', 'error')
            return redirect(url_for('editar_materia_prima', id=id))
    
    # OBTENER HISTORIAL DE COMPRAS PARA MOSTRAR
    historial_compras = HistorialCompra.query.filter_by(materia_prima_id=id, panaderia_id=current_user.panaderia_id).order_by(HistorialCompra.fecha_compra.desc()).all()
    
    return render_template('editar_materia_prima.html', 
                         materia=materia, 
                         proveedores=proveedores,
                         historial_compras=historial_compras)


@app.route('/desactivar_materia_prima/<int:id>')
@login_required
@modulo_requerido('inventario')
@tenant_required
def desactivar_materia_prima(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    materia = MateriaPrima.query.filter_by(panaderia_id=current_user.panaderia_id, id=id).first_or_404()
    materia.activo = False
    db.session.commit()
    
    flash(f'Materia prima "{materia.nombre}" desactivada correctamente', 'success')
    return redirect(url_for('materias_primas'))


@app.route('/activar_materia_prima/<int:id>')
@login_required
@modulo_requerido('inventario')
@tenant_required
def activar_materia_prima(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    materia = MateriaPrima.query.filter_by(panaderia_id=current_user.panaderia_id, id=id).first_or_404()
    materia.activo = True
    db.session.commit()
    
    flash(f'Materia prima "{materia.nombre}" activada correctamente', 'success')
    return redirect(url_for('materias_primas'))


@app.route('/historial_compras/<int:materia_prima_id>')
@login_required
@modulo_requerido('inventario')
@tenant_required
def historial_compras(materia_prima_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    materia = MateriaPrima.query.filter_by(panaderia_id=current_user.panaderia_id, id=materia_prima_id).first_or_404()
    historial = HistorialCompra.query.filter_by(materia_prima_id=materia_prima_id, panaderia_id=current_user.panaderia_id).order_by(HistorialCompra.fecha_compra.desc()).all()
    
    return render_template('historial_compras.html', materia=materia, historial=historial)
# =============================================
# RUTAS DE PRODUCCIÓN Y RECETAS - CORREGIDAS MULTI-TENANT
# =============================================


@app.route('/recetas')
@permisos_requeridos('recetas', 'ver')  # Solo uno (eliminé el duplicado)
@login_required
@tenant_required  # ✅ NUEVO: Decorador multi-tenant
def recetas():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # ✅ CORREGIDO: Usar current_user.panaderia_id en lugar de función personalizada
    panaderia_actual = current_user.panaderia_id
    logger.debug(f"🔍 DEBUG RECETAS: Panadería actual: {panaderia_actual}")
    
    # ✅ BLOQUE SUPER USUARIO: redirigir a gestión de clientes
    if es_super_usuario():
        flash("🔧 Como super usuario, esta función es para clientes. Ve a 'Gestión de Clientes'.", "info")
        return redirect(url_for('gestion_clientes'))
    
    # 🆕 OBTENER PARÁMETRO DE FILTRO (NUEVO)
    estado = request.args.get('estado', 'activas')  # 'activas', 'inactivas', 'todas'
    busqueda = request.args.get('busqueda', '')  # 🆕 Búsqueda opcional
    
    # 🆕 CONSTRUIR CONSULTA SEGÚN ESTADO (NUEVO)
    query = Receta.query.filter_by(panaderia_id=panaderia_actual)
    
    # Aplicar filtro de estado
    if estado == 'activas':
        query = query.filter_by(activo=True)
    elif estado == 'inactivas':
        query = query.filter_by(activo=False)
    # Si estado == 'todas', no aplicar filtro de activo
    
    # 🆕 APLICAR BÚSQUEDA SI EXISTE (NUEVO)
    if busqueda:
        query = query.filter(Receta.nombre.ilike(f'%{busqueda}%'))
    
    # Ordenar por nombre
    recetas_panaderia = query.order_by(Receta.nombre).all()
    
    # 🆕 CALCULAR TOTALES PARA BADGES (NUEVO)
    total_activas = Receta.query.filter_by(panaderia_id=panaderia_actual, activo=True).count()
    total_inactivas = Receta.query.filter_by(panaderia_id=panaderia_actual, activo=False).count()
    
    logger.debug(f"🔍 DEBUG RECETAS: Recetas encontradas para panadería {panaderia_actual}: {len(recetas_panaderia)}")
    logger.debug(f"   - Activas: {total_activas}, Inactivas: {total_inactivas}, Filtro: {estado}")
    for receta in recetas_panaderia:
        logger.debug(f"   - {receta.nombre} (ID: {receta.id}, Activo: {receta.activo})")
    
    # 🆕 PASAR TODAS LAS VARIABLES AL TEMPLATE (ACTUALIZADO)
    return render_template(
        'recetas.html', 
        recetas=recetas_panaderia,
        estado=estado,
        busqueda=busqueda,
        total_activas=total_activas,
        total_inactivas=total_inactivas
    )

@app.route('/detalle_receta/<int:id>')
@login_required
@permisos_requeridos('recetas', 'ver')
@tenant_required
def detalle_receta(id):
    """Página de detalle de una receta específica"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # ✅ CORREGIDO: Asegurar que la receta pertenezca al tenant actual
    receta = Receta.query.filter_by(id=id, panaderia_id=current_user.panaderia_id).first_or_404()
    return render_template('detalle_receta.html', receta=receta)

@app.route('/producir_receta/<int:id>', methods=['GET', 'POST'])
@login_required
@permisos_requeridos('recetas', 'gestionar')
@tenant_required  # ✅ NUEVO: Decorador multi-tenant
def producir_receta(id):
    """Producción de una receta - cálculo de ingredientes"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # ✅ CORREGIDO: Asegurar que la receta pertenezca al tenant actual
    receta = Receta.query.filter_by(id=id, panaderia_id=current_user.panaderia_id).first_or_404()
    
    if request.method == 'POST':
        try:
            cantidad = int(request.form['cantidad'])
            
                        # Verificar stock disponible (ingredientes + toppings)
            ingredientes_insuficientes = []
            for ingrediente in receta.ingredientes:
                cantidad_necesaria = (ingrediente.cantidad_gramos / receta.unidades_obtenidas) * cantidad
                if ingrediente.materia_prima.stock_actual < cantidad_necesaria:
                    ingredientes_insuficientes.append({
                        'nombre': ingrediente.materia_prima.nombre,
                        'necesario': cantidad_necesaria,
                        'disponible': ingrediente.materia_prima.stock_actual,
                        'unidad': ingrediente.materia_prima.unidad_medida
                    })
            
            # ✅ NUEVO: Validar stock de toppings
            toppings_insuficientes = []
            for topping in receta.toppings.filter_by(activo=True).all():
                if topping.materia_prima_id:
                    materia_prima_topping = topping.materia_prima
                    if materia_prima_topping:
                        # ✅ CORREGIDO (Opción A): gramos por lote × (cantidad_producir / unidades_obtenidas_receta).
                        # Ejemplo: receta de 26 unidades, orden de 52 unidades → 450g × (52/26) = 900g.
                        factor_escala = (cantidad / receta.unidades_obtenidas) if receta.unidades_obtenidas > 0 else 0
                        cantidad_necesaria_topping = topping.cantidad_por_unidad * factor_escala
                        if materia_prima_topping.stock_actual < cantidad_necesaria_topping:
                            toppings_insuficientes.append({
                                'nombre': materia_prima_topping.nombre,
                                'necesario': cantidad_necesaria_topping,
                                'disponible': materia_prima_topping.stock_actual,
                                'unidad': materia_prima_topping.unidad_medida
                            })
            
            if ingredientes_insuficientes or toppings_insuficientes:
                return render_template('produccion.html', 
                                     receta=receta,
                                     cantidad=cantidad,
                                     ingredientes_insuficientes=ingredientes_insuficientes,
                                     toppings_insuficientes=toppings_insuficientes)
            
            # Crear registro de producción
            orden_produccion = OrdenProduccion(
                receta_id=receta.id,
                cantidad_producir=cantidad,
                estado='confirmada',
                usuario_id=session['user_id'],
                fecha_inicio=datetime.now(),
                panaderia_id=current_user.panaderia_id  # ✅ NUEVO: Asignar panaderia_id
            )
            db.session.add(orden_produccion)
            db.session.flush()  # Para obtener el ID
            
                        # Descontar ingredientes del inventario y registrar en historial
            for ingrediente in receta.ingredientes:
                cantidad_necesaria = (ingrediente.cantidad_gramos / receta.unidades_obtenidas) * cantidad
                
                # Actualizar stock
                ingrediente.materia_prima.stock_actual -= cantidad_necesaria
                
                # Registrar en historial de inventario
                movimiento = HistorialInventario(
                    materia_prima_id=ingrediente.materia_prima.id,
                    orden_produccion_id=orden_produccion.id,
                    cantidad_utilizada=cantidad_necesaria,
                    tipo_movimiento='produccion',
                    panaderia_id=current_user.panaderia_id
                )
                db.session.add(movimiento)

            # ✅ NUEVO: Descontar toppings del inventario y registrar en historial
            for topping in receta.toppings.filter_by(activo=True).all():
                if topping.materia_prima_id:
                    materia_prima_topping = topping.materia_prima
                    if materia_prima_topping:
                        # ✅ CORREGIDO (Opción A): gramos por lote × factor de escala.
                        # Ejemplo: receta de 26 unidades, orden de 52 unidades → 450g × (52/26) = 900g.
                        factor_escala = (cantidad / receta.unidades_obtenidas) if receta.unidades_obtenidas > 0 else 0
                        cantidad_necesaria_topping = topping.cantidad_por_unidad * factor_escala
                        
                        # Actualizar stock
                        materia_prima_topping.stock_actual -= cantidad_necesaria_topping
                        
                        # Registrar en historial de inventario
                        movimiento_topping = HistorialInventario(
                            materia_prima_id=materia_prima_topping.id,
                            orden_produccion_id=orden_produccion.id,
                            cantidad_utilizada=cantidad_necesaria_topping,
                            tipo_movimiento='produccion',
                            panaderia_id=current_user.panaderia_id
                        )
                        db.session.add(movimiento_topping)
            
            db.session.commit()
            flash(f'✅ Producción de {cantidad} unidades confirmada. Ingredientes descontados del inventario.', 'success')
            return redirect(url_for('recetas'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'❌ Error al procesar la producción: {str(e)}', 'error')
            return redirect(url_for('producir_receta', id=id))
    
    # GET request - mostrar formulario de producción
    cantidad = request.args.get('cantidad', receta.unidades_obtenidas, type=int)
    return render_template('produccion.html', receta=receta, cantidad=cantidad)

@app.route('/api/calcular_ingredientes/<int:id>')
@login_required
@modulo_requerido('produccion')
@tenant_required  # ✅ NUEVO: Decorador multi-tenant
def calcular_ingredientes(id):
    """API para calcular ingredientes necesarios (AJAX) — ingredientes base + toppings"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    receta = Receta.query.filter_by(id=id, panaderia_id=current_user.panaderia_id).first()
    
    if not receta:
        return jsonify({'error': 'Receta no encontrada'}), 404
    
    cantidad = request.args.get('cantidad', receta.unidades_obtenidas, type=int)
    
    ingredientes_calculados = []
    factor_escala = cantidad / receta.unidades_obtenidas if receta.unidades_obtenidas > 0 else 0
    toppings_activos = [t for t in receta.toppings if t.activo and t.materia_prima]
    
    # Total por materia prima (puede repetirse, o ser ingrediente y topping a la vez).
    # El stock siempre está en gramos, sin importar la unidad de medida.
    necesarios = {}
    for ingrediente in receta.ingredientes:
        necesarios[ingrediente.materia_prima_id] = necesarios.get(ingrediente.materia_prima_id, 0) + ingrediente.cantidad_gramos * factor_escala
    for topping in toppings_activos:
        necesarios[topping.materia_prima_id] = necesarios.get(topping.materia_prima_id, 0) + topping.cantidad_por_unidad * factor_escala
    
    def alcanza(materia_prima):
        return (materia_prima.stock_actual or 0) >= necesarios[materia_prima.id] - 0.001
    
    # 1. Ingredientes base
    for ingrediente in receta.ingredientes:
        cantidad_necesaria = ingrediente.cantidad_gramos * factor_escala
        suficiente = alcanza(ingrediente.materia_prima)
        
        ingredientes_calculados.append({
            'id': ingrediente.id,
            'nombre': ingrediente.materia_prima.nombre,
            'cantidad_original': ingrediente.cantidad_gramos,
            'cantidad_calculada': round(cantidad_necesaria, 2),
            'unidad': 'g',  # las recetas y el stock siempre están en gramos
            'stock_disponible': ingrediente.materia_prima.stock_actual,
            'suficiente': suficiente,
            'tipo': 'ingrediente'  # ← NUEVO
        })
    
    # 2. Toppings (gramos por lote × factor de escala)
    if receta.unidades_obtenidas > 0:
        for topping in toppings_activos:
            ingredientes_calculados.append({
                'id': f'topping_{topping.id}',
                'nombre': topping.materia_prima.nombre,
                'cantidad_original': topping.cantidad_por_unidad,
                'cantidad_calculada': round(topping.cantidad_por_unidad * factor_escala, 2),
                'unidad': 'g',  # ✅ SIEMPRE gramos para toppings
                'stock_disponible': round(topping.materia_prima.stock_actual or 0, 2),
                'suficiente': alcanza(topping.materia_prima),
                'tipo': 'topping'
            })
    
    return jsonify(ingredientes_calculados)

def leer_pedido_produccion(datos):
    """Pares (receta, cantidad) de un pedido; una torta puede pedir varios tamaños a la vez."""
    ids = datos.getlist('receta_id', type=int)
    cantidades = datos.getlist('cantidad', type=int)
    if not ids or len(ids) != len(cantidades) or not all(0 < c <= 1000000 for c in cantidades):
        raise ValueError('Datos inválidos')
    
    recetas = {r.id: r for r in Receta.query.filter(
        Receta.id.in_(ids), Receta.panaderia_id == session.get('panaderia_id'))}
    if not all(i in recetas for i in ids):
        raise LookupError('Receta no encontrada')
    return [(recetas[i], c) for i, c in zip(ids, cantidades)]


@app.route('/api/calcular_ingredientes_tamanos')
@login_required
@modulo_requerido('produccion')
@tenant_required
def calcular_ingredientes_tamanos():
    """Ingredientes de varios tamaños sumados, para saber si alcanzan todos juntos"""
    try:
        pedido = leer_pedido_produccion(request.args)
    except (ValueError, LookupError) as e:
        return jsonify({'error': str(e)}), 400
    
    lineas, necesarios = {}, {}
    for receta, cantidad in pedido:
        if not receta.unidades_obtenidas:
            continue
        factor = cantidad / receta.unidades_obtenidas
        usos = [('ingrediente', i.materia_prima, i.cantidad_gramos) for i in receta.ingredientes]
        usos += [('topping', t.materia_prima, t.cantidad_por_unidad) for t in receta.toppings if t.activo]
        for tipo, materia, gramos in usos:
            if materia:
                lineas[tipo, materia] = lineas.get((tipo, materia), 0) + gramos * factor
                necesarios[materia] = necesarios.get(materia, 0) + gramos * factor
    
    # El stock siempre está en gramos. "falta" se mira por materia prima, sumando ingrediente y topping
    falta = {m: max(0, g - (m.stock_actual or 0)) for m, g in necesarios.items()}
    return jsonify([{
        'nombre': materia.nombre,
        'cantidad_calculada': round(gramos, 2),
        'unidad': 'g',
        'suficiente': falta[materia] <= 0.001,
        'falta': round(falta[materia], 2),
        'tipo': tipo
    } for (tipo, materia), gramos in lineas.items()])


def aplicar_precio_real(receta, nuevo_precio, origen):
    """Guarda el precio real de la receta y lo aplica al producto del Punto de Venta.

    Solo se llama cuando una persona guarda el precio: los cambios de costo o de precio
    teórico nunca mueven lo que se le cobra al cliente. Con precio 0 o vacío el
    Punto de Venta conserva el precio que ya cobraba.
    """
    if not math.isfinite(nuevo_precio) or nuevo_precio < 0:
        raise ValueError('el precio real no puede ser negativo')

    producto = receta.producto
    precio_anterior = (producto.precio_venta if producto else receta.precio_venta_real) or 0
    receta.precio_venta_real = nuevo_precio

    if nuevo_precio > 0 and abs(nuevo_precio - precio_anterior) >= 0.01:
        if producto:
            producto.precio_venta = nuevo_precio
        db.session.add(HistorialPrecioReceta(
            receta_id=receta.id,
            precio_anterior=precio_anterior,
            precio_nuevo=nuevo_precio,
            usuario_id=current_user.id,
            fecha_cambio=datetime.now(),
            motivo=f'{origen} - {current_user.nombre_completo}',
            panaderia_id=receta.panaderia_id
        ))


# ✅ NUEVA API PARA ACTUALIZAR PRECIO REAL EN TIEMPO REAL


@app.route('/api/historial_precios/<int:receta_id>')
@login_required
@modulo_requerido('produccion')
@tenant_required
def obtener_historial_precios(receta_id):
    """Obtiene el historial de precios de una receta"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        from models import HistorialPrecioReceta
        
        historial = HistorialPrecioReceta.query.filter_by(
            receta_id=receta_id,
            panaderia_id=current_user.panaderia_id
        ).order_by(HistorialPrecioReceta.fecha_cambio.desc()).limit(20).all()
        
        resultado = []
        for h in historial:
            resultado.append({
                'fecha': h.fecha_cambio.strftime('%d/%m/%Y %H:%M'),
                'precio_anterior': h.precio_anterior,
                'precio_nuevo': h.precio_nuevo,
                'motivo': h.motivo or 'Sin motivo registrado'
            })
        
        return jsonify({
            'success': True,
            'historial': resultado,
            'total_cambios': len(resultado)
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
@app.route('/api/actualizar_precio_real/<int:receta_id>', methods=['POST'])
@login_required
@modulo_requerido('produccion')
@tenant_required  # ✅ NUEVO: Decorador multi-tenant
def actualizar_precio_real(receta_id):
    """API para actualizar el precio real de una receta desde la lista"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    # ✅ CORREGIDO: Asegurar que la receta pertenezca al tenant actual
    receta = Receta.query.filter_by(id=receta_id, panaderia_id=current_user.panaderia_id).first_or_404()
    data = request.get_json()
    
    try:
        nuevo_precio = float(data.get('precio_real') or 0)
        aplicar_precio_real(receta, nuevo_precio, 'Lista de recetas')
        db.session.commit()
        
        return jsonify({
            'success': True,
            'precio_actualizado': nuevo_precio,
            'utilidad_pesos': receta.utilidad_real_pesos,
            'utilidad_porcentaje': round(receta.utilidad_real_porcentaje, 1),
            'rentabilidad': receta.rentabilidad_categoria,
            'punto_equilibrio': receta.punto_equilibrio_unidades,
            'costo_unitario': receta.costo_unitario
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# ✅ NUEVO ENDPOINT PARA CÁLCULOS EN TIEMPO REAL DE RECETAS
@app.route('/api/calcular_precio_receta', methods=['POST'])
@login_required
@modulo_requerido('produccion')
@tenant_required  # ✅ NUEVO: Decorador multi-tenant
def calcular_precio_receta():
    """API para cálculos en tiempo real de costos y precios con 45% CIF + 45% Ganancia"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        data = request.get_json()
        
        # Calcular costo total de ingredientes
        costo_total_mp = 0
        peso_total = 0
        
        for ingrediente in data.get('ingredientes', []):
            materia_prima_id = ingrediente.get('materia_prima_id')
            cantidad_gramos = float(ingrediente.get('cantidad_gramos', 0))
            
            if materia_prima_id and cantidad_gramos > 0:
                # ✅ CORREGIDO: Filtrar materia prima por tenant
                materia_prima = MateriaPrima.query.filter_by(
                    id=materia_prima_id, 
                    panaderia_id=current_user.panaderia_id
                ).first()
                if materia_prima:
                    # Calcular costo del ingrediente
                    costo_ingrediente = cantidad_gramos * materia_prima.costo_promedio
                    costo_total_mp += costo_ingrediente
                    peso_total += cantidad_gramos
        
        # Obtener parámetros adicionales
        peso_unidad = float(data.get('peso_unidad_gramos', 0))
        porcentaje_perdida = float(data.get('porcentaje_perdida', 10.0))
        
        # Calcular unidades obtenidas considerando pérdida por horneado
        peso_horneado_total = peso_total * (1 - porcentaje_perdida / 100)

        # Calcular unidades obtenidas
        if peso_unidad > 0:
            unidades_obtenidas = int(peso_horneado_total / peso_unidad)
        else:
            unidades_obtenidas = 0

        # APLICAR FÓRMULAS DEL EXCEL: 45% CIF + 45% GANANCIA
        costo_mp = costo_total_mp
        cif = costo_mp * 0.45  # 45% CIF
        costo_total_con_cif = costo_mp + cif
        ganancia = costo_total_con_cif * 0.45  # 45% Ganancia
        precio_total_preparacion = costo_total_con_cif + ganancia

        # Calcular precio por unidad
        if unidades_obtenidas > 0:
            precio_venta_unidad = precio_total_preparacion / unidades_obtenidas
        else:
            precio_venta_unidad = 0

        # Calcular métricas de rentabilidad
        if unidades_obtenidas > 0:
            costo_unitario = costo_total_con_cif / unidades_obtenidas
        else:
            costo_unitario = 0

        margen_contribucion = precio_venta_unidad - costo_unitario

        if precio_venta_unidad > 0:
            margen_porcentaje = (margen_contribucion / precio_venta_unidad) * 100
        else:
            margen_porcentaje = 0

        if margen_contribucion > 0:
            punto_equilibrio = int(costo_total_con_cif / margen_contribucion)
        else:
            punto_equilibrio = 0

        if costo_total_con_cif > 0:
            rentabilidad_porcentaje = (ganancia / costo_total_con_cif) * 100
        else:
            rentabilidad_porcentaje = 0
        
        return jsonify({
            'success': True,
            'costo_materia_prima': round(costo_mp, 2),
            'cif': round(cif, 2),
            'costo_total': round(costo_total_con_cif, 2),
            'ganancia': round(ganancia, 2),
            'precio_total_preparacion': round(precio_total_preparacion, 2),
            'precio_venta_unidad': round(precio_venta_unidad, 2),
            'peso_total': round(peso_total, 2),
            'unidades_obtenidas': unidades_obtenidas,
            'margen_contribucion': round(margen_contribucion, 2),
            'margen_porcentaje': round(margen_porcentaje, 2),
            'punto_equilibrio': punto_equilibrio,
            'rentabilidad_porcentaje': round(rentabilidad_porcentaje, 2),
            'costo_unitario': round(costo_unitario, 2)
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

def numero_formulario(campo, defecto):
    """Número enviado en un formulario; si el campo llega vacío usa el valor por defecto."""
    valor = request.form.get(campo, '').strip()
    return float(valor) if valor else float(defecto)


def aplicar_division(receta):
    """Guarda cómo se divide la mezcla: en moldes (tortas) o por peso de cada unidad (panes)."""
    if request.form.get('forma_division') != 'moldes':
        receta.moldes_por_mezcla = receta.molde_libras = receta.molde_nombre = None
        receta.peso_unidad_gramos = numero_formulario('peso_unidad_gramos', 0)
        if not receta.peso_unidad_gramos > 0:
            raise ValueError('escribe el peso de cada unidad en gramos')
        return

    molde = request.form.get('molde', '')
    cantidad = request.form.get('moldes_por_mezcla', type=int)
    if molde != 'otro' and molde not in [str(libras) for libras, _, _ in MOLDES_USUALES]:
        raise ValueError('elige qué molde usas')
    if not cantidad or not 1 <= cantidad <= 10000:
        raise ValueError('escribe cuántos moldes llenas con esta mezcla')

    receta.moldes_por_mezcla = cantidad
    receta.molde_libras = None if molde == 'otro' else float(molde)
    receta.molde_nombre = (request.form.get('molde_nombre', '').strip()[:50] or None) if molde == 'otro' else None


def indices_formulario(grupo):
    """Posiciones enviadas en un grupo tipo grupo[0][materia_prima_id], aunque falte alguna del medio."""
    patron = re.compile(re.escape(grupo) + r'\[(\d+)\]\[materia_prima_id\]')
    return sorted(int(m.group(1)) for m in map(patron.fullmatch, request.form) if m)


@app.route('/crear_receta', methods=['GET', 'POST'])
@permisos_requeridos('recetas', 'gestionar')
@login_required
@tenant_required  # ✅ NUEVO: Decorador multi-tenant
def crear_receta():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # ✅ DEBUG PARA CONFIRMAR PANADERÍA
    panaderia_actual = current_user.panaderia_id
    logger.debug(f"🔍 DEBUG CREAR_RECETA: Panadería actual: {panaderia_actual}")
    logger.debug(f"🔍 DEBUG CREAR_RECETA: User ID: {session.get('user_id')}")
    
    # ✅ CORREGIDO: Filtrar materias primas por tenant
    materias_primas = MateriaPrima.query.filter_by(activo=True, panaderia_id=panaderia_actual).all()
    logger.debug(f"🔍 Materias primas encontradas: {len(materias_primas)}")
    
    if request.method == 'POST':
        try:
            # ✅ CAPTURAR PRECIO REAL DEL FORMULARIO
            # ✅ REDONDEAR a entero (pesos colombianos)
            precio_venta_real = numero_formulario('precio_venta_real', 0)
            
            # Crear la receta base
            nueva_receta = Receta(
                nombre=request.form['nombre'],
                descripcion=request.form.get('descripcion', ''),
                categoria=request.form['categoria'],
                peso_unidad_gramos=0,
                porcentaje_perdida=numero_formulario('porcentaje_perdida', 10.0),
                porcentaje_merma_manejo=numero_formulario('porcentaje_merma_manejo', 0.0),
                porcentaje_cif=numero_formulario('porcentaje_cif', 45.0),
                margen_deseado=numero_formulario('margen_deseado', 30.0),
                activo=True,
                precio_venta_real=precio_venta_real,
                panaderia_id=panaderia_actual
            )
            
            aplicar_division(nueva_receta)
            
            db.session.add(nueva_receta)
            db.session.flush()  # Para obtener el ID
            
            # Procesar ingredientes - USANDO GRAMOS DIRECTOS
            ingredientes_data = []
            costo_total_materias_primas = 0
            peso_total_masa = 0

            # Recoger ingredientes del formulario
            for i in indices_formulario('ingredientes'):
                materia_prima_id = request.form[f'ingredientes[{i}][materia_prima_id]']
                gramos = numero_formulario(f'ingredientes[{i}][gramos]', 0)
                
                # ✅ CORREGIDO: Filtrar materia prima por tenant
                materia_prima = MateriaPrima.query.filter_by(
                    id=materia_prima_id, 
                    panaderia_id=panaderia_actual
                ).first()
                if materia_prima and gramos > 0:
                    cantidad_gramos = gramos
                    costo_ingrediente = cantidad_gramos * materia_prima.costo_promedio
                    
                    # ✅ Obtener costo unitario
                    costo_unitario = materia_prima.costo_promedio if materia_prima.costo_promedio else 0
                    costo_total_ingrediente = cantidad_gramos * costo_unitario
                    
                    ingrediente = RecetaIngrediente(
                        receta_id=nueva_receta.id,
                        materia_prima_id=materia_prima_id,
                        cantidad=cantidad_gramos,
                        porcentaje_aplicado=0,
                        cantidad_gramos=cantidad_gramos,
                        costo_ingrediente=costo_ingrediente,
                        unidad_medida=materia_prima.unidad_medida,
                        costo_unitario=costo_unitario,
                        costo_total=costo_total_ingrediente,
                        panaderia_id=panaderia_actual 
                    )
                    
                    db.session.add(ingrediente)
                    costo_total_materias_primas += costo_ingrediente
                    peso_total_masa += cantidad_gramos
                    ingredientes_data.append(ingrediente)
            
            if not ingredientes_data:
                raise ValueError('agrega al menos un ingrediente con sus gramos')

            # Calcular porcentajes después de tener el peso total
            for ingrediente in ingredientes_data:
                if peso_total_masa > 0:
                    ingrediente.porcentaje_aplicado = (ingrediente.cantidad_gramos / peso_total_masa) * 100

            # =============================================
            # PROCESAR TOPPINGS (adicionales, no afectan peso ni unidades)
            # =============================================
            for j in indices_formulario('toppings'):
                topping_mp_id = request.form[f'toppings[{j}][materia_prima_id]']
                # ✅ Los toppings se manejan en GRAMOS por unidad
                cantidad_por_unidad = numero_formulario(f'toppings[{j}][cantidad_gramos]', 0)
                
                if topping_mp_id and cantidad_por_unidad > 0:
                    # Filtrar materia prima por tenant
                    topping_mp = MateriaPrima.query.filter_by(
                        id=topping_mp_id,
                        panaderia_id=panaderia_actual
                    ).first()
                    
                    if topping_mp:
                        # ✅ CORREGIDO (Opción A): cantidad_por_unidad = GRAMOS POR LOTE.
                        # El costo del lote se calcula directo: gramos_lote × costo_por_gramo.
                        # El costo unitario se obtiene dividiendo el total entre las unidades producidas.
                        unidades_para_costo = nueva_receta.unidades_teoricas(peso_total_masa)
                        
                        costo_topping_total = cantidad_por_unidad * topping_mp.costo_promedio
                        costo_topping_unitario = (costo_topping_total / unidades_para_costo) if unidades_para_costo > 0 else 0
                        
                        nuevo_topping = RecetaTopping(
                            receta_id=nueva_receta.id,
                            materia_prima_id=topping_mp.id,
                            sub_receta_id=None,
                            cantidad_por_unidad=cantidad_por_unidad,
                            unidad_medida=topping_mp.unidad_medida,
                            costo_unitario=costo_topping_unitario,
                            costo_total=costo_topping_total,
                            panaderia_id=panaderia_actual,
                            activo=True
                        )
                        
                        db.session.add(nuevo_topping)
                        costo_total_materias_primas += costo_topping_total

            # Unidades, costos y precio teórico: fórmula única en models.py
            nueva_receta.aplicar_calculos(peso_total_masa, costo_total_materias_primas)
            if nueva_receta.unidades_obtenidas < 1:
                raise ValueError('la masa no alcanza para una unidad; revisa el peso por unidad o los gramos')
            precio_venta_unitario = nueva_receta.precio_venta_unitario
            unidades_obtenidas = nueva_receta.unidades_obtenidas
            
            # ✅ NUEVO: CREAR PRODUCTO AUTOMÁTICAMENTE A PARTIR DE LA RECETA
            producto_automatico = Producto(
                nombre=nueva_receta.nombre,
                descripcion=nueva_receta.descripcion,
                categoria_id=obtener_categoria_id(nueva_receta.categoria, panaderia_actual),
                precio_venta=precio_venta_real if precio_venta_real > 0 else precio_venta_unitario,
                stock_actual=0,
                stock_minimo=10,
                codigo_barras=f"PROD{nueva_receta.id:06d}",
                tipo_producto='produccion',
                es_pan=nueva_receta.es_pan,
                receta_id=nueva_receta.id,
                activo=True,
                panaderia_id=panaderia_actual
            )
            
            db.session.add(producto_automatico)
            db.session.flush()
            
            # ✅ ASIGNAR EL PRODUCTO A LA RECETA (relación bidireccional)
            nueva_receta.producto_id = producto_automatico.id
            
            db.session.commit()
            
            # ✅ MENSAJE MEJORADO QUE INCLUYE LA CREACIÓN DEL PRODUCTO
            mensaje = f'✅ Receta "{nueva_receta.nombre}" creada exitosamente! '
            mensaje += f'Peso total: {peso_total_masa:,.0f}g | '
            mensaje += f'Unidades: {unidades_obtenidas} | '
            mensaje += f'Precio teórico: ${precio_venta_unitario:,.0f}'
            
            if precio_venta_real > 0:
                mensaje += f' | Precio real: ${precio_venta_real:,.0f}'
                utilidad_pesos = nueva_receta.utilidad_real_pesos
                utilidad_porcentaje = nueva_receta.utilidad_real_porcentaje
                mensaje += f' | Utilidad: ${utilidad_pesos:,.0f} ({utilidad_porcentaje:.1f}%)'
            
            mensaje += f' | ✅ Producto automático creado: {producto_automatico.nombre}'
            
            flash(mensaje, 'success')
            return redirect(url_for('recetas'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'❌ No se pudo crear la receta: {str(e)}', 'error')
            return redirect(url_for('crear_receta'))
    
    return render_template('crear_receta.html', materias_primas=materias_primas, moldes=MOLDES_USUALES)

# ✅ FUNCIÓN HELPER CORREGIDA - AGREGAR panaderia_id
def sin_tildes(texto):
    """Texto en minúscula y sin tildes, para comparar y buscar"""
    return ''.join(c for c in unicodedata.normalize('NFD', texto or '')
                   if unicodedata.category(c) != 'Mn').lower().strip()


# Categorías de receta: la clave que guarda el formulario y el nombre que se muestra
CATEGORIAS_RECETA = {'pan': 'Panadería', 'torta': 'Tortas', 'galleta': 'Galletas',
                     'pasteleria': 'Pastelería', 'bolleria': 'Bollería', 'otro': 'Otros'}
_CATEGORIA_IGUAL = {'panaderia': 'pan', 'panes': 'pan', 'tortas': 'torta', 'galletas': 'galleta'}


def clave_categoria_receta(categoria):
    """La misma categoría escrita distinto ("Panadería", "pan") da la misma clave"""
    clave = sin_tildes(categoria) or 'otro'
    return _CATEGORIA_IGUAL.get(clave, clave)


def obtener_categoria_id(nombre_categoria, panaderia_id):
    """Obtiene el ID de categoría basado en el nombre - crea si no existe"""
    # Normalizar nombre de categoría
    nombre_categoria = nombre_categoria.strip().title()
    # El formulario envía estas dos sin tilde: usar la categoría ya existente
    # "Pan" del formulario es la misma "Panadería" que ya existe: no se crea otra
    nombre_categoria = {'Pasteleria': 'Pastelería', 'Bolleria': 'Bollería',
                        'Pan': 'Panadería', 'Panaderia': 'Panadería'}.get(nombre_categoria, nombre_categoria)
    
    # ✅ CORREGIDO: Filtrar categoría por tenant
    categoria = Categoria.query.filter_by(nombre=nombre_categoria, panaderia_id=panaderia_id).first()
    if not categoria:
        # Crear categoría si no existe
        categoria = Categoria(nombre=nombre_categoria, panaderia_id=panaderia_id)
        db.session.add(categoria)
        db.session.commit()
        logger.info(f"✅ Nueva categoría creada: {nombre_categoria} para panadería {panaderia_id}")
    
    return categoria.id

# ✅ RUTA MEJORADA PARA EDITAR RECETAS EXISTENTES
@app.route('/editar_receta/<int:id>', methods=['GET', 'POST'])
@login_required
@permisos_requeridos('recetas', 'gestionar')
@tenant_required  # ✅ NUEVO: Decorador multi-tenant
def editar_receta(id):
    """Editar una receta existente - AHORA CON PRECIO REAL"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # ✅ CORREGIDO: Asegurar que la receta pertenezca al tenant actual
    receta = Receta.query.filter_by(id=id, panaderia_id=current_user.panaderia_id).first_or_404()
    
    # Un tamaño saca sus ingredientes de la receta principal: tiene su propia pantalla
    if receta.tamano_de_id:
        return redirect(url_for('editar_tamano', id=receta.id))
    
    # ✅ CORREGIDO: Filtrar materias primas por tenant
    materias_primas = MateriaPrima.query.filter_by(activo=True, panaderia_id=current_user.panaderia_id).all()
    
    if request.method == 'POST':
        try:
            # ✅ ACTUALIZAR PRECIO REAL EN EDICIÓN
            # ✅ REDONDEAR a entero
            nuevo_precio_real = numero_formulario('precio_venta_real', 0)
            
            categoria_anterior = receta.categoria
            libras_antes = receta.molde_libras
            receta.nombre = request.form['nombre']
            receta.descripcion = request.form.get('descripcion', '')
            receta.categoria = request.form['categoria']
            aplicar_division(receta)
            receta.porcentaje_perdida = numero_formulario('porcentaje_perdida', 10.0)
            receta.porcentaje_merma_manejo = numero_formulario('porcentaje_merma_manejo', 0.0)
            receta.porcentaje_cif = numero_formulario('porcentaje_cif', 45.0)
            receta.margen_deseado = numero_formulario('margen_deseado', 30.0) 
            aplicar_precio_real(receta, nuevo_precio_real, 'Editar receta')
            
            # ✅ ELIMINAR INGREDIENTES EXISTENTES Y AGREGAR NUEVOS
            RecetaIngrediente.query.filter_by(receta_id=receta.id).delete()
            
            # Reprocesar ingredientes (misma lógica que crear)
            costo_total_materias_primas = 0
            peso_total_masa = 0
            ingredientes_data = []
            
            for i in indices_formulario('ingredientes'):
                materia_prima_id = request.form[f'ingredientes[{i}][materia_prima_id]']
                gramos = numero_formulario(f'ingredientes[{i}][gramos]', 0)
                
                # ✅ CORREGIDO: Filtrar materia prima por tenant
                materia_prima = MateriaPrima.query.filter_by(
                    id=materia_prima_id, 
                    panaderia_id=current_user.panaderia_id
                ).first()
                if materia_prima and gramos > 0:
                    cantidad_gramos = gramos
                    costo_ingrediente = cantidad_gramos * materia_prima.costo_promedio
                    
                    # ✅ Obtener costo unitario
                    costo_unitario = materia_prima.costo_promedio if materia_prima.costo_promedio else 0
                    costo_total_ingrediente = cantidad_gramos * costo_unitario
                    
                    ingrediente = RecetaIngrediente(
                        receta_id=receta.id,
                        materia_prima_id=materia_prima_id,
                        cantidad=cantidad_gramos,
                        porcentaje_aplicado=0,
                        cantidad_gramos=cantidad_gramos,
                        costo_ingrediente=costo_ingrediente,
                        unidad_medida=materia_prima.unidad_medida,
                        costo_unitario=costo_unitario,
                        costo_total=costo_total_ingrediente,
                        panaderia_id=current_user.panaderia_id
                    )
                    
                    db.session.add(ingrediente)
                    costo_total_materias_primas += costo_ingrediente
                    peso_total_masa += cantidad_gramos
                    ingredientes_data.append(ingrediente)
            
            if not ingredientes_data:
                raise ValueError('agrega al menos un ingrediente con sus gramos')

            # Recalcular porcentajes
            for ingrediente in ingredientes_data:
                if peso_total_masa > 0:
                    ingrediente.porcentaje_aplicado = (ingrediente.cantidad_gramos / peso_total_masa) * 100

            # =============================================
            # PROCESAR TOPPINGS (eliminar viejos, agregar nuevos)
            # =============================================
            RecetaTopping.query.filter_by(receta_id=receta.id).delete()
            
            for j in indices_formulario('toppings'):
                topping_mp_id = request.form[f'toppings[{j}][materia_prima_id]']
                # ✅ Los toppings se manejan en GRAMOS por unidad
                cantidad_por_unidad = numero_formulario(f'toppings[{j}][cantidad_gramos]', 0)
                
                if topping_mp_id and cantidad_por_unidad > 0:
                    topping_mp = MateriaPrima.query.filter_by(
                        id=topping_mp_id,
                        panaderia_id=current_user.panaderia_id
                    ).first()
                    
                    if topping_mp:
                        # ✅ CORREGIDO (Opción A): gramos por lote.
                        unidades_para_costo = receta.unidades_teoricas(peso_total_masa)
                        
                        costo_topping_total = cantidad_por_unidad * topping_mp.costo_promedio
                        costo_topping_unitario = (costo_topping_total / unidades_para_costo) if unidades_para_costo > 0 else 0
                        
                        nuevo_topping = RecetaTopping(
                            receta_id=receta.id,
                            materia_prima_id=topping_mp.id,
                            sub_receta_id=None,
                            cantidad_por_unidad=cantidad_por_unidad,
                            unidad_medida=topping_mp.unidad_medida,
                            costo_unitario=costo_topping_unitario,
                            costo_total=costo_topping_total,
                            panaderia_id=current_user.panaderia_id,
                            activo=True
                        )
                        
                        db.session.add(nuevo_topping)
                        costo_total_materias_primas += costo_topping_total

            # Unidades, costos y precio teórico: fórmula única en models.py
            receta.aplicar_calculos(peso_total_masa, costo_total_materias_primas)
            if receta.unidades_obtenidas < 1:
                raise ValueError('la masa no alcanza para una unidad; revisa el peso por unidad o los gramos')

            # El Punto de Venta muestra el mismo nombre y categoría que la receta
            if receta.producto:
                receta.producto.nombre = receta.nombre_en_venta
                receta.producto.es_pan = receta.es_pan
                if receta.categoria != categoria_anterior:
                    receta.producto.categoria_id = obtener_categoria_id(receta.categoria, current_user.panaderia_id)
                receta.producto.sincronizar_porcion()
            
            # Los otros tamaños de esta torta siguen a la receta principal (sus precios no cambian)
            if receta.tamanos:
                if not receta.moldes_por_mezcla:
                    raise ValueError('esta torta tiene otros tamaños, por eso debe seguir "En moldes"')
                if any(t.molde_libras and t.molde_libras == receta.molde_libras for t in receta.tamanos):
                    raise ValueError(f'ya tienes un tamaño de {receta.molde}; elige otro molde')
                db.session.flush()
                db.session.expire(receta, ['ingredientes', 'toppings'])
                for tamano in receta.tamanos:
                    if libras_antes != receta.molde_libras:
                        # La principal cambió de molde: se mantiene la proporción de libras y,
                        # donde no hay libras ("Otro"), los gramos que ya llevaba
                        if libras_antes and receta.molde_libras and tamano.molde_libras:
                            tamano.tamano_parte *= libras_antes / receta.molde_libras
                        else:
                            tamano.tamano_parte = tamano.peso_unidad_gramos / receta.peso_unidad_gramos
                    tamano.sincronizar_con_principal()
            
            db.session.commit()
            
            mensaje = f'✅ Receta "{receta.nombre}" actualizada!'
            if receta.producto:
                mensaje += f' En el Punto de Venta se cobra a ${receta.producto.precio_venta:,.0f}'
            flash(mensaje, 'success')
            return redirect(url_for('detalle_receta', id=receta.id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'❌ No se pudo actualizar la receta: {str(e)}', 'error')
            return redirect(url_for('editar_receta', id=id))
    
    # Para GET, mostrar formulario con datos existentes
    return render_template('crear_receta.html', 
                         receta=receta, 
                         materias_primas=materias_primas, 
                         moldes=MOLDES_USUALES,
                         editar=True)
    
    
@app.route('/receta/<int:id>/agregar_tamano', methods=['GET', 'POST'])
@login_required
@permisos_requeridos('recetas', 'gestionar')
@tenant_required
def agregar_tamano(id):
    """La misma torta en otro molde"""
    principal = Receta.query.filter_by(id=id, panaderia_id=current_user.panaderia_id).first_or_404()
    if principal.tamano_de_id:
        return redirect(url_for('agregar_tamano', id=principal.tamano_de_id))
    if not principal.molde:
        flash('Para tener varios tamaños, la receta debe hacerse "En moldes". Puedes cambiarlo en Editar.', 'warning')
        return redirect(url_for('detalle_receta', id=principal.id))
    return guardar_tamano(principal, None)


@app.route('/receta/<int:id>/editar_tamano', methods=['GET', 'POST'])
@login_required
@permisos_requeridos('recetas', 'gestionar')
@tenant_required
def editar_tamano(id):
    """Molde, gramos y precio de un tamaño. Los ingredientes se editan en la receta principal"""
    tamano = Receta.query.filter_by(id=id, panaderia_id=current_user.panaderia_id).first_or_404()
    if not tamano.tamano_de_id:
        return redirect(url_for('editar_receta', id=tamano.id))
    return guardar_tamano(tamano.principal, tamano)


def guardar_tamano(principal, tamano):
    """Muestra y guarda el formulario de un tamaño; tamano=None cuando es nuevo."""
    otros = [r for r in [principal] + principal.tamanos if r is not tamano]
    usados = [r.molde_libras for r in otros if r.molde_libras]
    
    # Quien viene de Producción Diaria vuelve allá, a la torta que estaba ordenando
    de_produccion = request.args.get('desde') == 'produccion'
    volver = (url_for('produccion_diaria', ordenar=principal.id) if de_produccion
              else url_for('detalle_receta', id=principal.id))
    
    if request.method == 'POST':
        try:
            molde = request.form.get('molde', '')
            nombre = request.form.get('molde_nombre', '').strip()[:50]
            gramos = request.form.get('gramos', type=float)
            precio = request.form.get('precio', type=float)
            
            if molde != 'otro' and molde not in [str(libras) for libras, _, _ in MOLDES_USUALES]:
                raise ValueError('elige en qué molde la haces')
            if molde == 'otro' and not nombre:
                raise ValueError('escribe cómo se llama tu molde')
            if not gramos or not 0 < gramos <= 1000000:
                raise ValueError('escribe cuántos gramos de mezcla le echas')
            if not precio or not 0 < precio <= 100000000:
                raise ValueError('escribe a cómo la vendes')
            
            libras = None if molde == 'otro' else float(molde)
            if libras in usados or (not libras and nombre.lower() in [(r.molde_nombre or '').lower() for r in otros]):
                raise ValueError('ese tamaño ya existe para esta torta')
            
            nuevo = tamano is None
            if nuevo:
                tamano = Receta(nombre=principal.nombre, peso_unidad_gramos=0, activo=True,
                                precio_venta_real=precio, panaderia_id=principal.panaderia_id)
                tamano.principal = principal
                db.session.add(tamano)
            tamano.molde_libras = libras
            tamano.molde_nombre = None if libras else nombre
            tamano.tamano_parte = gramos / principal.peso_unidad_gramos
            tamano.sincronizar_con_principal()
            
            if nuevo:
                db.session.flush()
                tamano.producto = Producto(
                    nombre=tamano.nombre[:100],
                    descripcion=tamano.descripcion,
                    categoria_id=principal.producto.categoria_id if principal.producto
                    else obtener_categoria_id(principal.categoria, principal.panaderia_id),
                    precio_venta=precio, stock_actual=0, stock_minimo=10,
                    codigo_barras=f"PROD{tamano.id:06d}", tipo_producto='produccion',
                    es_pan=tamano.es_pan, receta_id=tamano.id, activo=True,
                    panaderia_id=principal.panaderia_id
                )
                db.session.flush()
                tamano.sincronizar_con_principal()
                # Desde ahora la principal también dice su tamaño en el Punto de Venta
                if principal.producto:
                    principal.producto.nombre = principal.nombre_en_venta
            else:
                aplicar_precio_real(tamano, precio, 'Editar tamaño')
            
            db.session.commit()
            flash(f'✅ {tamano.nombre}: se vende a ${precio:,.0f}. '
                  + ('Ya puedes ordenarla en Producción Diaria.' if nuevo else 'Cambios guardados.'), 'success')
            return redirect(volver)
            
        except Exception as e:
            db.session.rollback()
            if not isinstance(e, ValueError):
                logger.exception(f'Error al guardar un tamaño de la receta {principal.id}: {e}')
            flash(f'❌ No se guardó el tamaño: {e if isinstance(e, ValueError) else "intenta de nuevo"}', 'error')
            return redirect(request.url)
    
    return render_template('tamano_receta.html', principal=principal, tamano=tamano,
                           moldes=MOLDES_USUALES, usados=usados, volver=volver)


@app.route('/eliminar_receta/<int:id>', methods=['POST'])
@login_required
@permisos_requeridos('recetas', 'gestionar')
@tenant_required
def eliminar_receta(id):
    """Elimina una receta - SOLO ADMINISTRADORES"""
    try:
        # Verificar que la receta existe y pertenece al tenant actual
        receta = Receta.query.filter_by(id=id, panaderia_id=current_user.panaderia_id).first()
        
        if not receta:
            flash('❌ Receta no encontrada', 'error')
            return redirect(url_for('recetas'))
        
        # Guardar nombre para el mensaje
        nombre_receta = receta.nombre
        
        if receta.tamanos:
            flash(f'⚠️ No se puede eliminar "{nombre_receta}" porque tiene otros tamaños. Desactívala en lugar de eliminarla.', 'warning')
            return redirect(url_for('detalle_receta', id=id))
        
        # Verificar si la receta está siendo usada por algún producto
        producto_asociado = Producto.query.filter_by(receta_id=id, panaderia_id=current_user.panaderia_id).first()
        
        if producto_asociado:
            flash(f'⚠️ No se puede eliminar "{nombre_receta}" porque está asociada al producto "{producto_asociado.nombre}". Desactiva la receta en lugar de eliminarla.', 'warning')
            return redirect(url_for('detalle_receta', id=id))
        
        # Eliminar ingredientes primero (cascade debería hacerlo, pero por seguridad)
        RecetaIngrediente.query.filter_by(receta_id=id, panaderia_id=current_user.panaderia_id).delete()
        HistorialPrecioReceta.query.filter_by(receta_id=id).delete()
        
        # Eliminar la receta
        db.session.delete(receta)
        db.session.commit()
        
        flash(f'✅ Receta "{nombre_receta}" eliminada exitosamente', 'success')
        return redirect(url_for('recetas'))
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Error al eliminar la receta: {str(e)}', 'error')
        return redirect(url_for('recetas'))
    
@app.route('/toggle_receta/<int:id>', methods=['POST'])
@login_required
@permisos_requeridos('recetas', 'gestionar')
@tenant_required
def toggle_receta(id):
    """Activa o desactiva una receta"""
    try:
        receta = Receta.query.filter_by(id=id, panaderia_id=current_user.panaderia_id).first()
        
        if not receta:
            flash('❌ Receta no encontrada', 'error')
            return redirect(url_for('recetas'))
        
        # Cambiar estado
        receta.activo = not receta.activo
        if request.form.get('con_tamanos'):
            for tamano in receta.tamanos:
                tamano.activo = receta.activo
        db.session.commit()
        
        estado = "activada" if receta.activo else "desactivada"
        flash(f'✅ Receta "{receta.nombre}" {estado} exitosamente', 'success')
        return redirect(url_for('detalle_receta', id=receta.id))
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Error al cambiar estado: {str(e)}', 'error')
        return redirect(url_for('recetas'))

# =============================================
# RUTA DE DIAGNÓSTICO - PRODUCTOS Y PUNTO DE VENTA
# =============================================

@app.route('/diagnostico_productos')
@login_required
@modulo_requerido('sistema')
def diagnostico_productos():
    """Página de diagnóstico para verificar productos y punto de venta"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Obtener todos los productos
    productos = Producto.query.filter_by(panaderia_id=current_user.panaderia_id).all()
    
    # Obtener recetas con/sin producto
    recetas = Receta.query.filter_by(panaderia_id=current_user.panaderia_id).all()
    
    # Probar la búsqueda
    resultados_busqueda_pan = []
    try:
        productos_pan = Producto.query.filter(
            Producto.activo == True,
            db.or_(
                Producto.nombre.ilike(f'%pan%'),
                Producto.codigo_barras.ilike(f'%pan%')
            )
        ).all()
        
        for producto in productos_pan:
            resultados_busqueda_pan.append({
                'nombre': producto.nombre,
                'stock': producto.stock_actual,
                'precio': producto.precio_venta,
                'activo': producto.activo,
                'tipo': producto.tipo_producto
            })
    except Exception as e:
        resultados_busqueda_pan = f"Error en búsqueda: {str(e)}"
    
    diagnostico = {
        'total_productos': len(productos),
        'total_recetas': len(recetas),
        'recetas_sin_producto': [],
        'productos_con_receta': [],
        'productos_externos': [],
        'productos_activos': [],
        'productos_con_stock': [],
        'busqueda_pan': resultados_busqueda_pan
    }
    
    for receta in recetas:
        if not receta.producto:
            diagnostico['recetas_sin_producto'].append({
                'id': receta.id,
                'nombre': receta.nombre,
                'categoria': receta.categoria
            })
        else:
            diagnostico['productos_con_receta'].append({
                'id': receta.producto.id,
                'nombre': receta.producto.nombre,
                'receta': receta.nombre,
                'stock': receta.producto.stock_actual,
                'precio': receta.producto.precio_venta,
                'activo': receta.producto.activo
            })
    
    for producto in productos:
        if producto.activo:
            diagnostico['productos_activos'].append({
                'nombre': producto.nombre,
                'stock': producto.stock_actual,
                'precio': producto.precio_venta,
                'tipo': producto.tipo_producto
            })
            
        if producto.stock_actual > 0:
            diagnostico['productos_con_stock'].append({
                'nombre': producto.nombre,
                'stock': producto.stock_actual,
                'precio': producto.precio_venta
            })
            
        if producto.tipo_producto == 'externo':
            diagnostico['productos_externos'].append({
                'nombre': producto.nombre,
                'stock': producto.stock_actual
            })
    
    return render_template('diagnostico_productos.html', diagnostico=diagnostico)
    
# =============================================
# RUTAS DE PRODUCCIÓN DIARIA - NUEVO MÓDULO
# =============================================



ORDEN_ESTADO = ['critico', 'bajo', 'medio', 'sin_config', 'optimo']


@app.route('/produccion_diaria')
@permisos_requeridos('produccion', 'ver')
@permisos_requeridos('produccion', 'ver')
@login_required
@tenant_required
def produccion_diaria():
    """Dashboard principal de producción diaria - SOLO datos de esta panadería"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # ✅ FILTRO CLAVE: Solo datos de ESTA panadería (CON ACCESO REMOTO)
    panaderia_actual = obtener_panaderia_actual()  # ← ÚNICO CAMBIO EN FILTRO
    
    logger.debug(f"🔍 DEBUG: Panadería actual: {panaderia_actual}")
    
        # ✅ BLOQUE SUPER USUARIO: redirigir a gestión de clientes
    if es_super_usuario():
        flash("🔧 Como super usuario, esta función es para clientes. Ve a 'Gestión de Clientes'.", "info")
        return redirect(url_for('gestion_clientes'))
    
    # ✅ SOLO DIAGNÓSTICO - NO crear recetas automáticas
    hay_recetas = diagnosticar_recetas(panaderia_actual)
    
    if not hay_recetas:
        logger.warning("⚠️  NO hay recetas activas. Debes crearlas en el módulo 'Fórmulas y Recetas'")
        flash("No hay recetas disponibles. Crea recetas en el módulo 'Fórmulas y Recetas' primero.", "warning")
    
    
    
    # Obtener recetas activas de ESTA panadería
    recetas_activas = Receta.query.filter_by(
        activo=True,
        panaderia_id=panaderia_actual
    ).all()
    
    logger.debug(f"🔍 DEBUG: Recetas activas encontradas: {len(recetas_activas)}")
    
    recetas_con_stock = []
    alertas = []
    
    for receta in recetas_activas:
        # Calcular stock actual (usar función real o 0 si no existe)
        try:
            stock_actual = calcular_stock_vitrina(receta.id)
        except:
            stock_actual = 0  # Si la función no existe o falla
        
        # Obtener configuración personalizada
        config = ConfiguracionProduccion.query.filter_by(receta_id=receta.id, panaderia_id=current_user.panaderia_id).first()
        if not config:
            # Crear configuración por defecto si no existe
            config = ConfiguracionProduccion(
                panaderia_id=current_user.panaderia_id,  # ✅ AGREGAR ESTA LÍNEA
                receta_id=receta.id,
                stock_minimo=10,
                stock_objetivo=50,
                stock_maximo=100,
                rotacion_diaria_esperada=10.0
            )
            db.session.add(config)
            db.session.commit()
        
        stock_minimo_personalizado = config.stock_minimo
        
        # Calcular ventas del día actual
        try:
            hoy = datetime.now().date()
            ventas_hoy = calcular_ventas_hoy(receta.producto.nombre if receta.producto else receta.nombre, hoy)
        except:
            ventas_hoy = 0
        
        # Proyección de agotamiento
        proyeccion_horas = None
        if config.rotacion_diaria_esperada > 0 and stock_actual > 0:
            horas_restantes = (stock_actual / config.rotacion_diaria_esperada) * 24
            if horas_restantes < 168:
                proyeccion_horas = int(horas_restantes)
        
        # Generar alertas
        if stock_actual <= stock_minimo_personalizado:
            alertas.append({
                'nivel': 'critico',
                'receta_id': receta.id,
                'mensaje': f'{receta.nombre} - Solo {stock_actual} unidades (Mínimo: {stock_minimo_personalizado})'
            })
        elif stock_actual <= (stock_minimo_personalizado * 2):
            alertas.append({
                'nivel': 'advertencia', 
                'receta_id': receta.id,
                'mensaje': f'{receta.nombre} - {stock_actual} unidades (Mínimo: {stock_minimo_personalizado})'
            })
        elif stock_actual >= config.stock_maximo:
            alertas.append({
                'nivel': 'info',
                'receta_id': receta.id,
                'mensaje': f'Stock alto de {receta.nombre} - {stock_actual} unidades (Máximo: {config.stock_maximo})'
            })
        
        recetas_con_stock.append({
            # Sin mínimo puesto por el panadero no hay "crítico" ni "sobra": solo si se acabó
            'estado': ('critico' if stock_actual <= 0
                       else 'sin_config' if not config.configurado
                       else 'critico' if stock_actual <= stock_minimo_personalizado
                       else 'bajo' if stock_actual <= stock_minimo_personalizado * 2
                       else 'medio' if stock_actual <= stock_minimo_personalizado * 3 else 'optimo'),
            'configurado': config.configurado,
            'nombre_venta': receta.nombre_en_venta,
            'id': receta.id,
            'nombre': receta.nombre,
            'stock_actual': stock_actual,
            'stock_minimo': stock_minimo_personalizado,
            'stock_maximo': config.stock_maximo,
            'ventas_hoy': ventas_hoy,
            'proyeccion_horas': proyeccion_horas,
            'rotacion_esperada': config.rotacion_diaria_esperada,
            'config': config,
            # Solo lo que se hace en moldes se parte en porciones
            'torta': receta.producto if receta.producto and (receta.molde or receta.producto.porcion) else None,
            'molde': receta.molde,
            'libras': receta.molde_libras or math.inf
        })
    
    # Cada torta sale una sola vez, con todos sus tamaños adentro (para ordenar y en la vitrina)
    familias = {}
    for receta, datos in zip(recetas_activas, recetas_con_stock):
        principal = receta.principal or receta
        familia = familias.setdefault(principal.id, {
            'id': principal.id, 'nombre': principal.nombre, 'en_moldes': bool(principal.molde),
            'categoria': principal.categoria, 'tamanos': []})
        familia['tamanos'].append(datos)
    for familia in familias.values():
        familia['tamanos'].sort(key=lambda t: t['libras'])
        tortas = [t['torta'] for t in familia['tamanos'] if t['torta']]
        familia['porcion'] = tortas[0].porcion_venta if tortas else None
        familia['porcion_vendidas'] = calcular_ventas_hoy(familia['porcion'].nombre, datetime.now().date()) if familia['porcion'] else 0
        familia['corte'] = next(((t, t.ultimo_corte) for t in tortas if t.ultimo_corte), None)
        familia['para_partir'] = [{
            'id': t.id, 'molde': t.receta.molde, 'hay': t.stock_actual or 0, 'costo': t.costo_real,
            'precio': t.precio_venta, 'porciones': t.porciones_sugeridas} for t in tortas]
        # La tarjeta muestra el peor estado de sus tamaños
        familia['estado'] = min((t['estado'] for t in familia['tamanos']), key=ORDEN_ESTADO.index)
        familia['alto'] = any(t['configurado'] and t['stock_actual'] >= t['stock_maximo'] for t in familia['tamanos'])
        familia['buscar'] = sin_tildes(' '.join([familia['nombre']] + [t['nombre'] for t in familia['tamanos']]))
    
    # La vitrina se agrupa por categoría; en cada grupo, primero lo que falta producir
    grupos = {}
    for familia in familias.values():
        clave = clave_categoria_receta(familia['categoria'])
        grupo = grupos.setdefault(clave, {
            'clave': clave, 'familias': [],
            'nombre': CATEGORIAS_RECETA.get(clave, (familia['categoria'] or '').strip().capitalize())})
        grupo['familias'].append(familia)
    for grupo in grupos.values():
        grupo['familias'].sort(key=lambda f: (ORDEN_ESTADO.index(f['estado']), sin_tildes(f['nombre'])))
    grupos = sorted(grupos.values(), key=lambda g: (g['clave'] == 'otro', sin_tildes(g['nombre'])))
    resumen = {estado: sum(f['estado'] == estado for f in familias.values()) for estado in ORDEN_ESTADO}
    resumen['alto'] = sum(f['alto'] for f in familias.values())
    
    
    
    # ✅ Obtener órdenes de producción activas SOLO de esta panadería
    ordenes_activas = OrdenProduccion.query.filter(
        OrdenProduccion.estado.in_(['PENDIENTE', 'EN_PRODUCCION']),
        OrdenProduccion.panaderia_id == panaderia_actual  # ← FILTRO MULTICLIENTE
    ).order_by(OrdenProduccion.fecha_produccion.desc()).all()  # Todas: una orden que no se ve no se puede iniciar ni confirmar
    
    # ✅ Obtener órdenes completadas del día SOLO de esta panadería
    hoy = datetime.now().date()
    ordenes_completadas_hoy_db = OrdenProduccion.query.filter(
        OrdenProduccion.estado == 'COMPLETADA',
        db.func.date(OrdenProduccion.fecha_fin) == hoy,
        OrdenProduccion.panaderia_id == panaderia_actual  # ← FILTRO MULTICLIENTE
    ).all()
    
    logger.debug(f"🔍 DEBUG: Recetas con stock procesadas: {len(recetas_con_stock)}")
    logger.debug(f"🔍 DEBUG: Alertas generadas: {len(alertas)}")
    logger.debug(f"🔍 DEBUG: Órdenes activas: {len(ordenes_activas)}")
    
    return render_template('produccion_diaria.html',
                         recetas_con_stock=recetas_con_stock,
                         familias=list(familias.values()),
                         grupos=grupos,
                         resumen=resumen,
                         ordenes_activas=ordenes_activas,
                         todas_las_ordenes_completadas=ordenes_completadas_hoy_db,
                         alertas=alertas)
    
def leer_cantidades_vitrina(valores):
    """Revisa lo que escribió el panadero. Devuelve (datos, None) o (None, mensaje)."""
    if not all(valores[k] for k in ('stock_minimo', 'stock_objetivo', 'stock_maximo', 'rotacion_diaria_esperada')):
        return None, 'Llena todas las casillas.'
    try:
        minimo = int(valores['stock_minimo'])
        objetivo = int(valores['stock_objetivo'])
        maximo = int(valores['stock_maximo'])
        por_dia = float(valores['rotacion_diaria_esperada'].replace(',', '.'))
    except ValueError:
        return None, 'Escribe solo números enteros en las casillas.'
    if minimo < 1 or objetivo < 1 or maximo < 1:
        return None, 'Las cantidades deben ser de 1 o más.'
    if minimo > objetivo:
        return None, 'El mínimo no puede ser mayor que la cantidad ideal.'
    if objetivo > maximo:
        return None, 'La cantidad ideal no puede ser mayor que el máximo.'
    if por_dia < 0:
        return None, 'Las ventas por día no pueden ser negativas.'
    tendencia = valores['tendencia_ventas'] if valores['tendencia_ventas'] in ('0.5', '1.0', '1.5', '2.0') else '1.0'
    return {'stock_minimo': minimo, 'stock_objetivo': objetivo, 'stock_maximo': maximo,
            'rotacion_diaria_esperada': por_dia, 'tendencia_ventas': float(tendencia)}, None


# ✅ NUEVA RUTA: Configuración personalizada de stock por producto
@app.route('/configurar_stock_producto/<int:receta_id>', methods=['GET', 'POST'])
@login_required
@modulo_requerido('produccion')
@tenant_required
def configurar_stock_producto(receta_id):
    """Configuración personalizada de stock por producto"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    receta = Receta.query.filter_by(id=receta_id, panaderia_id=current_user.panaderia_id).first_or_404()
    config = ConfiguracionProduccion.query.filter_by(receta_id=receta_id, panaderia_id=current_user.panaderia_id).first()
    
    # Crear configuración si no existe
    if not config:
        config = ConfiguracionProduccion(
            panaderia_id=current_user.panaderia_id,
            receta_id=receta_id,
            stock_minimo=10,
            stock_objetivo=50,
            stock_maximo=100,
            rotacion_diaria_esperada=10.0
        )
        db.session.add(config)
        db.session.commit()
    
    nombre = receta.nombre_en_venta
    valores = {'stock_minimo': config.stock_minimo, 'stock_objetivo': config.stock_objetivo,
               'stock_maximo': config.stock_maximo,
               'rotacion_diaria_esperada': config.rotacion_diaria_esperada,
               'tendencia_ventas': config.tendencia_ventas}
    error = None
    if request.method == 'POST':
        valores = {k: (request.form.get(k) or '').strip() for k in valores}
        datos, error = leer_cantidades_vitrina(valores)
        if datos:
            for campo, valor in datos.items():
                setattr(config, campo, valor)
            config.fecha_actualizacion = datetime.now()
            config.configurado = True
            db.session.commit()
            flash(f'✅ Listo: guardamos las cantidades de "{nombre}"', 'success')
            return redirect(url_for('produccion_diaria'))
    
    # Ventas reales de la semana, para sugerir números
    stock_actual = calcular_stock_vitrina(receta_id)
    ventas_ultima_semana = calcular_ventas_ultima_semana(receta.producto.nombre if receta.producto else receta.nombre)
    por_dia = ventas_ultima_semana / 7
    sugerencia = None
    if por_dia > 0:
        minimo = max(1, round(por_dia * 1.5))
        objetivo = max(minimo, round(por_dia * 3))
        sugerencia = {'stock_minimo': minimo, 'stock_objetivo': objetivo,
                      'stock_maximo': max(objetivo, round(por_dia * 4)),
                      'rotacion_diaria_esperada': round(por_dia, 1)}
    
    return render_template('configurar_stock_producto.html', 
                         receta=receta, 
                         nombre=nombre,
                         valores=valores,
                         error=error,
                         stock_actual=stock_actual,
                         ventas_ultima_semana=ventas_ultima_semana,
                         por_dia=por_dia,
                         sugerencia=sugerencia)

# ✅ NUEVA FUNCIÓN: Calcular ventas de la última semana
def calcular_ventas_ultima_semana(nombre_receta):
    """Calcular ventas de los últimos 7 días para una receta"""
    try:
        fecha_inicio = datetime.now().date() - timedelta(days=7)
        
        ventas_semana = db.session.query(
            db.func.sum(DetalleVenta.cantidad)
        ).join(Producto).join(Venta).filter(
            Producto.nombre == nombre_receta,
            Venta.fecha_hora >= fecha_inicio
        ).scalar() or 0
        
        return ventas_semana
    except Exception as e:
        logger.info(f"Error calculando ventas semana: {e}")
        return 0
    
# ✅ NUEVO: Ruta para configurar stock mínimo por receta
@app.route('/configurar_stock/<int:receta_id>', methods=['GET', 'POST'])
@login_required
@modulo_requerido('produccion')
@tenant_required
def configurar_stock(receta_id):
    """Configurar stock objetivo y parámetros para una receta"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    receta = Receta.query.filter_by(id=receta_id, panaderia_id=current_user.panaderia_id).first_or_404()
    config = ConfiguracionProduccion.query.filter_by(receta_id=receta_id, panaderia_id=current_user.panaderia_id).first()
    
    if not config:
        config = ConfiguracionProduccion(receta_id=receta_id)
        db.session.add(config)
        db.session.commit()
    
    if request.method == 'POST':
        try:
            config.stock_objetivo = int(request.form['stock_objetivo'])
            config.porcentaje_critico = float(request.form['porcentaje_critico'])
            config.porcentaje_bajo = float(request.form['porcentaje_bajo'])
            config.porcentaje_medio = float(request.form['porcentaje_medio'])
            config.tendencia_ventas = float(request.form.get('tendencia_ventas', 1.0))
            config.fecha_actualizacion = datetime.now()
            
            db.session.commit()
            flash(f'✅ Configuración de stock para "{receta.nombre}" actualizada', 'success')
            return redirect(url_for('produccion_diaria'))
            
        except Exception as e:
            flash(f'❌ Error al actualizar configuración: {str(e)}', 'error')
    
    return render_template('configurar_stock.html', receta=receta, config=config)

# ✅ NUEVO: API para obtener configuración de stock


@app.route('/api/historial_produccion')
@login_required
@modulo_requerido('produccion')
@tenant_required
def api_historial_produccion():
    """API para obtener historial de producción por fechas"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        
        if not fecha_inicio or not fecha_fin:
            return jsonify({'error': 'Fechas requeridas'}), 400
        
        from datetime import datetime
        fecha_inicio_dt = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin_dt = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        
        if fecha_inicio_dt > fecha_fin_dt:
            return jsonify({'error': 'Fecha inicio > fecha fin'}), 400
        
        panaderia_id = current_user.panaderia_id
        
        # Obtener órdenes completadas en el rango
        # ✅ CORREGIDO: Usar func.date() para comparar solo fechas
        from sqlalchemy import func as sql_func
        ordenes = OrdenProduccion.query.filter(
            OrdenProduccion.estado == 'COMPLETADA',
            OrdenProduccion.panaderia_id == panaderia_id,
            sql_func.date(OrdenProduccion.fecha_fin) >= fecha_inicio_dt,
            sql_func.date(OrdenProduccion.fecha_fin) <= fecha_fin_dt
        ).order_by(OrdenProduccion.fecha_fin.desc()).all()
        
        resultado = []
        total_producido = 0
        recetas_set = set()
        
        for orden in ordenes:
            receta_nombre = orden.receta.nombre if orden.receta else 'Receta eliminada'
            recetas_set.add(receta_nombre)
            total_producido += orden.unidades_producidas
            
            resultado.append({
                'id': orden.id,
                'receta_nombre': receta_nombre,
                'cantidad': orden.unidades_producidas,
                'fecha_fin': orden.fecha_fin.isoformat() if orden.fecha_fin else None,
                'usuario': orden.usuario.username if orden.usuario else 'N/A'
            })
        
        return jsonify({
            'success': True,
            'ordenes': resultado,
            'metricas': {
                'total_producido': total_producido,
                'recetas_producidas': len(recetas_set),
                'total_ordenes': len(resultado)
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
@app.route('/api/configuracion_stock/<int:receta_id>')
@login_required
@modulo_requerido('produccion')
@tenant_required
def api_configuracion_stock(receta_id):
    """API para obtener configuración de stock de una receta"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    config = ConfiguracionProduccion.query.filter_by(receta_id=receta_id, panaderia_id=current_user.panaderia_id).first()
    if not config:
        config = ConfiguracionProduccion(receta_id=receta_id)
        db.session.add(config)
        db.session.commit()
    
    return jsonify({
        'stock_objetivo': config.stock_objetivo,
        'porcentaje_critico': config.porcentaje_critico,
        'porcentaje_bajo': config.porcentaje_bajo,
        'porcentaje_medio': config.porcentaje_medio,
        'tendencia_ventas': config.tendencia_ventas
    })

@app.route('/produccion/ordenar_produccion', methods=['POST'])
@permisos_requeridos('produccion', 'gestionar')
@login_required
@tenant_required
def ordenar_produccion():
    """Crear nueva orden de producción desde el dashboard"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        try:
            pedido = leer_pedido_produccion(request.form)
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except LookupError as e:
            return jsonify({'error': str(e)}), 404
        
        # Una orden por receta: cada tamaño se inicia y se confirma por su lado
        ordenes = [OrdenProduccion(
            receta_id=receta.id,
            cantidad_producir=cantidad,
            estado='PENDIENTE',
            usuario_id=session['user_id'],
            panaderia_id=receta.panaderia_id
        ) for receta, cantidad in pedido]
        
        if len(pedido) == 1:
            mensaje = f'Orden de producción creada para {pedido[0][1]} unidades'
        else:
            mensaje = 'Órdenes creadas:\n' + '\n'.join(f'• {c} de {r.nombre}' for r, c in pedido)
        
        db.session.add_all(ordenes)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'orden_id': ordenes[0].id,
            'mensaje': mensaje
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@app.route('/debug_produccion')
@login_required
@modulo_requerido('produccion')
def debug_produccion():
    """Página de debug para producción"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Obtener órdenes de producción
    ordenes = OrdenProduccion.query.filter_by(panaderia_id=current_user.panaderia_id).all()
    
    debug_info = {
        'total_ordenes': len(ordenes),
        'ordenes_detalle': []
    }
    
    for orden in ordenes:
        debug_info['ordenes_detalle'].append({
            'id': orden.id,
            'receta': orden.receta.nombre if orden.receta else 'N/A',
            'cantidad': orden.cantidad_producir,
            'estado': orden.estado,
            'producto_asociado': orden.receta.producto.nombre if orden.receta and orden.receta.producto else 'NO',
            'stock_actual': orden.receta.producto.stock_actual if orden.receta and orden.receta.producto else 0
        })
    
    return render_template('debug_produccion.html', debug=debug_info)
# =============================================
# ✅ NUEVAS FUNCIONES PARA APRENDIZAJE AUTOMÁTICO
# =============================================

def calcular_rotacion_automatica(producto_id, dias_historial=30):
    """Calcula la rotación diaria automática basada en historial real"""
    try:
        fecha_inicio = datetime.now().date() - timedelta(days=dias_historial)
        
        # Obtener ventas de los últimos 'dias_historial' días
        ventas_totales = db.session.query(
            db.func.sum(DetalleVenta.cantidad)
        ).join(Venta).filter(
            DetalleVenta.producto_id == producto_id,
            Venta.fecha_hora >= fecha_inicio
        ).scalar() or 0
        
        # Calcular promedio diario (excluyendo días sin ventas)
        dias_con_ventas = db.session.query(
            db.func.count(db.distinct(db.func.date(Venta.fecha_hora)))
        ).join(DetalleVenta).filter(
            DetalleVenta.producto_id == producto_id,
            Venta.fecha_hora >= fecha_inicio
        ).scalar() or 1  # Evitar división por cero
        
        rotacion_promedio = ventas_totales / dias_con_ventas
        
        return round(rotacion_promedio, 2)
    except Exception as e:
        logger.error(f"❌ Error calculando rotación automática: {e}")
        return 10.0  # Valor por defecto

def actualizar_rotaciones_automaticas():
    """Actualiza automáticamente todas las rotaciones basado en datos históricos"""
    try:
        productos_activos = Producto.query.filter_by(activo=True, panaderia_id=current_user.panaderia_id).all()
        actualizaciones = 0
        
        for producto in productos_activos:
            if producto.receta:  # Solo productos con receta
                config = ConfiguracionProduccion.query.filter_by(receta_id=producto.receta.id, panaderia_id=current_user.panaderia_id).first()
                if config:
                    nueva_rotacion = calcular_rotacion_automatica(producto.id)
                    
                    # Solo actualizar si hay cambio significativo (> 10%)
                    cambio_significativo = abs(config.rotacion_diaria_esperada - nueva_rotacion) > (config.rotacion_diaria_esperada * 0.1)
                    
                    if cambio_significativo:
                        config.rotacion_diaria_esperada = nueva_rotacion
                        actualizaciones += 1
                        
                        # ✅ CORREGIDO: HistorialRotacionProducto (no historicalRotacionProducto)
                        historial = HistorialRotacionProducto(
                            panaderia_id=producto.panaderia_id,  # ✅ FIX DT-20: multi-tenant
                            producto_id=producto.id,
                            rotacion_real=nueva_rotacion
                        )
                        db.session.add(historial)
        
        db.session.commit()
        logger.info(f"✅ Rotaciones automáticas actualizadas: {actualizaciones} productos")
        return actualizaciones
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error actualizando rotaciones automáticas: {e}")
        return 0

def actualizar_control_vida_util():
    """Actualiza el control de vida útil de todos los productos"""
    try:
        productos_pan = Producto.query.filter_by(es_pan=True, activo=True, panaderia_id=current_user.panaderia_id).all()
        hoy = datetime.now().date()
        
        for producto in productos_pan:
            # Buscar registro de vida útil del día
            control = ControlVidaUtil.query.filter_by(
                producto_id=producto.id, 
                fecha_produccion=hoy
            ).first()
            
            if not control and producto.stock_actual > 0:
                # Crear nuevo registro para el día
                # ✅ CORREGIDO: dias_sin_rotacion (no días_sin_notacion)
                control = ControlVidaUtil(
                    producto_id=producto.id,
                    fecha_produccion=hoy,
                    stock_inicial=producto.stock_actual,
                    stock_actual=producto.stock_actual,
                    dias_sin_rotacion=0,
                    estado='FRESCO'
                )
                db.session.add(control)
            elif control:
                # Actualizar stock actual
                control.stock_actual = producto.stock_actual
                
                # Calcular rotación del día
                rotacion_hoy = control.stock_inicial - control.stock_actual
                
                if rotacion_hoy == 0:
                    control.dias_sin_rotacion += 1
                else:
                    control.dias_sin_rotacion = 0
                
                # Determinar estado basado en días sin rotación
                if control.dias_sin_rotacion >= 3:
                    control.estado = 'PERDIDA'
                elif control.dias_sin_rotacion == 2:
                    control.estado = 'RIESGO'
                elif control.dias_sin_rotacion == 1:
                    control.estado = 'ALERTA'
                else:
                    control.estado = 'FRESCO'
        
        db.session.commit()
        logger.info(f"✅ Control de vida útil actualizado para {len(productos_pan)} productos")
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error actualizando control vida útil: {e}")
        
        
# FUNCIONES AUXILIARES PARA CÁLCULOS
def calcular_stock_vitrina(receta_id):
    """Calcular stock actual en vitrina para una receta"""
    try:
        receta = Receta.query.filter_by(id=receta_id, panaderia_id=current_user.panaderia_id).first()
        logger.debug(f"🔍 DEBUG calcular_stock_vitrina: Receta: {receta.nombre if receta else 'N/A'}")
        
        # Si la receta tiene producto asociado, usar el stock del producto
        if receta and receta.producto:
            stock = receta.producto.stock_actual
            logger.debug(f"🔍 DEBUG: Usando stock del producto: {stock} unidades")
            return stock
        
        # Método antiguo (backup)
        produccion_total = db.session.query(
            db.func.sum(OrdenProduccion.cantidad_producir)
        ).filter(
            OrdenProduccion.receta_id == receta_id,
            OrdenProduccion.estado == 'COMPLETADA'
        ).scalar() or 0
        
        ventas_totales = db.session.query(
            db.func.sum(DetalleVenta.cantidad)
        ).join(Producto).filter(
            Producto.nombre == receta.nombre
        ).scalar() or 0
        
        stock_calculado = max(0, produccion_total - ventas_totales)
        logger.debug(f"🔍 DEBUG: Stock calculado (método antiguo): {stock_calculado}")
        
        return stock_calculado
        
    except Exception as e:
        logger.error(f"❌ Error calculando stock: {e}")
        return 0

def calcular_ventas_hoy(nombre_receta, fecha):
    """Calcular ventas del día actual para una receta"""
    try:
        inicio_dia = datetime.combine(fecha, datetime.min.time())
        fin_dia = datetime.combine(fecha, datetime.max.time())
        
        ventas_hoy = db.session.query(
            db.func.sum(DetalleVenta.cantidad)
        ).join(Producto).join(Venta).filter(
            Producto.nombre == nombre_receta,
            Venta.fecha_hora >= inicio_dia,
            Venta.fecha_hora <= fin_dia
        ).scalar() or 0
        
        return ventas_hoy
        
    except Exception as e:
        logger.info(f"Error calculando ventas hoy: {e}")
        return 0
    
    

# =============================================
# NUEVAS RUTAS PARA PRODUCCIÓN DIARIA MEJORADA
# =============================================

@app.route('/produccion/iniciar_produccion/<int:orden_id>')
@login_required
@modulo_requerido('produccion')
@tenant_required
def iniciar_produccion(orden_id):
    """Iniciar una orden de producción - Cambia estado a EN_PRODUCCION"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        # ✅ AGREGADO: Filtro multicliente
        panaderia_actual = session.get('panaderia_id')
        orden = OrdenProduccion.query.filter_by(id=orden_id, panaderia_id=panaderia_actual).first()
        
        if not orden:
            return jsonify({'error': 'Orden no encontrada'}), 404
        
        # Verificar que la orden esté en estado PENDIENTE
        if orden.estado != 'PENDIENTE':
            return jsonify({'error': 'Solo se pueden iniciar órdenes pendientes'}), 400
        
        # Verificar disponibilidad de ingredientes
        suficiente, faltantes = orden.verificar_ingredientes_disponibles()
        if not suficiente:
            return jsonify({
                'error': 'Ingredientes insuficientes',
                'faltantes': faltantes
            }), 400
        
        # Iniciar producción
        if orden.iniciar_produccion():
            db.session.commit()
            return jsonify({
                'success': True,
                'mensaje': f'Producción de {orden.receta.nombre} iniciada'
            })
        else:
            return jsonify({'error': 'No se pudo iniciar la producción'}), 500
            
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/produccion/confirmar_produccion/<int:orden_id>', methods=['POST'])
@login_required
@modulo_requerido('produccion')
@tenant_required
def confirmar_produccion(orden_id):
    """Confirmar producción completada - Actualiza stock y descuenta ingredientes"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        # ✅ AGREGADO: Filtro multicliente
        panaderia_actual = session.get('panaderia_id')
        orden = OrdenProduccion.query.filter_by(id=orden_id, panaderia_id=panaderia_actual).first()
        
        if not orden:
            return jsonify({'error': 'Orden no encontrada'}), 404
        
        # Verificar que la orden esté en estado EN_PRODUCCION
        if orden.estado != 'EN_PRODUCCION':
            return jsonify({'error': 'Solo se pueden confirmar órdenes en producción'}), 400
        
        # Unidades que realmente salieron (0 es válido: se dañó toda la producción)
        cantidad_real = request.form.get('cantidad_real', type=int)
        if cantidad_real is None or cantidad_real < 0 or cantidad_real > 1000000:
            return jsonify({'error': 'Escribe cuántas unidades salieron (un número entero, desde 0)'}), 400
        
        # Completar producción (esto actualiza stock y descuenta ingredientes automáticamente)
        if orden.completar_produccion(cantidad_real):
            db.session.commit()
            return jsonify({
                'success': True,
                'mensaje': f'Producción de {orden.receta.nombre} completada. Se sumaron {cantidad_real} unidades al stock.'
            })
        else:
            return jsonify({'error': 'No se pudo completar la producción'}), 500
            
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/produccion/partir_torta/<int:producto_id>', methods=['POST'])
@login_required
@modulo_requerido('produccion')
@tenant_required
def partir_torta(producto_id):
    """Parte tortas enteras del stock en porciones para vender"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        # Bloquea la torta mientras se parte: dos personas no pueden partir la misma
        torta = Producto.query.filter_by(
            id=producto_id, panaderia_id=session.get('panaderia_id')
        ).with_for_update().populate_existing().first()
        
        if not torta or not torta.receta or not (torta.receta.molde or torta.porcion_venta):
            return jsonify({'error': 'Este producto no se parte en porciones'}), 404
        
        tortas = request.form.get('tortas', type=int)
        porciones = request.form.get('porciones', type=int)
        precio = request.form.get('precio', type=float)
        
        if not tortas or tortas < 1:
            return jsonify({'error': 'Escribe cuántas tortas vas a partir'}), 400
        if tortas > (torta.stock_actual or 0):
            return jsonify({'error': f'Solo hay {max(torta.stock_actual or 0, 0)} de {torta.nombre} para partir'}), 400
        if not porciones or not 2 <= porciones <= 1000:
            return jsonify({'error': 'Escribe en cuántas porciones partes cada torta (2 o más)'}), 400
        if not precio or not 0 < precio <= 100000000:
            return jsonify({'error': 'Escribe a cómo vendes la porción'}), 400
        
        porcion = torta.partir(tortas, porciones, precio, session['user_id'])
        db.session.commit()
        return jsonify({
            'success': True,
            'mensaje': f'Listo: {tortas * porciones} porciones nuevas. Ahora hay {porcion.stock_actual} porciones '
                       f'y {torta.stock_actual} enteras de {torta.nombre}.'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.exception(f'Error al partir la torta {producto_id}: {e}')
        return jsonify({'error': 'No se pudo partir la torta. No se cambió nada.'}), 500


@app.route('/produccion/deshacer_corte/<int:producto_id>', methods=['POST'])
@login_required
@modulo_requerido('produccion')
@tenant_required
def deshacer_corte(producto_id):
    """Devuelve el último corte de una torta, mientras sus porciones sigan en el stock"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        # Bloquea la torta y sus porciones: nadie las vende mientras se devuelven
        torta = Producto.query.filter_by(
            id=producto_id, panaderia_id=session.get('panaderia_id')
        ).with_for_update().populate_existing().first()
        if not torta or not torta.porcion_venta:
            return jsonify({'error': 'Este producto no tiene cortes'}), 404
        db.session.refresh(torta.porcion_venta, with_for_update=True)
        
        corte = torta.deshacer_corte(session['user_id'])
        if not corte:
            db.session.rollback()
            return jsonify({'error': 'Ese corte ya no se puede deshacer: ya salieron porciones o ya se había deshecho.'}), 400
        db.session.commit()
        return jsonify({
            'success': True,
            'mensaje': f"Corte deshecho. Ahora hay {torta.stock_actual} enteras de {torta.nombre} "
                       f"y {torta.porcion_venta.stock_actual} porciones."
        })
        
    except Exception as e:
        db.session.rollback()
        logger.exception(f'Error al deshacer el corte de {producto_id}: {e}')
        return jsonify({'error': 'No se pudo deshacer el corte. No se cambió nada.'}), 500


@app.route('/produccion/cancelar_orden/<int:orden_id>')
@login_required
@modulo_requerido('produccion')
@tenant_required
def cancelar_orden_produccion(orden_id):
    """Cancelar una orden de producción"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        # ✅ AGREGADO: Filtro multicliente
        panaderia_actual = session.get('panaderia_id')
        orden = OrdenProduccion.query.filter_by(id=orden_id, panaderia_id=panaderia_actual).first()
        
        if not orden:
            return jsonify({'error': 'Orden no encontrada'}), 404
        
        # Solo se pueden cancelar órdenes pendientes o en producción
        if orden.estado not in ['PENDIENTE', 'EN_PRODUCCION']:
            return jsonify({'error': 'No se puede cancelar una orden completada'}), 400
        
        orden.estado = 'CANCELADA'
        db.session.commit()
        
        return jsonify({
            'success': True,
            'mensaje': f'Orden de producción cancelada'
        })
            
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
    

@app.route('/stock_vitrina')
@permisos_requeridos('produccion', 'ver')
@login_required
@tenant_required
def stock_vitrina():
    """Pantalla retirada: el stock completo vive en Producción Diaria ("Ver Stock Completo")"""
    return redirect(url_for('produccion_diaria', ver='stock'))

@app.route('/reporte_produccion_diaria')
@login_required
@modulo_requerido('produccion')
@tenant_required
def reporte_produccion_diaria():
    """Reporte imprimible de producción diaria con filtro de fechas"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 🔍 OBTENER TENANT ACTUAL
    panaderia_id = obtener_panaderia_actual()
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # ✅ NUEVO: Obtener fechas del query string
    fecha_inicio_str = request.args.get('fecha_inicio')
    fecha_fin_str = request.args.get('fecha_fin')
    
    # Si no hay fechas, usar hoy por defecto
    if fecha_inicio_str and fecha_fin_str:
        try:
            fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
            fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
            
            # Validar que inicio <= fin
            if fecha_inicio > fecha_fin:
                fecha_inicio, fecha_fin = fecha_fin, fecha_inicio
        except ValueError:
            fecha_inicio = datetime.now().date()
            fecha_fin = datetime.now().date()
    else:
        fecha_inicio = datetime.now().date()
        fecha_fin = datetime.now().date()
    
    # ✅ Órdenes completadas en el RANGO (CON FILTRO POR TENANT)
    ordenes_rango = OrdenProduccion.query.filter(
        OrdenProduccion.estado == 'COMPLETADA',
        db.func.date(OrdenProduccion.fecha_fin) >= fecha_inicio,
        db.func.date(OrdenProduccion.fecha_fin) <= fecha_fin,
        OrdenProduccion.panaderia_id == panaderia_id
    ).order_by(OrdenProduccion.fecha_fin.desc()).all()
    
    # ✅ Stock actual (CON FILTRO POR TENANT)
    recetas_activas = Receta.query.filter_by(
        panaderia_id=panaderia_id,
        activo=True
    ).all()
    
    # Stock por categoría: cada torta con sus tamaños y, al final, su porción
    familias = {}
    for receta in recetas_activas:
        principal = receta.principal or receta
        familia = familias.setdefault(principal.id, {
            'nombre': principal.nombre, 'categoria': principal.categoria, 'tamanos': []})
        familia['tamanos'].append(receta)
    grupos_stock = {}
    for familia in familias.values():
        familia['tamanos'].sort(key=lambda r: r.molde_libras or math.inf)
        filas = [{'nombre': r.nombre_en_venta, 'stock': calcular_stock_vitrina(r.id)} for r in familia['tamanos']]
        tortas = [r.producto for r in familia['tamanos'] if r.producto and (r.molde or r.producto.porcion)]
        porcion = tortas[0].porcion_venta if tortas else None
        if porcion:
            filas.append({'nombre': porcion.nombre, 'stock': porcion.stock_actual,
                          'porcion': True, 'precio': porcion.precio_venta})
        clave = clave_categoria_receta(familia['categoria'])
        grupo = grupos_stock.setdefault(clave, {
            'clave': clave, 'nombre': nombre_categoria_receta(familia['categoria']), 'familias': []})
        grupo['familias'].append((sin_tildes(familia['nombre']), filas))
    stock_por_categoria = []
    for grupo in sorted(grupos_stock.values(), key=lambda g: (g['clave'] == 'otro', sin_tildes(g['nombre']))):
        stock_por_categoria.append({'nombre': grupo['nombre'],
                                    'filas': [fila for _, filas in sorted(grupo['familias'], key=lambda x: x[0]) for fila in filas]})
    
    # Resumen por producto: cuánto se hizo de cada uno en el período
    resumen = {}
    for orden in ordenes_rango:
        item = resumen.setdefault(orden.receta_id, {
            'nombre': orden.receta.nombre_en_venta if orden.receta else 'Sin receta',
            'unidades': 0, 'ordenes': 0})
        item['unidades'] += orden.unidades_producidas or 0
        item['ordenes'] += 1
    resumen_productos = sorted(resumen.values(), key=lambda x: (-x['unidades'], sin_tildes(x['nombre'])))
    
    # Métricas del rango
    total_producido = sum(orden.unidades_producidas or 0 for orden in ordenes_rango)
    total_recetas = len(resumen)
    
    return render_template("reporte_produccion.html",
                         ordenes_hoy=ordenes_rango,
                         stock_por_categoria=stock_por_categoria,
                         resumen_productos=resumen_productos,
                         total_producido=total_producido,
                         total_recetas=total_recetas,
                         generado=datetime.now(),
                         fecha_inicio=fecha_inicio,
                         fecha_fin=fecha_fin)
    
# =============================================
# ✅ NUEVAS RUTAS PARA PUNTO DE VENTA INTELIGENTE
# =============================================



@app.route('/api/buscar_por_codigo_barras/<codigo>')
@login_required
@modulo_requerido('productos')
@tenant_required
def buscar_por_codigo_barras(codigo):
    """Buscar producto externo por código de barras - MULTI-TENANT"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        from models import ProductoExterno
        
        # ✅ OBTENER TENANT ACTUAL
        panaderia_id = current_user.panaderia_id
        logger.debug(f"🔍 Buscando código {codigo} en tenant {panaderia_id}")
        
        # ✅ FILTRO MULTI-TENANT
        producto = ProductoExterno.query.filter_by(
            codigo_barras=codigo,
            panaderia_id=panaderia_id,
            activo=True
        ).first()
        
        if producto:
            logger.info(f"✅ Producto encontrado: {producto.nombre}")
            return jsonify({
                'success': True,
                'producto': {
                    'id': producto.id,
                    'nombre': producto.nombre,
                    'precio_venta': producto.precio_venta,
                    'stock_actual': producto.stock_actual,
                    'categoria': producto.categoria,
                    'marca': producto.marca
                }
            })
        else:
            logger.error(f"❌ Producto no encontrado para código {codigo} en tenant {panaderia_id}")
            return jsonify({
                'success': False,
                'message': 'Producto no encontrado'
            }), 404
            
    except Exception as e:
        logger.error(f"❌ Error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500
@app.route('/api/verificar_stock/<int:producto_id>')
@login_required
@modulo_requerido('punto_venta')
@tenant_required
def verificar_stock_tiempo_real(producto_id):
    """API para verificar stock en tiempo real durante venta"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    producto = Producto.query.filter_by(id=producto_id, panaderia_id=current_user.panaderia_id).first_or_404()
    cantidad = request.args.get('cantidad', 1, type=int)
    
    # Obtener configuración de producción si existe
    config = None
    if producto.receta:
        config = ConfiguracionProduccion.query.filter_by(receta_id=producto.receta.id, panaderia_id=current_user.panaderia_id).first()
    
    return jsonify({
        'stock_actual': producto.stock_actual,
        'stock_suficiente': producto.stock_actual >= cantidad,
        'alerta_reorden': producto.stock_actual <= (config.stock_minimo if config else 10),
        'produccion_sugerida': (config.stock_objetivo - producto.stock_actual) if config and config.stock_objetivo > producto.stock_actual else 0,
        'mensaje_alerta': f'Stock bajo: {producto.stock_actual} unidades' if producto.stock_actual <= (config.stock_minimo if config else 10) else None
    })

@app.route('/api/productos_sugeridos')
@login_required
@modulo_requerido('punto_venta')
def productos_sugeridos_venta():
    """API para obtener productos sugeridos basados en rotación"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    # Productos con alta rotación y buen stock
    productos_alta_rotacion = []
    
    productos_activos = Producto.query.filter_by(activo=True, panaderia_id=current_user.panaderia_id).all()
    for producto in productos_activos:
        if producto.receta:
            config = ConfiguracionProduccion.query.filter_by(receta_id=producto.receta.id, panaderia_id=current_user.panaderia_id).first()
            if config and producto.stock_actual > 0:
                # Priorizar productos con alta rotación esperada
                if config.rotacion_diaria_esperada >= 5:  # Alta rotación
                    productos_alta_rotacion.append({
                        'id': producto.id,
                        'nombre': producto.nombre,
                        'precio': producto.precio_venta,
                        'stock_actual': producto.stock_actual,
                        'rotacion_esperada': config.rotacion_diaria_esperada
                    })
    
    # Ordenar por rotación esperada (mayor primero)
    productos_alta_rotacion.sort(key=lambda x: x['rotacion_esperada'], reverse=True)
    
    return jsonify(productos_alta_rotacion[:8])  # Top 8 productos

@app.route('/imprimir_factura/<int:factura_id>')
@login_required
@modulo_requerido('punto_venta')
def imprimir_factura(factura_id):
    """Generar vista imprimible - Versión mejorada que detecta tipo de documento"""
    try:
        venta = Venta.query.filter_by(id=factura_id, panaderia_id=current_user.panaderia_id).first_or_404()
        detalles = DetalleVenta.query.filter_by(venta_id=factura_id, panaderia_id=current_user.panaderia_id).all()
        config = obtener_configuracion_sistema()
        
        # 🆕 DETECTAR TIPO DE DOCUMENTO Y USAR TEMPLATE APROPIADO
        if venta.tipo_documento == 'ELECTRONICA':
            # Usar template de factura electrónica
            return render_template('factura_electronica.html',
                                venta=venta,
                                detalles=detalles,
                                config=config,
                                config_moneda=obtener_configuracion_moneda(),
                                ahora=datetime.now())
        else:
            
            # ✅ Obtener configuración de moneda
            config_moneda = obtener_configuracion_moneda()
            return render_template('recibo_pos.html',
                                venta=venta,
                                detalles=detalles,
                                config=config,
                                config_moneda=config_moneda,
                                ahora=datetime.now())
        
    except Exception as e:
        flash(f'❌ Error generando documento: {str(e)}', 'error')
        return redirect(request.referrer or url_for('ventas'))
    
# En app.py - NUEVAS RUTAS PARA PRODUCTOS EXTERNOS

@app.route('/agregar_producto_externo', methods=['POST'])
@login_required
@modulo_requerido('productos')
@tenant_required  # ← DECORADOR AGREGADO
def agregar_producto_externo():
    """Agregar nuevo producto externo al inventario"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'No autorizado'}), 401
    
    try:
        # Obtener datos del formulario
        codigo_barras = request.form.get('codigo_barras', '').strip()
        nombre = request.form.get('nombre', '').strip()
        descripcion = request.form.get('descripcion', '').strip()
        categoria = request.form.get('categoria', '').strip()
        marca = request.form.get('marca', '').strip()
        proveedor_id = request.form.get('proveedor_id')
        stock_actual = request.form.get('stock_actual', 0)
        stock_minimo = request.form.get('stock_minimo', 0)
        precio_compra = request.form.get('precio_compra', 0)
        precio_venta = request.form.get('precio_venta', 0)
        
        # Validaciones básicas
        if not nombre:
            return jsonify({'success': False, 'message': '❌ El nombre del producto es requerido'})
        
        if not proveedor_id:
            return jsonify({'success': False, 'message': '❌ Debe seleccionar un proveedor'})
        
        # Verificar si el código de barras ya existe EN ESTA PANADERÍA
        if codigo_barras:
            producto_existente = ProductoExterno.query.filter_by(
                codigo_barras=codigo_barras, 
                panaderia_id=current_user.panaderia_id  # ← CORREGIDO: Filtro por tenant
            ).first()
            if producto_existente:
                return jsonify({'success': False, 'message': '❌ Ya existe un producto con ese código de barras'})
        
        # Si no se proporciona código, generar uno único
        import uuid
        if not codigo_barras:
            codigo_barras = str(uuid.uuid4().int)[:13]  # Código único de 13 dígitos
        
        # Convertir tipos de datos
        stock_actual = int(stock_actual) if stock_actual else 0
        stock_minimo = int(stock_minimo) if stock_minimo else 0
        precio_compra = float(precio_compra) if precio_compra else 0.0
        precio_venta = float(precio_venta) if precio_venta else 0.0
        
        # Validar precios
        if precio_venta <= precio_compra:
            return jsonify({'success': False, 'message': '❌ El precio de venta debe ser mayor al precio de compra'})
        
        # Crear nuevo producto
        nuevo_producto = ProductoExterno(
            codigo_barras=codigo_barras,
            nombre=nombre,
            descripcion=descripcion,
            categoria=categoria,
            marca=marca,
            proveedor_id=proveedor_id,
            stock_actual=stock_actual,
            stock_minimo=stock_minimo,
            precio_compra=precio_compra,
            precio_venta=precio_venta,
            panaderia_id=current_user.panaderia_id,  # ← CORREGIDO: current_user.panaderia_id
            activo=True
        )
        
        # Guardar en la base de datos
        db.session.add(nuevo_producto)
        db.session.commit()
        
        return jsonify({'success': True, 'message': f'✅ Producto "{nombre}" agregado exitosamente'})
        
    except ValueError as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': '❌ Error en los datos numéricos. Verifique los valores ingresados'})
    except Exception as e:
        db.session.rollback()
        logger.info(f"Error: {e}")
        return jsonify({'success': False, 'message': '❌ Error al agregar el producto. Intente nuevamente'})
    

@app.route('/actualizar_stock_externo/<int:producto_id>', methods=['POST'])
@login_required
@modulo_requerido('productos')
def actualizar_stock_externo(producto_id):
    """Actualizar stock de producto externo (compras)"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    producto = Producto.query.filter_by(id=producto_id, panaderia_id=current_user.panaderia_id).first_or_404()
    
    try:
        cantidad = int(request.form['cantidad'])
        costo_compra = float(request.form.get('costo_compra', producto.costo_compra))
        
        # Actualizar stock y costo promedio
        producto.stock_actual += cantidad
        if costo_compra > 0:
            producto.costo_compra = costo_compra
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'nuevo_stock': producto.stock_actual,
            'utilidad_unitaria': producto.utilidad_unitaria,
            'margen_utilidad': round(producto.margen_utilidad, 1)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
@app.route('/reporte_inventario_externo')
@login_required
@modulo_requerido('productos')
@tenant_required
def reporte_inventario_externo():
    """Reporte completo de inventario de productos externos"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 👇 OBTENER EL TENANT ACTUAL (LA FUNCIÓN YA ESTÁ EN app.py)
    panaderia_id = obtener_panaderia_actual()
    
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # 👇 FILTRAR POR TENANT
    productos = ProductoExterno.query.filter_by(
        panaderia_id=panaderia_id,
        activo=True
    ).all()
    
    # Cálculos automáticos
    total_valor_inventario = 0
    productos_stock_bajo = []
    
    for producto in productos:
        # Valor del inventario
        producto.valor_inventario = producto.stock_actual * producto.precio_compra
        total_valor_inventario += producto.valor_inventario
        
        # Utilidad unitaria y margen
        producto.utilidad_unitaria = producto.precio_venta - producto.precio_compra
        producto.margen_ganancia = (producto.utilidad_unitaria / producto.precio_compra * 100) if producto.precio_compra > 0 else 0
        
        # Alertas de stock bajo
        if producto.stock_actual <= producto.stock_minimo:
            productos_stock_bajo.append(producto)
    
    # Obtener proveedores para el tenant actual
    proveedores = Proveedor.query.filter_by(panaderia_id=panaderia_id).all()
    
    return render_template('reporte_inventario_externo.html',
                         productos=productos,
                         total_valor_inventario=total_valor_inventario,
                         productos_stock_bajo=productos_stock_bajo,
                         proveedores=proveedores)

# =========================================================================
# SECCION: EXPORTS PDF - PRODUCTOS EXTERNOS
# =========================================================================

@app.route('/exportar_inventario_externo')
@login_required
@modulo_requerido('productos')
def exportar_inventario_externo():
    """Exportar inventario a PDF"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    productos = ProductoExterno.query.filter_by(activo=True, panaderia_id=current_user.panaderia_id).all()
    
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from io import BytesIO
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    
    # Estilos
    styles = getSampleStyleSheet()
    
    # Título
    title = Paragraph(_("Reporte de Inventario Externo"), styles['Title'])
    elements.append(title)
    elements.append(Paragraph("<br/>", styles['Normal']))
    
    # Preparar datos de la tabla
    data = [[_('Producto'), _('Categoría'), _('Stock'), _('Stock Mín'), _('Precio Compra'), 
             _('Precio Venta'), _('Utilidad'), _('Margen %'), _('Valor Inv.')]]
    
    for producto in productos:
        utilidad = producto.precio_venta - producto.precio_compra
        margen = (utilidad / producto.precio_compra * 100) if producto.precio_compra > 0 else 0
        valor_inventario = producto.stock_actual * producto.precio_compra
        
        data.append([
            producto.nombre,
            producto.categoria,
            str(producto.stock_actual),
            str(producto.stock_minimo),
            f"${producto.precio_compra:,.0f}",
            f"${producto.precio_venta:,.0f}",
            f"${utilidad:,.0f}",
            f"{margen:.1f}%",
            f"${valor_inventario:,.0f}"
        ])
    
    # Crear tabla
    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    
    elements.append(table)
    
    # Generar PDF
    doc.build(elements)
    buffer.seek(0)
    
    return Response(
        buffer.getvalue(),
        mimetype="application/pdf",
        headers={"Content-disposition": "attachment; filename=inventario_externo.pdf"}
    )
    
    
@app.route('/reporte_ventas_externas')
@licencia_premium_requerida()
@login_required
@modulo_requerido('reportes')
@tenant_required
def reporte_ventas_externas():
    """Reporte de ventas y rentabilidad de productos externos"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 👇 OBTENER EL TENANT ACTUAL
    panaderia_id = obtener_panaderia_actual()
    
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # Parámetros de fecha (opcionales)
    fecha_inicio = request.args.get('fecha_inicio')
    fecha_fin = request.args.get('fecha_fin')
    
    # 👇 CONSULTA BASE CON FILTRO POR TENANT
    query = DetalleVenta.query.join(ProductoExterno).join(Venta).filter(
        DetalleVenta.producto_externo_id.isnot(None),
        Venta.panaderia_id == panaderia_id  # ✅ FILTRO POR TENANT
    )
    
    # Filtrar por fechas si se proporcionan
    if fecha_inicio and fecha_fin:
        try:
            fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d')
            fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d')
            query = query.filter(
                Venta.fecha_hora.between(fecha_inicio, fecha_fin)
            )
        except ValueError:
            pass
    
    detalles_venta = query.all()
    
    # Procesar datos para el reporte
    ventas_por_producto = {}
    total_ventas = 0
    total_utilidad = 0
    
    for detalle in detalles_venta:
        producto = detalle.producto_externo
        if producto.id not in ventas_por_producto:
            ventas_por_producto[producto.id] = {
                'producto': producto,
                'cantidad_vendida': 0,
                'ingresos_totales': 0,
                'utilidad_total': 0
            }
        
        ventas_por_producto[producto.id]['cantidad_vendida'] += detalle.cantidad
        ventas_por_producto[producto.id]['ingresos_totales'] += detalle.cantidad * detalle.precio_unitario
        utilidad_producto = detalle.cantidad * (producto.precio_venta - producto.precio_compra)
        ventas_por_producto[producto.id]['utilidad_total'] += utilidad_producto
        
        total_ventas += detalle.cantidad * detalle.precio_unitario
        total_utilidad += utilidad_producto
    
    # Ordenar por cantidad vendida (más vendidos primero)
    productos_ordenados = sorted(
        ventas_por_producto.values(), 
        key=lambda x: x['cantidad_vendida'], 
        reverse=True
    )
    
    return render_template('reporte_ventas_externas.html',
                         productos_ventas=productos_ordenados,
                         total_ventas=total_ventas,
                         total_utilidad=total_utilidad,
                         fecha_inicio=fecha_inicio,
                         fecha_fin=fecha_fin)

@app.route('/exportar_ventas_externas')
@login_required
@modulo_requerido('reportes')
def exportar_ventas_externas():
    """Exportar reporte de ventas a PDF"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 👇 OBTENER EL TENANT ACTUAL
    panaderia_id = obtener_panaderia_actual()
    
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # 👇 CONSULTA CON FILTRO POR TENANT
    detalles_venta = DetalleVenta.query.join(ProductoExterno).join(Venta).filter(
        DetalleVenta.producto_externo_id.isnot(None),
        Venta.panaderia_id == panaderia_id  # ✅ FILTRO POR TENANT
    ).all()
    
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from io import BytesIO
    from flask import Response
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    
    # Estilos
    styles = getSampleStyleSheet()
    
        # Título
    title = Paragraph(_("Reporte de Ventas Externas"), styles['Title'])
    elements.append(title)
    elements.append(Paragraph("<br/>", styles['Normal']))
    
    
    
    # Procesar datos
    ventas_por_producto = {}
    
    for detalle in detalles_venta:
        producto = detalle.producto_externo
        if producto.id not in ventas_por_producto:
            ventas_por_producto[producto.id] = {
                'producto': producto,
                'cantidad': 0,
                'ingresos': 0,
                'costo': 0
            }
        
        ventas_por_producto[producto.id]['cantidad'] += detalle.cantidad
        ventas_por_producto[producto.id]['ingresos'] += detalle.cantidad * detalle.precio_unitario
        ventas_por_producto[producto.id]['costo'] += detalle.cantidad * producto.precio_compra
    
    # Preparar datos de la tabla
    table_data = [[_('Producto'), _('Categoría'), _('Unidades'), _('Ingresos'), _('Costo'), _('Utilidad'), _('Margen %')]]
    
    for venta_data in ventas_por_producto.values():
        utilidad = venta_data['ingresos'] - venta_data['costo']
        margen = (utilidad / venta_data['ingresos'] * 100) if venta_data['ingresos'] > 0 else 0
        
        table_data.append([
            venta_data['producto'].nombre,
            venta_data['producto'].categoria,
            str(venta_data['cantidad']),
            f"${venta_data['ingresos']:,.0f}",
            f"${venta_data['costo']:,.0f}",
            f"${utilidad:,.0f}",
            f"{margen:.1f}%"
        ])
    
    # Crear tabla
    table = Table(table_data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    
    elements.append(table)
    
    # Generar PDF
    doc.build(elements)
    buffer.seek(0)
    
    return Response(
        buffer.getvalue(),
        mimetype="application/pdf",
        headers={"Content-disposition": "attachment; filename=ventas_externas.pdf"}
    )
    
@app.route('/dashboard_externos')
@login_required
@modulo_requerido('productos')
@tenant_required
def dashboard_externos():
    """Dashboard ejecutivo de productos externos"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 👇 OBTENER EL TENANT ACTUAL
    panaderia_id = obtener_panaderia_actual()
    
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # 👇 FILTRAR POR TENANT
    total_productos = ProductoExterno.query.filter_by(
        panaderia_id=panaderia_id,
        activo=True
    ).count()
    
    productos_stock_bajo = ProductoExterno.query.filter(
        ProductoExterno.panaderia_id == panaderia_id,
        ProductoExterno.stock_actual <= ProductoExterno.stock_minimo,
        ProductoExterno.activo == True
    ).count()
    
    # Valor total del inventario
    productos = ProductoExterno.query.filter_by(
        panaderia_id=panaderia_id,
        activo=True
    ).all()
    valor_inventario = sum(p.stock_actual * p.precio_compra for p in productos)
    
    # Ventas del último mes
    un_mes_atras = datetime.now() - timedelta(days=30)

    ventas_recientes = DetalleVenta.query.join(ProductoExterno).join(Venta).filter(
        DetalleVenta.producto_externo_id.isnot(None),
        Venta.panaderia_id == panaderia_id,  # ✅ FILTRO POR TENANT
        Venta.fecha_hora >= un_mes_atras
    ).all()

    ingresos_ultimo_mes = sum(d.cantidad * d.precio_unitario for d in ventas_recientes)
    utilidad_ultimo_mes = sum(d.cantidad * (d.producto_externo.precio_venta - d.producto_externo.precio_compra) for d in ventas_recientes)

    margen_promedio = (utilidad_ultimo_mes / ingresos_ultimo_mes * 100) if ingresos_ultimo_mes > 0 else 0

    # 👇 PRODUCTOS MÁS VENDIDOS CON FILTRO POR TENANT
    top_productos = db.session.query(
        ProductoExterno,
        db.func.sum(DetalleVenta.cantidad).label('total_vendido')
    ).join(DetalleVenta).join(Venta).filter(
        DetalleVenta.producto_externo_id.isnot(None),
        Venta.panaderia_id == panaderia_id,  # ✅ FILTRO POR TENANT
        Venta.fecha_hora >= un_mes_atras
    ).group_by(ProductoExterno.id).order_by(
        db.desc('total_vendido')
    ).limit(5).all()
    
    return render_template('dashboard_externos.html',
                         total_productos=total_productos,
                         productos_stock_bajo=productos_stock_bajo,
                         valor_inventario=valor_inventario,
                         ingresos_ultimo_mes=ingresos_ultimo_mes,
                         utilidad_ultimo_mes=utilidad_ultimo_mes,
                         top_productos=top_productos,
                         margen_promedio=margen_promedio)

    
# =============================================
# 🆕 FILTRO DE MONEDA MULTI-PAÍS
# =============================================
@app.template_filter('categoria_receta')
def nombre_categoria_receta(categoria):
    """Nombre para mostrar: "pan" y "Panadería" se ven igual (Panadería)"""
    if not categoria:
        return 'Sin categoría'
    return CATEGORIAS_RECETA.get(clave_categoria_receta(categoria), categoria.strip().capitalize())


@app.template_filter('currency')
def format_currency(value, config_moneda=None):
    """
    Formatear valor como moneda según la configuración del tenant.
    Soporta: COP, MXN, USD, EUR, ARS, CLP, BRL, PEN, ANG
    """
    if value is None:
        return "$0"
    
    try:
        # Si no se pasa config, obtenerla del contexto actual
        if config_moneda is None:
            try:
                config = obtener_configuracion_sistema()
                moneda_code = config.moneda if config.moneda else 'COP'
                usa_centavos = config.usa_centavos if config.usa_centavos is not None else False
                simbolo = config.simbolo_moneda if config.simbolo_moneda else '$'
            except Exception:
                moneda_code = 'COP'
                usa_centavos = False
                simbolo = '$'
        else:
            moneda_code = config_moneda.get('moneda', 'COP')
            usa_centavos = config_moneda.get('usa_centavos', False)
            simbolo = config_moneda.get('simbolo', '$')
        
        # ✅ Determinar decimales según configuración
        if usa_centavos:
            decimales = 2
        else:
            decimales = 0
        
        # ✅ Formatear número
        formato = f"{value:,.{decimales}f}"
        
        # ✅ Ajustar separadores según el país
        if moneda_code in ['COP', 'CLP', 'ARS', 'MXN', 'BRL', 'EUR', 'PEN']:
            # Formato europeo/latinoamericano: 1.234,56
            partes = formato.split('.')
            if len(partes) > 1:
                entero = partes[0].replace(',', '.')
                decimal = partes[1]
                formato = f"{entero},{decimal}"
            else:
                formato = formato.replace(',', '.')
        # USD y ANG usan formato inglés: 1,234.56
        
        return f"{simbolo}{formato}"
    except (ValueError, TypeError) as e:
        logger.warning(f"⚠️ Error formateando moneda: {e}")
        return f"${value}"

# Filtro para formatear números con 2 decimales
@app.template_filter('round')
def round_filter(value, decimals=2):
    """Formatear número con decimales específicos"""
    try:
        return round(value, decimals)
    except (ValueError, TypeError):
        return value
    
# 🆕 Filtro dinámico de decimales según moneda
@app.template_filter('decimales')
def decimales_filter(value):
    """Retorna el número de decimales según la configuración del tenant"""
    try:
        config = obtener_configuracion_sistema()
        if config.usa_centavos:
            return 2
        return 0
    except Exception:
        return 0
   
# =============================================
# RUTA DE DIAGNÓSTICO PARA PRODUCTOS - AGREGAR ESTO
# =============================================
@app.route('/debug_api_productos')
@login_required
@modulo_requerido('sistema')
def debug_api_productos():
    """Diagnóstico de la API de productos"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        # Contar productos totales
        total_productos = Producto.query.count()
        
        # Productos activos
        productos_activos = Producto.query.filter_by(activo=True, panaderia_id=current_user.panaderia_id).all()
        
        # Productos con stock
        productos_con_stock = Producto.query.filter(Producto.stock_actual > 0, Producto.panaderia_id == current_user.panaderia_id).all()
        
        # Lista completa de productos
        todos_productos = Producto.query.filter_by(panaderia_id=current_user.panaderia_id).all()
        
        productos_data = []
        for producto in todos_productos:
            # Obtener nombre de categoría de forma segura
            categoria_nombre = "Sin categoría"
            if producto.categoria_id:
                categoria = Categoria.query.filter_by(id=producto.categoria_id, panaderia_id=current_user.panaderia_id).first()
                if categoria:
                    categoria_nombre = categoria.nombre
            
            productos_data.append({
                'id': producto.id,
                'nombre': producto.nombre,
                'activo': producto.activo,
                'stock_actual': producto.stock_actual,
                'precio_venta': producto.precio_venta,
                'tipo_producto': producto.tipo_producto,
                'categoria_id': producto.categoria_id,
                'categoria_nombre': categoria_nombre,
                'tiene_receta': producto.receta_id is not None
            })
        
        return jsonify({
            'estado': 'OK',
            'total_productos': total_productos,
            'productos_activos': len(productos_activos),
            'productos_con_stock': len(productos_con_stock),
            'productos': productos_data
        })
        
    except Exception as e:
        return jsonify({
            'estado': 'ERROR',
            'error': str(e)
        }), 500

# =============================================
# RUTA DE EMERGENCIA - CREAR PRODUCTOS DE PRUEBA
# =============================================
@app.route('/crear_productos_prueba')
@login_required
@modulo_requerido('sistema')
def crear_productos_prueba():
    """Crear productos de prueba si no existen"""
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 401
    
    try:
        # Verificar si ya existen productos
        if Producto.query.count() > 0:
            return jsonify({'mensaje': 'Ya existen productos en la base de datos'})
        
        # Obtener o crear categorías
        categoria_pan = Categoria.query.filter_by(nombre="Panadería", panaderia_id=current_user.panaderia_id).first()
        if not categoria_pan:
            categoria_pan = Categoria(nombre="Panadería", panaderia_id=current_user.panaderia_id)
            db.session.add(categoria_pan)
            db.session.flush()
        
        categoria_bebida = Categoria.query.filter_by(nombre="Bebidas", panaderia_id=current_user.panaderia_id).first()
        if not categoria_bebida:
            categoria_bebida = Categoria(nombre="Bebidas", panaderia_id=current_user.panaderia_id)
            db.session.add(categoria_bebida)
            db.session.flush()
        
        # Crear productos de prueba
        panaderia_id = current_user.panaderia_id  # ✅ FIX DT-20: multi-tenant
        productos_prueba = [
            Producto(
                panaderia_id=panaderia_id,
                nombre="Pan Mantequilla",
                categoria_id=categoria_pan.id,
                precio_venta=3000,
                stock_actual=15,
                activo=True,
                tipo_producto='produccion'
            ),
            Producto(
                panaderia_id=panaderia_id,
                nombre="Pan Integral", 
                categoria_id=categoria_pan.id,
                precio_venta=4000,
                stock_actual=10,
                activo=True,
                tipo_producto='produccion'
            ),
            Producto(
                panaderia_id=panaderia_id,
                nombre="Café Americano",
                categoria_id=categoria_bebida.id,
                precio_venta=2000,
                stock_actual=20,
                activo=True,
                tipo_producto='externo',
                costo_compra=800
            ),
            Producto(
                panaderia_id=panaderia_id,
                nombre="Jugo de Naranja",
                categoria_id=categoria_bebida.id, 
                precio_venta=4000,
                stock_actual=12,
                activo=True,
                tipo_producto='externo',
                costo_compra=1500
            )
        ]
        
        for producto in productos_prueba:
            db.session.add(producto)
        
        db.session.commit()
        
        return jsonify({
            'mensaje': '✅ Productos de prueba creados exitosamente',
            'productos_creados': len(productos_prueba)
        })
        

    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
    





@app.route('/reporte/cierre_caja')
@login_required
@permisos_requeridos('reportes', 'ver_cierre')
@tenant_required
def reporte_cierre_caja():
    """Reporte de cierre de caja con análisis automático - VERSIÓN CON ANÁLISIS POR PRODUCTO"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 🆕 USAR 1 FECHA SOLAMENTE + FECHAS DE COMPARACIÓN
    fecha_str = request.args.get('fecha', datetime.now().date().isoformat())
    
    try:
        # 🆕 CONVERTIR FECHA ÚNICA
        fecha_consultada = datetime.strptime(fecha_str, '%Y-%m-%d').date()
        hoy = datetime.now().date()
        ayer = hoy - timedelta(days=1)
        
        inicio_dia = datetime.combine(fecha_consultada, datetime.min.time())
        fin_dia = datetime.combine(fecha_consultada, datetime.max.time())
        
        # 🆕 OBTENER panaderia_id DEL USUARIO ACTUAL
        usuario_actual = db.session.get(Usuario, session["user_id"])
        panaderia_id = usuario_actual.panaderia_id
        
        # 🆕 CONSULTAS CON FILTRO MULTICLIENTE (Solo COMPLETADAS)
        ventas_dia = Venta.query.filter(
            db.func.date(Venta.fecha_hora) == fecha_consultada,
            Venta.panaderia_id == panaderia_id,
            Venta.estado == 'COMPLETADA'  # 🆕 Excluir anuladas
        ).all()
        
        # 🎁 SEPARAR VENTAS NORMALES VS DONACIONES
        ventas_normales = [v for v in ventas_dia if not v.es_donacion]
        donaciones = [v for v in ventas_dia if v.es_donacion]
        
        # 📊 CALCULAR MÉTRICAS SEPARADAS
        total_ventas_normales = sum(venta.total for venta in ventas_normales)
        total_transacciones = len(ventas_dia)
        
        
        
        # Calcular métricas por método de pago (SOLO VENTAS NORMALES)
        ventas_por_metodo = {}
        for venta in ventas_normales:
            metodo = venta.metodo_pago
            # ✅ CONVERTIR 'tarjeta' a 'transferencia' (unificar métodos)
            if metodo == 'tarjeta':
                metodo = 'transferencia'
            
            if metodo not in ventas_por_metodo:
                ventas_por_metodo[metodo] = 0
            ventas_por_metodo[metodo] += venta.total
        
                
        # 🆕 OBTENER COMPARATIVA CON DÍA ANTERIOR
        dia_anterior = fecha_consultada - timedelta(days=1)
        ventas_dia_anterior = Venta.query.filter(
            db.func.date(Venta.fecha_hora) == dia_anterior,
            Venta.panaderia_id == panaderia_id,  # 🎯 FILTRO MULTICLIENTE
            Venta.estado == 'COMPLETADA'         # ✅ excluye anuladas
        ).all()
        
        ventas_dia_anterior_normales = [v for v in ventas_dia_anterior if not v.es_donacion]
        total_dia_anterior = sum(venta.total for venta in ventas_dia_anterior_normales)
        
        # Calcular tendencia
        if total_dia_anterior > 0:
            tendencia = ((total_ventas_normales - total_dia_anterior) / total_dia_anterior) * 100
        else:
            tendencia = 100 if total_ventas_normales > 0 else 0
        
        
        # 🆕 PRODUCTOS MÁS VENDIDOS (INCLUYENDO DONACIONES)
        detalles_dia = DetalleVenta.query.join(Venta).filter(
            Venta.fecha_hora >= inicio_dia,
            Venta.fecha_hora <= fin_dia,
            Venta.panaderia_id == panaderia_id,
            Venta.estado == 'COMPLETADA'  # 🆕 Excluir anuladas
        ).all()
        
        
        productos_vendidos = {}
        for detalle in detalles_dia:
            if detalle.producto:
                nombre = detalle.producto.nombre
            elif detalle.producto_externo:
                nombre = detalle.producto_externo.nombre
            else:
                continue
                
            if nombre not in productos_vendidos:
                productos_vendidos[nombre] = 0
            productos_vendidos[nombre] += detalle.cantidad
        
        productos_top = sorted(productos_vendidos.items(), key=lambda x: x[1], reverse=True)[:5]
        
        # 🎯 --- INICIO: MÉTRICAS FINANCIERAS CON COSTOS REALES ---
                
        # 🎯 1. CALCULAR COSTOS E INGRESOS CON FUENTES REALES
        costo_total_inventario = 0
        ingresos_totales = 0
        total_productos_vendidos = 0

        # 🆕 VARIABLES PARA ANÁLISIS POR PRODUCTO
        ingresos_por_producto = {}
        costos_por_producto = {}
        utilidades_por_producto = {}

        # 🆕 NUEVAS VARIABLES PARA PRODUCTOS SEPARADOS
        productos_vendidos_lista = []
        productos_donados_detalle = []

        # 🆕 CONTADORES CORREGIDOS PARA DONACIONES
        total_unidades_donadas = 0
        total_productos_donados_unicos = 0

        for detalle in detalles_dia:
            # 🎯 OBTENER PRECIO DE COSTO CON FUENTES REALES
            precio_costo = 0
            fuente_costo = "No identificada"
            
            if detalle.producto:
                # 📦 PRODUCTO DE PANADERÍA CON RECETA
                producto = detalle.producto
                if producto.receta and hasattr(producto.receta, 'costo_unitario') and producto.receta.costo_unitario:
                    # 🎯 USAR COSTO UNITARIO REAL DE LA RECETA
                    precio_costo = producto.receta.costo_unitario
                    fuente_costo = "receta.costo_unitario (real)"
                    
                elif hasattr(producto, 'costo_compra') and producto.costo_compra:
                    precio_costo = producto.costo_compra
                    fuente_costo = "producto.costo_compra"
                else:
                    # Estimación de reserva
                    precio_costo = detalle.precio_unitario * 0.4
                    fuente_costo = "estimación (40%)"
                    
            elif detalle.producto_externo:
                # 🥤 PRODUCTO EXTERNO
                producto = detalle.producto_externo
                precio_costo = producto.precio_compra if hasattr(producto, 'precio_compra') else 0
                fuente_costo = "producto_externo.precio_compra"
            
            # 🎯 CALCULAR COSTO TOTAL Y INGRESOS
            costo_detalle = precio_costo * detalle.cantidad
            ingreso_detalle = detalle.precio_unitario * detalle.cantidad
            
            costo_total_inventario += costo_detalle
            ingresos_totales += ingreso_detalle
            total_productos_vendidos += detalle.cantidad
            
            # 🆕 ACUMULAR POR PRODUCTO PARA ANÁLISIS DETALLADO
            if detalle.producto:
                nombre_producto = detalle.producto.nombre
            else:
                nombre_producto = detalle.producto_externo.nombre
            
            if nombre_producto not in ingresos_por_producto:
                ingresos_por_producto[nombre_producto] = 0
                costos_por_producto[nombre_producto] = 0
                utilidades_por_producto[nombre_producto] = 0
            
            ingresos_por_producto[nombre_producto] += ingreso_detalle
            costos_por_producto[nombre_producto] += costo_detalle
            utilidades_por_producto[nombre_producto] += (ingreso_detalle - costo_detalle)
            
            # 🆕 SEPARAR PRODUCTOS VENDIDOS VS DONADOS
            es_donacion = detalle.venta.es_donacion if detalle.venta else False
            
            if not es_donacion:
                # PRODUCTO VENDIDO (GENERA INGRESOS REALES)
                productos_vendidos_lista.append({
                    'nombre': nombre_producto,
                    'cantidad': detalle.cantidad,
                    'ingresos': ingreso_detalle,
                    'costo': costo_detalle,
                    'utilidad': ingreso_detalle - costo_detalle,
                    'margen': ((ingreso_detalle - costo_detalle) / ingreso_detalle * 100) if ingreso_detalle > 0 else 0
                })
            else:
                # PRODUCTO DONADO (NO GENERA INGRESOS REALES)
                productos_donados_detalle.append({
                    'nombre': nombre_producto,
                    'cantidad': detalle.cantidad,
                    'valor_mercado': ingreso_detalle,  # Valor que habría generado
                    'costo_real': costo_detalle  # Costo real de producción
                })
                # 🆕 CONTAR UNIDADES DONADAS
                total_unidades_donadas += detalle.cantidad
                          

        # 🎯 2. CALCULAR MARGEN PROMEDIO CON COSTOS REALES (SOLO VENTAS NORMALES)
        ingresos_ventas_normales = sum(item['ingresos'] for item in productos_vendidos_lista)
        costos_ventas_normales = sum(item['costo'] for item in productos_vendidos_lista)
        
        if ingresos_ventas_normales > 0:
            margen_promedio = ((ingresos_ventas_normales - costos_ventas_normales) / ingresos_ventas_normales) * 100
        else:
            margen_promedio = 0

        # 🎯 3. CALCULAR UTILIDAD NETA REAL (SOLO VENTAS NORMALES)
        utilidad_neta = ingresos_ventas_normales - costos_ventas_normales

        # 🎯 4. CALCULAR TICKET PROMEDIO
        transacciones_normales = len(ventas_normales)
        if transacciones_normales > 0:
            ticket_promedio = total_ventas_normales / transacciones_normales
        else:
            ticket_promedio = 0

        # 🎯 5. CALCULAR PRODUCTOS POR VENTA
        if transacciones_normales > 0:
            productos_por_venta = total_productos_vendidos / transacciones_normales
        else:
            productos_por_venta = 0

        
        
        # 🆕 AGRUPAR PRODUCTOS VENDIDOS POR NOMBRE
        productos_vendidos_agrupados = {}
        for producto in productos_vendidos_lista:
            nombre = producto['nombre']
            if nombre not in productos_vendidos_agrupados:
                productos_vendidos_agrupados[nombre] = {
                    'nombre': nombre,
                    'cantidad': 0,
                    'ingresos': 0,
                    'costo': 0,
                    'utilidad': 0
                }
            
            productos_vendidos_agrupados[nombre]['cantidad'] += producto['cantidad']
            productos_vendidos_agrupados[nombre]['ingresos'] += producto['ingresos']
            productos_vendidos_agrupados[nombre]['costo'] += producto['costo']
            productos_vendidos_agrupados[nombre]['utilidad'] += producto['utilidad']
        
        # CALCULAR MARGEN PARA CADA PRODUCTO AGRUPADO
        for producto in productos_vendidos_agrupados.values():
            if producto['ingresos'] > 0:
                producto['margen'] = (producto['utilidad'] / producto['ingresos']) * 100
            else:
                producto['margen'] = 0
        
        productos_vendidos_final = list(productos_vendidos_agrupados.values())
        
        # 🆕 AGRUPAR PRODUCTOS DONADOS POR NOMBRE
        productos_donados_agrupados = {}
        for producto in productos_donados_detalle:
            nombre = producto['nombre']
            if nombre not in productos_donados_agrupados:
                productos_donados_agrupados[nombre] = {
                    'nombre': nombre,
                    'cantidad': 0,
                    'valor_mercado': 0,
                    'costo_real': 0
                }
            
            productos_donados_agrupados[nombre]['cantidad'] += producto['cantidad']
            productos_donados_agrupados[nombre]['valor_mercado'] += producto['valor_mercado']
            productos_donados_agrupados[nombre]['costo_real'] += producto['costo_real']
        
        productos_donados_final = list(productos_donados_agrupados.values())
        
        # 🆕 CALCULAR TOTALES CORREGIDOS PARA DONACIONES
        total_productos_donados_unicos = len(productos_donados_final)
        total_unidades_donadas = sum(item['cantidad'] for item in productos_donados_final)
        valor_total_donaciones = sum(item['valor_mercado'] for item in productos_donados_final)
        
                
        # 🎁 DATOS DE DONACIONES CORREGIDOS
        total_donaciones = len(donaciones)  # Número de transacciones de donación
        productos_donados = total_unidades_donadas  # Número total de unidades donadas
        
               
        # 🆕 PREPARAR VENTAS DETALLADAS PARA TABLA
        ventas_detalladas = []
        for venta in ventas_dia:
            cantidad_productos = sum(detalle.cantidad for detalle in venta.detalles)
            ventas_detalladas.append({
                'id': venta.id,
                'fecha_hora': venta.fecha_hora,
                'metodo_pago': venta.metodo_pago,
                'total': venta.total,
                'es_donacion': venta.es_donacion,
                'cantidad_productos': cantidad_productos
            })
               
        # ✅ INYECCIÓN: Calcular bajas del turno (informativo, no afecta caja)
        try:
            from models import BajaInventario
            total_bajas_turno = db.session.query(func.sum(BajaInventario.costo_total)).filter(
                BajaInventario.panaderia_id == panaderia_id,
                func.date(BajaInventario.fecha_baja) == fecha_consultada,
            ).scalar() or 0.0
        except Exception as e_bajas:
            print(f"Error calculando bajas del turno: {e_bajas}")
            total_bajas_turno = 0.0

        # 🆕 ENVIAR DATOS COMPLETOS AL TEMPLATE
        
        return render_template('cierre_caja.html',
                            fecha=fecha_consultada,
                            hoy=hoy,
                            ayer=ayer,
                            es_hoy=(fecha_consultada == hoy),
                            total_ventas=total_ventas_normales,
                            ventas_por_metodo=ventas_por_metodo,
                            tendencia=tendencia,
                            total_dia_anterior=total_dia_anterior,
                            productos_top=productos_top,
                            total_transacciones=total_transacciones,
                            total_donaciones=total_donaciones,
                            productos_donados=productos_donados,  # 🆕 AHORA ES UNIDADES, NO TRANSACCIONES
                            # 🆕 NUEVAS VARIABLES REQUERIDAS
                            valor_total_donaciones=valor_total_donaciones,
                            ventas_detalladas=ventas_detalladas,
                            # 🎯 MÉTRICAS FINANCIERAS CON COSTOS REALES
                            ticket_promedio=ticket_promedio,
                            productos_por_venta=productos_por_venta,
                            margen_promedio=margen_promedio,
                            costo_inventario=costo_total_inventario,
                            utilidad_neta=utilidad_neta,
                            # 🆕 ANÁLISIS POR PRODUCTO
                            ingresos_por_producto=ingresos_por_producto,
                            costos_por_producto=costos_por_producto,
                            utilidades_por_producto=utilidades_por_producto,
                            # 🆕 NUEVAS VARIABLES PARA PDF SEPARADO
                            productos_vendidos=productos_vendidos_final,
                            productos_donados_detalle=productos_donados_final,
                            total_bajas_turno=total_bajas_turno) # ✅ INYECCIÓN
                             
                            
    
    except Exception as e:
        logger.error(f"❌ ERROR en reporte_cierre_caja: {str(e)}")
        flash(f'Error generando reporte: {str(e)}', 'error')
        return redirect(url_for('dashboard'))
    
@app.route('/reporte/ventas')
@permisos_requeridos('reportes', 'ver')
@login_required
def reporte_ventas_periodo():
    """Reporte de ventas por período: solo cifras reales (ventas completadas)"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 🔍 OBTENER TENANT ACTUAL
    panaderia_id = obtener_panaderia_actual()
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    producto_filtro = (request.args.get('producto') or '').strip()
    hoy = datetime.now().date()
    try:
        fecha_inicio = datetime.strptime(request.args.get('fecha_inicio', ''), '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(request.args.get('fecha_fin', ''), '%Y-%m-%d').date()
    except ValueError:
        # Sin fechas (o mal escritas): los últimos 7 días, contando hoy
        fecha_fin = hoy
        fecha_inicio = hoy - timedelta(days=6)
    if fecha_inicio > fecha_fin:
        fecha_inicio, fecha_fin = fecha_fin, fecha_inicio
    dias = (fecha_fin - fecha_inicio).days + 1
    
    def lineas(inicio, fin, estado='COMPLETADA', donacion=False):
        """Renglones vendidos en el rango (si hay filtro, solo de ese producto)"""
        q = DetalleVenta.query.join(Venta).filter(
            db.func.date(Venta.fecha_hora) >= inicio,
            db.func.date(Venta.fecha_hora) <= fin,
            Venta.panaderia_id == panaderia_id,
            Venta.estado == estado,
            Venta.es_donacion == donacion)
        if producto_filtro:
            q = q.filter(db.or_(DetalleVenta.producto.has(nombre=producto_filtro),
                                DetalleVenta.producto_externo.has(nombre=producto_filtro)))
        return q.all()
    
    def ventas(inicio, fin, estado='COMPLETADA', donacion=False):
        """Ventas (tiquetes) del rango; con filtro, las que llevan ese producto"""
        if producto_filtro:
            return list({d.venta for d in lineas(inicio, fin, estado, donacion)})
        return Venta.query.filter(
            db.func.date(Venta.fecha_hora) >= inicio,
            db.func.date(Venta.fecha_hora) <= fin,
            Venta.panaderia_id == panaderia_id,
            Venta.estado == estado,
            Venta.es_donacion == donacion).all()
    
    def plata(inicio, fin):
        """Lo que entró: el total de las ventas, o lo del producto si hay filtro"""
        if producto_filtro:
            return sum(d.cantidad * d.precio_unitario for d in lineas(inicio, fin))
        return sum(v.total for v in ventas(inicio, fin))
    
    # Ventas completadas (sin donaciones): son la base de todas las cifras
    ventas_ok = ventas(fecha_inicio, fecha_fin)
    detalles = lineas(fecha_inicio, fecha_fin)
    total_ventas = plata(fecha_inicio, fecha_fin)
    total_transacciones = len(ventas_ok)
    promedio_venta = total_ventas / total_transacciones if total_transacciones else 0
    
    # Anuladas: aparte, para que se vean pero no sumen
    anuladas = ventas(fecha_inicio, fecha_fin, estado='ANULADA') + ventas(fecha_inicio, fecha_fin, estado='ANULADA', donacion=True)
    total_anuladas = sum(v.total for v in anuladas)
    
    # Comparación con el mismo número de días justo antes
    antes_fin = fecha_inicio - timedelta(days=1)
    antes_inicio = antes_fin - timedelta(days=dias - 1)
    total_antes = plata(antes_inicio, antes_fin)
    tendencia = {'antes': total_antes, 'ahora': total_ventas,
                 'antes_inicio': antes_inicio, 'antes_fin': antes_fin,
                 'porcentaje': ((total_ventas - total_antes) / total_antes * 100) if total_antes > 0 else None}
    
    # Productos: plata, unidades, veces vendido y su parte del total
    productos = {}
    for d in detalles:
        if d.producto:
            clave, nombre = f"P{d.producto.id}", d.producto.nombre
            categoria = d.producto.categoria_rel.nombre if d.producto.categoria_rel else 'Sin categoría'
        elif d.producto_externo:
            clave, nombre = f"E{d.producto_externo.id}", d.producto_externo.nombre
            categoria = (d.producto_externo.categoria or 'Productos externos').strip()
        else:
            continue
        p = productos.setdefault(clave, {'nombre': nombre, 'categoria': categoria, 'cantidad': 0,
                                         'ingresos': 0, 'ventas': set(), 'donaciones_cantidad': 0})
        p['cantidad'] += d.cantidad
        p['ingresos'] += d.cantidad * d.precio_unitario
        p['ventas'].add(d.venta_id)
    
    # Donaciones (no suman plata): cuántas y cuántas unidades
    detalles_donados = lineas(fecha_inicio, fecha_fin, donacion=True)
    total_donaciones = len({d.venta_id for d in detalles_donados})
    productos_donados = sum(d.cantidad for d in detalles_donados)
    for d in detalles_donados:
        clave = f"P{d.producto_id}" if d.producto_id else f"E{d.producto_externo_id}"
        if clave in productos:
            productos[clave]['donaciones_cantidad'] += d.cantidad
    
    suma_productos = sum(p['ingresos'] for p in productos.values())
    lista_productos = sorted(productos.values(), key=lambda p: (-p['ingresos'], sin_tildes(p['nombre'])))
    for p in lista_productos:
        p['veces'] = len(p.pop('ventas'))
        p['porcentaje'] = p['ingresos'] / suma_productos * 100 if suma_productos else 0
    
    # ¿Qué se vende más? por categoría real
    categorias = {}
    for p in lista_productos:
        categorias[p['categoria']] = categorias.get(p['categoria'], 0) + p['ingresos']
    lista_categorias = [{'nombre': n, 'ingresos': v, 'porcentaje': v / suma_productos * 100 if suma_productos else 0}
                        for n, v in sorted(categorias.items(), key=lambda x: -x[1])]
    
    # Ventas por día (por mes si el período es muy largo)
    por_mes = dias > 62
    puntos = {}
    if producto_filtro:
        for d in detalles:
            f_ = d.venta.fecha_hora.date()
            k = f_.replace(day=1) if por_mes else f_
            puntos[k] = puntos.get(k, 0) + d.cantidad * d.precio_unitario
    else:
        for v in ventas_ok:
            f_ = v.fecha_hora.date()
            k = f_.replace(day=1) if por_mes else f_
            puntos[k] = puntos.get(k, 0) + v.total
    dias_semana = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom']
    meses = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
    serie = []
    if por_mes:
        k = fecha_inicio.replace(day=1)
        while k <= fecha_fin:
            serie.append({'etiqueta': f"{meses[k.month - 1]} {k.year}", 'valor': puntos.get(k, 0)})
            k = (k.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        for n in range(dias):
            k = fecha_inicio + timedelta(days=n)
            serie.append({'etiqueta': f"{dias_semana[k.weekday()]} {k.day}", 'valor': puntos.get(k, 0)})
    
    # Lo que dicen tus números: solo hechos
    frases = []
    if lista_productos:
        frases.append(f"Lo que más plata dejó: {lista_productos[0]['nombre']} ({lista_productos[0]['porcentaje']:.0f}% de lo vendido).")
        mas_unidades = max(lista_productos, key=lambda p: p['cantidad'])
        if mas_unidades is not lista_productos[0]:
            frases.append(f"Lo que más unidades vendió: {mas_unidades['nombre']} ({mas_unidades['cantidad']:,} unidades).".replace(',', '.'))
    con_ventas = [x for x in serie if x['valor'] > 0]
    if len(con_ventas) > 1:
        mejor = max(con_ventas, key=lambda x: x['valor'])
        frases.append(f"Tu mejor {'mes' if por_mes else 'día'}: {mejor['etiqueta']}.")
    if tendencia['porcentaje'] is not None:
        cambio = tendencia['porcentaje']
        frases.append(f"Vendiste {abs(cambio):.0f}% {'más' if cambio >= 0 else 'menos'} que en los {dias} días anteriores.")
    
    return render_template('ventas_periodo.html',
                         fecha_inicio=fecha_inicio,
                         fecha_fin=fecha_fin,
                         dias=dias,
                         total_ventas=total_ventas,
                         promedio_venta=promedio_venta,
                         total_transacciones=total_transacciones,
                         anuladas=len(anuladas),
                         total_anuladas=total_anuladas,
                         tendencia=tendencia,
                         productos=lista_productos,
                         categorias=lista_categorias,
                         serie=serie,
                         por_mes=por_mes,
                         frases=frases,
                         total_donaciones=total_donaciones,
                         productos_donados=productos_donados,
                         producto_filtro=producto_filtro,
                         generado=datetime.now())

@app.route('/reporte/productos_populares')
@permisos_requeridos('reportes', 'ver')
@login_required
def reporte_productos_populares():
    """Reporte de productos más vendidos con análisis de rotación"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 🔍 OBTENER TENANT ACTUAL
    panaderia_id = obtener_panaderia_actual()
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # Obtener parámetros de fecha o usar valores por defecto
    fecha_inicio_str = request.args.get('fecha_inicio')
    fecha_fin_str = request.args.get('fecha_fin')
    
    if fecha_inicio_str and fecha_fin_str:
        fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
    else:
        fecha_fin = datetime.now().date()
        fecha_inicio = fecha_fin - timedelta(days=30)
    
    # ✅ Incluir el día completo de fecha_fin (evita truncar a medianoche)
    fecha_fin_inclusive = fecha_fin + timedelta(days=1)
    
    # Actualizar rotaciones automáticas antes de generar reporte
    actualizaciones = actualizar_rotaciones_automaticas()
    
    # ✅ Obtener productos más vendidos del período (CON FILTRO POR TENANT)
    detalles = DetalleVenta.query.join(Venta).filter(
        Venta.fecha_hora >= fecha_inicio,
        Venta.fecha_hora < fecha_fin_inclusive,       # ✅ incluye el día completo
        Venta.panaderia_id == panaderia_id,
        Venta.estado == 'COMPLETADA',
        Venta.es_donacion == False
    ).all()
    
    # Analizar productos
    analisis_productos = {}
    
    for detalle in detalles:
        if detalle.producto:
            producto_id = f"int_{detalle.producto.id}"   # 🆕 CRÍTICA-4: prefijo evita colisión int/ext
            nombre = detalle.producto.nombre
            tipo = 'Producción'
        elif detalle.producto_externo:
            producto_id = f"ext_{detalle.producto_externo.id}"   # 🆕 CRÍTICA-4: prefijo evita colisión int/ext
            nombre = detalle.producto_externo.nombre
            tipo = 'Externo'
        else:
            continue
        
        if producto_id not in analisis_productos:
            analisis_productos[producto_id] = {
                'nombre': nombre,
                'tipo': tipo,
                'cantidad_vendida': 0,
                'ingresos_totales': 0,
                'rotacion_promedio': 0
            }
        
                
        analisis_productos[producto_id]['cantidad_vendida'] += detalle.cantidad
        analisis_productos[producto_id]['ingresos_totales'] += detalle.cantidad * detalle.precio_unitario
    
    # 🎁 DONACIONES POR PRODUCTO (excluidas de "Ingresos")
    donaciones_por_producto = {}
    try:
        donaciones_periodo = DetalleVenta.query.join(Venta).filter(
            Venta.fecha_hora >= fecha_inicio,
            Venta.fecha_hora < fecha_fin_inclusive,       # ✅ incluye el día completo
            Venta.panaderia_id == panaderia_id,
            Venta.estado == 'COMPLETADA',
            Venta.es_donacion == True
        ).all()
        
        for det in donaciones_periodo:
            if det.producto:
                pid = f"int_{det.producto.id}"   # 🆕 CRÍTICA-4: mismo prefijo que analisis_productos
            elif det.producto_externo:
                pid = f"ext_{det.producto_externo.id}"   # 🆕 CRÍTICA-4: mismo prefijo que analisis_productos
            else:
                continue
            if pid not in donaciones_por_producto:
                donaciones_por_producto[pid] = {'cantidad': 0, 'valor_mercado': 0}
            donaciones_por_producto[pid]['cantidad'] += det.cantidad
            donaciones_por_producto[pid]['valor_mercado'] += det.cantidad * det.precio_unitario
        for pid, datos in analisis_productos.items():
            datos['donaciones_cantidad'] = donaciones_por_producto.get(pid, {}).get('cantidad', 0)
            datos['donaciones_valor'] = donaciones_por_producto.get(pid, {}).get('valor_mercado', 0)
        logger.info(f"🎁 Donaciones: {len(donaciones_periodo)} transacciones / {len(donaciones_por_producto)} productos")
    except Exception as e:
        logger.warning(f"⚠️  Error en donaciones por producto: {e}")
        donaciones_por_producto = {}
    
    # Ordenar por cantidad vendida
    productos_ordenados = sorted(analisis_productos.values(), 
                               key=lambda x: x['cantidad_vendida'], 
                               reverse=True)
    
    # Rotación/día = unidades vendidas en el período elegido / días de ese período
    # Si el tenant tiene < 7 días de vida, el promedio es engañoso → None (template muestra '—')
    primera_venta_tenant = Venta.query.filter(
        Venta.panaderia_id == panaderia_id,
        Venta.estado == 'COMPLETADA'
    ).order_by(Venta.fecha_hora.asc()).first()
    
    if primera_venta_tenant:
        dias_reales_tenant = (datetime.now().date() - primera_venta_tenant.fecha_hora.date()).days + 1
        # No contar días anteriores a la primera venta ni días futuros
        inicio_efectivo = max(fecha_inicio, primera_venta_tenant.fecha_hora.date())
        fin_efectivo = min(fecha_fin, datetime.now().date())
        dias_periodo = max((fin_efectivo - inicio_efectivo).days + 1, 1)
    else:
        dias_reales_tenant = 0
        dias_periodo = 1
    
    for producto in productos_ordenados[:20]:
        if dias_reales_tenant >= 7:
            producto['rotacion_promedio'] = round(producto['cantidad_vendida'] / dias_periodo, 2)
        else:
            producto['rotacion_promedio'] = None
    
    # ✅ OBTENER DATOS DE DONACIONES (CON FILTRO POR TENANT)
    ventas_periodo = Venta.query.filter(
        Venta.fecha_hora >= fecha_inicio,
        Venta.fecha_hora < fecha_fin_inclusive,       # ✅ incluye el día completo
        Venta.panaderia_id == panaderia_id
    ).all()
    
    donaciones = [v for v in ventas_periodo if v.es_donacion]
    total_donaciones = len(donaciones)
    productos_donados = sum(len(v.detalles) for v in donaciones)
    
    # 📊 KPIs globales del período (para las cards del rediseño "menos es más")
    #    Sumamos sobre TODOS los productos analizados, no solo los 20 del top
    total_unidades = sum(p['cantidad_vendida'] for p in productos_ordenados)
    total_ingresos = sum(p['ingresos_totales'] for p in productos_ordenados)
    
    # 💡 Recomendaciones dinámicas (reemplaza el texto fijo del template viejo)
    recomendaciones = _generar_recomendaciones_productos(
        productos=productos_ordenados[:20],
        total_donaciones=total_donaciones,
        productos_donados=productos_donados,
        dias_reales_tenant=dias_reales_tenant,
        dias_periodo=dias_periodo
    )
    
    return render_template('productos_populares.html',
                         productos=productos_ordenados[:20],
                         fecha_inicio=fecha_inicio,
                         fecha_fin=fecha_fin,
                         actualizaciones_ml=actualizaciones,
                         datetime=datetime,
                         total_donaciones=total_donaciones,
                         productos_donados=productos_donados,
                         total_unidades=total_unidades,
                         total_ingresos=total_ingresos,
                         dias_reales_tenant=dias_reales_tenant,
                         recomendaciones=recomendaciones)


def _generar_recomendaciones_productos(productos, total_donaciones, productos_donados, dias_reales_tenant, dias_periodo):
    """
    Genera recomendaciones dinámicas para el reporte de Productos Populares.

    Reemplaza el texto fijo hardcodeado del template viejo (L593-620 del HTML).
    Reglas basadas en los datos reales del tenant y el período analizado.

    Args:
        productos: lista de dicts con {nombre, tipo, cantidad_vendida, ingresos_totales,
                   rotacion_promedio, donaciones_cantidad, donaciones_valor}
        total_donaciones: int, # de ventas con es_donacion=True en el período
        productos_donados: int, # de líneas de detalle en ventas donación
        dias_reales_tenant: int, días desde la primera venta del tenant (0 si no hay ventas)
        dias_periodo: int, días del período analizado (divisor de rotacion_promedio)

    Returns:
        list[dict]: hasta 6 recomendaciones con {tipo, icono, titulo, detalle}
                    tipo ∈ {'danger', 'success', 'warning', 'info', 'secondary'}
    """
    recomendaciones = []

    # ─── FALLBACK: tenant nuevo o muy pocos datos ─────────────────────────────
    if dias_reales_tenant < 7 or len(productos) < 3:
        return [{
            'tipo': 'info',
            'icono': 'ℹ️',
            'titulo': _('Datos insuficientes para recomendaciones precisas'),
            'detalle': _(
                'Se necesitan al menos 7 días de ventas y 3 productos distintos '
                'para generar recomendaciones basadas en patrones reales. '
                'Seguí registrando ventas para desbloquear este análisis.'
            )
        }]

    # ─── Cálculos base ────────────────────────────────────────────────────────
    total_ingresos = sum(p.get('ingresos_totales', 0) for p in productos)
    total_unidades = sum(p.get('cantidad_vendida', 0) for p in productos)

    # ─── REGLA 1: Top 1 producto (estrella) ───────────────────────────────────
    if productos and total_ingresos > 0:
        top = productos[0]
        pct_ingresos = (top['ingresos_totales'] / total_ingresos) * 100
        pct_unidades = (top['cantidad_vendida'] / total_unidades * 100) if total_unidades > 0 else 0
        recomendaciones.append({
            'tipo': 'danger',
            'icono': '🔴',
            'titulo': _('Tu producto estrella: %(nombre)s') % {'nombre': top['nombre']},
            'detalle': _(
                'Concentra el %(pct_ing)s%% de los ingresos (%(pct_und)s%% de las unidades). '
                'Considerá aumentar la producción en horario pico y garantizar stock '
                'constante en vitrina.'
            ) % {'pct_ing': f'{pct_ingresos:.1f}', 'pct_und': f'{pct_unidades:.1f}'}
        })

    # ─── REGLA 2: Rotación saludable ──────────────────────────────────────────
    productos_rotacion_alta = [
        p for p in productos
        if p.get('rotacion_promedio') is not None and p['rotacion_promedio'] > 10
    ]
    if productos_rotacion_alta:
        nombres = ', '.join(p['nombre'] for p in productos_rotacion_alta[:3])
        extra = f' (+{len(productos_rotacion_alta) - 3} más)' if len(productos_rotacion_alta) > 3 else ''
        recomendaciones.append({
            'tipo': 'success',
            'icono': '🟢',
            'titulo': _('%(n)s productos con rotación saludable') % {'n': len(productos_rotacion_alta)},
            'detalle': _(
                'Rotación >10/día: %(nombres)s%(extra)s. '
                'Mantené la frecuencia de producción actual, está funcionando.'
            ) % {'nombres': nombres, 'extra': extra}
        })

    # ─── REGLA 3: Rotación crítica ────────────────────────────────────────────
    productos_rotacion_critica = [
        p for p in productos
        if p.get('rotacion_promedio') is not None and 0 < p['rotacion_promedio'] < 5
    ]
    # Con menos de 7 días no se aconseja reducir producción: la muestra es muy corta
    if productos_rotacion_critica and dias_periodo >= 7:
        criticos = productos_rotacion_critica[:2]
        nombres = ', '.join(f"{p['nombre']} ({p['rotacion_promedio']:.1f}/día)" for p in criticos)
        extra = f' (+{len(productos_rotacion_critica) - 2} más)' if len(productos_rotacion_critica) > 2 else ''
        recomendaciones.append({
            'tipo': 'warning',
            'icono': '🟡',
            'titulo': _('Rotación crítica detectada'),
            'detalle': _(
                'Productos con <5/día: %(nombres)s%(extra)s. '
                'Revisá la receta, el precio o considerá promoción en vitrina '
                'o reducir la producción diaria.'
            ) % {'nombres': nombres, 'extra': extra}
        })

    # ─── REGLA 4: Donaciones ──────────────────────────────────────────────────
    if total_donaciones > 0:
        valor_donado = sum(p.get('donaciones_valor', 0) for p in productos)
        recomendaciones.append({
            'tipo': 'info',
            'icono': '🎁',
            'titulo': _('%(n)s transacciones de donación') % {'n': total_donaciones},
            'detalle': _(
                'Se registraron %(n)s productos donados por un valor de mercado '
                'de $%(valor)s. Verificá si es una política intencional o un '
                'error de registro en el POS.'
            ) % {'n': productos_donados, 'valor': f'{valor_donado:,.0f}'}
        })

    # ─── REGLA 5: Cierre (análisis continuo) ──────────────────────────────────
    if len(recomendaciones) >= 3:
        recomendaciones.append({
            'tipo': 'secondary',
            'icono': '🔍',
            'titulo': _('Análisis continuo recomendado'),
            'detalle': _(
                'Revisá este reporte semanalmente para detectar cambios de '
                'tendencia. La rotación se recalcula automáticamente con cada '
                'venta registrada.'
            )
        })

    return recomendaciones[:6]


@app.route('/reporte/analisis_predictivo')
@licencia_premium_requerida()
@permisos_requeridos('reportes', 'ver')
@login_required
def reporte_analisis_predictivo():
    """Qué producir, qué comprar y qué no producir, según las ventas de los últimos 60 días"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 🔍 OBTENER TENANT ACTUAL
    panaderia_id = obtener_panaderia_actual()
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # ✅ FILTRAR RECETAS POR TENANT
    recetas_activas = Receta.query.filter_by(
        panaderia_id=panaderia_id,  # ✅ FILTRO MULTI-TENANT
        activo=True
    ).all()
    productos_con_receta = {
        receta.producto.id: receta.producto
        for receta in recetas_activas if receta.producto and receta.producto.activo
    }
    
    # Agrupar por lo que hay que hacer con cada producto
    grupos = {accion: [] for accion in
              ('producir_hoy', 'producir_pronto', 'sin_ventas', 'no_producir', 'bien', 'error')}
    for producto in productos_con_receta.values():
        # Proyección según ventas reales (no incluye donaciones)
        proyeccion = calcular_proyeccion_ventas(producto.id, panaderia_id=panaderia_id)
        stock = max(producto.stock_actual or 0, 0)
        grupos[proyeccion['accion']].append({
            'nombre': producto.nombre,
            'stock': stock,
            'porciones': max(producto.porcion.stock_actual or 0, 0) if producto.porcion else 0,
            'stock_minimo': producto.stock_minimo or 0,
            'por_dia': round(proyeccion['rotacion_actual']),
            'por_semana': proyeccion['proyeccion'],
            'faltan': max(math.ceil(proyeccion['proyeccion'] - max(proyeccion.get('stock', stock), 0) - 1e-9), 0),
            'dias_stock': proyeccion['dias_stock'],
            'ultima_venta': proyeccion['ultima_venta']
        })
    
    # Primero lo que se acaba antes; en excedentes, lo que más sobra
    for accion in ('producir_hoy', 'producir_pronto', 'bien'):
        grupos[accion].sort(key=lambda p: (p['dias_stock'], -p['por_semana']))
    grupos['no_producir'].sort(key=lambda p: -p['dias_stock'])
    grupos['sin_ventas'].sort(key=lambda p: (p['stock'] > 0, p['nombre'].lower()))
    
    # Lo que se acaba y no se hornea aquí: externos y productos sin receta activa
    por_comprar = [
        {'nombre': p.nombre, 'stock': max(p.stock_actual or 0, 0), 'stock_minimo': p.stock_minimo or 0,
         'externo': isinstance(p, ProductoExterno)}
        for modelo in (ProductoExterno, Producto)
        for p in modelo.query.filter(
            modelo.panaderia_id == panaderia_id,  # ✅ FILTRO MULTI-TENANT
            modelo.activo == True,
            modelo.stock_actual <= modelo.stock_minimo
        ).order_by(modelo.stock_actual, modelo.nombre).all()
        if modelo is ProductoExterno or (p.id not in productos_con_receta and not p.torta_id)
    ]
    
    # ✅ UNIDADES DONADAS RECIENTES (CON FILTRO POR TENANT)
    unidades_donadas = db.session.query(db.func.sum(DetalleVenta.cantidad)).join(Venta).filter(
        Venta.fecha_hora >= datetime.now().date() - timedelta(days=30),
        Venta.es_donacion == True,
        Venta.estado == 'COMPLETADA',       # ✅ excluye anuladas
        Venta.panaderia_id == panaderia_id  # ✅ FILTRO MULTI-TENANT
    ).scalar() or 0
    
    return render_template('analisis_predictivo.html',
                     grupos=grupos,
                     por_comprar=por_comprar,
                     unidades_donadas=unidades_donadas,
                     datetime=datetime)
    

# (aquí termina reporte_analisis_predictivo)


# 🆕 NUEVA FUNCIÓN - INSERTAR AQUÍ
@app.route('/reporte/ventas_avanzado')
@login_required
@licencia_premium_requerida()
@permisos_requeridos('reportes', 'ver')
def reporte_ventas_avanzado():
    """Reporte unificado: Ventas por período + Análisis Predictivo + ML"""
    # 📦 IMPORTAR DATETIME AL INICIO
    from datetime import datetime, timedelta
    from sqlalchemy import text
    
    # 🎯 VERIFICAR SESIÓN
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # 🎯 OBTENER PARÁMETROS DE FECHA (COMÚN A AMBOS REPORTES)
    fecha_inicio_str = request.args.get('fecha_inicio')
    fecha_fin_str = request.args.get('fecha_fin')
    periodo = request.args.get('periodo', 'semana_actual')
    
    # 🎯 OBTENER FECHAS CON VALORES POR DEFECTO
    hoy = datetime.now().date()
    
    if fecha_inicio_str and fecha_fin_str:
        fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
        periodo = 'personalizado'
    else:
        # Por defecto: esta semana
        fecha_fin = hoy
        fecha_inicio = fecha_fin - timedelta(days=fecha_fin.weekday())  # Inicio de semana (lunes)
        periodo = 'semana_actual'
    
    # 🎯 VALIDACIÓN DE FECHAS
    if fecha_inicio > fecha_fin:
        flash('❌ La fecha de inicio no puede ser mayor que la fecha fin', 'error')
        fecha_inicio = fecha_fin - timedelta(days=7)
    
    # 🎯 OBTENER panaderia_id DEL USUARIO ACTUAL (MULTICLIENTE)
    # ✅ Usar current_user en lugar de session["user_id"]
    usuario_actual = current_user

    # ✅ Verificar que el usuario esté autenticado
    if not usuario_actual or not usuario_actual.is_authenticated:
        flash('Debes iniciar sesión para acceder a este reporte', 'error')
        return redirect(url_for('login'))

    # ✅ Obtener panaderia_id de manera segura
    panaderia_id = getattr(usuario_actual, 'panaderia_id', None)
    if not panaderia_id:
        flash('Error al identificar tu panadería', 'error')
        return redirect(url_for('dashboard'))

    # ✅ VERIFICAR QUE EL TENANT EXISTA
    tenant_id = getattr(usuario_actual, 'tenant_id', None)
    if tenant_id:
        schema_name = f"tenant_{tenant_id}"
        # Verificar si el schema existe
        result = db.session.execute(
            text(f"SELECT schema_name FROM information_schema.schemata WHERE schema_name = :schema"),
            {'schema': schema_name}
        ).fetchone()
        if not result:
            flash('Error: Tu panadería no está configurada correctamente. Contacta al administrador.', 'error')
            return redirect(url_for('dashboard'))
    else:
        # Si no tiene tenant_id, usar panaderia_id como fallback
        tenant_id = panaderia_id
        logger.warning(f"⚠️ [VENTAS_AVANZADO] Usuario sin tenant_id, usando panaderia_id: {tenant_id}")

    logger.debug(f"🔍 [VENTAS_AVANZADO] Usuario: {usuario_actual.username}, Panadería: {panaderia_id}, Tenant: {tenant_id}")
    logger.info(f"📅 Período: {fecha_inicio} a {fecha_fin}")
    
    # =====================================================================
    # 📊 SECCIÓN 1: DATOS DE VENTAS REALES
    # =====================================================================
    
    # 🎯 OBTENER VENTAS DEL PERÍODO (INCLUYENDO DONACIONES)
    ventas_periodo = Venta.query.filter(
        db.func.date(Venta.fecha_hora) >= fecha_inicio,
        db.func.date(Venta.fecha_hora) <= fecha_fin,
        Venta.panaderia_id == panaderia_id,  # 🎯 FILTRO MULTICLIENTE
        Venta.estado == 'COMPLETADA'         # ✅ excluye anuladas
    ).all()
    
    # 🎁 SEPARAR VENTAS NORMALES VS DONACIONES
    ventas_normales = [v for v in ventas_periodo if not v.es_donacion]
    donaciones = [v for v in ventas_periodo if v.es_donacion]
    
    # 🎯 CALCULAR MÉTRICAS BÁSICAS DE VENTAS
    total_ventas_normales = sum(venta.total for venta in ventas_normales)
    total_transacciones = len(ventas_periodo)
    
    # 🎯 CALCULAR PROMEDIO DE VENTA (SOLO VENTAS NORMALES)
    promedio_venta = total_ventas_normales / len(ventas_normales) if ventas_normales else 0
    
    # 🎁 DATOS DE DONACIONES
    total_donaciones = len(donaciones)
    productos_donados = sum(len(v.detalles) for v in donaciones)
    
    logger.info(f"💰 Ventas: ${total_ventas_normales:.2f}, Transacciones: {total_transacciones}")
    
    # =====================================================================
    # 📈 NUEVOS CÁLCULOS PARA GRÁFICOS Y DATOS REALES
    # =====================================================================
    
    # 🎯 TOP 5 PRODUCTOS MÁS VENDIDOS (REALES - CON VALIDACIÓN)
    from collections import Counter
    productos_vendidos = []
    nombres_categorias = {
        c.id: c.nombre for c in Categoria.query.filter_by(panaderia_id=panaderia_id).all()
    }
    
    for venta in ventas_normales:
        for item in venta.detalles:
            if item.producto is not None:
                productos_vendidos.append({
                    'clave': f"P{item.producto.id}",
                    'nombre': item.producto.nombre,
                    'cantidad': item.cantidad,
                    'categoria': nombres_categorias.get(item.producto.categoria_id, 'Sin Categoría')
                })
            elif item.producto_externo is not None:
                productos_vendidos.append({
                    'clave': f"E{item.producto_externo.id}",
                    'nombre': item.producto_externo.nombre,
                    'cantidad': item.cantidad,
                    'categoria': item.producto_externo.categoria or 'Sin Categoría'
                })
            else:
                logger.warning(f"⚠️  DetalleVenta {item.id} sin producto asociado, omitiendo...")
    
    # Contar por clave: un interno y un externo pueden llamarse igual
    contador_productos = Counter()
    nombres_productos = {}
    for producto in productos_vendidos:
        contador_productos[producto['clave']] += producto['cantidad']
        nombres_productos[producto['clave']] = producto['nombre']
    
    # Obtener top 5 productos (o menos si no hay suficientes)
    top_5_productos = [(nombres_productos[clave], cantidad)
                       for clave, cantidad in contador_productos.most_common(5)]
    top_productos_labels = [producto[0] for producto in top_5_productos]
    top_productos_data = [producto[1] for producto in top_5_productos]
    
    # 🎯 DISTRIBUCIÓN POR CATEGORÍA
    categorias_counter = Counter()
    for producto in productos_vendidos:
        categoria = producto['categoria']
        categorias_counter[categoria] += producto['cantidad']
    
    categorias_labels = [categoria for categoria, _cant in categorias_counter.most_common()]
    categorias_data = [cantidad for _cat, cantidad in categorias_counter.most_common()]
    
    # 🎯 TENDENCIA DIARIA DE VENTAS
    ventas_por_dia = {}
    for venta in ventas_normales:
        fecha = venta.fecha_hora.date()
        ventas_por_dia[fecha] = ventas_por_dia.get(fecha, 0) + venta.total
    
    # Ordenar por fecha y llenar vacíos
    todas_fechas = []
    fecha_actual = fecha_inicio
    while fecha_actual <= fecha_fin:
        todas_fechas.append(fecha_actual)
        fecha_actual += timedelta(days=1)
    
    tendencia_labels = [fecha.strftime('%d/%m') for fecha in todas_fechas]
    tendencia_data = [ventas_por_dia.get(fecha, 0) for fecha in todas_fechas]
    
    # 🎯 CÁLCULO DE TENDENCIA vs PERÍODO ANTERIOR (misma cantidad de días)
    periodo_anterior_inicio = fecha_inicio - timedelta(days=(fecha_fin - fecha_inicio).days + 1)
    periodo_anterior_fin = fecha_inicio - timedelta(days=1)
    
    ventas_periodo_anterior = Venta.query.filter(
        Venta.panaderia_id == panaderia_id,
        db.func.date(Venta.fecha_hora) >= periodo_anterior_inicio,
        db.func.date(Venta.fecha_hora) <= periodo_anterior_fin,
        Venta.estado == 'COMPLETADA',
        Venta.es_donacion == False
    ).all()
    
    total_ventas_anterior = sum(v.total for v in ventas_periodo_anterior)
    
    if total_ventas_anterior > 0:
        tendencia_porcentaje = ((total_ventas_normales - total_ventas_anterior) / total_ventas_anterior * 100)
    else:
        tendencia_porcentaje = None  # Sin ventas previas no hay con qué comparar
    
    # 🎯 PORCENTAJES VENTAS VS DONACIONES
    porcentaje_ventas = 100 - (total_donaciones / total_transacciones * 100) if total_transacciones > 0 else 100
    porcentaje_donaciones = (total_donaciones / total_transacciones * 100) if total_transacciones > 0 else 0
    
    # =====================================================================
    # 🤖 SECCIÓN 2: ANÁLISIS ML (MANTENIENDO TU LÓGICA EXISTENTE)
    # =====================================================================
    
    # 🎯 ALERTAS INTELIGENTES
    try:
        alertas = generar_alertas_inteligentes(panaderia_id)
        logger.info(f"🔔 Alertas: {len(alertas)}")
    except Exception as e:
        logger.warning(f"⚠️  Error en alertas: {e}")
        import traceback
        traceback.print_exc()
        alertas = []
    
    # 🎯 ANÁLISIS DE PRODUCTOS
    try:
        detalles_periodo = DetalleVenta.query.join(Venta).filter(
        db.func.date(Venta.fecha_hora) >= fecha_inicio,
        db.func.date(Venta.fecha_hora) <= fecha_fin,
        Venta.panaderia_id == panaderia_id,  # ✅ FILTRO MULTI-TENANT
        Venta.estado == 'COMPLETADA',        # ✅ excluye anuladas
        Venta.es_donacion == False           # ✅ excluye donaciones de "Ingresos"
    ).all()
        
                
        productos_analisis = analizar_productos_periodo(detalles_periodo)
        logger.info(f"📦 Productos analizados: {len(productos_analisis)}")
        
        # 🎁 DONACIONES POR PRODUCTO (excluidas de "Ingresos")
        donaciones_por_producto = {}
        try:
            donaciones_periodo = DetalleVenta.query.join(Venta).filter(
                db.func.date(Venta.fecha_hora) >= fecha_inicio,
                db.func.date(Venta.fecha_hora) <= fecha_fin,
                Venta.panaderia_id == panaderia_id,
                Venta.estado == 'COMPLETADA',
                Venta.es_donacion == True
            ).all()
            for det in donaciones_periodo:
                if det.producto:
                    key = f"P{det.producto.id}"
                elif det.producto_externo:
                    key = f"E{det.producto_externo.id}"
                else:
                    continue
                if key not in donaciones_por_producto:
                    donaciones_por_producto[key] = {
                        'cantidad': 0,
                        'valor_mercado': 0
                    }
                donaciones_por_producto[key]['cantidad'] += det.cantidad
                donaciones_por_producto[key]['valor_mercado'] += det.cantidad * det.precio_unitario
            # Inyectar en cada producto del análisis (para la tabla del template)
            for key, datos in productos_analisis.items():
                datos['donaciones_cantidad'] = donaciones_por_producto.get(key, {}).get('cantidad', 0)
                datos['donaciones_valor'] = donaciones_por_producto.get(key, {}).get('valor_mercado', 0)
            logger.info(f"🎁 Donaciones: {len(donaciones_periodo)} transacciones / {len(donaciones_por_producto)} productos")
        except Exception as e:
            logger.warning(f"⚠️  Error en donaciones por producto: {e}")
            donaciones_por_producto = {}
            
    except Exception as e:
        logger.warning(f"⚠️  Error en análisis productos: {e}")
        productos_analisis = {}
    
    # 🏆 ORDENAR DE MÁS A MENOS VENDIDO Y COMPARAR INGRESOS ENTRE PRODUCTOS
    # Alto: juntos dejan el 80% del dinero; Medio: el 15% siguiente; Bajo: el resto
    productos_analisis = dict(sorted(
        productos_analisis.items(), key=lambda item: (-item[1]['cantidad'], item[1]['nombre'].lower())
    ))
    ingresos_productos = sum(p['ingresos'] for p in productos_analisis.values())
    acumulado = 0
    for producto in sorted(productos_analisis.values(), key=lambda p: -p['ingresos']):
        parte = acumulado / ingresos_productos if ingresos_productos > 0 else 1
        producto['desempeno'] = 'alto' if parte < 0.80 else 'medio' if parte < 0.95 else 'bajo'
        acumulado += producto['ingresos']
    
    # 📋 PLAN DE ACCIÓN CON LOS DATOS DE ESTA PANADERÍA
    plan = {'agotados': [], 'stock_bajo': [], 'mejor_dia': None, 'dia_flojo': None, 'horas': []}
    
    # Agotados que están entre los 5 más vendidos del período
    for clave in list(productos_analisis)[:5]:
        modelo = Producto if clave.startswith('P') else ProductoExterno
        producto = modelo.query.get(int(clave[1:]))
        if producto and producto.activo and (producto.stock_actual or 0) <= 0:
            plan['agotados'].append(producto.nombre)
    plan['stock_bajo'] = sorted(
        (a for a in alertas if a.get('tipo') == 'STOCK_CRITICO' and a['producto'] not in plan['agotados']),
        key=lambda a: a['stock_actual']
    )
    
    # Día más alto y más flojo: promedio por día de la semana, con al menos 14 días de ventas
    if len(ventas_por_dia) >= 14:
        nombres_dias = [_('lunes'), _('martes'), _('miércoles'), _('jueves'), _('viernes'), _('sábado'), _('domingo')]
        montos_por_dia = {}
        for fecha, monto in ventas_por_dia.items():
            montos_por_dia.setdefault(fecha.weekday(), []).append(monto)
        promedios = {n: sum(montos) / len(montos) for n, montos in montos_por_dia.items()}
        mejor, flojo = max(promedios, key=promedios.get), min(promedios, key=promedios.get)
        plan['mejor_dia'] = {'nombre': nombres_dias[mejor], 'promedio': promedios[mejor]}
        if promedios[flojo] < promedios[mejor] * 0.8:
            plan['dia_flojo'] = {'nombre': nombres_dias[flojo], 'promedio': promedios[flojo]}
    
    # Las tres horas con más ventas (con muy pocas ventas no dicen nada)
    if len(ventas_normales) >= 20:
        por_hora = Counter(venta.fecha_hora.hour for venta in ventas_normales)
        plan['horas'] = [
            f"{h % 12 or 12} " + ('a.\u00a0m.' if h < 12 else 'p.\u00a0m.')
            for h in sorted(hora for hora, _cantidad in por_hora.most_common(3))
        ]
    
    # 🎯 PROYECCIONES ML (POR AHORA VACÍO)
    productos_analisis_ml = []
    
    # 🎯 GENERAR RECOMENDACIONES BASADAS EN DATOS REALES
    recomendaciones = []
    if top_5_productos:
        recomendaciones.append(f"Aumentar producción de '{top_5_productos[0][0]}' en 20%")
    if tendencia_porcentaje is not None and tendencia_porcentaje > 50:
        recomendaciones.append("Mantener estrategia comercial actual - crecimiento excelente")
    elif tendencia_porcentaje is not None and tendencia_porcentaje < 0:
        recomendaciones.append("Revisar estrategia comercial - tendencia negativa detectada")
    
    if len(ventas_normales) > 0:
        # Análisis de horarios pico
        ventas_por_hora = Counter()
        for venta in ventas_normales:
            hora = venta.fecha_hora.hour
            ventas_por_hora[hora] += 1
        
        if ventas_por_hora:
            hora_pico = ventas_por_hora.most_common(1)[0][0]
            recomendaciones.append(f"Optimizar personal para horario pico: {hora_pico}:00")
    
    logger.info(f"✅ [VENTAS_AVANZADO] Reporte generado exitosamente")
    logger.info(f"📊 Productos en top: {len(top_productos_labels)}, Categorías: {len(categorias_labels)}")
    
    # =====================================================================
    # 🎯 RENDERIZAR TEMPLATE UNIFICADO CON TODOS LOS DATOS
    # =====================================================================
    
    # =============================================
    # 📊 CALCULAR DÍAS DE ACTIVIDAD PARA IA
    # =============================================
    from datetime import datetime

    # ✅ Contar DÍAS CON DATOS (no días transcurridos)
    dias_con_ventas = db.session.query(
        db.func.date(Venta.fecha_hora).label('fecha')
    ).filter(
        Venta.panaderia_id == panaderia_id,
        Venta.estado == 'COMPLETADA',
        Venta.es_donacion == False
    ).distinct().count()

    dias_actividad = dias_con_ventas
    logger.info(f"📅 Días con datos: {dias_actividad}")
        
        # =============================================
    # 📊 ANÁLISIS DE TENDENCIAS (NIVEL 2)
    # =============================================
    from models import analizar_tendencias_ventas
    analisis_tendencias = analizar_tendencias_ventas(panaderia_id)
    
    # =============================================
    # 🔮 PREDICCIONES CON ML (NIVEL 3)
    # =============================================
    from models import predecir_ventas_futuras
    predicciones_ml = predecir_ventas_futuras(panaderia_id)
    
    # =============================================
    # 💡 RECOMENDACIONES PERSONALIZADAS (NIVEL 4)
    # =============================================
    from models import generar_recomendaciones_personalizadas
    recomendaciones_personalizadas = generar_recomendaciones_personalizadas(panaderia_id)
    
    # Stock crítico y productos sin ventas ya salen en "Alertas Inteligentes"; no repetirlos
    if recomendaciones_personalizadas.get('disponible'):
        recomendaciones_personalizadas['recomendaciones'] = [
            r for r in recomendaciones_personalizadas['recomendaciones']
            if r['categoria'] not in ('stock_critico', 'productos_inactivos', 'tendencia_general')
        ]
    
    # =====================================================================
    # 🎯 RENDERIZAR TEMPLATE UNIFICADO CON TODOS LOS DATOS
    # =====================================================================
    return render_template('ventas_avanzado.html',
                         # Fechas y período
                         periodo=periodo,
                         fecha_inicio=fecha_inicio,
                         fecha_fin=fecha_fin,
                         
                         # Métricas principales (manteniendo compatibilidad)
                         total_ventas=total_ventas_normales,
                         promedio_venta=promedio_venta,
                         total_transacciones=total_transacciones,
                         total_donaciones=total_donaciones,
                         productos_donados=productos_donados,
                         donaciones_por_producto=donaciones_por_producto,   # 🎁 NUEVO
                         
                         # ML (funciones existentes)
                         tendencia=tendencia_porcentaje,
                         total_ventas_anterior=total_ventas_anterior,
                         alertas=alertas,
                         productos_analisis=productos_analisis,
                         plan=plan,
                         productos_analisis_ml=productos_analisis_ml,
                         
                         # NUEVOS DATOS PARA GRÁFICOS Y ANÁLISIS
                         tendencia_ventas=tendencia_porcentaje,
                         ticket_promedio=promedio_venta,
                         
                         # Datos para gráficos
                         top_productos_labels=top_productos_labels,
                         top_productos_data=top_productos_data,
                         categorias_labels=categorias_labels,
                         categorias_data=categorias_data,
                         tendencia_labels=tendencia_labels,
                         tendencia_data=tendencia_data,
                         porcentaje_ventas=porcentaje_ventas,
                         porcentaje_donaciones=porcentaje_donaciones,
                         
                         # Datos para secciones
                         ventas_detalle=ventas_periodo,
                         productos_vendidos=productos_vendidos,
                         recomendaciones=recomendaciones,
                         
                         # 🆕 DÍAS DE ACTIVIDAD PARA IA
                         dias_actividad=dias_actividad,
                         
                         # 🆕 ANÁLISIS DE TENDENCIAS (NIVEL 2)
                         analisis_tendencias=analisis_tendencias,
                         
                         # 🆕 PREDICCIONES CON ML (NIVEL 3)
                         predicciones_ml=predicciones_ml,
                         
                         recomendaciones_personalizadas=recomendaciones_personalizadas,
                         
                         datetime=datetime)

# Busca un lugar después de las otras rutas y agrega:

# ================================================== MÓDULO FINANCIERO ====================================================
# === NUEVO MÓDULO FINANCIERO INTUITIVO ===

# === FUNCIONES AUXILIARES ===
# ================================================== MÓDULO FINANCIERO ====================================================

# === FUNCIONES AUXILIARES MEJORADAS ===
def obtener_ventas_del_dia(fecha, panaderia_id=None):
    """Obtener ventas reales del punto de venta para una fecha específica"""
    try:
        from datetime import datetime, timedelta
        # Convertir fecha para comparación
        fecha_inicio = datetime(fecha.year, fecha.month, fecha.day)
        fecha_fin = fecha_inicio + timedelta(days=1)
        
        # Determinar panaderia_id (parámetro o contexto actual)
        if panaderia_id is None:
            panaderia_id = obtener_panaderia_actual()
        
        # Buscar ventas en ese rango de fechas (con filtros completos)
        ventas = Venta.query.filter(
            Venta.fecha_hora >= fecha_inicio,
            Venta.fecha_hora < fecha_fin,
            Venta.panaderia_id == panaderia_id,   # ✅ multi-tenant
            Venta.estado == 'COMPLETADA',         # ✅ excluye anuladas
            Venta.es_donacion == False            # ✅ excluye donaciones
        ).all()
        
        total_ventas = sum(venta.total for venta in ventas)
        return total_ventas
        
    except Exception as e:
        logger.info(f"Error al obtener ventas: {e}")
        return 0

def mover_saldo_banco(panaderia_id, cambio, comentario):
    """
    ÚNICO punto que modifica el saldo bancario: suma `cambio` (puede ser negativo)
    y deja el movimiento en el historial. Devuelve el saldo resultante.

    Reglas del saldo:
    - Transferencias del cierre de caja: suman al guardar el cierre.
    - Efectivo: suma cuando se concilia su depósito, no en el cierre.
    - Pagos: restan al registrarse.

    No hace commit ni atrapa errores: si falla, la ruta que la llama debe hacer
    rollback para no guardar una operación sin su movimiento de saldo.
    """
    # Un movimiento a la vez por panadería (el bloqueo se libera en commit/rollback)
    db.session.execute(text("SELECT pg_advisory_xact_lock(:clave)"), {"clave": panaderia_id})
    
    ultimo = SaldoBanco.query.filter_by(panaderia_id=panaderia_id).order_by(SaldoBanco.fecha_actualizacion.desc()).first()
    saldo_actual = (ultimo.saldo_actual or 0) if ultimo else 0
    if abs(cambio) < 0.01:
        return saldo_actual  # nada que mover: no ensuciar el historial
    nuevo_saldo = saldo_actual + cambio
    
    db.session.add(SaldoBanco(
        panaderia_id=panaderia_id,
        banco='Principal',
        saldo_actual=nuevo_saldo,
        comentario=f"Actualización: {comentario}"
    ))
    return nuevo_saldo

def conciliar_y_sumar_al_saldo(deposito):
    """
    Marca el depósito como CONCILIADO y suma su monto al saldo. No hace commit.
    Las transferencias no suman: ya entraron al saldo con el cierre de caja.
    Devuelve el saldo resultante, o None si el saldo no cambió.
    """
    es_transferencia = (deposito.metodo_deposito or '').strip().lower() == 'transferencia'
    deposito.estado = 'CONCILIADO'
    deposito.fecha_conciliacion = date.today()
    deposito.monto_aplicado_saldo = 0 if es_transferencia else deposito.monto
    if es_transferencia:
        return None
    return mover_saldo_banco(
        deposito.panaderia_id, deposito.monto,
        f"+${deposito.monto:,.0f} depósito #{deposito.id} conciliado"
    )

def sanitizar_numero(valor, default=0.0):
    """Convierte valores a float de forma segura, manejando None y strings vacíos"""
    try:
        if valor is None or valor == '':
            return default
        return float(valor)
    except (ValueError, TypeError):
        return default

# === RUTAS MEJORADAS ===


@app.route('/registrar_pago_individual', methods=['POST'])
@login_required
@modulo_requerido('finanzas')
@tenant_required  # ← DECORADOR MULTI-TENANT AGREGADO
def registrar_pago_individual():
    """Registrar un pago individual con actualización automática del saldo"""
    try:
        from datetime import datetime
        
        # Obtener datos del formulario con manejo de campos vacíos
        categoria = request.form['categoria']
        monto = sanitizar_numero(request.form.get('monto'), 0.0)
        
        # Validar que el monto sea positivo
        if monto <= 0:
            flash('❌ El monto debe ser mayor a 0', 'error')
            return redirect(url_for('gestion_financiera'))
        
        fecha_pago = datetime.strptime(request.form['fecha_pago'], '%Y-%m-%d').date()
        referencia = request.form.get('referencia', '')
        descripcion = request.form.get('descripcion', '')
        numero_factura = request.form.get('numero_factura', '')
        
        # Proveedor (solo para categoría de materias primas)
        proveedor_id = None
        if categoria == 'MATERIAS_PRIMAS':
            proveedor_id_str = request.form.get('proveedor_id', '')
            if proveedor_id_str and proveedor_id_str.strip():
                try:
                    proveedor_id = int(proveedor_id_str)
                except ValueError:
                    proveedor_id = None
        
        # Crear nuevo pago CON FILTRO TENANT
        # ✅ Derivar 'concepto' de categoria + descripcion
        concepto = categoria
        if descripcion:
            concepto = f"{categoria} - {descripcion[:50]}"
        
        nuevo_pago = PagoIndividual(
            panaderia_id=current_user.panaderia_id,
            concepto=concepto,
            categoria=categoria,
            proveedor_id=proveedor_id,
            monto=monto,
            fecha_pago=fecha_pago,
            referencia=referencia,
            descripcion=descripcion,
            numero_factura=numero_factura
        )
        
        db.session.add(nuevo_pago)
        
        # 🆕 ACTUALIZAR SALDO - RESTAR EL PAGO
        saldo_actual = mover_saldo_banco(current_user.panaderia_id, -monto, f"-${monto:,.0f} pagos")
        
        db.session.commit()
        
        flash(f'✅ Pago registrado: ${monto:,.0f} - {categoria} - Saldo actual: ${saldo_actual:,.0f}', 'success')
        
    except ValueError as e:
        db.session.rollback()
        flash(f'❌ Error en los datos numéricos: {str(e)}', 'error')
    except Exception as e:
        db.session.rollback()
        logger.exception("Error al registrar pago individual")
        flash(f'❌ Error al registrar pago: {str(e)}', 'error')
    
    return redirect(url_for('gestion_financiera'))

@app.route('/registrar_cierre_caja', methods=['POST'])
@login_required
@modulo_requerido('finanzas')
@tenant_required  # ← DECORADOR MULTI-TENANT AGREGADO
def registrar_cierre_caja():
    """
    Registrar el cierre de caja diario con validaciones de seguridad.
    Hay un solo cierre por fecha: guardarlo de nuevo corrige el anterior y el
    saldo bancario se mueve solo por la diferencia.
    Al saldo solo suman las transferencias; el efectivo suma al conciliar su depósito.
    """
    from sqlalchemy.exc import IntegrityError
    try:
        from datetime import datetime
        
        # Obtener datos del formulario con sanitización
        fecha = datetime.strptime(request.form['fecha'], '%Y-%m-%d').date()
        
        # 🔒 VALIDACIÓN: No permitir fechas futuras en cierre de caja
        from datetime import date
        hoy = date.today()
        if fecha > hoy:
            flash(f'❌ No se puede registrar un cierre de caja con fecha futura ({fecha.strftime("%d/%m/%Y")}). La fecha debe ser hoy o anterior.', 'error')
            return redirect(url_for('gestion_financiera'))
        venta_total = sanitizar_numero(request.form.get('venta_total', 0))
        efectivo = sanitizar_numero(request.form.get('efectivo', 0))
        transferencias = sanitizar_numero(request.form.get('transferencias', 0))
        # tarjetas eliminado - solo usamos efectivo y transferencias
        
        # 🔒 VALIDACIÓN CRÍTICA: Verificar que la suma coincida con el total
        suma_metodos = efectivo + transferencias
        diferencia = abs(suma_metodos - venta_total)
        
        if diferencia > 1:
            if suma_metodos > venta_total:
                flash(f'❌ El total ingresado en métodos de pago (${suma_metodos:,.0f}) es SUPERIOR al total de ventas (${venta_total:,.0f}). Diferencia: +${diferencia:,.0f}', 'error')
            else:
                flash(f'❌ El total ingresado en métodos de pago (${suma_metodos:,.0f}) es INFERIOR al total de ventas (${venta_total:,.0f}). Diferencia: -${diferencia:,.0f}', 'error')
            return redirect(url_for('gestion_financiera'))
        
        # Verificar si ya existe registro para esta fecha - CORREGIDO: current_user.panaderia_id
        # with_for_update: dos correcciones simultáneas se atienden una después de la otra
        registro_existente = RegistroDiario.query.filter_by(
            panaderia_id=current_user.panaderia_id, fecha=fecha
        ).with_for_update().first()
        
        # Cuánto había sumado ya este cierre al saldo (leer ANTES de sobrescribir)
        aplicado_previo = 0
        if registro_existente:
            registro = registro_existente
            aplicado_previo = registro.monto_aplicado_saldo
            if aplicado_previo is None:
                # Cierre anterior al 10 Dic 2026: no se guardaba el dato, pero sumaba todo
                aplicado_previo = (registro.efectivo or 0) + (registro.transferencias or 0)
        else:
            registro = RegistroDiario(fecha=fecha, panaderia_id=current_user.panaderia_id)
        
        # Actualizar datos de ingresos
        registro.venta_total = venta_total
        registro.efectivo = efectivo
        registro.transferencias = transferencias
        # registro.tarjetas = tarjetas  # campo eliminado
        
        registro.monto_aplicado_saldo = transferencias
        
        # Calcular totales automáticamente
        registro.calcular_totales()
        
        if not registro_existente:
            db.session.add(registro)
        db.session.flush()  # Si otro clic ya creó el cierre, falla aquí, antes de tocar el saldo
        
        # 🆕 ACTUALIZAR SALDO - SOLO TRANSFERENCIAS (menos lo que este cierre ya había sumado)
        comentario = f"+${transferencias:,.0f} transferencias"
        if aplicado_previo:
            comentario += f" | -${aplicado_previo:,.0f} cierre anterior corregido"
        saldo_actual = mover_saldo_banco(current_user.panaderia_id, transferencias - aplicado_previo, comentario)
        
        db.session.commit()
        
        # Mensaje personalizado
        accion = f'corregido (ya existía el del {fecha.strftime("%d/%m/%Y")})' if registro_existente else 'registrado'
        # Al corregir, explicar por qué el saldo no sube por el total de transferencias
        nota_correccion = f' (este cierre ya había sumado ${aplicado_previo:,.0f} y ahora suma ${transferencias:,.0f})' if registro_existente else ''
        nota_efectivo = f' - Efectivo por depositar: ${efectivo:,.0f} (suma al saldo al conciliar su depósito)' if efectivo > 0 else ''
        flash(f'✅ Cierre de caja {accion}! Ingresos: ${venta_total:,.0f} - Saldo actualizado: ${saldo_actual:,.0f}{nota_correccion}{nota_efectivo}', 'success')
        
    except IntegrityError as e:
        db.session.rollback()
        if 'uq_registros_diarios_panaderia_fecha' in str(e.orig):
            logger.warning(f"Cierre de caja duplicado rechazado (doble clic), panaderia_id={current_user.panaderia_id}")
            flash('⚠️ No se guardó este envío: ya se estaba registrando un cierre para esa fecha. Revisa el saldo y, si hace falta, vuelve a guardarlo.', 'warning')
        else:
            logger.exception("Error de integridad al registrar cierre de caja")
            flash('❌ No se pudo guardar el cierre por un error en la base de datos. No se modificó el saldo.', 'error')
    except Exception as e:
        db.session.rollback()
        logger.exception("Error al registrar cierre de caja")
        flash(f'❌ Error al registrar cierre: {str(e)}', 'error')
    
    return redirect(url_for('gestion_financiera'))



# ================================================== MÓDULO DE REPORTES ====================================================

from reportes import GeneradorReportes
from io import BytesIO


@app.route('/gestion_financiera')
@login_required
@permisos_requeridos('finanzas', 'ver')
def gestion_financiera():
    """Módulo de Gestión Financiera y Contabilidad"""
    from models import db, Usuario, PagoIndividual, SaldoBanco
    from sqlalchemy import func
    from datetime import datetime, date
    
    # Obtener pagos recientes (transacciones) - filtrado por tenant
    transacciones = PagoIndividual.query.filter_by(
        panaderia_id=current_user.panaderia_id
    ).order_by(
        PagoIndividual.fecha_pago.desc()
    ).limit(50).all()
    
    # Calcular saldo actual desde SaldoBanco
    saldo_banco = SaldoBanco.query.filter_by(panaderia_id=current_user.panaderia_id).order_by(
        SaldoBanco.fecha_actualizacion.desc()
    ).first()
    
    saldo_actual = saldo_banco.saldo_actual if saldo_banco else 0
    
    # Calcular totales para estadísticas (usando PagoIndividual) - filtrado por tenant
    total_ingresos = PagoIndividual.query.filter(
        PagoIndividual.panaderia_id == current_user.panaderia_id,
        PagoIndividual.monto >= 0
    ).with_entities(func.sum(PagoIndividual.monto)).scalar() or 0
    
    total_egresos = PagoIndividual.query.filter(
        PagoIndividual.panaderia_id == current_user.panaderia_id,
        PagoIndividual.monto < 0
    ).with_entities(func.sum(PagoIndividual.monto)).scalar() or 0  # total_egresos es negativo
    
    # Calcular totales del mes
    hoy = datetime.now().date()
    inicio_mes = hoy.replace(day=1)
    ingresos_mes = PagoIndividual.query.filter(
        PagoIndividual.panaderia_id == current_user.panaderia_id,
        PagoIndividual.monto >= 0,
        PagoIndividual.fecha_pago >= inicio_mes
    ).with_entities(func.sum(PagoIndividual.monto)).scalar() or 0
    
    egresos_mes = PagoIndividual.query.filter(
        PagoIndividual.panaderia_id == current_user.panaderia_id,
        PagoIndividual.monto < 0,
        PagoIndividual.fecha_pago >= inicio_mes
    ).with_entities(func.sum(PagoIndividual.monto)).scalar() or 0
    
    flujo_neto_mes = ingresos_mes + egresos_mes  # egresos_mes es negativo
    
    # Configuración (valores por defecto)
    # Obtener registros de últimos 7 días
    registros_recientes = RegistroDiario.query.filter_by(
        panaderia_id=current_user.panaderia_id
    ).order_by(RegistroDiario.fecha.desc()).limit(7).all()
    
    # Obtener pagos de hoy
    hoy = date.today()
    pagos_hoy = PagoIndividual.query.filter_by(
        panaderia_id=current_user.panaderia_id,
        fecha_pago=hoy
    ).all()
    
        # Obtener proveedores
    proveedores = Proveedor.query.filter_by(
        panaderia_id=current_user.panaderia_id
    ).all()
    
    # ✅ Bancos sugeridos (bancos ya usados en este tenant + fallback inicial)
    bancos_usados = db.session.query(DepositoBancario.banco).filter(
        DepositoBancario.panaderia_id == current_user.panaderia_id,
        DepositoBancario.banco.isnot(None),
        DepositoBancario.banco != ''
    ).distinct().order_by(DepositoBancario.banco).all()
    
    bancos_sugeridos = [b[0] for b in bancos_usados if b[0]]
    
    # Si el tenant no tiene bancos usados, usar un set base inicial
    # (el usuario puede agregar cualquier otro banco escribiéndolo)
    if not bancos_sugeridos:
        bancos_sugeridos = [
            'Bancolombia', 'Davivienda', 'BBVA Colombia',
            'Banco de Bogotá', 'Banco de Occidente', 'Banco Popular',
            'Scotiabank Colpatria', 'Itaú', 'Nequi', 'Daviplata',
            'Banco Agrario', 'Banco Caja Social',
        ]
    
    config = {
        'saldo_actual': saldo_actual,
        'alerta_saldo_minimo': 100000
    }
    
    return render_template('gestion_financiera.html',
                         registros_recientes=registros_recientes,
                         pagos_hoy=pagos_hoy,
                         proveedores=proveedores,
                         hoy=hoy,
                         config=config,
                         saldo_actual=saldo_actual,
                         transacciones=transacciones,
                         total_ingresos_mes=ingresos_mes,
                         total_egresos_mes=abs(egresos_mes),
                         flujo_neto_mes=flujo_neto_mes,
                         bancos_sugeridos=bancos_sugeridos)
@app.route('/reportes')
@permisos_requeridos('reportes', 'ver')
@permisos_requeridos('reportes', 'ver')
@login_required
def reportes():
    """Vista principal de reportes"""
    # 🔍 Verificar tenant
    panaderia_id = obtener_panaderia_actual()
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    return render_template('reportes.html')

@app.route('/historial_pagos')
@permisos_requeridos('reportes', 'ver')
@login_required
@tenant_required
def historial_pagos():
    """Historial completo de pagos con filtros y paginación"""
    from datetime import datetime, date, timedelta
    from sqlalchemy import func
    
    panaderia_id = obtener_panaderia_actual()
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # Parámetros de filtro
    fecha_inicio_str = request.args.get('fecha_inicio')
    fecha_fin_str = request.args.get('fecha_fin')
    categoria_filtro = request.args.get('categoria', '')
    proveedor_id_str = request.args.get('proveedor_id', '')
    pagina = request.args.get('pagina', 1, type=int)
    if pagina < 1:
        pagina = 1
    
    # Fechas (default: últimos 30 días)
    hoy = date.today()
    if fecha_inicio_str and fecha_fin_str:
        try:
            fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
            fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
        except ValueError:
            fecha_inicio = hoy - timedelta(days=30)
            fecha_fin = hoy
    else:
        fecha_fin = hoy
        fecha_inicio = hoy - timedelta(days=30)
    
    if fecha_inicio > fecha_fin:
        fecha_inicio, fecha_fin = fecha_fin, fecha_inicio
    
    # Query base con filtros
    query = PagoIndividual.query.filter(
        PagoIndividual.panaderia_id == panaderia_id,
        PagoIndividual.fecha_pago >= fecha_inicio,
        PagoIndividual.fecha_pago <= fecha_fin
    )
    
    if categoria_filtro:
        query = query.filter(PagoIndividual.categoria == categoria_filtro)
    
    proveedor_id = None
    if proveedor_id_str:
        try:
            proveedor_id = int(proveedor_id_str)
            query = query.filter(PagoIndividual.proveedor_id == proveedor_id)
        except ValueError:
            proveedor_id = None
    
    # Total antes de paginar
    total_pagos = query.count()
    
    # Paginación
    por_pagina = 25
    total_paginas = (total_pagos + por_pagina - 1) // por_pagina if total_pagos > 0 else 1
    if pagina > total_paginas:
        pagina = total_paginas
    
    offset = (pagina - 1) * por_pagina
    pagos = query.order_by(PagoIndividual.fecha_pago.desc(), PagoIndividual.id.desc()).offset(offset).limit(por_pagina).all()
    
    # Totales del período (sin paginación)
    totales = query.with_entities(
        func.sum(PagoIndividual.monto).label('total'),
        func.count(PagoIndividual.id).label('cantidad')
    ).first()
    
    total_monto = float(totales.total or 0) if totales else 0
    total_cantidad = int(totales.cantidad or 0) if totales else 0
    promedio = total_monto / total_cantidad if total_cantidad > 0 else 0
    
    # Desglose por categoría
    desglose = query.with_entities(
        PagoIndividual.categoria,
        func.sum(PagoIndividual.monto).label('total'),
        func.count(PagoIndividual.id).label('cantidad')
    ).group_by(PagoIndividual.categoria).order_by(func.sum(PagoIndividual.monto).desc()).all()
    
    # Proveedores para el filtro
    proveedores = Proveedor.query.filter_by(panaderia_id=panaderia_id).order_by(Proveedor.nombre).all()
    
    # Categorías disponibles (mismas del form de pagos)
    categorias_disponibles = [
        ('MATERIAS_PRIMAS', 'Proveedores - Materias Primas'),
        ('SERVICIOS_PUBLICOS', 'Servicios Públicos'),
        ('NOMINA', 'Nómina y Salarios'),
        ('ALQUILER', 'Alquiler del Local'),
        ('SERVICIOS_EXTERNOS', 'Servicios Externos'),
        ('MANTENIMIENTO', 'Mantenimiento y Reparaciones'),
        ('IMPUESTOS', 'Impuestos y Tributos'),
        ('GASTOS_ADMINISTRATIVOS', 'Gastos Administrativos'),
        ('INVERSIONES', 'Inversiones y Mejoras'),
        ('OTROS', 'Otros Gastos'),
    ]
    
    return render_template('historial_pagos.html',
                         pagos=pagos,
                         total_pagos=total_pagos,
                         total_paginas=total_paginas,
                         pagina=pagina,
                         por_pagina=por_pagina,
                         fecha_inicio=fecha_inicio,
                         fecha_fin=fecha_fin,
                         categoria_filtro=categoria_filtro,
                         proveedor_id=proveedor_id,
                         proveedores=proveedores,
                         categorias_disponibles=categorias_disponibles,
                         total_monto=total_monto,
                         total_cantidad=total_cantidad,
                         promedio=promedio,
                         desglose=desglose,
                         hoy=hoy)

@app.route('/historial_depositos')
@permisos_requeridos('reportes', 'ver')
@login_required
@tenant_required
def historial_depositos():
    """Historial completo de depósitos bancarios con filtros y paginación"""
    from datetime import datetime, date, timedelta
    from sqlalchemy import func
    
    panaderia_id = obtener_panaderia_actual()
    if not panaderia_id:
        flash('No se pudo determinar la panadería', 'error')
        return redirect(url_for('dashboard'))
    
    # Parámetros de filtro
    fecha_inicio_str = request.args.get('fecha_inicio')
    fecha_fin_str = request.args.get('fecha_fin')
    banco_filtro = request.args.get('banco', '')
    estado_filtro = request.args.get('estado', '')
    pagina = request.args.get('pagina', 1, type=int)
    if pagina < 1:
        pagina = 1
    
    # Fechas (default: últimos 30 días)
    hoy = date.today()
    if fecha_inicio_str and fecha_fin_str:
        try:
            fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
            fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
        except ValueError:
            fecha_inicio = hoy - timedelta(days=30)
            fecha_fin = hoy
    else:
        fecha_fin = hoy
        fecha_inicio = hoy - timedelta(days=30)
    
    if fecha_inicio > fecha_fin:
        fecha_inicio, fecha_fin = fecha_fin, fecha_inicio
    
    # Query base con filtros
    query = DepositoBancario.query.filter(
        DepositoBancario.panaderia_id == panaderia_id,
        DepositoBancario.fecha_deposito >= fecha_inicio,
        DepositoBancario.fecha_deposito <= fecha_fin
    )
    
    if banco_filtro:
        query = query.filter(DepositoBancario.banco == banco_filtro)
    
    if estado_filtro:
        query = query.filter(DepositoBancario.estado == estado_filtro)
    
    # Total antes de paginar
    total_depositos = query.count()
    
    # Paginación
    por_pagina = 25
    total_paginas = (total_depositos + por_pagina - 1) // por_pagina if total_depositos > 0 else 1
    if pagina > total_paginas:
        pagina = total_paginas
    
    offset = (pagina - 1) * por_pagina
    depositos = query.order_by(DepositoBancario.fecha_deposito.desc(), DepositoBancario.id.desc()).offset(offset).limit(por_pagina).all()
    
    # Totales del período
    totales = query.with_entities(
        func.sum(DepositoBancario.monto).label('total'),
        func.count(DepositoBancario.id).label('cantidad')
    ).first()
    
    total_monto = float(totales.total or 0) if totales else 0
    total_cantidad = int(totales.cantidad or 0) if totales else 0
    promedio = total_monto / total_cantidad if total_cantidad > 0 else 0
    
    # Desglose por banco
    desglose = query.with_entities(
        DepositoBancario.banco,
        func.sum(DepositoBancario.monto).label('total'),
        func.count(DepositoBancario.id).label('cantidad')
    ).group_by(DepositoBancario.banco).order_by(func.sum(DepositoBancario.monto).desc()).all()
    
    # Bancos disponibles (para filtro) — extraídos de los datos reales
    bancos_disponibles = db.session.query(DepositoBancario.banco).filter(
        DepositoBancario.panaderia_id == panaderia_id,
        DepositoBancario.banco.isnot(None)
    ).distinct().order_by(DepositoBancario.banco).all()
    bancos_disponibles = [b[0] for b in bancos_disponibles if b[0]]
    
    # Estados disponibles
    estados_disponibles = [
        ('REGISTRADO', 'Registrado'),
        ('CONCILIADO', 'Conciliado'),
        ('ANULADO', 'Anulado'),
    ]
    
    return render_template('historial_depositos.html',
                         depositos=depositos,
                         total_depositos=total_depositos,
                         total_paginas=total_paginas,
                         pagina=pagina,
                         por_pagina=por_pagina,
                         fecha_inicio=fecha_inicio,
                         fecha_fin=fecha_fin,
                         banco_filtro=banco_filtro,
                         estado_filtro=estado_filtro,
                         bancos_disponibles=bancos_disponibles,
                         estados_disponibles=estados_disponibles,
                         total_monto=total_monto,
                         total_cantidad=total_cantidad,
                         promedio=promedio,
                         desglose=desglose,
                         hoy=hoy)



# =========================================================================
# SECCION: EXPORTS PDF - REPORTES PROFESIONALES
# =========================================================================
# Endpoints para generar reportes en PDF usando GeneradorReportes.
# Todos requieren autenticacion y filtran por tenant (panaderia_id).
# =========================================================================

@app.route('/generar_reporte_estado_resultados')
@permisos_requeridos('reportes', 'exportar')
@login_required
@tenant_required
def generar_reporte_estado_resultados():
    """Genera reporte de Estado de Resultados en PDF - CON FILTRO MULTI-TENANT"""
    try:
        from datetime import datetime
        
        # 🔍 OBTENER TENANT ACTUAL
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            flash('No se pudo determinar la panadería', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        
        # Validar fechas
        if not fecha_inicio or not fecha_fin:
            flash('❌ Debes seleccionar ambas fechas', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        
        if fecha_inicio > fecha_fin:
            flash('❌ La fecha de inicio no puede ser mayor a la fecha fin', 'error')
            return redirect(url_for('reportes'))
        
        # ✅ PASAR panaderia_id a la función
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_estado_resultados(panaderia_id, fecha_inicio, fecha_fin)
        
        nombre_archivo = f"estado_resultados_{fecha_inicio}_{fecha_fin}.pdf"
        
        return Response(
            pdf_buffer,
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )
        
    except Exception as e:
        flash(f'❌ Error al generar reporte: {str(e)}', 'error')
        return redirect(url_for('reportes'))

@app.route('/generar_reporte_flujo_caja')
@permisos_requeridos('reportes', 'exportar')
@login_required
@licencia_premium_requerida()
@tenant_required
def generar_reporte_flujo_caja():
    """Genera reporte de Flujo de Caja en PDF"""
    try:
        from datetime import datetime
        
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        
        # Validar fechas
        if not fecha_inicio or not fecha_fin:
            flash('❌ Debes seleccionar ambas fechas', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        
        if fecha_inicio > fecha_fin:
            flash('❌ La fecha de inicio no puede ser mayor a la fecha fin', 'error')
            return redirect(url_for('reportes'))
        
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_flujo_caja(fecha_inicio, fecha_fin)
        
        nombre_archivo = f"flujo_caja_{fecha_inicio}_{fecha_fin}.pdf"
        
        return Response(
            pdf_buffer,
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )
        
    except Exception as e:
        flash(f'❌ Error al generar reporte: {str(e)}', 'error')
        return redirect(url_for('reportes'))
    
#===============================================libro contable==========================================================

@app.route('/generar_reporte_libro_diario')
@permisos_requeridos('reportes', 'exportar')
@login_required
@licencia_premium_requerida()
@tenant_required 
def generar_reporte_libro_diario():
    """Genera reporte de Libro Diario Contable en PDF"""
    try:
        from datetime import datetime
        
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        
        # Validar fechas
        if not fecha_inicio or not fecha_fin:
            flash('❌ Debes seleccionar ambas fechas', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        
        if fecha_inicio > fecha_fin:
            flash('❌ La fecha de inicio no puede ser mayor a la fecha fin', 'error')
            return redirect(url_for('reportes'))
        
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_libro_diario(fecha_inicio, fecha_fin)
        
        nombre_archivo = f"libro_diario_{fecha_inicio}_{fecha_fin}.pdf"
        
        return Response(
            pdf_buffer,
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )
        
    except Exception as e:
        flash(f'❌ Error al generar reporte: {str(e)}', 'error')
        return redirect(url_for('reportes'))
#===========================================Conciliacion Babcaria===================================================
@app.route('/generar_reporte_conciliacion')
@permisos_requeridos('reportes', 'exportar')
@login_required
@licencia_premium_requerida()
@tenant_required 
def generar_reporte_conciliacion():
    """Genera reporte de Conciliación Bancaria en PDF"""
    try:
        fecha_corte = request.args.get('fecha_corte')
        saldo_extracto_str = request.args.get('saldo_extracto', '0')
        
        # Validar fecha
        if not fecha_corte:
            flash('❌ Debes seleccionar la fecha de corte', 'error')
            return redirect(url_for('reportes'))
        
        fecha_corte = datetime.strptime(fecha_corte, '%Y-%m-%d').date()
        saldo_extracto = float(saldo_extracto_str) if saldo_extracto_str else 0
        
        logger.debug(f"🔍 Generando conciliación para fecha: {fecha_corte}, saldo: {saldo_extracto}")
        
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_conciliacion_bancaria(fecha_corte, saldo_extracto)
        
        # Verificar que el buffer no esté vacío
        buffer_size = pdf_buffer.getbuffer().nbytes
        logger.info(f"📊 Tamaño del buffer PDF: {buffer_size} bytes")
        
        if buffer_size == 0:
            raise Exception("El PDF generado está vacío")
        
        nombre_archivo = f"conciliacion_bancaria_{fecha_corte}.pdf"
        
        # Obtener los datos del buffer
        pdf_data = pdf_buffer.getvalue()
        
        return Response(
            pdf_data,
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )
        
    except Exception as e:
        logger.error(f"❌ Error detallado en generación de conciliación: {str(e)}")
        import traceback
        traceback.print_exc()
        flash(f'❌ Error al generar conciliación: {str(e)}', 'error')
        return redirect(url_for('reportes'))
    
#========================================== Análisis de Gastos por Categoría=================================================
# DEBUG: Verificar métodos disponibles

generador_test = GeneradorReportes()
metodos = [method for method in dir(generador_test) if callable(getattr(generador_test, method)) and not method.startswith('_')]


@app.route('/generar_reporte_analisis_gastos')
@login_required
@licencia_premium_requerida()
@modulo_requerido('reportes')
@tenant_required 
def generar_reporte_analisis_gastos():
    """Genera reporte de Análisis de Gastos por Categoría en PDF - CON FILTRO MULTI-TENANT"""
    try:
        from datetime import datetime
        
        # 🔍 OBTENER TENANT ACTUAL
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            flash('No se pudo determinar la panadería', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        
        # Validar fechas
        if not fecha_inicio or not fecha_fin:
            flash('❌ Debes seleccionar ambas fechas', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        
        if fecha_inicio > fecha_fin:
            flash('❌ La fecha de inicio no puede ser mayor a la fecha fin', 'error')
            return redirect(url_for('reportes'))
        
        # ✅ PASAR panaderia_id a la función
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_analisis_gastos(panaderia_id, fecha_inicio, fecha_fin)
        
        # Verificar que el buffer no esté vacío
        if pdf_buffer.getbuffer().nbytes == 0:
            raise Exception("El PDF generado está vacío")
        
        nombre_archivo = f"analisis_gastos_{fecha_inicio}_a_{fecha_fin}.pdf"
        
        return Response(
            pdf_buffer.getvalue(),
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )
        
    except Exception as e:
        logger.info(f"Error al generar análisis de gastos: {str(e)}")
        import traceback
        traceback.print_exc()
        flash(f'❌ Error al generar análisis de gastos: {str(e)}', 'error')
        return redirect(url_for('reportes'))

#==========================================================Tendencia de Ventas==============================================

@app.route('/generar_reporte_tendencia_ventas')
@login_required
@licencia_premium_requerida()
@modulo_requerido('reportes')
@tenant_required
def generar_reporte_tendencia_ventas():
    """Genera reporte de Tendencia de Ventas en PDF - CON FILTRO MULTI-TENANT"""
    try:
        from datetime import datetime
        
        # 🔍 OBTENER TENANT ACTUAL
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            flash('No se pudo determinar la panadería', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        
        # Validar fechas
        if not fecha_inicio or not fecha_fin:
            flash('❌ Debes seleccionar ambas fechas', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        
        if fecha_inicio > fecha_fin:
            flash('❌ La fecha de inicio no puede ser mayor a la fecha fin', 'error')
            return redirect(url_for('reportes'))
        
        # ✅ PASAR panaderia_id a la función
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_tendencia_ventas(panaderia_id, fecha_inicio, fecha_fin)
        
        nombre_archivo = f"tendencia_ventas_{fecha_inicio}_a_{fecha_fin}.pdf"
        
        return Response(
            pdf_buffer.getvalue(),
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )
        
    except Exception as e:
        logger.info(f"Error al generar tendencia de ventas: {str(e)}")
        flash(f'❌ Error al generar tendencia de ventas: {str(e)}', 'error')
        return redirect(url_for('reportes'))
    
# ===============================================Recomendaciones con IA===========================================================
    
    # ========================================================== IA Predictivo ===============================================

@app.route('/generar_reporte_ia_predictivo')
@licencia_premium_requerida()
@login_required
@modulo_requerido('reportes')
@tenant_required 
def generar_reporte_ia_predictivo():
    """Genera reporte de IA Predictivo en PDF - CON FILTRO MULTI-TENANT"""
    try:
        from datetime import datetime
        
        # 🔍 OBTENER TENANT ACTUAL
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            flash('No se pudo determinar la panadería', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        
        # Validar fechas
        if not fecha_inicio or not fecha_fin:
            flash('❌ Debes seleccionar ambas fechas', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        
        if fecha_inicio > fecha_fin:
            flash('❌ La fecha de inicio no puede ser mayor a la fecha fin', 'error')
            return redirect(url_for('reportes'))
        
        # ✅ PASAR panaderia_id a la función
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_ia_predictivo(panaderia_id, fecha_inicio, fecha_fin)
        
        nombre_archivo = f"analisis_ia_predictivo_{fecha_inicio}_a_{fecha_fin}.pdf"
        
        return Response(
            pdf_buffer.getvalue(),
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )
        
    except Exception as e:
        logger.info(f"Error al generar reporte de IA: {str(e)}")
        flash(f'❌ Error al generar análisis de IA: {str(e)}', 'error')
        return redirect(url_for('reportes'))
    

#========================================= Análisis de Inventarios=============================================================

# ========================================================== Análisis de Inventarios ===============================================

def _numero_es(valor, decimales=0):
    """1234.5 -> '1.234,5' (como se escribe en Colombia)"""
    texto = f"{valor:,.{decimales}f}"
    if decimales and texto.endswith('.' + '0' * decimales):
        texto = texto[:-(decimales + 1)]  # 2.0 kg -> 2 kg
    return texto.replace(',', '#').replace('.', ',').replace('#', '.')


def _cantidad_legible(base, unidad_medida):
    """Los ingredientes se guardan en gramos (o mililitros): 1446 -> '1,4 kg'"""
    liquido = (unidad_medida or '').strip().lower() in ('litro', 'litros', 'l', 'lt', 'ml', 'mililitro', 'mililitros', 'cc')
    grande, chica = ('L', 'ml') if liquido else ('kg', 'g')
    base = max(base or 0, 0)
    if base >= 1000:
        valor = base / 1000
        return f"{_numero_es(valor, 1 if valor < 10 else 0)} {grande}"
    return f"{_numero_es(base, 0)} {chica}"


def _alcanza_texto(dias):
    if dias is None:
        return ''
    if dias < 1:
        return 'No alcanza para hoy'
    if dias < 2:
        return 'Alcanza para 1 día'
    if dias <= 60:
        return f'Alcanza para {int(dias)} días'
    return 'Alcanza para más de 2 meses'


@app.route('/reporte_inventario')
@login_required
@licencia_premium_requerida()
@modulo_requerido('reportes')
@tenant_required
def reporte_inventario():
    """¿Cómo está mi inventario? Foto de hoy: plata guardada, lo que se acaba y la lista completa"""
    try:
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            flash('No se pudo determinar la panadería', 'error')
            return redirect(url_for('reportes'))
        
        hoy = datetime.now()
        desde = hoy - timedelta(days=30)
        
        # ── Ingredientes: lo gastado sale del historial que anota cada producción
        uso = dict(db.session.query(HistorialInventario.materia_prima_id,
                                    db.func.sum(HistorialInventario.cantidad_utilizada)).filter(
            HistorialInventario.panaderia_id == panaderia_id,  # ✅ FILTRO MULTI-TENANT
            HistorialInventario.tipo_movimiento.in_(('produccion', 'CONSUMO_PRODUCCION')),
            HistorialInventario.fecha_movimiento >= desde
        ).group_by(HistorialInventario.materia_prima_id).all())
        primera = db.session.query(db.func.min(HistorialInventario.fecha_movimiento)).filter(
            HistorialInventario.panaderia_id == panaderia_id,
            HistorialInventario.tipo_movimiento.in_(('produccion', 'CONSUMO_PRODUCCION'))
        ).scalar()
        # Si la panadería empezó hace poco, se promedia sobre los días que lleva
        dias_uso = max(1, min(30, (hoy - primera).days + 1)) if primera else 30
        
        ingredientes = []
        for mp in MateriaPrima.query.filter_by(panaderia_id=panaderia_id, activo=True).all():
            stock = max(mp.stock_actual or 0, 0)
            por_dia = (uso.get(mp.id) or 0) / dias_uso
            dias = stock / por_dia if por_dia > 0 else None
            empaques = ''
            if mp.gramos_por_empaque and mp.gramos_por_empaque > 1 and mp.unidad_compra:
                n = stock / mp.gramos_por_empaque
                empaques = f"{_numero_es(n, 1 if n < 10 else 0)} × {mp.unidad_compra}"
            ingredientes.append({
                'nombre': mp.nombre,
                'hay': _cantidad_legible(stock, mp.unidad_medida),
                'empaques': empaques,
                'minimo': _cantidad_legible(mp.stock_minimo, mp.unidad_medida),
                'bajo': stock <= (mp.stock_minimo or 0),
                'alcanza': _alcanza_texto(dias),
                'dias': dias,
                'valor': stock * (mp.costo_promedio or 0),
            })
        
        # ── Productos para revender: lo vendido en los últimos 30 días
        vendidos = dict(db.session.query(DetalleVenta.producto_externo_id,
                                         db.func.sum(DetalleVenta.cantidad)).join(Venta).filter(
            Venta.panaderia_id == panaderia_id,  # ✅ FILTRO MULTI-TENANT
            Venta.estado == 'COMPLETADA',
            Venta.fecha_hora >= desde,
            DetalleVenta.producto_externo_id.isnot(None)
        ).group_by(DetalleVenta.producto_externo_id).all())
        reventa = []
        for p in ProductoExterno.query.filter_by(panaderia_id=panaderia_id, activo=True).all():
            stock = max(p.stock_actual or 0, 0)
            por_dia = (vendidos.get(p.id) or 0) / 30
            dias = stock / por_dia if por_dia > 0 else None
            reventa.append({
                'nombre': p.nombre,
                'hay': f"{_numero_es(stock)} und",
                'minimo': f"{_numero_es(p.stock_minimo or 0)} und",
                'bajo': stock <= (p.stock_minimo or 0),
                'alcanza': _alcanza_texto(dias),
                'dias': dias,
                'valor': stock * (p.precio_compra or 0),
            })
        
        # ── Pan y tortas en vitrina (qué producir lo dice "¿Qué debo producir?")
        vitrina = []
        for p in Producto.query.filter_by(panaderia_id=panaderia_id, activo=True, tipo_producto='produccion').all():
            stock = max(p.stock_actual or 0, 0)
            if p.torta_id and not stock:
                continue  # Porciones agotadas: salen de partir la torta
            vitrina.append({
                'nombre': p.nombre,
                'hay': f"{_numero_es(stock)} und",
                'sin_costo': not p.costo_real,
                'valor': stock * (p.costo_real or 0),
            })
        
        orden = lambda f: sin_tildes(f['nombre'])
        for lista in (ingredientes, reventa, vitrina):
            lista.sort(key=orden)
        
        se_acaba = [dict(f, tipo='Ingrediente') for f in ingredientes if f['bajo']] + \
                   [dict(f, tipo='Para revender') for f in reventa if f['bajo']]
        se_acaba.sort(key=lambda f: (f['dias'] if f['dias'] is not None else 9999, orden(f)))
        
        totales = {
            'ingredientes': sum(f['valor'] for f in ingredientes),
            'reventa': sum(f['valor'] for f in reventa),
            'vitrina': sum(f['valor'] for f in vitrina),
        }
        totales['todo'] = sum(totales.values())
        
        return render_template('reporte_inventario.html',
                             ingredientes=ingredientes,
                             reventa=reventa,
                             vitrina=vitrina,
                             se_acaba=se_acaba,
                             totales=totales,
                             dias_uso=dias_uso,
                             generado=hoy)
    except Exception as e:
        logger.error(f"❌ Error en reporte_inventario: {e}")
        import traceback
        traceback.print_exc()
        flash('Error al abrir el reporte de inventario', 'error')
        return redirect(url_for('reportes'))


@app.route('/generar_reporte_analisis_inventarios')
@login_required
def generar_reporte_analisis_inventarios():
    """El PDF viejo se reemplazó por la pantalla ¿Cómo está mi inventario?"""
    return redirect(url_for('reporte_inventario'))

@app.route('/generar_reporte_tesoreria_unificado')
@login_required
@licencia_premium_requerida()
@modulo_requerido('reportes')
@tenant_required
def generar_reporte_tesoreria_unificado():
    """Genera el Reporte Unificado de Tesorería - PDF"""
    try:
        from datetime import datetime
        from reportes import GeneradorReportes
        from flask import Response
        
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        nivel_detalle = request.args.get('nivel_detalle', 'completo')
        
        if not fecha_inicio or not fecha_fin:
            flash('❌ Debes seleccionar ambas fechas', 'error')
            return redirect(url_for('reportes'))
        
        fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
        fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        
        if fecha_inicio > fecha_fin:
            flash('❌ La fecha de inicio no puede ser mayor a la fecha fin', 'error')
            return redirect(url_for('reportes'))
        
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            flash('No se pudo determinar la panadería', 'error')
            return redirect(url_for('reportes'))
        
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_tesoreria_unificado(
        
            panaderia_id=panaderia_id,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            nivel_detalle=nivel_detalle
        )
        
        nombre_archivo = f"tesoreria_unificado_{fecha_inicio}_{fecha_fin}.pdf"
        
        return Response(
            pdf_buffer,
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )
        
    except Exception as e:
        logger.info(f"Error al generar reporte de tesorería unificado: {str(e)}")
        import traceback
        traceback.print_exc()
        flash(f'❌ Error al generar reporte: {str(e)}', 'error')
        return redirect(url_for('reportes'))
   
# =========================================================================
# SECCION: EXPORTS PDF - HISTORIALES (Pagos y Depositos)
# =========================================================================
# Endpoints para exportar historiales filtrados por rango de fechas.
# Fase D2 (2 Oct 2026).
# =========================================================================

@app.route('/exportar_historial_pagos')
@permisos_requeridos('reportes', 'exportar')
@login_required
@licencia_premium_requerida()
@tenant_required
def exportar_historial_pagos():
    """Genera PDF del historial de pagos con los filtros actuales de la vista."""
    try:
        from datetime import datetime, date, timedelta

        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            flash('No se pudo determinar la panadería', 'error')
            return redirect(url_for('historial_pagos'))

        # Leer filtros de la URL (mismos que usa la vista HTML)
        fecha_inicio_str = request.args.get('fecha_inicio')
        fecha_fin_str = request.args.get('fecha_fin')
        categoria = request.args.get('categoria', '')
        proveedor_id = request.args.get('proveedor_id', '')

        # Default: últimos 30 días (igual que la vista HTML)
        hoy = date.today()
        if fecha_inicio_str and fecha_fin_str:
            try:
                fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
                fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
            except ValueError:
                fecha_inicio = hoy - timedelta(days=30)
                fecha_fin = hoy
        else:
            fecha_inicio = hoy - timedelta(days=30)
            fecha_fin = hoy

        if fecha_inicio > fecha_fin:
            fecha_inicio, fecha_fin = fecha_fin, fecha_inicio

        # Generar PDF
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_historial_pagos(
            panaderia_id, fecha_inicio, fecha_fin, categoria, proveedor_id
        )

        if pdf_buffer.getbuffer().nbytes == 0:
            raise Exception("El PDF generado está vacío")

        nombre_archivo = f"historial_pagos_{fecha_inicio}_{fecha_fin}.pdf"

        return Response(
            pdf_buffer.getvalue(),
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )

    except Exception as e:
        logger.info(f"Error exportando historial de pagos: {e}")
        flash(f'Error al generar el PDF: {str(e)}', 'error')
        return redirect(url_for('historial_pagos'))


@app.route('/exportar_historial_depositos')
@permisos_requeridos('reportes', 'exportar')
@login_required
@licencia_premium_requerida()
@tenant_required
def exportar_historial_depositos():
    """Genera PDF del historial de depósitos con los filtros actuales de la vista."""
    try:
        from datetime import datetime, date, timedelta

        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            flash('No se pudo determinar la panadería', 'error')
            return redirect(url_for('historial_depositos'))

        # Leer filtros de la URL (mismos que usa la vista HTML)
        fecha_inicio_str = request.args.get('fecha_inicio')
        fecha_fin_str = request.args.get('fecha_fin')
        banco = request.args.get('banco', '')
        estado = request.args.get('estado', '')

        # Default: últimos 30 días
        hoy = date.today()
        if fecha_inicio_str and fecha_fin_str:
            try:
                fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
                fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date()
            except ValueError:
                fecha_inicio = hoy - timedelta(days=30)
                fecha_fin = hoy
        else:
            fecha_inicio = hoy - timedelta(days=30)
            fecha_fin = hoy

        if fecha_inicio > fecha_fin:
            fecha_inicio, fecha_fin = fecha_fin, fecha_inicio

        # Generar PDF
        generador = GeneradorReportes()
        pdf_buffer = generador.generar_reporte_historial_depositos(
            panaderia_id, fecha_inicio, fecha_fin, banco, estado
        )

        if pdf_buffer.getbuffer().nbytes == 0:
            raise Exception("El PDF generado está vacío")

        nombre_archivo = f"historial_depositos_{fecha_inicio}_{fecha_fin}.pdf"

        return Response(
            pdf_buffer.getvalue(),
            mimetype='application/pdf',
            headers={
                'Content-Disposition': f'attachment; filename={nombre_archivo}'
            }
        )

    except Exception as e:
        logger.info(f"Error exportando historial de depósitos: {e}")
        flash(f'Error al generar el PDF: {str(e)}', 'error')
        return redirect(url_for('historial_depositos'))
    
# ==========================================
# RUTAS PARA DEPÓSITOS BANCARIOS (MÓDULO TESORERÍA)
# ==========================================

@app.route('/depositos_bancarios', methods=['GET'])
@tenant_required
@login_required  # <-- SOLO ESTOS DOS
@permisos_requeridos('finanzas', 'ver_depositos')

def listar_depositos_bancarios():
    """Lista todos los depósitos bancarios del tenant actual"""
    try:
        from reportes import GeneradorReportes

        # Obtener parámetros de filtro
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')
        estado = request.args.get('estado')

        generador = GeneradorReportes()

        if fecha_inicio and fecha_fin:
            # Convertir fechas string a date
            fecha_inicio_dt = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
            fecha_fin_dt = datetime.strptime(fecha_fin, '%Y-%m-%d').date()

            # Usar función del generador de reportes
            depositos = generador.obtener_depositos_por_rango(fecha_inicio_dt, fecha_fin_dt)
        else:
            # Si no hay fechas, obtener todos los depósitos del tenant
            depositos = DepositoBancario.query.filter_by(
                panaderia_id=current_user.panaderia_id
            ).order_by(DepositoBancario.fecha_deposito.desc()).all()

        # Aplicar filtro de estado si se especificó
        if estado:
            depositos = [d for d in depositos if d.estado == estado]

        # Formatear respuesta
        depositos_list = []
        for dep in depositos:
            depositos_list.append({
                'id': dep.id,
                'fecha_deposito': dep.fecha_deposito.strftime('%Y-%m-%d'),
                'monto': dep.monto,
                'descripcion': dep.descripcion,
                'referencia': dep.referencia,
                'cuenta_bancaria': dep.cuenta_bancaria,
                'metodo_deposito': dep.metodo_deposito,
                'estado': dep.estado,
                'fecha_conciliacion': dep.fecha_conciliacion.strftime('%Y-%m-%d') if dep.fecha_conciliacion else None,
                'fecha_creacion': dep.fecha_creacion.strftime('%Y-%m-%d %H:%M:%S'),
                'fecha_actualizacion': dep.fecha_actualizacion.strftime('%Y-%m-%d %H:%M:%S')
            })

        return jsonify({
            'success': True,
            'depositos': depositos_list,
            'total': len(depositos_list)
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/depositos_bancarios/<int:deposito_id>', methods=['GET'])
@tenant_required
@login_required
@permisos_requeridos('finanzas', 'ver_depositos')

def obtener_deposito_bancario(deposito_id):
    """Obtiene un depósito bancario específico por ID"""
    try:
        deposito = DepositoBancario.query.filter_by(
            id=deposito_id,
            panaderia_id=current_user.panaderia_id
        ).first()

        if not deposito:
            return jsonify({
                'success': False,
                'error': 'Depósito no encontrado'
            }), 404

        return jsonify({
            'success': True,
            'deposito': deposito.to_dict()  # ✅ DT-nueva-MEDIA (10 Nov): usa to_dict() para incluir campos de auditoría
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/depositos_bancarios/crear', methods=['POST'])
@tenant_required
@login_required
@permisos_requeridos('finanzas', 'ver_depositos')

def crear_deposito_bancario():
    """Crea un nuevo depósito bancario - VERSIÓN CORREGIDA"""
    try:
        # Verificar si es JSON o form data
        if request.is_json:
            data = request.get_json()
        else:
            # Obtener datos del formulario
            data = {
                'fecha_deposito': request.form.get('fecha_deposito'),
                'monto': request.form.get('monto'),
                'descripcion': request.form.get('descripcion', ''),
                'referencia': request.form.get('referencia', ''),
                'banco': request.form.get('banco', ''),
                'cuenta_bancaria': request.form.get('cuenta_bancaria', ''),
                'metodo_deposito': request.form.get('metodo_deposito'),
                'estado': request.form.get('estado', 'REGISTRADO')
            }

        logger.debug(f"📝 Datos recibidos: {data}")  # Debug

        # ✅ DT-nueva-MEDIA (9 Nov): whitelist de estado (evita strings libres)
        estado_solicitado = data.get('estado', 'REGISTRADO')
        if estado_solicitado not in ESTADOS_DEPOSITO_VALIDOS:
            return jsonify({
                'success': False,
                'error': f"Estado inválido: '{estado_solicitado}'. "
                         f"Valores permitidos: {sorted(ESTADOS_DEPOSITO_VALIDOS)}"
            }), 400

        # Validar campos obligatorios
        if not data.get('fecha_deposito'):
            return jsonify({
                'success': False,
                'error': 'La fecha de depósito es obligatoria'
            }), 400
        
        if not data.get('monto') or float(data['monto']) <= 0:
            return jsonify({
                'success': False,
                'error': 'El monto debe ser mayor a 0'
            }), 400

        # Convertir fecha
        from datetime import datetime, date
        try:
            fecha_deposito = datetime.strptime(data['fecha_deposito'], '%Y-%m-%d').date()
        except ValueError:
            try:
                fecha_deposito = datetime.strptime(data['fecha_deposito'], '%d/%m/%Y').date()
            except:
                return jsonify({
                    'success': False,
                    'error': 'Formato de fecha inválido. Use YYYY-MM-DD'
                }), 400
        
        # 🔒 VALIDACIÓN: No permitir fechas futuras
        hoy = date.today()
        if fecha_deposito > hoy:
            return jsonify({
                'success': False, 
                'error': 'No se pueden registrar depósitos con fecha futura. La fecha debe ser hoy o anterior.'
            }), 400

        nuevo_deposito = DepositoBancario(
            panaderia_id=current_user.panaderia_id,
            banco=data.get('banco', None),  # ✅ NUEVO (opcional)
            fecha_deposito=fecha_deposito,
            monto=float(data['monto']),
            descripcion=data.get('descripcion', ''),
            referencia=data.get('referencia', ''),
            cuenta_bancaria=data.get('cuenta_bancaria', ''),
            metodo_deposito=data.get('metodo_deposito', 'efectivo'),
            estado=estado_solicitado,
            usuario_id=current_user.id  # ✅ DT-nueva-MEDIA (9 Nov): auditoría
        )

        db.session.add(nuevo_deposito)
        db.session.flush()  # asigna el id, que se usa en el historial del saldo
        saldo_actual = conciliar_y_sumar_al_saldo(nuevo_deposito) if estado_solicitado == 'CONCILIADO' else None
        db.session.commit()

        logger.info(f"✅ Depósito creado exitosamente: ID {nuevo_deposito.id}")

        return jsonify({
            'success': True,
            'message': 'Depósito creado exitosamente',
            'deposito_id': nuevo_deposito.id,
            'saldo_actual': saldo_actual
        })

    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error al crear depósito: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': f'Error interno: {str(e)}'
        }), 500


@app.route('/depositos_bancarios/editar/<int:deposito_id>', methods=['POST'])
@tenant_required
@login_required
@permisos_requeridos('finanzas', 'ver_depositos')

def editar_deposito_bancario(deposito_id):
    """Edita un depósito bancario existente"""
    try:
        data = request.get_json()

        # Buscar depósito asegurándose de que pertenece al tenant actual
        deposito = DepositoBancario.query.filter_by(
            id=deposito_id,
            panaderia_id=current_user.panaderia_id
        ).with_for_update().first()  # evita dos cambios simultáneos

        if not deposito:
            return jsonify({
                'success': False,
                'error': 'Depósito no encontrado'
            }), 404

        # ✅ CRÍTICA-1: los depósitos CONCILIADOS son inmutables (auditoría contable).
        # Para desconciliar se requerirá un endpoint dedicado con auditoría.
        if deposito.estado == 'CONCILIADO':
            logger.warning(
                f"⛔ Intento de editar depósito CONCILIADO id={deposito_id} "
                f"por usuario={current_user.username} — bloqueado."
            )
            return jsonify({
                'success': False,
                'error': 'No se puede editar un depósito CONCILIADO. Contacte al administrador si necesita desconciliarlo.'
            }), 403

        # ✅ DT-nueva-MEDIA (9 Nov): un depósito ANULADO es inmutable
        if deposito.estado == 'ANULADO':
            return jsonify({
                'success': False,
                'error': 'Un depósito ANULADO no se puede editar. Cree uno nuevo si es necesario.'
            }), 409

        saldo_actual = None

        # Actualizar campos permitidos
        if 'fecha_deposito' in data:
            fecha_deposito = datetime.strptime(data['fecha_deposito'], '%Y-%m-%d').date()

            # 🔒 VALIDACIÓN: No permitir fechas futuras
            hoy = date.today()
            if fecha_deposito > hoy:
                return jsonify({'success': False, 'error': 'No se pueden registrar depósitos con fecha futura. La fecha debe ser hoy o anterior.'}), 400
        if 'monto' in data:
            monto = float(data['monto'])
            if not monto > 0:
                return jsonify({'success': False, 'error': 'El monto debe ser mayor a 0'}), 400
            deposito.monto = monto
        if 'descripcion' in data:
            deposito.descripcion = data['descripcion']
        if 'referencia' in data:
            deposito.referencia = data['referencia']
        if 'cuenta_bancaria' in data:
            deposito.cuenta_bancaria = data['cuenta_bancaria']
        if 'metodo_deposito' in data:
            deposito.metodo_deposito = data['metodo_deposito']
        if 'estado' in data:
            # ✅ DT-nueva-MEDIA (9 Nov): whitelist de estado (evita strings libres)
            if data['estado'] not in ESTADOS_DEPOSITO_VALIDOS:
                return jsonify({
                    'success': False,
                    'error': f"Estado inválido: '{data['estado']}'. "
                             f"Valores permitidos: {sorted(ESTADOS_DEPOSITO_VALIDOS)}"
                }), 400
            # ✅ DT-nueva-MEDIA (9 Nov): ANULADO solo por endpoint dedicado (Paso 4.4)
            if data['estado'] == 'ANULADO':
                return jsonify({
                    'success': False,
                    'error': 'Para anular un depósito use el endpoint '
                             '/depositos_bancarios/anular/<id> (requiere motivo).'
                }), 400
            if data['estado'] == 'CONCILIADO':
                # Va después de actualizar monto y método: suma el valor ya corregido
                saldo_actual = conciliar_y_sumar_al_saldo(deposito)
            else:
                deposito.estado = data['estado']

        # ✅ DT-nueva-MEDIA (9 Nov): auditoría de quién editó
        deposito.usuario_id = current_user.id
        deposito.fecha_actualizacion = datetime.now()

        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Depósito actualizado exitosamente',
            'saldo_actual': saldo_actual
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/depositos_bancarios/eliminar/<int:deposito_id>', methods=['POST'])
@tenant_required
@login_required
@permisos_requeridos('finanzas', 'ver_depositos')

def eliminar_deposito_bancario(deposito_id):
    """Elimina un depósito bancario (solo si está en estado REGISTRADO)"""
    try:
        deposito = DepositoBancario.query.filter_by(
            id=deposito_id,
            panaderia_id=current_user.panaderia_id
        ).with_for_update().first()  # evita dos cambios simultáneos

        if not deposito:
            return jsonify({
                'success': False,
                'error': 'Depósito no encontrado'
            }), 404

        if deposito.estado != 'REGISTRADO':
            return jsonify({
                'success': False,
                'error': 'Solo se pueden eliminar depósitos en estado REGISTRADO'
            }), 400

        db.session.delete(deposito)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Depósito eliminado exitosamente'
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500
        

@app.route('/depositos_bancarios/anular/<int:deposito_id>', methods=['POST'])
@tenant_required
@login_required
@permisos_requeridos('finanzas', 'ver_depositos')
def anular_deposito_bancario(deposito_id):
    """Anula un depósito bancario con motivo y auditoría."""
    try:
        data = request.get_json() or {}
        motivo = (data.get('motivo') or '').strip()
        if not motivo:
            return jsonify({
                'success': False,
                'error': 'El motivo de anulación es obligatorio.'
            }), 400

        deposito = DepositoBancario.query.filter_by(
            id=deposito_id,
            panaderia_id=current_user.panaderia_id
        ).with_for_update().first()  # evita dos cambios simultáneos
        if not deposito:
            return jsonify({'success': False, 'error': 'Depósito no encontrado'}), 404

        # ✅ DT-nueva-MEDIA (9 Nov): guards de transición
        if deposito.estado == 'CONCILIADO':
            return jsonify({
                'success': False,
                'error': 'No se puede anular un depósito CONCILIADO. Use el endpoint /desconciliar primero.'
            }), 403
        if deposito.estado == 'ANULADO':
            return jsonify({
                'success': False,
                'error': 'El depósito ya está ANULADO.'
            }), 400

        deposito.estado = 'ANULADO'
        deposito.motivo_anulacion = motivo
        deposito.fecha_anulacion = datetime.now()
        deposito.usuario_id = current_user.id
        deposito.fecha_actualizacion = datetime.now()
        db.session.commit()

        logger.warning(
            f"⚠️ Depósito ANULADO id={deposito_id} por usuario={current_user.username} "
            f"— motivo: {motivo}"
        )
        return jsonify({'success': True, 'message': 'Depósito anulado exitosamente'})

    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error al anular depósito: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    
@app.route('/depositos_bancarios/desconciliar/<int:deposito_id>', methods=['POST'])
@tenant_required
@login_required
@permisos_requeridos('finanzas', 'ver_depositos')
def desconciliar_deposito_bancario(deposito_id):
    """Desconcilia un depósito bancario. SOLO admin_cliente/super_admin."""
    try:
        # ✅ Rol: solo admin puede desconciliar (afecta contabilidad cerrada)
        rol = (current_user.rol or '').strip().lower()
        if rol not in ('admin_cliente', 'super_admin'):
            return jsonify({
                'success': False,
                'error': 'Solo un administrador puede desconciliar depósitos.'
            }), 403

        data = request.get_json() or {}
        motivo = (data.get('motivo') or '').strip()
        if not motivo:
            return jsonify({
                'success': False,
                'error': 'El motivo de desconciliación es obligatorio.'
            }), 400

        deposito = DepositoBancario.query.filter_by(
            id=deposito_id,
            panaderia_id=current_user.panaderia_id
        ).with_for_update().first()  # evita dos cambios simultáneos
        if not deposito:
            return jsonify({'success': False, 'error': 'Depósito no encontrado'}), 404

        if deposito.estado != 'CONCILIADO':
            return jsonify({
                'success': False,
                'error': f"Solo se pueden desconciliar depósitos CONCILIADOS (actual: {deposito.estado})."
            }), 400

        # Quitar del saldo exactamente lo que este depósito sumó al conciliarse
        saldo_actual = None
        aplicado = deposito.monto_aplicado_saldo or 0
        if aplicado:
            saldo_actual = mover_saldo_banco(
                deposito.panaderia_id, -aplicado,
                f"-${aplicado:,.0f} depósito #{deposito.id} desconciliado"
            )

        deposito.estado = 'REGISTRADO'
        deposito.fecha_conciliacion = None
        deposito.monto_aplicado_saldo = None
        deposito.motivo_desconciliacion = motivo
        deposito.fecha_desconciliacion = datetime.now()
        deposito.usuario_id = current_user.id
        deposito.fecha_actualizacion = datetime.now()
        db.session.commit()

        logger.warning(
            f"⚠️ Depósito DESCONCILIADO id={deposito_id} por usuario={current_user.username} "
            f"— motivo: {motivo}"
        )
        return jsonify({
            'success': True,
            'message': 'Depósito desconciliado exitosamente',
            'saldo_actual': saldo_actual
        })

    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error al desconciliar depósito: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500



@app.route('/depositos_bancarios/conciliar/<int:deposito_id>', methods=['POST'])
@tenant_required
@modulo_requerido('tesoreria')
@permisos_requeridos('finanzas', 'ver_depositos')

def conciliar_deposito_bancario(deposito_id):
    """Concilia un depósito REGISTRADO y suma su monto al saldo bancario."""
    try:
        deposito = DepositoBancario.query.filter_by(
            id=deposito_id,
            panaderia_id=current_user.panaderia_id
        ).with_for_update().first()  # evita conciliar dos veces con doble clic

        if not deposito:
            return jsonify({'success': False, 'error': 'Depósito no encontrado'}), 404

        if deposito.estado != 'REGISTRADO':
            return jsonify({
                'success': False,
                'error': f"Solo se pueden conciliar depósitos REGISTRADOS (actual: {deposito.estado})."
            }), 409

        saldo_actual = conciliar_y_sumar_al_saldo(deposito)
        deposito.usuario_id = current_user.id  # ✅ DT-nueva-MEDIA (9 Nov): auditoría
        deposito.fecha_actualizacion = datetime.now()
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Depósito conciliado exitosamente',
            'saldo_actual': saldo_actual
        })

    except Exception as e:
        db.session.rollback()
        logger.exception(f"Error al conciliar depósito {deposito_id}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/depositos_bancarios/estadisticas', methods=['GET'])
@tenant_required
@login_required
@permisos_requeridos('finanzas', 'ver_depositos')

def estadisticas_depositos_bancarios():
    """Obtiene estadísticas de depósitos bancarios"""
    try:
        # Obtener parámetros de filtro
        fecha_inicio = request.args.get('fecha_inicio')
        fecha_fin = request.args.get('fecha_fin')

        # Construir consulta base
        query = DepositoBancario.query.filter_by(panaderia_id=current_user.panaderia_id)
        query = query.filter(DepositoBancario.estado != 'ANULADO')   # ✅ excluye anulados

        if fecha_inicio and fecha_fin:
            fecha_inicio_dt = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
            fecha_fin_dt = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
            query = query.filter(DepositoBancario.fecha_deposito.between(fecha_inicio_dt, fecha_fin_dt))

        depositos = query.all()

        # Calcular estadísticas
        total_depositos = len(depositos)
        total_monto = sum(d.monto for d in depositos)
        depositos_conciliados = [d for d in depositos if d.estado == 'CONCILIADO']
        total_conciliados = len(depositos_conciliados)
        monto_conciliado = sum(d.monto for d in depositos_conciliados)

        # Por método de depósito
        por_metodo = {}
        for d in depositos:
            metodo = d.metodo_deposito or 'No especificado'
            if metodo not in por_metodo:
                por_metodo[metodo] = {'count': 0, 'monto': 0}
            por_metodo[metodo]['count'] += 1
            por_metodo[metodo]['monto'] += d.monto

        return jsonify({
            'success': True,
            'estadisticas': {
                'total_depositos': total_depositos,
                'total_monto': total_monto,
                'depositos_conciliados': total_conciliados,
                'monto_conciliado': monto_conciliado,
                'por_metodo': por_metodo,
                'porcentaje_conciliacion': (total_conciliados / total_depositos * 100) if total_depositos > 0 else 0
            }
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500
    

# ============================================ MODELO DE ACTIVOS FIJOS EN APP.PY ========================================================

# === RUTAS DE ACTIVOS FIJOS ===

@app.route('/activos_fijos')
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
@permisos_requeridos('activos', 'ver')
@permisos_requeridos('activos', 'ver')
def activos_fijos():
    """Gestión de activos fijos - Multi-tenant"""
    try:
        panaderia_id = current_user.panaderia_id
        
        activos = ActivoFijo.query.filter_by(panaderia_id=panaderia_id).all()
        
        def eliminado(a):
            return (a.estado or '').upper() in ('INACTIVO', 'BAJA')
        en_uso = [a for a in activos if not eliminado(a)]
        
        # Lo que pierden de valor cada mes: solo equipos que aún no llegan a su tope
        perdida_mensual = sum(a.calcular_depreciacion_mensual() for a in en_uso
                              if a.depreciacion_acumulada() < (a.valor_compra or 0) - (a.valor_residual or 0))
        
        # Más nuevos primero; los eliminados al final
        from datetime import date
        activos.sort(key=lambda a: a.fecha_compra or date.min, reverse=True)
        activos.sort(key=eliminado)
        
        return render_template('activos_fijos.html', 
                             activos=activos,
                             total_activos=len(en_uso),
                             total_eliminados=len(activos) - len(en_uso),
                             valor_total=sum(a.valor_actual() for a in en_uso),
                             activos_mantenimiento=len([a for a in en_uso if (a.estado or '').upper() == 'MANTENIMIENTO']),
                             perdida_mensual=perdida_mensual,
                             categorias=CATEGORIAS_ACTIVOS)
    except Exception as e:
        logger.error(f"❌ Error en activos_fijos: {e}")
        flash('Error al cargar activos fijos', 'error')
        return redirect(url_for('dashboard'))

@app.route('/registrar_activo', methods=['GET', 'POST'])
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
@permisos_requeridos('activos', 'gestionar')
def registrar_activo():
    """Registrar nuevo activo fijo - Multi-tenant"""
    if request.method == 'POST':
        try:
            nombre = request.form['nombre']
            categoria = request.form['categoria']
            descripcion = request.form['descripcion']
            numero_serie = request.form['numero_serie']
            fecha_compra = datetime.strptime(request.form['fecha_compra'], '%Y-%m-%d').date()
            proveedor = request.form['proveedor']
            valor_compra = float(request.form['valor_compra'])
            metodo_pago = request.form['metodo_pago']
            vida_util = int(request.form['vida_util'])
            valor_residual = float(request.form.get('valor_residual', 0))
            ubicacion = request.form['ubicacion']
            responsable = request.form['responsable']
            
            nuevo_activo = ActivoFijo(
                panaderia_id=current_user.panaderia_id,
                nombre=nombre,
                categoria=categoria,
                descripcion=descripcion,
                numero_serie=numero_serie,
                fecha_compra=fecha_compra,
                proveedor=proveedor,
                valor_compra=valor_compra,
                metodo_pago=metodo_pago,
                vida_util=vida_util,
                valor_residual=valor_residual,
                ubicacion=ubicacion,
                responsable=responsable,
                estado='ACTIVO'
            )
            
            db.session.add(nuevo_activo)
            db.session.commit()
            
            flash('✅ Activo registrado exitosamente', 'success')
            return redirect(url_for('activos_fijos'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'❌ Error al registrar activo: {str(e)}', 'error')
    
    return render_template('registrar_activo.html', 
                           categorias=CATEGORIAS_ACTIVOS,
                           vida_util_sugerida=VIDA_UTIL_SUGERIDA)



@app.route('/editar_activo/<int:id>', methods=['GET', 'POST'])
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
def editar_activo(id):
    """Editar activo fijo - Multi-tenant"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    activo = ActivoFijo.query.filter_by(panaderia_id=current_user.panaderia_id, id=id).first_or_404()
    
    if request.method == 'POST':
        try:
            activo.nombre = request.form['nombre']
            activo.categoria = request.form['categoria']
            activo.descripcion = request.form['descripcion']
            activo.numero_serie = request.form.get('numero_serie', '')
            activo.fecha_compra = datetime.strptime(request.form['fecha_compra'], '%Y-%m-%d').date()
            activo.proveedor = request.form.get('proveedor', '')
            activo.valor_compra = float(request.form['valor_compra'])
            activo.metodo_pago = request.form.get('metodo_pago', '')
            activo.vida_util = int(request.form.get('vida_util', 5))
            activo.valor_residual = float(request.form.get('valor_residual', 0))
            activo.ubicacion = request.form.get('ubicacion', '')
            activo.responsable = request.form.get('responsable', '')
            activo.estado = request.form['estado']
            
            db.session.commit()
            
            flash('✅ Activo actualizado exitosamente', 'success')
            return redirect(url_for('lista_activos'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'❌ Error al actualizar activo: {str(e)}', 'error')
    
    return render_template('editar_activo.html', 
                           activo=activo, 
                           categorias=CATEGORIAS_ACTIVOS,
                           vida_util_sugerida=VIDA_UTIL_SUGERIDA)

@app.route('/eliminar_activo/<int:id>', methods=['POST'])
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
def eliminar_activo(id):
    """Soft-delete: marca el activo como INACTIVO (mantiene trazabilidad)"""
    from sqlalchemy import text
    
    try:
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        # Verificar que el activo existe
        existe = db.session.execute(
            text(f"SELECT id, nombre FROM {schema_name}.activos_fijos WHERE id = :id AND panaderia_id = :pid"),
            {'id': id, 'pid': panaderia_id}
        ).fetchone()
        
        if not existe:
            return jsonify({'success': False, 'error': 'Activo no encontrado'}), 404
        
        # Soft-delete: marcar como INACTIVO
        db.session.execute(
            text(f"UPDATE {schema_name}.activos_fijos SET estado = 'INACTIVO' WHERE id = :id AND panaderia_id = :pid"),
            {'id': id, 'pid': panaderia_id}
        )
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Activo "{existe[1]}" marcado como INACTIVO. Puedes reactivarlo cuando quieras.'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error en eliminar_activo: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/reactivar_activo/<int:id>', methods=['POST'])
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
def reactivar_activo(id):
    """Reactivar un activo previamente marcado como INACTIVO"""
    from sqlalchemy import text
    
    try:
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        existe = db.session.execute(
            text(f"SELECT id, nombre FROM {schema_name}.activos_fijos WHERE id = :id AND panaderia_id = :pid"),
            {'id': id, 'pid': panaderia_id}
        ).fetchone()
        
        if not existe:
            return jsonify({'success': False, 'error': 'Activo no encontrado'}), 404
        
        db.session.execute(
            text(f"UPDATE {schema_name}.activos_fijos SET estado = 'ACTIVO' WHERE id = :id AND panaderia_id = :pid"),
            {'id': id, 'pid': panaderia_id}
        )
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Activo "{existe[1]}" reactivado exitosamente.'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error en reactivar_activo: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/activo/<int:activo_id>/mantenimientos')
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
def listar_mantenimientos(activo_id):
    """Listar mantenimientos de un activo"""
    from sqlalchemy import text
    
    try:
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        # ✅ OBTENER ACTIVO
        activo_result = db.session.execute(
            text(f"""
                SELECT id, nombre, estado FROM {schema_name}.activos_fijos 
                WHERE id = :activo_id AND panaderia_id = :panaderia_id
            """),
            {'activo_id': activo_id, 'panaderia_id': panaderia_id}
        ).fetchone()
        
        if not activo_result:
            flash('Activo no encontrado', 'error')
            return redirect(url_for('activos_fijos'))
        
        activo = {'id': activo_result[0], 'nombre': activo_result[1], 'estado': activo_result[2] or 'ACTIVO'}
        
        # ✅ OBTENER MANTENIMIENTOS
                # ✅ OBTENER MANTENIMIENTOS (por activo_fijo_id, no activo_id)
        mantenimientos_result = db.session.execute(
            text(f"""
                SELECT 
                    id, fecha_mantenimiento, tipo, descripcion, costo, tecnico
                FROM {schema_name}.historial_mantenimientos 
                WHERE activo_fijo_id = :activo_id AND panaderia_id = :panaderia_id
                ORDER BY fecha_mantenimiento DESC
            """),
            {'activo_id': activo_id, 'panaderia_id': panaderia_id}
        ).fetchall()
        
        # ✅ Convertir a lista de diccionarios
        mantenimientos = []
        for row in mantenimientos_result:
            mantenimientos.append({
                'id': row[0],
                'fecha_mantenimiento': row[1],
                'tipo': row[2],
                'descripcion': row[3] or 'Sin descripción',
                'costo': float(row[4]) if row[4] else 0,
                'tecnico': row[5] or 'No especificado'
            })
        
        return render_template('mantenimientos.html', 
                             activo=activo, 
                             mantenimientos=mantenimientos)
        
    except Exception as e:
        logger.error(f"❌ Error en listar_mantenimientos: {e}")
        import traceback
        traceback.print_exc()
        flash('Error al cargar los mantenimientos', 'error')
        return redirect(url_for('activos_fijos'))

@app.route('/activo/<int:activo_id>/mantenimiento/nuevo', methods=['GET', 'POST'])
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
def nuevo_mantenimiento(activo_id):
    """Agregar nuevo mantenimiento a un activo"""
    from datetime import datetime
    from sqlalchemy import text
    
    try:
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        # ✅ OBTENER ACTIVO CON SQL DIRECTO (EVITA PROBLEMAS DE SESIÓN)
        activo_result = db.session.execute(
            text(f"""
                SELECT id, nombre, estado FROM {schema_name}.activos_fijos 
                WHERE id = :activo_id AND panaderia_id = :panaderia_id
            """),
            {'activo_id': activo_id, 'panaderia_id': panaderia_id}
        ).fetchone()
        
        if not activo_result:
            flash('Activo no encontrado', 'error')
            return redirect(url_for('activos_fijos'))
        
        # Crear objeto para el template
        activo = {
            'id': activo_result[0],
            'nombre': activo_result[1],
            'estado': activo_result[2]
        }
        
        if request.method == 'POST':
            # ✅ OBTENER DATOS DEL FORMULARIO
            fecha_mantenimiento = datetime.strptime(request.form['fecha_mantenimiento'], '%Y-%m-%d').date()
            tipo = request.form['tipo']
            descripcion = request.form['descripcion']
            costo = max(float(request.form.get('costo') or 0), 0)  # vacío = sin costo
            tecnico = request.form.get('tecnico', '')
            notas = request.form.get('notas', '')
            
            # ✅ CREAR MANTENIMIENTO CON SQL DIRECTO
                        # ✅ CREAR MANTENIMIENTO CON SQL DIRECTO (usando activo_fijo_id)
            db.session.execute(
                text(f"""
                    INSERT INTO {schema_name}.historial_mantenimientos 
                    (activo_fijo_id, fecha_mantenimiento, tipo, descripcion, costo, tecnico, notas, panaderia_id)
                    VALUES (:activo_fijo_id, :fecha_mantenimiento, :tipo, :descripcion, :costo, :tecnico, :notas, :panaderia_id)
                """),
                {
                    'activo_fijo_id': activo_id,  # ← ✅ CAMBIO: activo_fijo_id
                    'fecha_mantenimiento': fecha_mantenimiento,
                    'tipo': tipo,
                    'descripcion': descripcion,
                    'costo': costo,
                    'tecnico': tecnico,
                    'notas': notas,
                    'panaderia_id': panaderia_id
                }
            )
            
            # ✅ SI CAMBIA ESTADO, ACTUALIZAR ACTIVO
            if 'cambiar_estado' in request.form:
                db.session.execute(
                    text(f"""
                        UPDATE {schema_name}.activos_fijos 
                        SET estado = 'MANTENIMIENTO' 
                        WHERE id = :activo_id AND panaderia_id = :panaderia_id
                    """),
                    {'activo_id': activo_id, 'panaderia_id': panaderia_id}
                )
            
            db.session.commit()
            
            flash(f'✅ Mantenimiento registrado para "{activo["nombre"]}"', 'success')
            return redirect(url_for('listar_mantenimientos', activo_id=activo_id))
        
        return render_template('nuevo_mantenimiento.html', activo=activo, now=datetime.now())
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error en nuevo_mantenimiento: {e}")
        import traceback
        traceback.print_exc()
        flash(f'Error al registrar mantenimiento: {str(e)}', 'error')
        return redirect(url_for('activos_fijos'))

@app.route('/mantenimiento/<int:id>/eliminar', methods=['POST'])
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
def eliminar_mantenimiento(id):
    """Eliminar un mantenimiento"""
    from sqlalchemy import text
    
    try:
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        # ✅ VERIFICAR QUE EL MANTENIMIENTO EXISTE
        check = db.session.execute(
            text(f"""
                SELECT activo_fijo_id FROM {schema_name}.historial_mantenimientos 
                WHERE id = :id AND panaderia_id = :panaderia_id
            """),
            {'id': id, 'panaderia_id': panaderia_id}
        ).fetchone()
        
        if not check:
            flash('Mantenimiento no encontrado', 'error')
            return redirect(url_for('activos_fijos'))
        
        activo_id = check[0]
        
        # ✅ ELIMINAR MANTENIMIENTO
        db.session.execute(
            text(f"""
                DELETE FROM {schema_name}.historial_mantenimientos 
                WHERE id = :id AND panaderia_id = :panaderia_id
            """),
            {'id': id, 'panaderia_id': panaderia_id}
        )
        
        db.session.commit()
        
        flash('✅ Mantenimiento eliminado', 'success')
        return redirect(url_for('listar_mantenimientos', activo_id=activo_id))
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error en eliminar_mantenimiento: {e}")
        flash('Error al eliminar mantenimiento', 'error')
        return redirect(url_for('activos_fijos'))


@app.route('/mantenimiento/<int:id>/detalle')
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
def detalle_mantenimiento(id):
    """Ver detalle de un mantenimiento"""
    from sqlalchemy import text
    
    try:
        panaderia_id = current_user.panaderia_id
        schema_name = f"tenant_{panaderia_id}"
        
        # ✅ OBTENER MANTENIMIENTO CON SQL DIRECTO
        result = db.session.execute(
            text(f"""
                SELECT 
                    hm.id, hm.activo_fijo_id, hm.fecha_mantenimiento, hm.tipo, 
                    hm.descripcion, hm.costo, hm.tecnico, hm.notas,
                    af.nombre as activo_nombre, af.estado as activo_estado
                FROM {schema_name}.historial_mantenimientos hm
                LEFT JOIN {schema_name}.activos_fijos af ON hm.activo_fijo_id = af.id
                WHERE hm.id = :id AND hm.panaderia_id = :panaderia_id
            """),
            {'id': id, 'panaderia_id': panaderia_id}
        ).fetchone()
        
        if not result:
            flash('Mantenimiento no encontrado', 'error')
            return redirect(url_for('activos_fijos'))
        
        # ✅ Guardar activo_id para usarlo en caso de error
        activo_id = result[1]
        
        # ✅ Crear objeto con estructura que espera el template
        mantenimiento = {
            'id': result[0],
            'activo_fijo_id': result[1],
            'fecha_mantenimiento': result[2],
            'tipo': result[3],
            'descripcion': result[4] or 'Sin descripción',
            'costo': float(result[5]) if result[5] else 0,
            'tecnico': result[6] or 'No especificado',
            'notas': result[7] or 'Sin notas',
            'activo_nombre': result[8] or 'Activo',
            'activo': {  # ✅ Para el template
                'nombre': result[8] or 'Activo',
                'estado': result[9] or 'ACTIVO'
            },
            'fecha_registro': result[2]  # ✅ Para el template
        }
        
        return render_template('detalle_mantenimiento.html', mantenimiento=mantenimiento)
        
    except Exception as e:
        logger.error(f"❌ Error en detalle_mantenimiento: {e}")
        import traceback
        traceback.print_exc()
        flash('Error al cargar detalle del mantenimiento', 'error')
        # ✅ Usar 'id' que viene de la URL como fallback
        return redirect(url_for('listar_mantenimientos', activo_id=id))
    
    
@app.route('/lista_activos')
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
@permisos_requeridos('activos', 'ver')
def lista_activos():
    """Lista completa de activos fijos - Multi-tenant"""
    try:
        activos = ActivoFijo.query.filter_by(panaderia_id=current_user.panaderia_id).order_by(ActivoFijo.fecha_compra.desc()).all()
        return render_template('lista_activos.html', activos=activos, categorias=CATEGORIAS_ACTIVOS)
    except Exception as e:
        logger.error(f"❌ Error en lista_activos: {e}")
        flash('Error al cargar la lista de activos', 'error')
        return redirect(url_for('activos_fijos'))

@app.route('/activo/<int:id>')
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
@permisos_requeridos('activos', 'ver')
def ficha_activo(id):
    """Ficha de un equipo: solo lectura, con sus cifras y últimos mantenimientos"""
    from sqlalchemy import text
    try:
        panaderia_id = current_user.panaderia_id
        activo = ActivoFijo.query.filter_by(id=id, panaderia_id=panaderia_id).first()
        if not activo:
            flash('No encontramos ese equipo', 'error')
            return redirect(url_for('activos_fijos'))
        
        estado = (activo.estado or 'ACTIVO').upper()
        if estado in ('INACTIVO', 'BAJA'):
            estado_texto = 'Eliminado'
        elif estado == 'MANTENIMIENTO':
            estado_texto = 'Mantenimiento'
        else:
            estado_texto = 'En uso'
        
        pagado = activo.valor_compra or 0
        perdido = activo.depreciacion_acumulada()
        
        schema_name = f"tenant_{panaderia_id}"
        filas = db.session.execute(
            text(f"""
                SELECT id, fecha_mantenimiento, tipo, descripcion, costo
                FROM {schema_name}.historial_mantenimientos
                WHERE activo_fijo_id = :activo_id AND panaderia_id = :panaderia_id
                ORDER BY fecha_mantenimiento DESC
            """),
            {'activo_id': id, 'panaderia_id': panaderia_id}
        ).fetchall()
        mantenimientos = [{'id': r[0], 'fecha': r[1], 'tipo': r[2] or '',
                           'descripcion': r[3] or '', 'costo': float(r[4] or 0)} for r in filas]
        
        return render_template('ficha_activo.html',
                             activo=activo,
                             categoria=CATEGORIAS_ACTIVOS.get(activo.categoria, activo.categoria),
                             estado_texto=estado_texto,
                             pagado=pagado,
                             perdido=perdido,
                             hoy=pagado - perdido,
                             porcentaje=perdido / pagado * 100 if pagado else 0,
                             mantenimientos=mantenimientos[:5],
                             total_mantenimientos=len(mantenimientos),
                             gasto_mantenimientos=sum(m['costo'] for m in mantenimientos))
    except Exception as e:
        logger.error(f"❌ Error en ficha_activo: {e}")
        flash('Error al abrir la ficha del equipo', 'error')
        return redirect(url_for('activos_fijos'))

@app.route('/reporte_activos')
@licencia_premium_requerida()
@login_required
@tenant_required
@modulo_requerido('activos')
@permisos_requeridos('activos', 'ver')
def reporte_activos():
    """Reporte de activos fijos - Multi-tenant. Las gráficas se dibujan en el navegador."""
    try:
        panaderia_id = current_user.panaderia_id
        
        from models import ConfiguracionSistema
        config_sistema = ConfiguracionSistema.query.filter_by(panaderia_id=panaderia_id).first()
        nit_empresa = (config_sistema.nit_empresa or '') if config_sistema else ''
        
        todos = ActivoFijo.query.filter_by(panaderia_id=panaderia_id).all()
        # "Inactivo" = eliminado (se guarda para no perder el rastro): no suma
        eliminados = [a for a in todos if (a.estado or '').upper() in ('INACTIVO', 'BAJA')]
        activos = [a for a in todos if a not in eliminados]
        
        filas = []
        for a in activos:
            perdido = a.depreciacion_acumulada()
            filas.append({
                'nombre': a.nombre,
                'categoria': CATEGORIAS_ACTIVOS.get(a.categoria, a.categoria),
                'estado': 'Mantenimiento' if (a.estado or '').upper() == 'MANTENIMIENTO' else 'En uso',
                'fecha_compra': a.fecha_compra,
                'pagado': a.valor_compra or 0,
                'perdido': perdido,
                'hoy': (a.valor_compra or 0) - perdido,
                'porcentaje': perdido / a.valor_compra * 100 if a.valor_compra else 0,
            })
        filas.sort(key=lambda f: (-f['pagado'], sin_tildes(f['nombre'])))
        
        total_pagado = sum(f['pagado'] for f in filas)
        total_perdido = sum(f['perdido'] for f in filas)
        total_hoy = total_pagado - total_perdido
        
        categorias = {}
        for f in filas:
            c = categorias.setdefault(f['categoria'], {'nombre': f['categoria'], 'cantidad': 0, 'pagado': 0, 'hoy': 0})
            c['cantidad'] += 1
            c['pagado'] += f['pagado']
            c['hoy'] += f['hoy']
        lista_categorias = sorted(categorias.values(), key=lambda c: -c['pagado'])
        for c in lista_categorias:
            c['porcentaje'] = c['pagado'] / total_pagado * 100 if total_pagado else 0
        
        estados = {'En uso': sum(f['estado'] == 'En uso' for f in filas),
                   'Mantenimiento': sum(f['estado'] == 'Mantenimiento' for f in filas)}
        
        return render_template('reporte_activos.html',
                             nit_empresa=nit_empresa,
                             filas=filas,
                             categorias=lista_categorias,
                             estados=estados,
                             total_pagado=total_pagado,
                             total_perdido=total_perdido,
                             total_hoy=total_hoy,
                             eliminados=len(eliminados),
                             total_eliminados=sum(a.valor_compra or 0 for a in eliminados),
                             generado=datetime.now())
    except Exception as e:
        logger.error(f"❌ Error en reporte_activos: {e}")
        flash('Error al generar reporte de activos', 'error')
        return redirect(url_for('activos_fijos'))

@app.route('/api/activos_metrics')
@login_required
@tenant_required
@modulo_requerido('activos')
def api_activos_metrics():
    """API de métricas de activos - Multi-tenant"""
    try:
        activos = ActivoFijo.query.filter_by(panaderia_id=current_user.panaderia_id).all()
        
        metrics = {
            'total_activos': len(activos),
            'valor_total': sum(activo.valor_actual() for activo in activos),
            'activos_mantenimiento': len([a for a in activos if a.estado == 'MANTENIMIENTO']),
            'proxima_depreciacion': 0
        }
        
        return jsonify(metrics)
    except Exception as e:
        logger.error(f"❌ Error en api_activos_metrics: {e}")
        return jsonify({'error': str(e)}), 500

#========================================= 🆕 RUTAS PARA GESTIÓN DE USUARIOS==================================================
#========================================= 🆕 RUTAS PARA GESTIÓN DE USUARIOS==================================================
@app.route('/gestion_usuarios')
@licencia_premium_requerida()
@permisos_requeridos('usuarios', 'ver')
@permisos_requeridos('usuarios', 'ver')
@login_required
def gestion_usuarios():
    """Gestión de usuarios de la panadería actual"""
    try:
        if 'user_id' not in session:
            return redirect(url_for('login'))
        
        # ✅ VERIFICACIÓN SEGURA DE ROL
        if not hasattr(current_user, 'rol') or current_user.rol != 'admin_cliente':
            flash('No tienes permisos para gestionar usuarios', 'error')
            return redirect(url_for('dashboard'))
        
        panaderia_actual_id = current_user.panaderia_id
        
        # =============================================
        # ✅ PASO 1: OBTENER CONFIGURACIÓN DEL SCHEMA DEL TENANT
        # =============================================
        panaderia_actual = obtener_configuracion_panaderia_segura(panaderia_actual_id)
        
        if not panaderia_actual:
            flash('Error: No se encontró información de la panadería', 'error')
            return redirect(url_for('dashboard'))
        
        # =============================================
        # ✅ PASO 2: OBTENER USUARIOS CON SQL DIRECTO (SIN DEPENDENCIA DE SCHEMA)
        # =============================================
        from sqlalchemy import text
        
        schema_name = f"tenant_{panaderia_actual_id}"
        
        # ✅ SQL directo con schema explícito (NO usa SET search_path)
        result = db.session.execute(
            text(f"""
                SELECT id, username, nombre_completo, email, rol, activo, fecha_creacion, panaderia_id
                FROM {schema_name}.usuarios 
                WHERE panaderia_id = :panaderia_id
            """),
            {'panaderia_id': panaderia_actual_id}
        ).fetchall()
        
        # ✅ Convertir resultados a diccionarios
        usuarios_data = []
        for row in result:
            usuarios_data.append({
                'id': row[0],
                'username': row[1],
                'nombre_completo': row[2],
                'email': row[3] or '',
                'rol': row[4],
                'activo': row[5],
                'fecha_creacion': row[6],
                'panaderia_id': row[7]
            })
        
        # =============================================
        # 🆕 CALCULAR DATOS DE LICENCIA
        # =============================================
        from datetime import date
        
        tipos_licencia_map = {
            'local': 'LOCAL (Permanente)',
            'basico': 'BÁSICA',
            'nube_basica': 'BÁSICA',
            'premium': 'PREMIUM',
            'nube_premium': 'PREMIUM',
            'empresarial': 'EMPRESARIAL'
        }
        
        tipo_licencia_raw = panaderia_actual.tipo_licencia or 'local'
        tipo_mostrar = tipos_licencia_map.get(tipo_licencia_raw, tipo_licencia_raw.upper())
        
        datos_licencia = {
            'tipo': tipo_mostrar,
            'tipo_raw': tipo_licencia_raw,
            'max_usuarios': panaderia_actual.max_usuarios or 3,
            'fecha_expiracion': None,
            'dias_restantes': None,
            'estado': 'activa',
            'alerta': None,
            'color': 'success'
        }
        
        if panaderia_actual.fecha_expiracion:
            fecha_exp = panaderia_actual.fecha_expiracion
            datos_licencia['fecha_expiracion'] = fecha_exp
            
            if isinstance(fecha_exp, str):
                fecha_exp = datetime.strptime(fecha_exp, '%Y-%m-%d').date()
            
            hoy = date.today()
            dias = (fecha_exp - hoy).days
            datos_licencia['dias_restantes'] = dias
            
            if dias < 0:
                datos_licencia['estado'] = 'expirada'
                datos_licencia['color'] = 'danger'
                datos_licencia['alerta'] = f'🔴 LICENCIA EXPIRADA (hace {abs(dias)} días)'
            elif dias == 0:
                datos_licencia['estado'] = 'por_vencer'
                datos_licencia['color'] = 'warning'
                datos_licencia['alerta'] = '⚠️ ¡Tu licencia vence HOY!'
            elif dias <= 7:
                datos_licencia['estado'] = 'por_vencer'
                datos_licencia['color'] = 'warning'
                datos_licencia['alerta'] = f'⚠️ Tu licencia vence en {dias} días'
            elif dias <= 30:
                datos_licencia['estado'] = 'por_vencer'
                datos_licencia['color'] = 'info'
                datos_licencia['alerta'] = f'ℹ️ Tu licencia vence en {dias} días'
            else:
                datos_licencia['estado'] = 'activa'
                datos_licencia['color'] = 'success'
                datos_licencia['alerta'] = f'✅ Licencia activa - Vence en {dias} días'
        else:
            datos_licencia['estado'] = 'permanente'
            datos_licencia['color'] = 'secondary'
            datos_licencia['alerta'] = '🔒 Licencia Local (Permanente)'
        
        return render_template('gestion_usuarios.html',
                             usuarios=usuarios_data,
                             panaderia_actual=panaderia_actual,
                             datos_licencia=datos_licencia)
                             
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ ERROR en gestión_usuarios: {e}")
        import traceback
        traceback.print_exc()
        flash('Error interno del servidor', 'error')
        return redirect(url_for('dashboard'))
    
    

@app.route('/editar_usuario/<int:usuario_id>', methods=['GET', 'POST'])
@licencia_premium_requerida()
@login_required
@permisos_requeridos('usuarios', 'gestionar')
def editar_usuario(usuario_id):
    """Editar usuario existente"""
    usuario = Usuario.query.filter_by(id=usuario_id, panaderia_id=current_user.panaderia_id).first_or_404()
    
    if request.method == 'POST':
        try:
            usuario.nombre_completo = request.form['nombre_completo']
            usuario.email = request.form.get('email', '')
            usuario.telefono = request.form.get('telefono', '')
            usuario.rol = request.form['rol']
            usuario.activo = 'activo' in request.form
            
            # Si se proporcionó nueva contraseña
            nueva_password = request.form.get('nueva_password', '')
            if nueva_password:
                usuario.set_password(nueva_password)
            
            db.session.commit()
            flash(f'✅ Usuario {usuario.username} actualizado', 'success')
            return redirect(url_for('gestion_usuarios'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'❌ Error al actualizar usuario: {str(e)}', 'error')
    
    return render_template('editar_usuario.html', usuario=usuario)

@app.route('/toggle_usuario/<int:usuario_id>', methods=['POST'])
@login_required
@permisos_requeridos('usuarios', 'gestionar')
def toggle_usuario(usuario_id):
    """Activar/desactivar usuario"""
    if usuario_id == current_user.id:
        flash('❌ No puedes desactivar tu propio usuario', 'error')
        return redirect(url_for('gestion_usuarios'))
    
    usuario = Usuario.query.filter_by(id=usuario_id, panaderia_id=current_user.panaderia_id).first_or_404()
    usuario.activo = not usuario.activo
    
    estado = "activado" if usuario.activo else "desactivado"
    db.session.commit()
    
    flash(f'✅ Usuario {usuario.username} {estado}', 'success')
    return redirect(url_for('gestion_usuarios'))

# 🆕 RUTA PARA PERFIL DE USUARIO
@app.route('/mi_perfil', methods=['GET', 'POST'])
@login_required
def mi_perfil():
    """Perfil del usuario actual"""
    if request.method == 'POST':
        try:
            current_user.nombre_completo = request.form['nombre_completo']
            current_user.email = request.form.get('email', '')
            current_user.telefono = request.form.get('telefono', '')

            # Cambio de contraseña
            # ✅ Fix de raíz (1 Nov 2026): current_user ya es attached gracias a
            # db.session.merge() en load_user (L~1546 y ~1572). Por eso
            # current_user.set_password() + db.session.commit() persiste
            # correctamente. Sin necesidad de SQL directo.
            nueva_password = request.form.get('nueva_password', '')
            if nueva_password:
                password_actual = request.form.get('password_actual', '')
                if not password_actual:
                    flash('❌ Debes ingresar tu contraseña actual para cambiarla', 'error')
                    return redirect(url_for('mi_perfil'))
                if not check_password_hash(current_user.password_hash, password_actual):
                    flash('❌ La contraseña actual es incorrecta', 'error')
                    return redirect(url_for('mi_perfil'))
                if len(nueva_password) < 6:
                    flash('❌ La nueva contraseña debe tener al menos 6 caracteres', 'error')
                    return redirect(url_for('mi_perfil'))
                current_user.set_password(nueva_password)
                flash('✅ Contraseña actualizada correctamente', 'success')

            db.session.commit()
            flash('✅ Perfil actualizado correctamente', 'success')
            return redirect(url_for('mi_perfil'))

        except Exception as e:
            db.session.rollback()
            flash(f'❌ Error al actualizar perfil: {str(e)}', 'error')

    # ✅ Obtener configuración de licencia para mostrar en el perfil
    from datetime import date
    config = obtener_configuracion_panaderia_segura(current_user.panaderia_id)
    return render_template('mi_perfil.html', config=config, hoy=date.today())

# 🆕 RUTAS PARA GESTIÓN DE PERMISOS - AGREGAR DESPUÉS DE LAS RUTAS DE USUARIOS EXISTENTES

@app.route('/gestionar_permisos/<int:usuario_id>')
@login_required
def gestionar_permisos(usuario_id):
    """Interfaz para gestionar permisos de usuario"""
    # Solo administradores pueden gestionar permisos
    if not current_user.tiene_permiso('usuarios', 'gestionar'):
        flash('❌ No tienes permisos para gestionar permisos', 'error')
        return redirect(url_for('dashboard'))
    
    usuario = Usuario.query.filter_by(id=usuario_id, panaderia_id=current_user.panaderia_id).first_or_404()
    return render_template('gestionar_permisos.html', usuario=usuario)

@app.route('/guardar_permisos/<int:usuario_id>', methods=['POST'])
@login_required
def guardar_permisos(usuario_id):
    """Guardar permisos personalizados"""
    try:
        # Verificar permisos
        if not current_user.tiene_permiso('usuarios', 'gestionar'):
            flash('❌ No tienes permisos para gestionar permisos', 'error')
            return redirect(url_for('dashboard'))
        
        usuario = Usuario.query.filter_by(id=usuario_id, panaderia_id=current_user.panaderia_id).first_or_404()
        
        # Eliminar permisos existentes del usuario
        from models import PermisoUsuario
        PermisoUsuario.query.filter_by(usuario_id=usuario_id).delete()
        
        # Procesar nuevos permisos del formulario
        for key, value in request.form.items():
            if key.startswith('permiso_'):
                # Formato: permiso_modulo_accion
                partes = key.split('_')
                if len(partes) >= 3:
                    modulo = partes[1]
                    accion = partes[2]
                    
                    permiso = PermisoUsuario(
                        panaderia_id=current_user.panaderia_id,  # ✅ FIX DT-20: multi-tenant
                        usuario_id=usuario_id,
                        modulo=modulo,
                        accion=accion,
                        permitido=True
                    )
                    db.session.add(permiso)
        
        db.session.commit()
        flash(f'✅ Permisos de {usuario.username} actualizados correctamente', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Error al guardar permisos: {str(e)}', 'error')
        logger.info(f"Error guardando permisos: {e}")
    
    return redirect(url_for('gestion_usuarios'))

# =============================================
# 🆕 RUTAS PARA GESTIÓN DE CLIENTES (SUSCRIPCIONES)
# =============================================

@app.route('/gestion_clientes')
@login_required
@solo_super_admin
@modulo_requerido('gestion_clientes')
@permisos_requeridos('clientes', 'ver')
def gestion_clientes():
    """Panel de gestión de clientes/suscripciones"""
    from models import Tenant
    from sqlalchemy import text
    from datetime import date
    
    def calcular_dias_restantes(fecha_exp):
        """Calcula los días restantes hasta la fecha de expiración"""
        if not fecha_exp:
            return None
        try:
            if isinstance(fecha_exp, str):
                from datetime import datetime
                fecha_exp = datetime.strptime(fecha_exp, '%Y-%m-%d').date()
            dias = (fecha_exp - date.today()).days
            return max(0, dias)
        except Exception as e:
            logger.warning(f"⚠️ Error calculando días: {e}")
            return None
    
    # ✅ Obtener todos los tenants
    tenants = Tenant.query.order_by(Tenant.id.desc()).all()
    
    # ✅ Combinar datos de Tenant con ConfiguracionPanaderia (usando SQL DIRECTO)
    configuraciones = []
    
    for tenant in tenants:
        schema_name = f"tenant_{tenant.id}"
        
        try:
            # ✅ Usar SQL DIRECTO para obtener la configuración del schema del tenant
            result = db.session.execute(
                text(f"""
                    SELECT id, panaderia_id, nombre_panaderia, tipo_licencia, max_usuarios, fecha_expiracion
                    FROM {schema_name}.configuracion_panaderia 
                    WHERE panaderia_id = :panaderia_id
                """),
                {'panaderia_id': tenant.id}
            ).fetchone()
            
            if result:
                # ✅ Configuración encontrada en el schema del tenant
                tipo_licencia = result[3] if result[3] else 'local'
                max_usuarios = result[4] if result[4] else 3
                fecha_expiracion = result[5]
                
                logger.info(f"✅ Tenant {tenant.id}: {tenant.nombre} - Licencia: {tipo_licencia}")
            else:
                # ⚠️ No hay configuración en el schema del tenant
                logger.warning(f"⚠️ Tenant {tenant.id}: {tenant.nombre} - SIN CONFIGURACIÓN")
                tipo_licencia = 'local'
                max_usuarios = 3
                fecha_expiracion = None
            
            # ✅ Crear objeto combinado con días reales
            configuraciones.append({
                'id': tenant.id,
                'panaderia_id': tenant.id,
                'nombre': result[2] if result and result[2] else tenant.nombre,   # ✅ Lee de configuracion_panaderia
                'plan': tipo_licencia,
                'tipo_licencia': tipo_licencia,
                'activo': tenant.activo,
                'fecha_expiracion': fecha_expiracion,
                'max_usuarios': max_usuarios,
                'dias_para_expiracion': calcular_dias_restantes(fecha_expiracion)
            })
            
        except Exception as e:
            logger.error(f"   ❌ Error obteniendo configuración para tenant {tenant.id}: {e}")
            # Fallback: usar datos por defecto
            configuraciones.append({
                'id': tenant.id,
                'panaderia_id': tenant.id,
                'nombre': tenant.nombre,
                'plan': 'local',
                'tipo_licencia': 'local',
                'activo': tenant.activo,
                'fecha_expiracion': None,
                'max_usuarios': 3,
                'dias_para_expiracion': None
            })
    
    # ✅ Calcular métricas
    clientes_activos = sum(1 for t in tenants if t.activo)
    clientes_por_vencer = 0
    clientes_vencidos = sum(1 for t in tenants if not t.activo)
    total_clientes = len(tenants)
    
    return render_template('gestion_clientes.html',
                         configuraciones=configuraciones,
                         clientes_activos=clientes_activos,
                         clientes_por_vencer=clientes_por_vencer,
                         clientes_vencidos=clientes_vencidos,
                         total_clientes=total_clientes)

@app.route('/crear_cliente', methods=['POST'])
@login_required
@solo_super_admin
@modulo_requerido('sistema')
@permisos_requeridos('clientes', 'gestionar')
def crear_cliente():
    """Crear un nuevo cliente/panadería con usuarios automáticos"""
    
    from models import Usuario
    import secrets
    import string
    import sqlite3
    import os
    import shutil
    from sqlalchemy import text
    
    try:
        # Obtener datos del formulario
        nombre_panaderia = request.form.get('nombre_panaderia')
        telefono_contacto = request.form.get('telefono_contacto')
        direccion = request.form.get('direccion')
        tipo_licencia = request.form.get('tipo_licencia')
        max_usuarios = int(request.form.get('max_usuarios', 3))
        fecha_expiracion = request.form.get('fecha_expiracion')
        dias_gracia = int(request.form.get('dias_gracia', 7))
        razon_social = request.form.get('razon_social')
        nit = request.form.get('nit')
        
        # Generar subdominio para la BD del tenant
        subdominio = nombre_panaderia.lower().replace(' ', '_').replace('-', '_')[:20]
        subdominio = ''.join(c for c in subdominio if c.isalnum() or c == '_')
        email_admin = f"admin_{subdominio}@panaderias.com"
        
        # GENERAR CONTRASEÑA TEMPORAL
        def generar_contrasena_temporal():
            # ✅ Sin caracteres ambiguos: I, l, 1, O, 0
            caracteres = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789!@#$%"
            return ''.join(secrets.choice(caracteres) for _ in range(10))
        
        contrasena_temp = generar_contrasena_temporal()
        
        # =============================================
        # PASO 1: CREAR TENANT SAAS (OBTIENE ID Y CREA CONFIGURACIÓN)
        # =============================================
        exito, mensaje, tenant_id = crear_tenant_saas(
            nombre_panaderia, 
            subdominio, 
            email_admin, 
            max_usuarios,
            fecha_expiracion,
            contrasena_temp,
            tipo_licencia 
        )
        
        if not exito:
            flash(f'❌ Error al crear tenant SaaS: {mensaje}', 'error')
            return redirect(url_for('gestion_clientes'))
        
        logger.info(f"✅ SaaS: Tenant {nombre_panaderia} creado exitosamente (ID: {tenant_id})")
        
       # =============================================
        # ✅ PASO 2: OBTENER CONFIGURACIÓN DEL SCHEMA DEL TENANT
        # =============================================
        config_existente = obtener_configuracion_panaderia_segura(tenant_id)

        if not config_existente:
            flash(f'❌ Error: Configuración no encontrada para tenant {tenant_id}', 'error')
            return redirect(url_for('gestion_clientes'))

        panaderia_id = config_existente.panaderia_id  # ✅ FIX: usar panaderia_id del objeto, no el id (PK de la tabla)
        logger.info(f"✅ Configuración existente encontrada: panaderia_id={panaderia_id} (tenant_id={tenant_id})")
        
        # =============================================
        # PASO 3: CREAR USUARIOS AUTOMÁTICAMENTE
        # =============================================
        usuarios_base = []

        usuarios_base.append({
            'username': f'admin_{tenant_id}',
            'rol': 'admin_cliente',
            'nombre': f'Administrador {nombre_panaderia}'
        })

        if max_usuarios >= 2:
            usuarios_base.append({
                'username': f'super_{tenant_id}',
                'rol': 'supervisor', 
                'nombre': f'Supervisor {nombre_panaderia}'
            })

        if max_usuarios >= 3:
            usuarios_base.append({
                'username': f'cajero_{tenant_id}',
                'rol': 'cajero',
                'nombre': f'Cajero Principal {nombre_panaderia}'
            })
        
        # =============================================
        # ✅ LEGADO SQLITE ELIMINADO (2026-09-16)
        # =============================================
        # Los usuarios se crean SOLO en PostgreSQL (schema del tenant).
        # El bloque anterior escribía usuarios en SQLite pero nadie los leía.
        # Eliminado durante la migración completa a PostgreSQL multi-tenant.
        
        # =============================================
        # ✅ PASO 5: CREAR USUARIOS EN POSTGRESQL (schema del tenant)
        # =============================================
        # NOTA: crear_tenant_saas() YA creó los usuarios en el schema del tenant.
        # Este bloque es defensivo: verifica e inserta solo si faltan (ON CONFLICT DO NOTHING).
        logger.info(f"📝 Verificando usuarios en PostgreSQL (schema tenant_{tenant_id})...")
        schema_name = f"tenant_{tenant_id}"
        
        for user_data in usuarios_base:
            try:
                result = db.session.execute(
                    text(f"""
                        INSERT INTO {schema_name}.usuarios 
                        (username, password_hash, nombre_completo, rol, activo, panaderia_id, tenant_id)
                        VALUES 
                        (:username, :password_hash, :nombre_completo, :rol, :activo, :panaderia_id, :tenant_id)
                        ON CONFLICT (username) DO NOTHING
                    """),
                    {
                        'username': user_data['username'],
                        'password_hash': generate_password_hash(contrasena_temp),
                        'nombre_completo': user_data['nombre'],
                        'rol': user_data['rol'],
                        'activo': True,
                        'panaderia_id': panaderia_id,
                        'tenant_id': tenant_id
                    }
                )
                if result.rowcount > 0:
                    logger.info(f"   ✅ Usuario creado en PostgreSQL: {user_data['username']}")
                else:
                    logger.info(f"   ℹ️ Usuario ya existía en PostgreSQL: {user_data['username']}")
            except Exception as e:
                logger.warning(f"   ⚠️ Error creando usuario {user_data['username']} en PostgreSQL: {e}")
        
        db.session.commit()
        logger.info(f"✅ Usuarios verificados en PostgreSQL para tenant {tenant_id}")
        
        # =============================================
        # ⚠️ COMENTADO: PASO 6 - VERIFICAR EN BD PRINCIPAL
        # =============================================
        # Este paso está comentado porque los usuarios deben crearse SOLO en el schema del tenant.
        # El código original causaba problemas de duplicación.
        
    
        
        # Mensaje de éxito
        # Reemplazar el flash con:
        flash(
            f'✅ Cliente "{nombre_panaderia}" creado exitosamente | '
            f'👥 Usuarios: {", ".join([u["username"] for u in usuarios_base])} | '
            f'🔑 Contraseña: {contrasena_temp} | '
            f'🏪 Tenant SaaS: {subdominio} | '
            f'💡 Cambiar contraseña al primer inicio',
            'success'
        )
        
    except Exception as e:
        db.session.rollback()
        flash(f'❌ Error al crear cliente: {str(e)}', 'error')
        logger.error(f"❌ Error en crear_cliente: {e}")
        import traceback
        traceback.print_exc()
    
    return redirect(url_for('gestion_clientes'))

logger.info("✅ Ruta /cambiar_licencia registrada")
# =============================================
# 🆕 CAMBIAR LICENCIA DE UN TENANT
# =============================================
@app.route('/cambiar_licencia/<int:tenant_id>', methods=['POST'])
@login_required
@solo_super_admin
@permisos_requeridos('clientes', 'gestionar')
def cambiar_licencia(tenant_id):
    """Cambia el tipo de licencia de un tenant y crea usuarios faltantes"""
    from sqlalchemy import text
    from werkzeug.security import generate_password_hash
    import secrets
    import string
    
    try:
        # ✅ Verificar permisos
        if not hasattr(current_user, 'is_authenticated') or not current_user.is_authenticated:
            return jsonify({'success': False, 'error': 'No autenticado'}), 401
            
        if not hasattr(current_user, 'rol') or current_user.rol != 'super_admin':
            return jsonify({'success': False, 'error': 'No autorizado'}), 403
        
        data = request.get_json()
        nuevo_tipo = data.get('tipo_licencia')
        
        if not nuevo_tipo:
            return jsonify({'success': False, 'error': 'Tipo de licencia requerido'}), 400
        
        # ✅ Obtener configuración actual usando SQL DIRECTO
        schema_name = f"tenant_{tenant_id}"
        
        # 🔍 Buscar configuración en el schema del tenant
        result = db.session.execute(
            text(f"""
                SELECT id, panaderia_id, nombre_panaderia, tipo_licencia, max_usuarios
                FROM {schema_name}.configuracion_panaderia 
                WHERE panaderia_id = :panaderia_id
            """),
            {'panaderia_id': tenant_id}
        ).fetchone()
        
        if not result:
            return jsonify({'success': False, 'error': 'Tenant no encontrado'}), 404
        
        # ✅ Extraer datos
        config_id = result[0]
        panaderia_id = result[1]
        nombre_panaderia = result[2]
        old_tipo = result[3]
        max_usuarios = result[4]
        
        logger.info(f"✅ Configuración encontrada: {nombre_panaderia} (Licencia: {old_tipo})")
        
        # ✅ Actualizar tipo de licencia y max_usuarios
        nuevo_max_usuarios = 3 if nuevo_tipo in ['nube_premium', 'premium'] else 1
        
        # 🔍 Verificar que el registro existe antes de actualizar
        check = db.session.execute(
            text(f"""
                SELECT id FROM {schema_name}.configuracion_panaderia 
                WHERE panaderia_id = :panaderia_id
            """),
            {'panaderia_id': tenant_id}
        ).fetchone()
        
        if not check:
            logger.error(f"❌ No se encontró configuración para tenant {tenant_id}")
            return jsonify({'success': False, 'error': 'Configuración no encontrada'}), 404
        
        logger.info(f"✅ Registro encontrado. Actualizando licencia de {old_tipo} a {nuevo_tipo}...")
        
        # ✅ Ejecutar UPDATE
        result = db.session.execute(
            text(f"""
                UPDATE {schema_name}.configuracion_panaderia 
                SET tipo_licencia = :tipo_licencia, 
                    max_usuarios = :max_usuarios,
                    fecha_actualizacion = NOW()
                WHERE panaderia_id = :panaderia_id
                RETURNING id
            """),
            {
                'tipo_licencia': nuevo_tipo,
                'max_usuarios': nuevo_max_usuarios,
                'panaderia_id': tenant_id
            }
        )
        
        # ✅ Verificar que se actualizó al menos una fila
        updated = result.fetchone()
        if not updated:
            logger.error(f"❌ No se pudo actualizar la configuración para tenant {tenant_id}")
            return jsonify({'success': False, 'error': 'Error al actualizar configuración'}), 500
        
        logger.info(f"✅ Configuración actualizada correctamente (ID: {updated[0]})")
        
        # ✅ Sincronizar public.tenants.plan (espejo para el panel maestro dev_master)
        plan_publico = 'premium' if nuevo_tipo in ['nube_premium', 'premium'] else 'basico'
        db.session.execute(
            text("""
                UPDATE public.tenants
                SET plan = :plan
                WHERE id = :tenant_id
            """),
            {'plan': plan_publico, 'tenant_id': tenant_id}
        )
        logger.info(f"✅ public.tenants.plan sincronizado: {plan_publico}")
        
        mensaje_extra = ""
        contrasena_temp = None
        
        # ✅ Crear usuarios faltantes (para Premium) - SIN GENERAR CONTRASEÑA INNECESARIA
        if nuevo_tipo in ['nube_premium', 'premium']:
            # Verificar si ya existen los usuarios
            usuarios_existentes = db.session.execute(
                text(f"SELECT username FROM {schema_name}.usuarios WHERE panaderia_id = :tenant_id"),
                {'tenant_id': tenant_id}
            ).fetchall()
            
            usernames_existentes = [u[0] for u in usuarios_existentes]
            
            super_existe = f'super_{tenant_id}' in usernames_existentes
            cajero_existe = f'cajero_{tenant_id}' in usernames_existentes
            
            # ✅ Solo generar contraseña temporal si ALGUNO NO existe
            if not super_existe or not cajero_existe:
                # ✅ Sin caracteres ambiguos: I, l, 1, O, 0
                caracteres = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789!@#$%"
                contrasena_temp = ''.join(secrets.choice(caracteres) for _ in range(10))
                hashed_password = generate_password_hash(contrasena_temp)
                logger.info("   🔑 Contraseña temporal generada (se muestra en pantalla, no se registra)")
            else:
                contrasena_temp = None
                hashed_password = None
                logger.info(f"   ℹ️ Usuarios super_{tenant_id} y cajero_{tenant_id} ya existen. No se genera contraseña.")
            
            # ✅ Crear o actualizar Supervisor
            if not super_existe:
                db.session.execute(
                    text(f"""
                        INSERT INTO {schema_name}.usuarios 
                        (username, password_hash, nombre_completo, rol, panaderia_id, tenant_id, activo)
                        VALUES (:username, :password_hash, :nombre_completo, :rol, :panaderia_id, :tenant_id, true)
                    """),
                    {
                        'username': f'super_{tenant_id}',
                        'password_hash': hashed_password,
                        'nombre_completo': f'Supervisor {nombre_panaderia}',
                        'rol': 'supervisor',
                        'panaderia_id': tenant_id,
                        'tenant_id': tenant_id
                    }
                )
                logger.info(f"✅ Usuario super_{tenant_id} creado")
            else:
                # ✅ Si ya existe, actualizar contraseña SOLO si se generó una nueva
                if hashed_password:
                    db.session.execute(
                        text(f"""
                            UPDATE {schema_name}.usuarios 
                            SET password_hash = :password_hash
                            WHERE username = :username AND panaderia_id = :panaderia_id
                        """),
                        {
                            'username': f'super_{tenant_id}',
                            'password_hash': hashed_password,
                            'panaderia_id': tenant_id
                        }
                    )
                    logger.info(f"✅ Contraseña de super_{tenant_id} actualizada")
                else:
                    logger.info(f"   ⏭️ super_{tenant_id} ya existe, mantiene su contraseña")
            
            # ✅ Crear o actualizar Cajero
            if not cajero_existe:
                db.session.execute(
                    text(f"""
                        INSERT INTO {schema_name}.usuarios 
                        (username, password_hash, nombre_completo, rol, panaderia_id, tenant_id, activo)
                        VALUES (:username, :password_hash, :nombre_completo, :rol, :panaderia_id, :tenant_id, true)
                    """),
                    {
                        'username': f'cajero_{tenant_id}',
                        'password_hash': hashed_password,
                        'nombre_completo': f'Cajero {nombre_panaderia}',
                        'rol': 'cajero',
                        'panaderia_id': tenant_id,
                        'tenant_id': tenant_id
                    }
                )
                logger.info(f"✅ Usuario cajero_{tenant_id} creado")
            else:
                # ✅ Si ya existe, actualizar contraseña SOLO si se generó una nueva
                if hashed_password:
                    db.session.execute(
                        text(f"""
                            UPDATE {schema_name}.usuarios 
                            SET password_hash = :password_hash
                            WHERE username = :username AND panaderia_id = :panaderia_id
                        """),
                        {
                            'username': f'cajero_{tenant_id}',
                            'password_hash': hashed_password,
                            'panaderia_id': tenant_id
                        }
                    )
                    logger.info(f"✅ Contraseña de cajero_{tenant_id} actualizada")
                else:
                    logger.info(f"   ⏭️ cajero_{tenant_id} ya existe, mantiene su contraseña")
            
            if contrasena_temp:
                mensaje_extra = f" Usuarios creados/actualizados (super_{tenant_id} y cajero_{tenant_id}). La contraseña de admin_{tenant_id} no cambia. Los nuevos usuarios pueden usar la contraseña temporal: {contrasena_temp}"
            else:
                mensaje_extra = f" Usuarios ya existentes (super_{tenant_id} y cajero_{tenant_id}). Mantienen sus contraseñas. admin_{tenant_id} no cambia."
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Licencia cambiada de {old_tipo} a {nuevo_tipo}{mensaje_extra}',
            'nuevo_tipo': nuevo_tipo,
            'contrasena_temp': contrasena_temp
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error cambiando licencia: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
    
@app.route('/resetear_password/<int:usuario_id>', methods=['POST'])
@login_required
def resetear_password(usuario_id):
    """🎯 SISTEMA DE RESETEO PROFESIONAL - ACTUALIZA POR USERNAME"""
    from sqlalchemy import text
    from werkzeug.security import generate_password_hash
    import secrets
    import string
    
    try:
        # ✅ VERIFICACIÓN SEGURA DE PERMISOS
        if not hasattr(current_user, 'is_authenticated') or not current_user.is_authenticated:
            return jsonify({'success': False, 'error': 'No autenticado'}), 401
        
        if not hasattr(current_user, 'rol'):
            return jsonify({'success': False, 'error': 'No autorizado'}), 403
        
        if current_user.rol not in ['super_admin', 'admin_cliente']:
            return jsonify({
                'success': False, 
                'error': '❌ No tienes permisos para resetear contraseñas'
            }), 403
        
        # ✅ OBTENER panaderia_id DEL FORMULARIO
        data = request.get_json()
        panaderia_id = data.get('panaderia_id') if data else None
        
        if not panaderia_id:
            logger.error("❌ [RESETEO] Panadería no especificada")
            return jsonify({'success': False, 'error': 'Panadería no especificada'}), 400
        
        logger.debug(f"🔍 [RESETEO] Resetear usuario ID: {usuario_id} en panadería: {panaderia_id}")
        
        # ✅ Si es admin_cliente, verificar que pertenece a su tenant
        if current_user.rol == 'admin_cliente':
            if panaderia_id != current_user.panaderia_id:
                return jsonify({
                    'success': False, 
                    'error': '❌ No autorizado para resetear en esta panadería'
                }), 403
        
        # ✅ BUSCAR EL USUARIO EN EL SCHEMA CORRECTO
        schema_name = f"tenant_{panaderia_id}"
        
        result = db.session.execute(
            text(f"SELECT id, username FROM {schema_name}.usuarios WHERE id = :uid AND panaderia_id = :pid"),
            {'uid': usuario_id, 'pid': panaderia_id}
        ).fetchone()
        
        if not result:
            logger.error(f"❌ [RESETEO] Usuario ID {usuario_id} no encontrado en {schema_name}")
            return jsonify({'success': False, 'error': 'Usuario no encontrado'}), 404
        
        username = result[1]
        logger.info(f"✅ [RESETEO] Usuario encontrado: {username} en {schema_name}")
        
        # 🎯 GENERAR NUEVA CONTRASEÑA
        nueva_password = generar_contrasena_segura()
        
        # 🔥 MEJORA 1: Usar método pbkdf2:sha256 en lugar del método por defecto
        # (Este es el cambio CRÍTICO que resuelve el problema)
        hashed_password = generate_password_hash(
            nueva_password,
            method='pbkdf2:sha256',
            salt_length=16
        )
        
        logger.info("🔑 [RESETEO] Nueva contraseña generada (se muestra en pantalla, no se registra)")
        
        # ✅ ACTUALIZAR CONTRASEÑA USANDO username (MÁS CONFIABLE)
        update_result = db.session.execute(
            text(f"""
                UPDATE {schema_name}.usuarios 
                SET password_hash = :password_hash
                WHERE username = :username AND panaderia_id = :panaderia_id
            """),
            {
                'password_hash': hashed_password,
                'username': username,
                'panaderia_id': panaderia_id
            }
        )
        
        # ✅ VERIFICAR CUÁNTAS FILAS SE ACTUALIZARON
        filas_afectadas = update_result.rowcount
        logger.info(f"📊 [RESETEO] Filas actualizadas: {filas_afectadas}")
        
        if filas_afectadas == 0:
            logger.error(f"❌ [RESETEO] No se actualizó ninguna fila para {username}")
            return jsonify({'success': False, 'error': 'Error al actualizar contraseña'}), 500
        
        # 🔥 MEJORA 2: FORZAR COMMIT explícito
        db.session.commit()
        logger.info(f"✅ [RESETEO] Commit ejecutado correctamente")
        
        # 🔥 MEJORA 3: VERIFICACIÓN POST-COMMIT con check_password_hash
        verify = db.session.execute(
            text(f"SELECT password_hash FROM {schema_name}.usuarios WHERE username = :username AND panaderia_id = :pid"),
            {'username': username, 'pid': panaderia_id}
        ).fetchone()
        
        if verify:
            stored_hash = verify[0]
            # ✅ SEGURIDAD: hash truncado + debug
            logger.debug(f"✅ [VERIFICACIÓN] Hash post-commit (preview): {stored_hash[:20] if stored_hash else 'N/A'}...")
            
            # ✅ Verificar que el hash funciona correctamente
            from werkzeug.security import check_password_hash
            test_verify = check_password_hash(stored_hash, nueva_password)
            logger.debug(f"✅ [PRUEBA] check_password_hash: {test_verify}")
            
            if not test_verify:
                logger.error("❌ [ALERTA] El hash guardado NO es válido!")
                return jsonify({'success': False, 'error': 'Error de verificación del hash'}), 500
        else:
            logger.error("❌ [RESETEO] No se pudo verificar el hash actualizado")
        
        return jsonify({
            'success': True,
            'nueva_password': nueva_password,
            'usuario': username,
            'message': f'Contraseña reseteada exitosamente para {username}'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ [RESETEO] Error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False, 
            'error': f'Error al resetear contraseña: {str(e)}'
        }), 500

def generar_contrasena_segura():
    """
    🎯 GENERADOR DE CONTRASEÑAS - SIN CARACTERES AMBIGUOS
    Excluye: I, l, 1, O, 0 (visualmente confundibles)
    Incluye solo símbolos comunes: ! @ # $ %
    """
    import secrets

    # ✅ Sin caracteres ambiguos: I, l, 1, O, 0
    caracteres_seguros = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789!@#$%"

    longitud = 12
    intentos_maximos = 10

    for intento in range(intentos_maximos):
        password = ''.join(secrets.choice(caracteres_seguros) for _ in range(longitud))

        # VERIFICAR CRITERIOS DE COMPLEJIDAD
        tiene_minuscula = any(c.islower() for c in password)
        tiene_mayuscula = any(c.isupper() for c in password)
        tiene_numero = any(c.isdigit() for c in password)
        tiene_simbolo = any(c in "!@#$%" for c in password)

        if all([tiene_minuscula, tiene_mayuscula, tiene_numero, tiene_simbolo]):
            logger.info(f"✅ [GENERADOR] Contraseña segura generada en intento {intento + 1}")
            return password

    # 🎯 FALLBACK
    password_fallback = ''.join(secrets.choice(caracteres_seguros) for _ in range(longitud))
    logger.warning("⚠️ [GENERADOR] Usando contraseña de respaldo (fallback)")
    return password_fallback

def todas(condiciones):
    """🎯 FUNCIÓN AUXILIAR PARA VERIFICAR MÚLTIPLES CONDICIONES"""
    return all(condiciones)

def registrar_reseteo_password(usuario_id, administrador_id):
    """
    🎯 PREPARACIÓN PARA AUDITORÍA DE SEGURIDAD PROFESIONAL
    En FASE 2, esto se migrará a tabla de auditoría en base de datos
    """
    try:
        # 📊 LOG TEMPORAL
        logger.info(f"📊 [AUDITORÍA] Reseteo - Usuario: {usuario_id}, Admin: {administrador_id}")
        
        # 🆕 CÓDIGO PREPARADO PARA FASE 2 (ACTUALMENTE COMENTADO)
        # from datetime import datetime
        # from models import AuditoriaSeguridad
        # 
        # auditoria = AuditoriaSeguridad(
        #     usuario_id=usuario_id,
        #     administrador_id=administrador_id,
        #     accion='reset_password',
        #     ip_address=request.remote_addr,
        #     user_agent=request.headers.get('User-Agent'),
        #     fecha_hora=datetime.now(),
        #     detalles='Reseteo manual por administrador'
        # )
        # db.session.add(auditoria)
        # db.session.commit()
        
    except Exception as e:
        logger.warning(f"⚠️ [AUDITORÍA] Error registrando reseteo: {e}")
        
        
@app.route('/obtener_usuarios_panaderia/<int:panaderia_id>')
@login_required
@solo_super_admin
def obtener_usuarios_panaderia(panaderia_id):
    """Obtener usuarios de una panadería específica (solo super_admin)"""
    from sqlalchemy import text
    
    # ✅ VERIFICACIÓN SEGURA
    try:
        if not hasattr(current_user, 'is_authenticated') or not current_user.is_authenticated:
            return jsonify({'error': 'No autenticado'}), 401
            
        if not hasattr(current_user, 'rol') or current_user.rol != 'super_admin':
            return jsonify({'error': 'No autorizado'}), 403
    except Exception as e:
        logger.debug(f"🔍 DEBUG obtener_usuarios_panaderia - Error autenticación: {e}")
        return jsonify({'error': 'Error de autenticación'}), 401
    
    try:
        # 🐛 DEBUG: Ver qué tenant está buscando
        logger.debug(f"🔍 DEBUG obtener_usuarios_panaderia - Buscando usuarios para tenant: {panaderia_id}")
        
        # Buscar en el schema del tenant
        schema_name = f"tenant_{panaderia_id}"
        
        # Verificar si el schema existe
        result = db.session.execute(
            text(f"SELECT schema_name FROM information_schema.schemata WHERE schema_name = :schema"),
            {'schema': schema_name}
        ).fetchone()
        
        if not result:
            logger.debug(f"⚠️ DEBUG obtener_usuarios_panaderia - Schema {schema_name} NO existe")
            return jsonify({'error': 'Panadería no encontrada'}), 404
        
        logger.debug(f"✅ DEBUG obtener_usuarios_panaderia - Schema {schema_name} existe")
        
        # ✅ Obtener usuarios del schema INCLUYENDO panaderia_id
        usuarios = db.session.execute(
            text(f"""
                SELECT id, username, nombre_completo, rol, activo, panaderia_id 
                FROM {schema_name}.usuarios 
                WHERE panaderia_id = :panaderia_id
            """),
            {'panaderia_id': panaderia_id}
        ).fetchall()
        
        # 🐛 DEBUG: Ver cuántos usuarios encontró
        logger.debug(f"✅ DEBUG obtener_usuarios_panaderia - Encontrados {len(usuarios)} usuarios")
        
        usuarios_list = []
        for row in usuarios:
            usuarios_list.append({
                'id': row[0],
                'username': row[1],
                'nombre_completo': row[2] or row[1],
                'rol': row[3],
                'activo': bool(row[4]) if row[4] is not None else True,
                'panaderia_id': row[5]  # ✅ INCLUIR EL PANADERIA_ID
            })
        
        logger.debug(f"✅ DEBUG obtener_usuarios_panaderia - Devolviendo {len(usuarios_list)} usuarios con panaderia_id")
        return jsonify({'usuarios': usuarios_list})
        
    except Exception as e:
        logger.error(f"❌ Error obteniendo usuarios: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500
    

    
# =============================================
# 🆕 RUTAS PARA LOS 3 BOTONES DE GESTIÓN DE CLIENTES (VERSIÓN CORREGIDA)
# =============================================

@app.route('/obtener_datos_cliente_super/<int:cliente_id>')
@login_required
@solo_super_admin
@permisos_requeridos('clientes', 'ver')
def obtener_datos_cliente_super(cliente_id):
    """Obtener datos de un cliente específico para edición (SUPER ADMIN) - SQL DIRECTO CALIFICADO"""
    logger.debug(f"🔍🔍🔍 DEBUG obtener_datos_cliente_super: cliente_id={cliente_id}")
    if current_user.rol != 'super_admin':
        return jsonify({'success': False, 'error': 'No autorizado'})
    
    try:
        from sqlalchemy import text
        from datetime import datetime
        
        schema_name = f"tenant_{cliente_id}"
        
        # ✅ SQL DIRECTO CON SCHEMA CALIFICADO (no depende del search_path)
        result = db.session.execute(
            text(f"""
                SELECT id, panaderia_id, nombre_panaderia, telefono_contacto, 
                       direccion, tipo_licencia, max_usuarios, fecha_expiracion, 
                       dias_gracia, razon_social, nit
                FROM {schema_name}.configuracion_panaderia
                WHERE panaderia_id = :pid
                LIMIT 1
            """),
            {'pid': cliente_id}
        ).fetchone()
        
        if not result:
            return jsonify({'success': False, 'error': f'Cliente {cliente_id} no encontrado'})
        
        # Determinar estado de suscripción
        estado_suscripcion = 'activa'
        fecha_expiracion = result[7]
        tipo_licencia = result[5]
        if tipo_licencia != 'local' and fecha_expiracion:
            # ✅ Convertir datetime a date si es necesario
            if isinstance(fecha_expiracion, datetime):
                fecha_expiracion = fecha_expiracion.date()
            if fecha_expiracion < datetime.now().date():
                estado_suscripcion = 'expirada'
            elif (fecha_expiracion - datetime.now().date()).days <= 7:
                estado_suscripcion = 'por_vencer'
        
        return jsonify({
            'success': True,
            'data': {
                'id': result[0],
                'panaderia_id': result[1],
                'nombre_panaderia': result[2],
                'telefono_contacto': result[3],
                'direccion': result[4],
                'tipo_licencia': result[5],
                'max_usuarios': result[6],
                'fecha_expiracion': fecha_expiracion.strftime('%Y-%m-%d') if fecha_expiracion else None,
                'dias_gracia': result[8],
                'razon_social': result[9],
                'nit': result[10],
                'estado_suscripcion': estado_suscripcion
            }
        })
    except Exception as e:
        logger.error(f"❌ Error en obtener_datos_cliente_super: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})

@app.route('/editar_cliente_super', methods=['POST'])
@login_required
@solo_super_admin
@permisos_requeridos('clientes', 'gestionar')
def editar_cliente_super():
    """Editar datos de un cliente existente (SUPER ADMIN) - SQL DIRECTO CALIFICADO"""
    if current_user.rol != 'super_admin':
        return jsonify({'success': False, 'error': 'No autorizado'})
    
    try:
        from datetime import datetime
        from sqlalchemy import text
        
        cliente_id = request.form.get('cliente_id')
        logger.debug(f"🔍🔍🔍 DEBUG editar_cliente_super: cliente_id={cliente_id}")
        if not cliente_id:
            return jsonify({'success': False, 'error': 'ID de cliente no proporcionado'})
        
        # ✅ Validar campos numéricos (evitar int('') y int(None))
        max_usuarios_str = (request.form.get('max_usuarios') or '').strip()
        max_usuarios = int(max_usuarios_str) if max_usuarios_str else 3
        
        dias_gracia_str = (request.form.get('dias_gracia') or '').strip()
        dias_gracia = int(dias_gracia_str) if dias_gracia_str else 7
        
        # ✅ Manejar fecha de expiración
        tipo_licencia = request.form.get('tipo_licencia', 'local')
        fecha_expiracion_str = (request.form.get('fecha_expiracion') or '').strip()
        fecha_expiracion = None
        if tipo_licencia != 'local' and fecha_expiracion_str:
            fecha_expiracion = datetime.strptime(fecha_expiracion_str, '%Y-%m-%d').date()
        
        # ✅ Truncar teléfono a 20 caracteres (por si acaso)
        telefono = (request.form.get('telefono_contacto') or '')[:20]
        
        # ✅ SQL DIRECTO CON SCHEMA CALIFICADO (no depende del search_path)
        schema_name = f"tenant_{cliente_id}"
        
        # Primero verificar que la fila existe
        existe = db.session.execute(
            text(f"SELECT 1 FROM {schema_name}.configuracion_panaderia WHERE panaderia_id = :pid LIMIT 1"),
            {'pid': cliente_id}
        ).fetchone()
        
        if not existe:
            return jsonify({'success': False, 'error': f'Cliente {cliente_id} no encontrado'})
        
        # ✅ UPDATE con schema explícito (NO usa search_path)
        db.session.execute(
            text(f"""
                UPDATE {schema_name}.configuracion_panaderia
                SET nombre_panaderia = :nombre,
                    telefono_contacto = :telefono,
                    direccion = :direccion,
                    tipo_licencia = :tipo,
                    max_usuarios = :max_usuarios,
                    dias_gracia = :dias_gracia,
                    razon_social = :razon,
                    nit = :nit,
                    fecha_expiracion = :fecha_exp,
                    fecha_actualizacion = :fecha_act
                WHERE panaderia_id = :pid
            """),
            {
                'nombre': request.form.get('nombre_panaderia'),
                'telefono': telefono,
                'direccion': request.form.get('direccion'),
                'tipo': tipo_licencia,
                'max_usuarios': max_usuarios,
                'dias_gracia': dias_gracia,
                'razon': request.form.get('razon_social'),
                'nit': request.form.get('nit'),
                'fecha_exp': fecha_expiracion,
                'fecha_act': datetime.utcnow(),
                'pid': cliente_id
            }
        )
        
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Cliente actualizado correctamente'})
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error en editar_cliente_super: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})

@app.route('/renovar_suscripcion_super', methods=['POST'])
@login_required
@solo_super_admin
@permisos_requeridos('clientes', 'gestionar')
def renovar_suscripcion_super():
    """Renovar suscripción de un cliente (SUPER ADMIN)"""
    from sqlalchemy import text
    from datetime import datetime, timedelta
    
    try:
        logger.debug("🔍 [RENOVAR] Iniciando renovación de suscripción...")
        
        # ✅ Verificar permisos
        if not hasattr(current_user, 'is_authenticated') or not current_user.is_authenticated:
            logger.error("❌ [RENOVAR] Usuario no autenticado")
            return jsonify({'success': False, 'error': 'No autenticado'}), 401
            
        if not hasattr(current_user, 'rol') or current_user.rol != 'super_admin':
            logger.error(f"❌ [RENOVAR] Usuario no autorizado: {current_user.rol}")
            return jsonify({'success': False, 'error': 'No autorizado'}), 403
        
        # ✅ Obtener datos del formulario
        logger.debug("🔍 [RENOVAR] Obteniendo datos del formulario...")
        cliente_id = request.form.get('cliente_id')
        tipo_licencia = request.form.get('tipo_licencia')
        max_usuarios = int(request.form.get('max_usuarios', 3))
        nueva_fecha_expiracion = request.form.get('nueva_fecha_expiracion')
        periodo = request.form.get('periodo')
        dias_personalizados = request.form.get('dias_personalizados')
        
        logger.info(f"   📌 cliente_id: {cliente_id}")
        logger.info(f"   📌 tipo_licencia: {tipo_licencia}")
        logger.info(f"   📌 max_usuarios: {max_usuarios}")
        logger.info(f"   📌 nueva_fecha_expiracion: {nueva_fecha_expiracion}")
        logger.info(f"   📌 periodo: {periodo}")
        logger.info(f"   📌 dias_personalizados: {dias_personalizados}")
        
        if not cliente_id:
            logger.error("❌ [RENOVAR] ID de cliente no proporcionado")
            return jsonify({'success': False, 'error': 'ID de cliente no proporcionado'}), 400
        
        # ✅ Usar SQL DIRECTO en el schema del tenant
        schema_name = f"tenant_{cliente_id}"
        logger.debug(f"🔍 [RENOVAR] Schema: {schema_name}")
        
        # ✅ Verificar que el tenant existe
        logger.debug("🔍 [RENOVAR] Verificando existencia del tenant...")
        check = db.session.execute(
            text(f"SELECT id FROM {schema_name}.configuracion_panaderia WHERE panaderia_id = :pid"),
            {'pid': cliente_id}
        ).fetchone()
        
        if not check:
            logger.error(f"❌ [RENOVAR] Tenant {cliente_id} no encontrado")
            return jsonify({'success': False, 'error': f'Tenant {cliente_id} no encontrado'}), 404
        
        logger.info(f"✅ [RENOVAR] Tenant {cliente_id} encontrado")
        
        # ✅ Si no se proporcionó fecha, calcularla según el período
        if not nueva_fecha_expiracion:
            logger.debug("🔍 [RENOVAR] No se proporcionó fecha, calculando...")
            hoy = datetime.now().date()
            if periodo and periodo != 'custom':
                dias = int(periodo)
                nueva_fecha_expiracion = (hoy + timedelta(days=dias)).strftime('%Y-%m-%d')
                logger.info(f"   📌 Calculado por período: {dias} días → {nueva_fecha_expiracion}")
            elif dias_personalizados:
                dias = int(dias_personalizados)
                nueva_fecha_expiracion = (hoy + timedelta(days=dias)).strftime('%Y-%m-%d')
                logger.info(f"   📌 Calculado por días personalizados: {dias} días → {nueva_fecha_expiracion}")
            else:
                nueva_fecha_expiracion = (hoy + timedelta(days=30)).strftime('%Y-%m-%d')
                logger.info(f"   📌 Calculado por defecto: 30 días → {nueva_fecha_expiracion}")
        
        logger.info(f"✅ [RENOVAR] Fecha final: {nueva_fecha_expiracion}")
        
        # ✅ Actualizar configuración en el schema del tenant
        logger.debug("🔍 [RENOVAR] Actualizando configuración...")
        result = db.session.execute(
            text(f"""
                UPDATE {schema_name}.configuracion_panaderia 
                SET tipo_licencia = :tipo_licencia,
                    max_usuarios = :max_usuarios,
                    fecha_expiracion = :fecha_expiracion,
                    fecha_actualizacion = NOW()
                WHERE panaderia_id = :panaderia_id
                RETURNING id
            """),
            {
                'tipo_licencia': tipo_licencia,
                'max_usuarios': max_usuarios,
                'fecha_expiracion': nueva_fecha_expiracion,
                'panaderia_id': cliente_id
            }
        )
        
        updated = result.fetchone()
        if not updated:
            logger.error("❌ [RENOVAR] No se pudo actualizar la configuración")
            return jsonify({'success': False, 'error': 'Error al actualizar configuración'}), 500
        
        db.session.commit()
        logger.info(f"✅ [RENOVAR] Configuración actualizada correctamente (ID: {updated[0]})")
        
        return jsonify({
            'success': True, 
            'message': f'Suscripción renovada exitosamente hasta {nueva_fecha_expiracion}'
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ [RENOVAR] Error renovando suscripción: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500



 
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0



# ============================================
# ELIMINAR CLIENTE (TENANT) - Solo Super Admin
# ============================================
@app.route('/eliminar_cliente/<int:tenant_id>', methods=['POST'])
@login_required
@solo_super_admin
@permisos_requeridos('clientes', 'gestionar')
def eliminar_cliente(tenant_id):
    """Elimina un cliente - Busca por tenant_id en configuracion_panaderia"""
    from sqlalchemy import text
    import os
    
    logger.debug(f"🔍 [ELIMINAR] Iniciando eliminación del tenant ID: {tenant_id}")
    try:
        # ✅ VERIFICACIÓN SEGURA
        if not hasattr(current_user, 'is_authenticated') or not current_user.is_authenticated:
            return jsonify({'success': False, 'error': 'No autenticado'}), 401
            
        if not hasattr(current_user, 'rol') or current_user.rol != 'super_admin':
            return jsonify({'success': False, 'error': 'No tienes permiso'}), 403
        
        # =============================================
        # 1. BUSCAR TENANT EN POSTGRESQL
        # =============================================
        tenant = db.session.execute(
            text("SELECT id, nombre, subdominio FROM public.tenants WHERE id = :id"),
            {'id': tenant_id}
        ).fetchone()
        
        if not tenant:
            return jsonify({'success': False, 'error': 'Cliente no encontrado'}), 404
        
        tenant_nombre = tenant[1]
        tenant_subdominio = tenant[2]
        logger.info(f"✅ [ELIMINAR] Encontrado tenant: {tenant_nombre} (subdominio: {tenant_subdominio})")
        
        if tenant_id == 1:
            return jsonify({'success': False, 'error': 'No se puede eliminar el principal'}), 403
        
        # =============================================
        # 2. ELIMINAR SCHEMA DEL TENANT
        # =============================================
        schema_name = f"tenant_{tenant_id}"
        db.session.execute(text(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE"))
        db.session.commit()
        logger.info(f"✅ [ELIMINAR] Schema {schema_name} eliminado")
        
        # =============================================
        # 3. ELIMINAR TENANT DE LA TABLA MAESTRA
        # =============================================
        db.session.execute(
            text("DELETE FROM public.tenants WHERE id = :id"),
            {'id': tenant_id}
        )
        db.session.commit()
        logger.info(f"✅ [ELIMINAR] Tenant {tenant_nombre} eliminado de public.tenants")
        
        # =============================================
        # 4. ELIMINAR CONFIGURACIÓN HUÉRFANA
        # =============================================
        db.session.execute(
            text("DELETE FROM public.configuracion_panaderia WHERE tenant_id = :id OR panaderia_id = :id"),
            {'id': tenant_id}
        )
        db.session.commit()
        logger.info(f"✅ [ELIMINAR] Configuración huérfana eliminada")
        
        # =============================================
        # 5. ELIMINAR USUARIOS DEL TENANT EN PUBLIC (DT-36)
        # =============================================
        # Tras DT-36, public.usuarios es la única tabla con
        # relación directa al tenant (por columna tenant_id).
        # Se limpia para evitar huérfanos acumulados.
        db.session.execute(
            text("DELETE FROM public.usuarios WHERE tenant_id = :id"),
            {'id': tenant_id}
        )
        db.session.commit()
        logger.info(f"✅ [ELIMINAR] Usuarios huérfanos del tenant {tenant_id} eliminados de public.usuarios")
        
        # =============================================
        # 6. REPARAR SECUENCIA
        # =============================================
        db.session.execute(text("SELECT setval('tenants_id_seq', (SELECT COALESCE(MAX(id), 1) FROM public.tenants))"))
        db.session.commit()
        logger.info(f"✅ [ELIMINAR] Secuencia reparada")
        
        return jsonify({'success': True, 'message': f'Cliente "{tenant_nombre}" eliminado exitosamente'})
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ [ELIMINAR] Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
# ============================================
# ACTIVAR/DESACTIVAR CLIENTE (TOGGLE)
# ============================================
@app.route('/toggle_cliente/<int:tenant_id>', methods=['POST'])
@login_required
@solo_super_admin
@permisos_requeridos('clientes', 'gestionar')
def toggle_cliente(tenant_id):
    """Activa o desactiva un cliente (Solo super_admin)"""
    from sqlalchemy import text
    
    try:
        # ✅ VERIFICACIÓN SEGURA
        if not hasattr(current_user, 'is_authenticated') or not current_user.is_authenticated:
            return jsonify({'success': False, 'error': 'No autenticado'}), 401
            
        if not hasattr(current_user, 'rol') or current_user.rol != 'super_admin':
            return jsonify({'success': False, 'error': 'No tienes permiso'}), 403
        
        logger.debug(f"🔍 [TOGGLE] Iniciando toggle del tenant ID: {tenant_id}")
        
        # 1. OBTENER ESTADO ACTUAL EN POSTGRESQL
        resultado = db.session.execute(
            text("SELECT activo FROM public.tenants WHERE id = :id"),
            {'id': tenant_id}
        ).fetchone()
        
        if not resultado:
            return jsonify({'success': False, 'error': 'Cliente no encontrado'}), 404
        
        estado_actual = resultado[0] if resultado[0] is not None else True
        nuevo_estado = not estado_actual   
        
        logger.info(f"📊 Estado actual: {estado_actual} → Nuevo estado: {nuevo_estado}")
        
        # 2. ACTUALIZAR TENANT EN POSTGRESQL
        db.session.execute(
            text("UPDATE public.tenants SET activo = :activo WHERE id = :id"),
            {'activo': nuevo_estado, 'id': tenant_id}
        )
        db.session.commit()
        logger.info(f"✅ Tenant actualizado en public.tenants")
        
        # 3. ACTUALIZAR CONFIGURACIÓN
        db.session.execute(
            text("UPDATE public.configuracion_panaderia SET activo = :activo WHERE tenant_id = :id OR panaderia_id = :id"),
            {'activo': nuevo_estado, 'id': tenant_id}   # (ahora nuevo_estado es bool)
        )
        db.session.commit()
        logger.info(f"✅ Configuración actualizada en public.configuracion_panaderia")
        
        estado_texto = "ACTIVADO" if nuevo_estado else "DESACTIVADO"
        logger.info(f"✅ Cliente ID {tenant_id} {estado_texto}")
        
        return jsonify({
            'success': True,
            'message': f'Cliente {estado_texto} exitosamente',
            'nuevo_estado': 1 if nuevo_estado else 0   # Para compatibilidad JSON
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error en toggle_cliente: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

# ============================================
# INICIAR APLICACIÓN
# ============================================
# ============================================
# 🆕 INICIALIZACIÓN DE TODOS LOS TENANTS AL ARRANQUE
# ============================================
# Se ejecuta UNA SOLA VEZ al arrancar la app.
# Inicializa tablas y datos base para cada tenant activo.
# Esto evita que se ejecute en CADA request (optimización de rendimiento).
def _sincronizar_columnas_tenant(schema_name):
    """
    Sincroniza las columnas de todas las tablas del modelo con el schema del tenant.
    Agrega con ALTER TABLE ... ADD COLUMN IF NOT EXISTS las columnas que falten.
    
    NO elimina columnas extras (por seguridad).
    Retorna: (columnas_agregadas_total, errores_total)
    """
    from sqlalchemy import text
    from sqlalchemy import inspect
    from datetime import datetime, date
    
    columnas_agregadas = 0
    errores = 0
    
    try:
        # Obtener el inspector de la BD para leer el esquema
        inspector = inspect(db.engine)
        
        for table_name, table in db.metadata.tables.items():
            # Saltar tablas de otros schemas (ej. public.tenants)
            if table.schema is not None and table.schema != schema_name:
                continue
            
            try:
                # Obtener columnas actuales de la tabla en el schema del tenant
                columnas_existentes = {
                    col['name'] 
                    for col in inspector.get_columns(table_name, schema=schema_name)
                }
            except Exception:
                # La tabla no existe todavía; la crea db.create_all()
                continue
            
            # Comparar con las columnas del modelo
            for column in table.columns:
                if column.name in columnas_existentes:
                    continue
                
                # Esta columna falta: agregarla
                try:
                    # Determinar el tipo SQL para ALTER TABLE
                    col_type = column.type.compile(dialect=db.engine.dialect)
                    
                    # Construir el ALTER TABLE
                    alter_sql = f'ALTER TABLE {schema_name}.{table_name} ADD COLUMN IF NOT EXISTS "{column.name}" {col_type}'
                    
                    # Agregar DEFAULT si lo tiene (manejo correcto por tipo)
                    if column.default is not None and hasattr(column.default, 'arg'):
                        default_val = column.default.arg
                        
                        # Caso 1: Default dinámico (callable) → usar funciones SQL
                        if callable(default_val):
                            func_name = getattr(default_val, '__name__', '').lower()
                            
                            if 'utcnow' in func_name or 'now' in func_name:
                                alter_sql += " DEFAULT CURRENT_TIMESTAMP"
                            elif 'today' in func_name:
                                alter_sql += " DEFAULT CURRENT_DATE"
                            # Otros callables desconocidos → sin DEFAULT (evita errores)
                        
                        # Caso 2: Default estático
                        else:
                            if isinstance(default_val, bool):
                                alter_sql += f" DEFAULT {'TRUE' if default_val else 'FALSE'}"
                            elif isinstance(default_val, (int, float)):
                                alter_sql += f" DEFAULT {default_val}"
                            elif isinstance(default_val, str):
                                # Escapar comillas simples
                                default_val_escaped = default_val.replace("'", "''")
                                alter_sql += f" DEFAULT '{default_val_escaped}'"
                            elif isinstance(default_val, (datetime, date)):
                                alter_sql += f" DEFAULT '{default_val.isoformat()}'"
                            elif default_val is not None:
                                # Último intento: convertir a string y comillas
                                alter_sql += f" DEFAULT '{str(default_val)}'"
                    
                    db.session.execute(text(alter_sql))
                    columnas_agregadas += 1
                    
                except Exception as e:
                    logger.warning(f"      ⚠️ No se pudo agregar {table_name}.{column.name}: {e}")
                    errores += 1
        
        db.session.commit()
        
    except Exception as e:
        logger.error(f"      ❌ Error en _sincronizar_columnas_tenant: {e}")
        db.session.rollback()
        errores += 1
    
    return columnas_agregadas, errores


def inicializar_al_arranque():
    """
    Inicializa todos los tenants activos al arrancar la app.

    Estrategia de esquema (Fase F, 13 Nov 2026):
    - crear_tenant_saas() crea el schema de un tenant NUEVO (DDL canónico
      en db/schema_tenant_canonical.sql + _sincronizar_columnas_tenant()
      como red de seguridad post-creación).
    - _migrar_tenants.py (script manual) aplica cambios de esquema a tenants
      EXISTENTES.
    - El arranque NO modifica esquemas. Solo verifica datos base (panadería,
      config, categorías, consecutivo POS) y configura search_path.
    - Si un tenant tiene drift (tabla o columna faltante), _test_tenant_schema.py
      lo detecta. Es error de infraestructura, no algo que la app deba arreglar
      sola.
    """
    from sqlalchemy import text
    from models import Tenant
    
    logger.info("=" * 60)
    logger.info("🚀 INICIALIZANDO TENANTS AL ARRANQUE")
    logger.info("=" * 60)
    
    with app.app_context():
        try:
            # Obtener todos los tenants activos
            tenants_activos = Tenant.query.filter_by(activo=True).all()
            
            if not tenants_activos:
                logger.warning("⚠️ No hay tenants activos para inicializar")
                return
            
            logger.info(f"📋 Encontrados {len(tenants_activos)} tenants activos")
            
            # (Fase F) Eliminadas total_columnas_agregadas y total_errores:
            # el arranque ya no sincroniza columnas, solo verifica datos base.
            
            for tenant in tenants_activos:
                tenant_id = tenant.id
                schema_name = f"tenant_{tenant_id}"
                
                try:
                    # 1. Verificar que el schema existe
                    result = db.session.execute(
                        text(f"SELECT schema_name FROM information_schema.schemata WHERE schema_name = :schema"),
                        {'schema': schema_name}
                    ).fetchone()
                    
                    if not result:
                        logger.warning(f"   ⚠️ Tenant {tenant_id}: schema {schema_name} NO existe. Saltando.")
                        continue
                    
                    # 2. Configurar search_path
                    set_tenant_schema(tenant_id)

                    # 3. NO crear tablas ni sincronizar columnas en runtime.
                    #    El esquema debe ser creado por crear_tenant_saas() (DDL
                    #    canónico en db/schema_tenant_canonical.sql) y actualizado
                    #    por scripts de migración versionados.
                    #    _test_tenant_schema.py detecta drift. Ver
                    #    _migrar_tenants.py para migraciones manuales.

                    # 4. Verificar y crear datos base (lógica de negocio, no de esquema)
                    verificar_y_crear_datos_tenant(tenant_id)

                    # 5. Log de tenant inicializado
                    logger.info(f"   ✅ Tenant {tenant_id} ({tenant.nombre}) inicializado (schema no auto-modificado)")
                    
                except Exception as e:
                    logger.error(f"   ❌ Error inicializando tenant {tenant_id}: {e}")
                    db.session.rollback()
                    continue
            
            logger.info("=" * 60)
            logger.info(f"✅ INICIALIZACIÓN COMPLETA")
            logger.info(f"   📊 Tenants procesados: {len(tenants_activos)}")
            logger.info("=" * 60)
            
        except Exception as e:
            logger.error(f"❌ Error crítico en inicializar_al_arranque: {e}")
            import traceback
            traceback.print_exc()



def _pid_vivo(pid):
    """
    Verifica si un PID está vivo en Windows sin matarlo.
    os.kill(pid, 0) en Windows TERMINA el proceso, no lo verifica.
    """
    try:
        import subprocess
        result = subprocess.run(
            ['tasklist', '/FI', f'PID eq {pid}', '/NH'],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return str(pid) in result.stdout
    except Exception:
        return False

# ============================================
# 🔄 RESET DEMO (solo super_admin)
# ============================================
@app.route('/admin/reset-demo', methods=['POST'])
@login_required
def admin_reset_demo():
    """Lanza el reset-all del tenant_27 en background. Solo super_admin."""
    # 1. Verificar permisos
    if not (hasattr(current_user, 'rol') and current_user.rol == 'super_admin'):
        return jsonify({'success': False, 'error': 'No autorizado. Solo super_admin.'}), 403

    import os
    import subprocess
    import sys

    lock_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.reset_demo.lock')
    lock_creado = False  # ✅ B3: trackear si nosotros creamos el lock

    # 2. B3: Crear lock ATÓMICAMENTE antes de lanzar el subprocess.
    #    Esto elimina la race condition entre "verificar" y "crear".
    for intento in range(2):
        try:
            fd = os.open(lock_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            lock_creado = True
            break
        except FileExistsError:
            # Lock existe: verificar si el PID dueño sigue vivo
            try:
                with open(lock_file, 'r') as f:
                    pid_existente = int(f.read().strip())
                if _pid_vivo(pid_existente):
                    # Proceso vivo → rechazar
                    return jsonify({
                        'success': False,
                        'error': 'Ya hay un reset en curso. Espera a que termine.',
                        'lock_exists': True,
                    }), 409
                else:
                    # Proceso muerto → lock obsoleto, borrar y reintentar UNA vez
                    try:
                        os.remove(lock_file)
                    except Exception:
                        pass
            except Exception:
                # Lock corrupto → borrar y reintentar
                try:
                    os.remove(lock_file)
                except Exception:
                    pass
        except Exception as e:
            return jsonify({'success': False, 'error': f'Error creando lock: {e}'}), 500
    else:
        # Después de 2 intentos no pudimos crear el lock → alguien más lo tiene
        return jsonify({
            'success': False,
            'error': 'Conflicto al crear lock. Reintentá en unos segundos.',
        }), 409

    try:
        # 3. Preparar paths
        script_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            'seed_demo.py'
        )
        python_exe = sys.executable

        log_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            'reset_demo.log'
        )
        log_file = open(log_path, 'w', encoding='utf-8')

        # 4. Variables de entorno (encoding UTF-8 + saltar confirmación)
        env = os.environ.copy()
        env['RESET_DEMO_NO_CONFIRM'] = '1'
        env['PYTHONIOENCODING'] = 'utf-8'

        # 5. Lanzar subprocess en background
        proc = subprocess.Popen(
            [python_exe, script_path, '--tenant=27', '--reset-all'],
            stdout=log_file,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            cwd=os.path.dirname(os.path.abspath(__file__)),
            env=env,
        )

        # 6. Crear lock con el PID
        with open(lock_file, 'w') as f:
            f.write(str(proc.pid))

        return jsonify({
            'success': True,
            'message': 'Reset iniciado. Tarda ~5 minutos.',
            'pid': proc.pid,
            'log_file': 'reset_demo.log',
        })

    except Exception as e:
        # Si falla, limpiar el lock SOLO si lo creamos nosotros
        if lock_creado:
            try:
                if os.path.exists(lock_file):
                    os.remove(lock_file)
            except Exception:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/admin/reset-demo/status', methods=['GET'])
@login_required
def admin_reset_demo_status():
    """Verifica si hay un reset en curso."""
    if not (hasattr(current_user, 'rol') and current_user.rol == 'super_admin'):
        return jsonify({'success': False, 'error': 'No autorizado'}), 403

    import os
    lock_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.reset_demo.lock')

    if not os.path.exists(lock_file):
        # ✅ B4 v2: sin lock → leer el estado del último reset desde el JSON
        status_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            'reset_demo.last_status.json'
        )
        try:
            import json as _json
            with open(status_path, 'r', encoding='utf-8') as f:
                last = _json.load(f)
            exitoso = bool(last.get('exitoso', True))
            mensaje = 'Último reset completado exitosamente.' if exitoso \
                      else 'El último reset FALLÓ. Revisá reset_demo.log.'
            return jsonify({
                'success': True,
                'in_progress': False,
                'exitoso': exitoso,
                'message': mensaje,
                'timestamp': last.get('timestamp'),
                'errores': last.get('errores', 0),
            })
        except FileNotFoundError:
            # Nunca corrió un reset en este entorno
            return jsonify({
                'success': True,
                'in_progress': False,
                'message': 'Sin reset en curso.',
            })
        except Exception as e:
            return jsonify({
                'success': True,
                'in_progress': False,
                'message': f'Sin reset en curso (error leyendo estado: {e}).',
            })

    try:
        with open(lock_file, 'r') as f:
            pid = int(f.read().strip())

        if _pid_vivo(pid):
            return jsonify({
                'success': True,
                'in_progress': True,
                'message': 'Reset en curso...',
                'pid': pid,
            })
        else:
            # Proceso muerto → limpiar lock
            try:
                os.remove(lock_file)
            except Exception:
                pass
            return jsonify({'success': True, 'in_progress': False, 'message': 'Reset terminado.'})
    except Exception:
        # Lock corrupto â†’ limpiar
        try:
            os.remove(lock_file)
        except Exception:
            pass
        return jsonify({'success': True, 'in_progress': False, 'message': 'Sin reset en curso.'})



# ============================================
# 🎁 BANNER DEMO (inyectado via after_request)
# ============================================
@app.after_request
def inyectar_banner_demo(response):
    """Inyecta el banner Demo en el HTML del tenant_27."""
    try:
        # Solo procesar HTML 200
        if response.status_code != 200:
            return response
        if 'text/html' not in response.content_type:
            return response
        
        # Solo si el usuario está autenticado y es tenant_27
        if not current_user.is_authenticated:
            return response
        if getattr(current_user, 'panaderia_id', None) != 27:
            return response
        
        # Evitar doble inyección (por si el template ya lo tiene)
        html = response.get_data(as_text=True)
        if 'BANNER-DEMO-PANADERIAPRO' in html:
            return response
        if '<body' not in html:
            return response
        
        banner = '''
    <!-- BANNER-DEMO-PANADERIAPRO -->
    <div class="alert alert-warning mb-0 rounded-0 text-center py-2"
         style="border-bottom: 3px solid #f5b81b; position: sticky; top: 0; z-index: 9999;">
        <strong>⚠️ Este es un Demo de PanaderíaPro.</strong>
        Los cambios son temporales y pueden borrarse en cualquier momento. Para empezar con tus propios datos,
        <a href="mailto:contacto@panaderiapro.com" class="alert-link">contáctanos</a>.
    </div>
    <!-- /BANNER-DEMO-PANADERIAPRO -->
'''
        
        # Insertar justo después del cierre del tag <body...>
        idx = html.find('<body')
        end = html.find('>', idx)
        if end > 0:
            html = html[:end+1] + banner + html[end+1:]
            response.set_data(html)
    except Exception:
        pass
    return response

# ============================================
# FIN BANNER DEMO
# ============================================
# ============================================
# 🆕 ENDPOINTS FALTANTES (agregados para arreglar 404s)
# ============================================

@app.route('/api/donaciones/hoy')
@login_required
def api_donaciones_hoy():
    """Retorna el total de donaciones del día actual."""
    try:
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            return jsonify({'success': False, 'error': 'No autorizado'}), 401
        
        hoy = date.today()
        
        resultado = db.session.execute(text(f"""
            SELECT 
                COALESCE(SUM(total), 0) AS total_donaciones,
                COUNT(*) AS num_donaciones
            FROM tenant_{panaderia_id}.ventas
            WHERE DATE(fecha_hora) = :hoy
              AND es_donacion = TRUE
              AND panaderia_id = :panaderia_id
        """), {'hoy': hoy, 'panaderia_id': panaderia_id}).fetchone()
        
        return jsonify({
            'success': True,
            'total_donaciones': float(resultado[0] or 0),
            'num_donaciones': int(resultado[1] or 0),
            'fecha': hoy.isoformat(),
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/stock_vitrina_actualizado')
@login_required
def api_stock_vitrina_actualizado():
    """Retorna el stock actual por receta con su estado (para la vitrina)."""
    try:
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            return jsonify({'success': False, 'error': 'No autorizado'}), 401
        
        # El JS usa data-receta-id, por eso devolvemos el id de la receta
        filas = db.session.execute(text(f"""
            SELECT 
                r.id AS receta_id,
                r.nombre AS receta_nombre,
                r.unidades_obtenidas,
                p.id AS producto_id,
                COALESCE(p.stock_actual, 0) AS stock_actual,
                COALESCE(p.stock_minimo, 0) AS stock_minimo
            FROM tenant_{panaderia_id}.recetas r
            LEFT JOIN tenant_{panaderia_id}.productos p 
                ON p.receta_id = r.id 
                AND p.panaderia_id = r.panaderia_id
            WHERE r.activo = TRUE 
              AND r.panaderia_id = :panaderia_id
            ORDER BY r.id
        """), {'panaderia_id': panaderia_id}).fetchall()
        
        stock_list = []
        for fila in filas:
            receta_id = fila[0]
            unidades_obtenidas = int(fila[2] or 0)
            stock_actual = int(fila[4] or 0)
            stock_minimo = int(fila[5] or 0)
            
            # Porcentaje (vs unidades_obtenidas como capacidad máxima)
            if unidades_obtenidas > 0:
                porcentaje = min(int((stock_actual / unidades_obtenidas) * 100), 100)
            else:
                porcentaje = 0
            
            # Estado
            if stock_actual == 0:
                estado = 'CRITICO'
            elif stock_actual < stock_minimo:
                estado = 'BAJO'
            elif porcentaje < 50:
                estado = 'MEDIO'
            else:
                estado = 'OPTIMO'
            
            stock_list.append({
                'id': receta_id,
                'nombre': fila[1],
                'stock_actual': stock_actual,
                'porcentaje': porcentaje,
                'estado': estado,
            })
        
        return jsonify({
            'success': True,
            'stock': stock_list,
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500



# ============================================
# API: BAJA DE INVENTARIO (Feature 30 Oct 2026)
# ============================================

@app.route('/api/productos_vitrina', methods=['GET'])
@login_required
@modulo_requerido('punto_venta')
def api_productos_vitrina():
    """
    Devuelve la lista de productos de vitrina (tipo_producto='produccion')
    con stock > 0, para poblar el carrito de Baja de Inventario.
    """
    try:
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            return jsonify({'success': False, 'error': 'No autorizado'}), 401

        productos = Producto.query.filter_by(
            panaderia_id=panaderia_id,
            activo=True,
            tipo_producto='produccion',
        ).filter(Producto.stock_actual > 0).order_by(Producto.nombre).all()

        productos_list = []
        for p in productos:
            # Calcular costo real: si tiene receta, usar costo_total/unidades_obtenidas
            costo_real = float(p.costo_compra or 0)
            if p.receta_id:
                receta = Receta.query.get(p.receta_id)
                if receta and receta.unidades_obtenidas and receta.unidades_obtenidas > 0:
                    costo_real = float(receta.costo_unitario)

            productos_list.append({
                'id': p.id,
                'nombre': p.nombre,
                'stock_actual': int(p.stock_actual or 0),
                'precio_venta': float(p.precio_venta or 0),
                'costo_compra': costo_real,  # ← ahora envía el costo real (receta o compra)
                'categoria_id': p.categoria_id,
            })

        return jsonify({'success': True, 'productos': productos_list})
    except Exception as e:
        logger.exception(f"Error en /api/productos_vitrina: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/registrar_baja', methods=['POST'])
@login_required
@modulo_requerido('punto_venta')
def registrar_baja():
    """
    Registra una baja de inventario (pérdida de producto de vitrina).

    Entrada JSON:
      - items: lista de { producto_id, cantidad }
      - motivo: 'VENCIMIENTO' | 'ROTURA'
      - observaciones: string libre (opcional)

    Transacción atómica:
      1. Descuenta stock de productos.
      2. Registra movimiento BAJA_INVENTARIO en historial_inventario.
      3. Inserta en bajas_inventario.

    ⚠️ Si algo falla, rollback total. Nada queda a medias.
    """
    try:
        panaderia_id = obtener_panaderia_actual()
        if not panaderia_id:
            return jsonify({'success': False, 'error': 'No autorizado'}), 401

        data = request.get_json() or {}
        items = data.get('items', [])
        motivo = (data.get('motivo') or '').upper()
        observaciones = (data.get('observaciones') or '').strip()

        # ---- Validaciones básicas ----
        if not items:
            return jsonify({'success': False, 'error': 'No hay productos para dar de baja'}), 400

        if motivo not in ('VENCIMIENTO', 'ROTURA'):
            return jsonify({'success': False, 'error': 'Motivo inválido. Debe ser VENCIMIENTO o ROTURA.'}), 400

        usuario_id = getattr(current_user, 'id', None)
        total_costo_baja = 0.0
        bajas_registradas = []

        # ---- Procesar cada item ----
        for item in items:
            producto_id = item.get('producto_id')
            cantidad = int(item.get('cantidad', 0))

            if cantidad <= 0:
                db.session.rollback()
                return jsonify({'success': False, 'error': 'La cantidad debe ser mayor a 0'}), 400

            producto = Producto.query.filter_by(
                id=producto_id,
                panaderia_id=panaderia_id,
                activo=True,
            ).first()

            if not producto:
                db.session.rollback()
                return jsonify({'success': False, 'error': f'Producto no encontrado: ID {producto_id}'}), 404

            if producto.tipo_producto != 'produccion':
                db.session.rollback()
                return jsonify({'success': False, 'error': f'El producto {producto.nombre} no es de vitrina'}), 400

            stock_actual = int(producto.stock_actual or 0)
            if cantidad > stock_actual:
                db.session.rollback()
                return jsonify({
                    'success': False,
                    'error': f'Stock insuficiente para {producto.nombre}. Disponible: {stock_actual}, solicitado: {cantidad}'
                }), 400

            # Snapshot de costos
            # Para productos de producción (con receta): costo real = costo_total / unidades_obtenidas
            # Para productos externos (sin receta): costo_compra
            costo_unitario = float(producto.costo_compra or 0)
            if producto.receta_id:
                receta = Receta.query.get(producto.receta_id)
                if receta and receta.unidades_obtenidas and receta.unidades_obtenidas > 0:
                    costo_unitario = float(receta.costo_unitario)

            costo_total_item = costo_unitario * cantidad

            # 1. Descontar stock del producto
            nueva_cantidad = stock_actual - cantidad
            producto.stock_actual = nueva_cantidad

            # 2. Insertar en bajas_inventario (registro de la pérdida)
            # ⚠️ NO escribimos en HistorialInventario: esa tabla es para movimientos
            #    de producción (siempre ligados a orden_produccion_id + materia_prima_id).
            #    Una baja de vitrina NO es producción: su historial vive en bajas_inventario.
            baja = BajaInventario(
                panaderia_id=panaderia_id,
                producto_id=producto.id,
                cantidad=cantidad,
                motivo=motivo,
                costo_unitario=costo_unitario,
                costo_total=costo_total_item,
                usuario_id=usuario_id,
                observaciones=observaciones or None,
            )
            db.session.add(baja)
            bajas_registradas.append(baja)

            total_costo_baja += costo_total_item

        # ---- Commit atómico ----
        db.session.commit()

        logger.info(
            f"[BAJA_INVENTARIO] Tenant {panaderia_id} | "
            f"{len(bajas_registradas)} producto(s) | motivo={motivo} | "
            f"costo_total=${total_costo_baja:.2f} | usuario_id={usuario_id}"
        )

        return jsonify({
            'success': True,
            'message': f'Baja registrada: {len(bajas_registradas)} producto(s), costo total ${total_costo_baja:.2f}',
            'bajas_count': len(bajas_registradas),
            'costo_total': round(total_costo_baja, 2),
        })

    except Exception as e:
        db.session.rollback()
        logger.exception(f"Error en /registrar_baja: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
# ============================================
# FIN ENDPOINTS NUEVOS
# ============================================


# ============================================
# 🆕 HEALTHCHECK (SaaS) — DT-Fase C-3-resto
# ============================================
@app.route('/api/health')
def health_check():
    """Endpoint público para verificar estado del sistema (SaaS)."""
    try:
        from models import ConfiguracionSistema
        config = ConfiguracionSistema.query.first()
        if not config:
            return jsonify({"status": "error", "message": "No config"}), 500
        
        return jsonify({
            "status": "maintenance" if config.modo_mantenimiento else "ok",
            "sistema": config.nombre_sistema,
            "version": config.version,
            "ultima_actualizacion": config.ultima_actualizacion.isoformat() if config.ultima_actualizacion else None
        })
    except Exception as e:
        logger.exception(f"Error en /api/health: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================
# INICIAR APLICACIÓN
# ============================================
if __name__ == '__main__':
    logger.info("🚀 Iniciando Servidor...")
    logger.info("📂 Sistema Multi-Tenant para Panaderías")
    logger.info("🌐 http://localhost:5000")
    logger.info("=" * 50)
    
    # ✅ NUEVO: Inicializar tenants UNA SOLA VEZ al arrancar
    inicializar_al_arranque()
    
    app.run(debug=True, host='0.0.0.0', port=5000)