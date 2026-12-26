import json
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime, timedelta
import math
from sqlalchemy import func, extract
from werkzeug.security import generate_password_hash, check_password_hash 
from sqlalchemy.orm import backref

# SOLO esta línea - elimina cualquier otra db
db = SQLAlchemy()


# 🆕 SISTEMA DE ROLES Y PERMISOS - VERSIÓN CORREGIDA
class Usuario(UserMixin, db.Model):
    __tablename__ = 'usuarios'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    nombre_completo = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120))
    telefono = db.Column(db.String(20))
    
    # 🆕 NUEVOS CAMPOS PARA ROLES
    rol = db.Column(db.String(20), default='cajero')  # cajero, supervisor, administrador, gerente
    activo = db.Column(db.Boolean, default=True)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_ultimo_acceso = db.Column(db.DateTime)
    sucursal_id = db.Column(db.Integer, db.ForeignKey('sucursales.id'), nullable=True)  # Para multi-sucursal futuro
    # COMENTADO TEMPORALMENTE PARA MIGRACIÓN:
    # panaderia_id = db.Column(db.Integer, db.ForeignKey('configuracion_panaderia.id'), nullable=False, default=1)
    # CAMPO TEMPORAL SIN FOREIGN KEY:
    panaderia_id = db.Column(db.Integer, nullable=False)  # ✅ Sin Foreign Key
    tenant_id = db.Column(db.Integer, nullable=True)
    
    # 🆕 RELACIÓN CON PERMISOS PERSONALIZADOS
    permisos_personalizados = db.relationship('PermisoUsuario', backref='usuario', lazy=True, cascade='all, delete-orphan')
    
    # 🆕 CORREGIDO: Cambiar nombre de relación para evitar conflicto
    ventas_realizadas = db.relationship(
        'Venta',
        foreign_keys='Venta.usuario_id',   # ← Feature Anulación POS: aclarar CUÁL FK usar
        backref='usuario_asociado',
        lazy=True
    )
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
   # 🆕 MÉTODOS ACTUALIZADOS PARA GESTIÓN DE PERMISOS
    def tiene_permiso(self, modulo, accion):
        """Verificar si usuario tiene permiso para acción en módulo"""
        # 1. Administrador tiene acceso completo
        if self.rol == 'admin_cliente':
            return True
            
        # 2. Verificar permisos personalizados primero
        permiso_personalizado = PermisoUsuario.query.filter_by(
            usuario_id=self.id, 
            modulo=modulo, 
            accion=accion
        ).first()
        
        if permiso_personalizado:
            return permiso_personalizado.permitido
        
        # 3. Fallback a permisos del rol
        permisos_rol = ROLES_PERMISOS.get(self.rol, {})
        acciones_permitidas = permisos_rol.get(modulo, [])
        
        return accion in acciones_permitidas
    
    def puede_acceder_modulo(self, modulo):
        """Verificar si usuario puede acceder a un módulo completo"""
        if self.rol == 'admin_cliente':
            return True
            
        # Verificar permisos personalizados
        tiene_permiso_personal = PermisoUsuario.query.filter_by(
            usuario_id=self.id, 
            modulo=modulo, 
            permitido=True
        ).first()
        
        if tiene_permiso_personal:
            return True
            
        # Verificar permisos del rol
        permisos_rol = ROLES_PERMISOS.get(self.rol, {})
        return modulo in permisos_rol
    
    def obtener_modulos_permitidos(self):
        """Obtener lista de módulos a los que tiene acceso"""
        if self.rol == 'admin_cliente':
            return list(MODULOS_SISTEMA.keys())
        
        permisos_rol = ROLES_PERMISOS.get(self.rol, {})
        return list(permisos_rol.keys())
    
    def modulos_con_acceso_completo(self):
        """
        Devuelve solo los módulos donde el usuario tiene acceso 'completo'.
        Excluye módulos donde solo tiene permisos parciales (ej: ver_cierre).
        
        Regla:
        - admin_cliente → todos los módulos EXCEPTO los exclusivos de super_admin
        - otros roles → módulos con ≥2 acciones O en LISTA_BLANCA
        """
        # Módulos exclusivos de super_admin (NO accesibles por admin_cliente)
        MODULOS_EXCLUSIVOS_SUPER_ADMIN = {'clientes'}  # gestion_clientes
        
        # Admin ve todos los módulos EXCEPTO los exclusivos de super_admin
        if self.rol == 'admin_cliente':
            return [m for m in MODULOS_SISTEMA.keys() 
                    if m not in MODULOS_EXCLUSIVOS_SUPER_ADMIN]
        
        # Módulos siempre visibles si el rol los tiene (aunque sea 1 acción)
        LISTA_BLANCA = {'dashboard'}
        
        modulos_completos = []
        permisos_rol = ROLES_PERMISOS.get(self.rol, {})
        
        for modulo, acciones in permisos_rol.items():
            if len(acciones) >= 2 or modulo in LISTA_BLANCA:
                modulos_completos.append(modulo)
        
        return modulos_completos
    
    def __repr__(self):
        return f'<Usuario {self.username} - {self.rol}>'

# 🆕 DEFINICIÓN DE ROLES Y PERMISOS (MANTENER IGUAL)
MODULOS_SISTEMA = {
    'dashboard': 'Panel Principal',
    'punto_venta': 'Punto de Venta',
    'productos': 'Gestión de Productos',
    'categorias': 'Categorías',
    'produccion': 'Producción y Recetas',
    'inventario': 'Inventario y Materias Primas',
    'clientes': 'Gestión de Clientes',
    'proveedores': 'Proveedores',
    'finanzas': 'Control Financiero',
    'reportes': 'Reportes y Análisis',
    'configuracion': 'Configuración',
    'activos': 'Activos Fijos',
    'usuarios': 'Gestión de Usuarios',
    'sistema': 'Sistema y Diagnóstico'
}

ROLES_PERMISOS = {
    'cajero': {
        'dashboard': ['ver'],
        'punto_venta': ['vender', 'ver_ventas_propias', 'imprimir_ticket', 'cierre_caja'], 
        'reportes': ['ver_cierre'],  # 🆕 AGREGADO: Permiso para ver cierre de caja
        'finanzas': [],  # (Fase F, 13 Nov) ver_cierre_diario eliminado
        'usuarios': ['ver_perfil']  # Solo puede ver su propio perfil
    },
    
    'supervisor': {
        'dashboard': ['ver'],
        'punto_venta': ['vender', 'ver_todas_ventas', 'anular_ventas', 'cierre_caja'],
        'productos': ['ver', 'editar_stock'],
        'produccion': ['ver', 'producir'],
        'inventario': ['ver'],
        'clientes': ['ver', 'gestionar'],
        'proveedores': ['ver'],
        'ventas': ['ver_todas', 'exportar'],
        'reportes': ['ver_ventas', 'ver_produccion', 'ver_cierre'],  # 🆕 AGREGADO: ver_cierre
        # 'finanzas': ['ver_cierre_diario'],  # (Fase F, 13 Nov) Eliminado: cierre legacy
        'usuarios': ['ver_perfil']
    },
    
    'gerente': {
        'dashboard': ['ver'],
        'punto_venta': ['vender', 'ver_todas_ventas', 'anular_ventas', 'cierre_caja'],
        'productos': ['ver', 'crear', 'editar', 'eliminar'],
        'categorias': ['ver', 'gestionar'],
        'produccion': ['ver', 'producir', 'crear_recetas', 'editar_recetas'],
        'inventario': ['ver', 'gestionar'],
        'clientes': ['ver', 'gestionar'],
        'proveedores': ['ver', 'gestionar'],
        'ventas': ['ver_todas', 'exportar', 'analizar'],
        'reportes': ['ver_todos', 'exportar', 'analizar', 'ver_cierre'],  # 🆕 AGREGADO: ver_cierre
        'finanzas': ['ver_todo', 'gestionar'],
        'activos': ['ver', 'gestionar'],
        'configuracion': ['ver', 'editar_parametros'],
        'usuarios': ['ver_perfil']
    },
    
    'admin_cliente': {
        # ✅ Acceso completo a TODOS los módulos EXCEPTO gestion_clientes
        'dashboard': ['ver'],
        'punto_venta': ['vender', 'ver_todas_ventas', 'anular_ventas', 'cierre_caja'],
        'productos': ['ver', 'crear', 'editar', 'eliminar'],
        'categorias': ['ver', 'gestionar'],
        'produccion': ['ver', 'producir', 'crear_recetas', 'editar_recetas'],
        'inventario': ['ver', 'gestionar'],
        # ❌ ELIMINADO: 'clientes' - NO debe tener acceso
        'proveedores': ['ver', 'gestionar'],
        'finanzas': ['ver_todo', 'gestionar'],
        'reportes': ['ver_todos', 'exportar', 'analizar', 'ver_cierre'],
        'configuracion': ['ver', 'editar_parametros'],
        'activos': ['ver', 'gestionar'],  # ✅ CORRECTO
        'usuarios': ['gestionar', 'ver_perfil'],  # ✅ CORRECTO (se llama 'usuarios')
        # ❌ ELIMINADO: 'gestion_usuarios' - no existe
        'sistema': ['diagnosticar']
        # ❌ NO incluye: 'clientes' (exclusivo de super_admin)
    },
    
    'super_admin': {
        # 🎯 ACCESO COMPLETO A TODO EL SISTEMA
        'dashboard': ['ver'],
        'punto_venta': ['vender', 'ver_todas_ventas', 'anular_ventas', 'cierre_caja'],
        'productos': ['ver', 'crear', 'editar', 'eliminar'],
        'categorias': ['ver', 'gestionar'],
        'produccion': ['ver', 'producir', 'crear_recetas', 'editar_recetas'],
        'inventario': ['ver', 'gestionar'],
        'clientes': ['ver', 'gestionar'],
        'proveedores': ['ver', 'gestionar'],
        'finanzas': ['ver_todo', 'gestionar'],
        'reportes': ['ver_todos', 'exportar', 'analizar', 'ver_cierre'],  # 🆕 AGREGADO: ver_cierre
        'configuracion': ['ver', 'editar_parametros'],
        'activos': ['ver', 'gestionar'],
        'usuarios': ['gestionar', 'ver_perfil'],
        'sistema': ['diagnosticar', 'gestion_clientes']  # ✅ Solo super_admin ve gestión de clientes
    }
}

class Sucursal(db.Model):
    __tablename__ = 'sucursales'
    
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    direccion = db.Column(db.Text)
    telefono = db.Column(db.String(20))
    activa = db.Column(db.Boolean, default=True)
    
    usuarios = db.relationship('Usuario', backref='sucursal', lazy=True)
    
    def __repr__(self):
        return f'<Sucursal {self.nombre}>'
    
# =============================================
# 🆕 CLASE CATEGORÍA (FALTANTE) - AGREGAR ANTES DE PRODUCTO
# =============================================

class Categoria(db.Model):
    __tablename__ = 'categorias'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    descripcion = db.Column(db.Text, nullable=True)  # ✅ Fase C.3: campo descriptivo
    
    # ✅ NUEVO: Relación con panadería para multicliente
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    panaderia = db.relationship('Panaderia', backref=db.backref('categorias_list', lazy=True))
    
    # Relación con productos
    productos = db.relationship('Producto', backref='categoria_rel', lazy=True)
    
    def __repr__(self):
        return f'<Categoria {self.nombre}>'
    
# =============================================
# 🆕 MODELO PARA CONFIGURACIÓN DE PANADERÍA Y LICENCIAS
# =============================================

class ConfiguracionPanaderia(db.Model):
    __tablename__ = 'configuracion_panaderia'
    
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)# ✅ PRIMARY KEY PRIMERO Y AUTOINCREMENT
    panaderia_id = db.Column(db.Integer, nullable=False)
    
    # 🆕 CAMPO PARA SINCRONIZAR CON TENANT_MASTER
    tenant_id = db.Column(db.Integer, nullable=True)
    
    # 🆕 CAMPO PARA ACTIVAR/DESACTIVAR CLIENTE
    activo = db.Column(db.Boolean, default=True)
    
    # INFORMACIÓN BÁSICA DE LA PANADERÍA
    nombre_panaderia = db.Column(db.String(200), nullable=False, default='Mi Panadería')
    telefono_contacto = db.Column(db.String(20))
    direccion = db.Column(db.Text)
    
    # 🆕 SISTEMA DE LICENCIAS Y LÍMITES
    tipo_licencia = db.Column(db.String(20), default='local')
    max_usuarios = db.Column(db.Integer, default=3)
    ventas_ilimitadas = db.Column(db.Boolean, default=True)
    
    # CONTROL DE SUSCRIPCIÓN PARA NUBE
    fecha_expiracion = db.Column(db.Date)
    estado_suscripcion = db.Column(db.String(20), default='activa')
    dias_gracia = db.Column(db.Integer, default=7)
    
    # SISTEMA DE NOTIFICACIONES
    ultima_notificacion = db.Column(db.DateTime)
    notificaciones_pendientes = db.Column(db.Integer, default=0)
    
    # DATOS DE FACTURACIÓN CLIENTE NUBE
    razon_social = db.Column(db.String(200))
    nit = db.Column(db.String(20))
    email_facturacion = db.Column(db.String(120))
    telefono_facturacion = db.Column(db.String(20))
    
    # DATOS DE PAGO
    metodo_pago = db.Column(db.String(50), default='transferencia')
    referencia_pago = db.Column(db.String(100))
    
    # FECHAS DE CONTROL
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    ultimo_cierre = db.Column(db.Date)
    sistema_activo = db.Column(db.Boolean, default=True)
    
    def __repr__(self):
        return f'<ConfiguracionPanaderia {self.nombre_panaderia} - {self.tipo_licencia}>'
    
    # =============================================
    # MÉTODOS DE LA CLASE
    # =============================================
    
    @property
    def usuarios_activos_count(self):
        """Cuenta cuántos usuarios activos tiene la panadería"""
        # ✅ FILTRAR POR panaderia_id
        return Usuario.query.filter_by(
            panaderia_id=self.panaderia_id,
            activo=True
        ).count()
    
    @property
    def puede_crear_usuario(self):
        """Verifica si se puede crear un nuevo usuario"""
        return self.usuarios_activos_count < self.max_usuarios
    
    @property
    def usuarios_restantes(self):
        """Calcula cuántos usuarios más se pueden crear"""
        return max(0, self.max_usuarios - self.usuarios_activos_count)
    
    @property
    def suscripcion_activa(self):
        """Verifica si la suscripción está activa (solo para nube)"""
        if self.tipo_licencia == 'local':
            return True
        
        if self.estado_suscripcion == 'bloqueada':
            return False
        
        if self.fecha_expiracion:
            from datetime import datetime
            fecha = self.fecha_expiracion
            # ✅ Convertir datetime a date si es necesario
            if isinstance(fecha, datetime):
                fecha = fecha.date()
            dias_restantes = (fecha - datetime.now().date()).days
            return dias_restantes + self.dias_gracia > 0
        
        return True
    
    @property
    def dias_para_expiracion(self):
        """Calcula días restantes para expiración (solo nube)"""
        if self.tipo_licencia == 'local' or not self.fecha_expiracion:
            return 999
        
        from datetime import datetime
        fecha = self.fecha_expiracion
        # ✅ Convertir datetime a date si es necesario
        if isinstance(fecha, datetime):
            fecha = fecha.date()
        
        dias = (fecha - datetime.now().date()).days
        return dias
    
    @property
    def estado_suscripcion_detallado(self):
        """Estado detallado de la suscripción - ACTUALIZADO AUTOMÁTICAMENTE"""
        # 🔄 Actualizar estado antes de mostrarlo
        self.actualizar_estado_suscripcion()
        
        if self.tipo_licencia == 'local':
            return "Licencia Local - Permanente"
        
        if self.estado_suscripcion == 'bloqueada':
            return "🔴 BLOQUEADA - Contactar soporte"
        
        if self.estado_suscripcion == 'expirada':
            return "🔴 EXPIRADA - Renovar para continuar"
        
        if self.estado_suscripcion == 'activa':
            dias = self.dias_para_expiracion
            if dias > 30:
                return f"🟢 ACTIVA - {dias} días restantes"
            elif dias > 7:
                return f"🟡 ACTIVA - {dias} días restantes ⚠️"
            elif dias > 0:
                return f"🟠 POR VENCER - {dias} días ⚠️⚠️"
            else:
                return f"🟢 ACTIVA - Sin fecha de vencimiento"
        
        return "Estado desconocido"
    
    def actualizar_estado_suscripcion(self):
        """Actualiza el estado de suscripción basado en fechas"""
        if self.tipo_licencia == 'local':
            self.estado_suscripcion = 'activa'
            return
        
        if not self.fecha_expiracion:
            self.estado_suscripcion = 'activa'
            return
        
        from datetime import datetime
        fecha = self.fecha_expiracion
        # ✅ Convertir datetime a date si es necesario
        if isinstance(fecha, datetime):
            fecha = fecha.date()
        dias_restantes = (fecha - datetime.now().date()).days
        
        if dias_restantes + self.dias_gracia < 0:
            self.estado_suscripcion = 'bloqueada'
        elif dias_restantes < 0:
            self.estado_suscripcion = 'expirada'
        else:
            self.estado_suscripcion = 'activa'           

class Panaderia(db.Model):
    __tablename__ = 'panaderias'
    
    id = db.Column(db.Integer, primary_key=True)
    # DT-32 fix: columna panaderia_id eliminada (redundante con id)
    nombre = db.Column(db.String(100), nullable=False)
    direccion = db.Column(db.String(200))
    telefono = db.Column(db.String(20))
    email = db.Column(db.String(100))
    ruc = db.Column(db.String(20))
    propietario = db.Column(db.String(100))
    
    # CONFIGURACIÓN
    moneda = db.Column(db.String(10), default='USD')
    impuesto = db.Column(db.Float, default=0.0)
    logo = db.Column(db.String(200))
    
    # CONTROL
    activa = db.Column(db.Boolean, default=True)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<Panaderia {self.nombre}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'nombre': self.nombre,
            'direccion': self.direccion,
            'telefono': self.telefono,
            'email': self.email,
            'moneda': self.moneda,
            'activa': self.activa
        }
        
class Producto(db.Model):
    __tablename__ = 'productos'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    descripcion = db.Column(db.Text)
    categoria_id = db.Column(db.Integer, db.ForeignKey('categorias.id'), nullable=False)
    stock_actual = db.Column(db.Integer, default=0)  # ← NUEVO CAMPO
    stock_minimo = db.Column(db.Integer, default=10) # ← NUEVO CAMPO
    precio_venta = db.Column(db.Float, nullable=False)
    codigo_barras = db.Column(db.String(50), unique=True)
    activo = db.Column(db.Boolean, default=True)
     # ✅ NUEVO: Campos para aprendizaje automático
    vida_util_dias = db.Column(db.Integer, default=3)  # ✅ Vida útil realista del pan
    es_pan = db.Column(db.Boolean, default=True)  # ✅ Para identificar productos sin IVA
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    # ✅ NUEVO: Tipo de producto
    tipo_producto = db.Column(db.String(20), default='produccion')  # 'produccion' o 'externo'
    
    # ✅ NUEVO: Campos para productos externos
    costo_compra = db.Column(db.Float, default=0)  # Solo para productos externos
    proveedor_externo = db.Column(db.String(100))  # Solo para productos externos
    
    # ✅ ACTUALIZAR RELACIÓN CON RECETA (One-to-One)
    receta_id = db.Column(db.Integer, db.ForeignKey('recetas.id'), nullable=True)
    receta = db.relationship('Receta', 
                           foreign_keys=[receta_id],
                           backref=db.backref('producto_asociado', uselist=False))
    
    # ✅ NUEVO: Relación con panadería para multicliente
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    panaderia = db.relationship('Panaderia', backref=db.backref('productos_list', lazy=True))
    
    # PORCIONES: el producto "Porción de X" sale de partir la torta X. No lleva receta_id
    # (la receta es de la torta entera); su costo por porción se guarda en costo_compra
    torta_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=True)
    porciones_habituales = db.Column(db.Integer, nullable=True)
    torta = db.relationship('Producto', foreign_keys=[torta_id], remote_side=[id],
                            backref=db.backref('porcion', uselist=False))
    
    # ✅ NUEVAS PROPIEDADES CALCULADAS
    @property
    def costo_real(self):
        """Costo por unidad: el de su receta; sin receta, el guardado. 0 si no se conoce"""
        return (self.receta.costo_unitario if self.receta else 0) or self.costo_compra or 0

    @property
    def torta_principal(self):
        """La torta de la receta principal: todos sus tamaños comparten una sola porción"""
        principal = self.receta.principal if self.receta else None
        return principal.producto if principal and principal.producto else self

    @property
    def porcion_venta(self):
        """La porción en que se parte esta torta (la misma para todos sus tamaños)"""
        return self.torta_principal.porcion

    @property
    def porciones_sugeridas(self):
        """En cuántas porciones se suele partir este tamaño"""
        return self.porciones_habituales or (self.porcion.porciones_habituales if self.porcion else None)

    def partir(self, tortas, porciones, precio, usuario_id):
        """Parte tortas enteras en porciones: resta las tortas, suma las porciones y lo anota.

        porciones: las que salen de CADA torta. El precio es el que escribió el panadero.
        Si quedaban porciones, su costo se promedia con el de las nuevas.
        """
        principal = self.torta_principal
        porcion, nuevas = principal.porcion, tortas * porciones
        if not porcion:
            porcion = Producto(categoria_id=principal.categoria_id, stock_actual=0, stock_minimo=0, costo_compra=0,
                               tipo_producto='produccion', vida_util_dias=principal.vida_util_dias,
                               panaderia_id=self.panaderia_id, torta=principal)
            db.session.add(porcion)
        principal.sincronizar_porcion()
        porcion.precio_venta = precio
        # Cada tamaño recuerda sus porciones; las de la principal también sirven para la proyección
        self.porciones_habituales = porciones
        if principal is self:
            porcion.porciones_habituales = porciones
        porcion.activo = True

        antes_torta, antes_porcion = self.stock_actual, max(porcion.stock_actual or 0, 0)
        porcion.costo_compra = (antes_porcion * (porcion.costo_compra or 0) + tortas * self.costo_real) / (antes_porcion + nuevas)
        self.stock_actual = antes_torta - tortas
        porcion.stock_actual = antes_porcion + nuevas
        db.session.flush()

        nota = f'Se partieron {tortas} de {self.nombre} en {porciones} porciones cada una'
        for producto, antes, cantidad in ((self, antes_torta, tortas), (porcion, antes_porcion, nuevas)):
            db.session.add(HistorialInventario(
                panaderia_id=self.panaderia_id, producto_id=producto.id, cantidad_anterior=antes,
                cantidad_nueva=producto.stock_actual, cantidad_utilizada=cantidad,
                tipo_movimiento='particion_torta', usuario_id=usuario_id, observaciones=nota
            ))
        return porcion

    @property
    def ultimo_corte(self):
        """El último corte de esta torta, solo si se puede deshacer; si no, None.

        Se puede mientras todas sus porciones sigan en el stock y no se haya deshecho ya.
        """
        porcion = self.porcion_venta
        if not porcion:
            return None
        corte, entera = (
            HistorialInventario.query.filter(
                HistorialInventario.producto_id == producto.id,
                HistorialInventario.tipo_movimiento.in_(('particion_torta', 'deshacer_corte'))
            ).order_by(HistorialInventario.id.desc()).first()
            for producto in (porcion, self)
        )
        if not corte or not entera or corte.tipo_movimiento != 'particion_torta':
            return None
        # La porción es de todos los tamaños: el último corte tiene que ser de este
        if entera.tipo_movimiento != 'particion_torta' or entera.observaciones != corte.observaciones:
            return None
        if (porcion.stock_actual or 0) < corte.cantidad_nueva:
            return None
        return {'tortas': int(entera.cantidad_utilizada), 'porciones': int(corte.cantidad_utilizada)}

    def deshacer_corte(self, usuario_id):
        """Devuelve el último corte: vuelven las tortas enteras y salen sus porciones.

        El precio de la porción no se toca: solo cambia cuando el panadero lo escribe.
        """
        corte, porcion = self.ultimo_corte, self.porcion_venta
        if not corte:
            return None

        antes_torta, antes_porcion = self.stock_actual or 0, porcion.stock_actual
        quedan = antes_porcion - corte['porciones']
        if quedan > 0:
            # Se saca del promedio lo que costaron las tortas que se devuelven
            costo = (antes_porcion * (porcion.costo_compra or 0) - corte['tortas'] * self.costo_real) / quedan
            if costo > 0:
                porcion.costo_compra = costo
        self.stock_actual = antes_torta + corte['tortas']
        porcion.stock_actual = quedan

        nota = f"Se deshizo el corte de {corte['tortas']} de {self.nombre} ({corte['porciones']} porciones)"
        for producto, antes, cantidad in ((self, antes_torta, corte['tortas']), (porcion, antes_porcion, corte['porciones'])):
            db.session.add(HistorialInventario(
                panaderia_id=self.panaderia_id, producto_id=producto.id, cantidad_anterior=antes,
                cantidad_nueva=producto.stock_actual, cantidad_utilizada=cantidad,
                tipo_movimiento='deshacer_corte', usuario_id=usuario_id, observaciones=nota
            ))
        return corte

    def sincronizar_porcion(self):
        """La porción siempre lleva el nombre (sin el tamaño) y la categoría de su torta"""
        if self.porcion:
            self.porcion.nombre = f'Porción de {self.receta.nombre if self.receta else self.nombre}'[:100]
            self.porcion.categoria_id = self.categoria_id
            self.porcion.es_pan = self.es_pan

    @property
    def es_produccion_interna(self):
        return self.tipo_producto == 'produccion'
    
    @property
    def es_producto_externo(self):
        return self.tipo_producto == 'externo'
    
    @property
    def utilidad_unitaria(self):
        if self.es_producto_externo:
            return self.precio_venta - self.costo_compra
        return 0  # Para producción interna, la utilidad se calcula en la receta
    
    @property
    def margen_utilidad(self):
        if self.es_producto_externo and self.precio_venta > 0:
            return (self.utilidad_unitaria / self.precio_venta) * 100
        return 0  
    
class Proveedor(db.Model):
    __tablename__ = 'proveedor'
    id = db.Column(db.Integer, primary_key=True)
    panaderia_id = db.Column(db.Integer, nullable=False)
    nombre = db.Column(db.String(100), nullable=False)
    contacto = db.Column(db.String(100))
    telefono = db.Column(db.String(20))
    email = db.Column(db.String(100))
    direccion = db.Column(db.Text)
    productos_que_suministra = db.Column(db.Text)
    tiempo_entrega_dias = db.Column(db.Integer, default=1)
    evaluacion = db.Column(db.Integer, default=5)
    activo = db.Column(db.Boolean, default=True)
    fecha_registro = db.Column(db.DateTime, default=datetime.now)
    
    # ✅ RELACIÓN CORREGIDA - Solo esta es necesaria
    # La relación se define en MateriaPrima con backref

class ProductoExterno(db.Model):
    __tablename__ = 'productos_externos'
    
    id = db.Column(db.Integer, primary_key=True)
    codigo_barras = db.Column(db.String(100), unique=True)
    nombre = db.Column(db.String(200), nullable=False)
    descripcion = db.Column(db.Text)
    categoria = db.Column(db.String(100), nullable=False)
    marca = db.Column(db.String(100))
    
    # RELACIÓN CON PROVEEDOR
    proveedor_id = db.Column(db.Integer, db.ForeignKey('proveedor.id'))
    proveedor = db.relationship('Proveedor', backref='productos')
    
    # RELACIÓN CON PANADERÍA (CORREGIDA)
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    panaderia = db.relationship('Panaderia', backref='productos_externos')
    
    # INVENTARIO Y PRECIOS
    stock_actual = db.Column(db.Integer, default=0)
    stock_minimo = db.Column(db.Integer, default=5)
    fecha_vencimiento = db.Column(db.Date, nullable=True)  # 🆕 AGREGADO
    precio_compra = db.Column(db.Float, nullable=False)
    precio_venta = db.Column(db.Float, nullable=False)
    
    # MÉTRICAS AUTOMÁTICAS
    total_ventas = db.Column(db.Integer, default=0)
    total_ingresos = db.Column(db.Float, default=0.0)
    utilidad_total = db.Column(db.Float, default=0.0)
    
    # CONTROL
    activo = db.Column(db.Boolean, default=True)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_ultima_compra = db.Column(db.DateTime)
    fecha_ultima_venta = db.Column(db.DateTime)
    
    def calcular_utilidad_unitaria(self):
        return self.precio_venta - self.precio_compra
    
    def calcular_margen_ganancia(self):
        if self.precio_compra > 0:
            return (self.calcular_utilidad_unitaria() / self.precio_compra) * 100
        return 0
    
    def valor_inventario(self):
        return self.stock_actual * self.precio_compra
    
    def __repr__(self):
        return f'<ProductoExterno {self.nombre} (Panadería {self.panaderia_id})>'

class CompraExterna(db.Model):
    __tablename__ = 'compras_externas'
    
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    producto_externo_id = db.Column(db.Integer, db.ForeignKey('productos_externos.id'))
    proveedor_id = db.Column(db.Integer, db.ForeignKey('proveedor.id'))
    cantidad = db.Column(db.Integer, nullable=False)
    precio_unitario = db.Column(db.Float, nullable=False)
    total = db.Column(db.Float, nullable=False)
    fecha_compra = db.Column(db.DateTime, default=datetime.utcnow)
    factura = db.Column(db.String(50))
    observaciones = db.Column(db.Text)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    
    # ✅ RELACIONES (ambas FK existen ahora)
    producto = db.relationship('ProductoExterno', backref='compras_externas')
    proveedor = db.relationship('Proveedor', backref='compras_externas')


class MateriaPrima(db.Model):
    __tablename__ = 'materias_primas'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    proveedor_id = db.Column(db.Integer, db.ForeignKey('proveedor.id'), nullable=False)
    unidad_medida = db.Column(db.String(20), nullable=False)
    costo_promedio = db.Column(db.Float, default=0)
    stock_actual = db.Column(db.Float, default=0)
    stock_minimo = db.Column(db.Float, default=0)
    fecha_ultima_actualizacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_vencimiento = db.Column(db.Date, nullable=True)
    activo = db.Column(db.Boolean, default=True)
    
    # NUEVOS CAMPOS PARA EL SISTEMA DE EMPAQUES
    unidad_compra = db.Column(db.String(50), default='Unidad')
    gramos_por_empaque = db.Column(db.Float, default=1.0)
    stock_minimo_empaques = db.Column(db.Integer, default=1)
    
    # ✅ RELACIÓN CON PANADERÍA (NUEVO - CLAVE PARA MULTICLIENTE)
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    panaderia = db.relationship('Panaderia', backref='materias_primas')
    
    # Relación con proveedor
    proveedor = db.relationship('Proveedor', backref='materias_primas')

    # ✅ AGREGA ESTAS PROPIEDADES QUE FALTAN
    @property
    def valor_inventario(self):
        """Calcula el valor total del inventario de esta materia prima"""
        return self.stock_actual * self.costo_promedio

    @property
    def stock_empaques_actual(self):
        """Calcula el stock actual en empaques"""
        if self.gramos_por_empaque > 0:
            return self.stock_actual / self.gramos_por_empaque
        return 0

    @property
    def proveedor_rel(self):
        """Propiedad para compatibilidad con el template"""
        return self.proveedor

    def __repr__(self):
        return f'<MateriaPrima {self.nombre} (Panadería {self.panaderia_id})>'
    
# Moldes usuales en panadería: (libras, nombre, diámetro aproximado).
# Las libras son el nombre comercial del molde, NO el peso de la mezcla que lleva.
MOLDES_USUALES = (
    (0.25, '¼ de libra', '15–18 cm'),
    (0.5, '½ libra', '20–22 cm'),
    (0.75, '¾ de libra', ''),
    (1.0, '1 libra', '25–26 cm'),
    (1.5, '1½ libras', '29 cm'),
    (2.0, '2 libras (1 kilo)', '33 cm'),
)


class Receta(db.Model):
    __tablename__ = 'recetas'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(255), nullable=False)
    descripcion = db.Column(db.Text)
    categoria = db.Column(db.String(100))
    peso_unidad_gramos = db.Column(db.Float, nullable=False, default=0)
    porcentaje_perdida = db.Column(db.Float, default=10.0)
    costo_total = db.Column(db.Float, default=0)
    precio_venta = db.Column(db.Float, default=0)
    activo = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    porcentaje_cif = db.Column(db.Float, default=45.0)  # 45% por defecto
    porcentaje_merma_manejo = db.Column(db.Float, default=2.0)
    margen_deseado = db.Column(db.Float, default=30.0)
    
    # NUEVOS CAMPOS PARA EL SISTEMA DE PRECIOS REALES
    precio_venta_real = db.Column(db.Float, default=0)  # ✅ PRECIO REAL DE VENTA
    precio_venta_unitario = db.Column(db.Float, default=0)  # Precio teórico por unidad
    precio_por_gramo = db.Column(db.Float, default=0)  # Precio por gramo teórico
    
    # CAMPOS EXISTENTES DE PRODUCCIÓN
    peso_total_masa = db.Column(db.Float, default=0)  # Peso total en gramos
    unidades_obtenidas = db.Column(db.Integer, default=0)  # Unidades por lote
    peso_horneado_unidad = db.Column(db.Float, default=0)  # Peso después de horneado
    costo_materias_primas = db.Column(db.Float, default=0)  # Costo solo de materias primas
    costo_indirecto = db.Column(db.Float, default=0)  # Costos indirectos (CIF)
    margen_ganancia = db.Column(db.Float, default=0)  # Margen de ganancia teórico
    
    # MOLDES (tortas, ponqués, pan de molde). Sin moldes_por_mezcla, la masa se divide por peso
    moldes_por_mezcla = db.Column(db.Integer, nullable=True)  # Cuántos moldes llena la mezcla
    molde_libras = db.Column(db.Float, nullable=True)  # Tamaño comercial; vacío = "Otro"
    molde_nombre = db.Column(db.String(50), nullable=True)  # Nombre del molde cuando es "Otro"
    
    # TAMAÑOS: la misma torta en otro molde es una receta ligada a la principal, con su propio
    # producto, precio y stock. Sus ingredientes salen de la principal: nunca se editan aparte
    tamano_de_id = db.Column(db.Integer, db.ForeignKey('recetas.id'), nullable=True)
    tamano_parte = db.Column(db.Float, nullable=True)  # Mezcla que lleva frente a UNA torta de la principal
    principal = db.relationship('Receta', foreign_keys=[tamano_de_id], remote_side=[id],
                                backref=db.backref('tamanos', order_by='Receta.molde_libras'))
    
    
     # =============================================
    # ✅ NUEVO: RELACIÓN CON PRODUCTO (PASO 1.1)
    # =============================================
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=True)
    producto = db.relationship('Producto', 
                             foreign_keys=[producto_id],
                             backref=db.backref('receta_asociada', uselist=False)) 
    # =============================================
    
    # ✅ NUEVO: Relación con panadería para multicliente
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    panaderia = db.relationship('Panaderia', backref=db.backref('recetas_list', lazy=True))
    
    ingredientes = db.relationship('RecetaIngrediente', backref='receta', lazy=True, cascade='all, delete-orphan')
    
    
    # PROPIEDADES CALCULADAS PARA ANÁLISIS REAL
    @property
    def precio_venta_efectivo(self):
        """Precio que realmente se usa: real si existe, sino teórico"""
        return self.precio_venta_real if self.precio_venta_real > 0 else self.precio_venta_unitario
    
    @property
    def es_pan(self):
        """Es pan según su categoría (no por el nombre: "empanada" contiene "pan")"""
        return (self.categoria or '').strip().lower() in ('pan', 'panaderia', 'panadería')

    @property
    def molde(self):
        """Nombre del molde que usa la receta, o None si se divide por peso"""
        if not self.moldes_por_mezcla:
            return None
        for libras, nombre, _ in MOLDES_USUALES:
            if self.molde_libras == libras:
                return nombre
        return self.molde_nombre or 'Otro'

    @property
    def nombre_en_venta(self):
        """Nombre en el Punto de Venta: si la torta tiene varios tamaños, cada una dice el suyo"""
        principal = self.principal or self
        if principal is self and not self.tamanos:
            return self.nombre[:100]
        # El producto admite 100 letras: se recorta la torta, nunca el tamaño
        fin = f' {self.molde}'
        return principal.nombre[:100 - len(fin)] + fin

    def sincronizar_con_principal(self):
        """Pone al día un tamaño con su receta principal: nombre, ingredientes, toppings y costo.

        Nunca toca el precio real ni el del Punto de Venta.
        """
        principal = self.principal
        self.nombre = f'{principal.nombre} {self.molde}'
        for campo in ('descripcion', 'categoria', 'porcentaje_perdida', 'porcentaje_merma_manejo',
                      'porcentaje_cif', 'margen_deseado'):
            setattr(self, campo, getattr(principal, campo))

        # La receta del tamaño es para UN molde
        self.moldes_por_mezcla = 1
        factor = self.tamano_parte / principal.moldes_por_mezcla
        with db.session.no_autoflush:
            self.ingredientes = [RecetaIngrediente(
                materia_prima=i.materia_prima, cantidad=i.cantidad_gramos * factor,
                cantidad_gramos=i.cantidad_gramos * factor, porcentaje_aplicado=i.porcentaje_aplicado,
                unidad_medida=i.unidad_medida, panaderia_id=self.panaderia_id
            ) for i in principal.ingredientes]
            self.toppings = [RecetaTopping(
                materia_prima=t.materia_prima, sub_receta_id=t.sub_receta_id,
                cantidad_por_unidad=t.cantidad_por_unidad * factor, unidad_medida=t.unidad_medida,
                panaderia_id=self.panaderia_id, activo=True
            ) for t in principal.toppings if t.activo]
            self.actualizar_costos()

            if self.producto:
                self.producto.nombre = self.nombre_en_venta
                self.producto.es_pan = self.es_pan
                if principal.producto:
                    self.producto.categoria_id = principal.producto.categoria_id
                self.producto.sincronizar_porcion()

    def unidades_teoricas(self, peso_total_masa):
        """Unidades del lote antes de la merma: los moldes que llena, o masa ÷ peso por unidad"""
        if self.moldes_por_mezcla:
            return self.moldes_por_mezcla
        if not self.peso_unidad_gramos or self.peso_unidad_gramos <= 0:
            return 0
        return math.floor((peso_total_masa or 0) / self.peso_unidad_gramos + 1e-9)

    @property
    def unidades_exactas(self):
        """Unidades para vender del lote, con decimales: 2 panes con 2% de merma = 1,96.

        Es el promedio a lo largo de muchos lotes y es entre lo que se reparte el costo.
        """
        return self.unidades_teoricas(self.peso_total_masa) * (1 - (self.porcentaje_merma_manejo or 0) / 100)

    @property
    def costo_unitario(self):
        """Costo por unidad para vender"""
        if not self.unidades_obtenidas or self.unidades_obtenidas <= 0:
            return 0
        exactas = self.unidades_exactas
        # Recetas antiguas pueden tener unidades que no salen de su fórmula: se respetan
        # hasta que se recalculen
        unidades = exactas if math.floor(exactas + 0.5) == self.unidades_obtenidas else self.unidades_obtenidas
        return (self.costo_total or 0) / unidades

    def aplicar_calculos(self, peso_total_masa, costo_materias_primas):
        """Única fórmula de unidades, costos y precio teórico de la receta.

        La usan crear, editar y la compra de materias primas. La misma cuenta en vivo
        está en crear_receta.html (función calcular). Nunca toca el precio real.
        """
        self.peso_total_masa = peso_total_masa
        self.costo_materias_primas = costo_materias_primas
        self.costo_indirecto = costo_materias_primas * self.porcentaje_cif / 100
        self.costo_total = self.costo_materias_primas + self.costo_indirecto

        # Con moldes, el peso de cada unidad sale de repartir la mezcla
        if self.moldes_por_mezcla:
            self.peso_unidad_gramos = peso_total_masa / self.moldes_por_mezcla

        # La pérdida de horneado solo cambia el peso final; la merma de manejo reduce las unidades
        self.peso_horneado_unidad = self.peso_unidad_gramos * (1 - self.porcentaje_perdida / 100)
        self.unidades_obtenidas = math.floor(self.unidades_exactas + 0.5)

        margen = self.margen_deseado / 100
        self.precio_venta_unitario = self.costo_unitario / (1 - margen) if margen < 1 else 0
        self.margen_ganancia = self.precio_venta_unitario * margen
        self.precio_por_gramo = self.precio_venta_unitario / self.peso_unidad_gramos if self.peso_unidad_gramos > 0 else 0
        self.precio_venta = self.precio_venta_unitario * self.unidades_obtenidas

    def actualizar_costos(self):
        """Recalcula la receta con el costo actual de sus materias primas.

        Cambian el costo y el precio teórico; el precio real y el del Punto de Venta no.
        """
        for campo, defecto in (('porcentaje_perdida', 10.0), ('porcentaje_merma_manejo', 0.0),
                               ('porcentaje_cif', 45.0), ('margen_deseado', 30.0)):
            if getattr(self, campo) is None:
                setattr(self, campo, defecto)

        peso = costo = 0
        for ingrediente in self.ingredientes:
            ingrediente.costo_unitario = ingrediente.materia_prima.costo_promedio or 0
            ingrediente.costo_ingrediente = ingrediente.cantidad_gramos * ingrediente.costo_unitario
            ingrediente.costo_total = ingrediente.costo_ingrediente
            peso += ingrediente.cantidad_gramos
            costo += ingrediente.costo_ingrediente

        teoricas = self.unidades_teoricas(peso)
        for topping in self.toppings:
            if topping.activo and topping.materia_prima:
                # cantidad_por_unidad son los gramos del lote completo
                topping.costo_total = topping.cantidad_por_unidad * (topping.materia_prima.costo_promedio or 0)
                topping.costo_unitario = topping.costo_total / teoricas if teoricas > 0 else 0
                costo += topping.costo_total

        self.aplicar_calculos(peso, costo)

    @property
    def utilidad_real_pesos(self):
        """Utilidad real en pesos por unidad"""
        if self.precio_venta_efectivo > 0:
            return self.precio_venta_efectivo - self.costo_unitario
        return 0

    @property
    def utilidad_real_porcentaje(self):
        """Margen de utilidad real en porcentaje"""
        if self.precio_venta_efectivo > 0 and self.utilidad_real_pesos > 0:
            return (self.utilidad_real_pesos / self.precio_venta_efectivo) * 100
        return 0

    @property
    def meta_utilidad(self):
        """Compara lo que se gana de verdad con la utilidad deseada (margen_deseado).

        estado: 'sin_datos', 'perdida', 'bajo_meta' o 'cumple'.
        La misma comparación en vivo está en crear_receta.html (función comparar).
        """
        precio, costo, teorico = self.precio_venta_efectivo or 0, self.costo_unitario, self.precio_venta_unitario or 0
        margen = self.margen_deseado if self.margen_deseado is not None else 30.0

        if precio <= 0 or costo <= 0:
            estado = 'sin_datos'
        elif precio < costo:
            estado = 'perdida'
        elif precio < teorico - 0.5:  # medio peso de tolerancia por redondeo
            estado = 'bajo_meta'
        else:
            estado = 'cumple'

        return {
            'estado': estado,
            'margen': margen,
            'utilidad_deseada': teorico * margen / 100,
            'falta_precio': teorico - precio,
            'costo_maximo': precio * (1 - margen / 100),
            'margen_alcanzable': math.floor((precio - costo) / precio * 100) if precio > costo else 0,
        }

    @property
    def margen_contribucion(self):
        """Margen de contribución por unidad (igual a utilidad en pesos)"""
        return self.utilidad_real_pesos

    @property
    def punto_equilibrio_unidades(self):
        """Cuántas unidades hay que vender para recuperar lo que costó el lote"""
        if self.precio_venta_efectivo and self.precio_venta_efectivo > 0:
            return math.ceil((self.costo_total or 0) / self.precio_venta_efectivo - 1e-9)
        return 0

    @property
    def rentabilidad_categoria(self):
        """Categorizar la rentabilidad basada en el margen real"""
        margen = self.utilidad_real_porcentaje
        if margen >= 40:
            return "Alta"
        elif margen >= 25:
            return "Media"
        elif margen >= 15:
            return "Baja"
        elif margen > 0:
            return "Mínima"
        else:
            return "Pérdida"

    @property
    def eficiencia_costo(self):
        """Eficiencia en el uso de costos (qué % del precio es costo)"""
        if self.precio_venta_efectivo > 0:
            return (self.costo_unitario / self.precio_venta_efectivo) * 100
        return 100  # Si no hay precio, todo es costo

    @property
    def valor_produccion_total(self):
        """Valor total de la producción si se vende todo"""
        if self.unidades_obtenidas > 0:
            return self.precio_venta_efectivo * self.unidades_obtenidas
        return 0

    @property
    def utilidad_total_lote(self):
        """Utilidad total si se vende todo el lote"""
        return self.utilidad_real_pesos * self.unidades_obtenidas

    # PROPIEDADES CALCULADAS ORIGINALES (se mantienen como respaldo)
    @property
    def peso_total_masa_calculado(self):
        """Peso total de la masa sumando todos los ingredientes"""
        return sum(ing.cantidad_gramos for ing in self.ingredientes)

    @property
    def unidades_obtenidas_calculadas(self):
        """Cantidad de unidades que se obtienen del lote"""
        if self.peso_unidad_gramos > 0:
            return int(self.peso_total_masa / self.peso_unidad_gramos)
        return 0

    @property
    def peso_horneado_unidad_calculado(self):
        """Peso de cada unidad después del horneado (considerando pérdidas)"""
        if self.peso_unidad_gramos > 0:
            perdida_gramos = self.peso_unidad_gramos * (self.porcentaje_perdida / 100)
            return self.peso_unidad_gramos - perdida_gramos
        return 0

    @property
    def costo_unitario_calculado(self):
        """Costo por unidad producida"""
        if self.unidades_obtenidas > 0:
            return self.costo_total / self.unidades_obtenidas
        return 0
    
    # Agregar método a la clase Receta para calcular costos con ganancia
def calcular_precio_venta(self):
    """Calcular precio de venta con CIF 45% y ganancia 45%"""
    # Costo total de materia prima
    costo_mp = self.calcular_costo_total()
    
    # Costo Indirecto de Fabricación (CIF 45%)
    cif = costo_mp * 0.45
    
    # Costo total (MP + CIF)
    costo_total = costo_mp + cif
    
    # Ganancia (45% sobre costo total)
    ganancia = costo_total * 0.45
    
    # Precio total de preparación
    precio_total = costo_total + ganancia
    
    # Precio por unidad
    if self.unidades_produccion > 0:
        precio_unidad = precio_total / self.unidades_produccion
    else:
        precio_unidad = 0
    
    return {
        'costo_materia_prima': costo_mp,
        'cif': cif,
        'costo_total': costo_total,
        'ganancia': ganancia,
        'precio_total_preparacion': precio_total,
        'precio_venta_unidad': precio_unidad
    }
    
class HistorialCompra(db.Model):
    __tablename__ = 'historial_compras'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    materia_prima_id = db.Column(db.Integer, db.ForeignKey('materias_primas.id'), nullable=False)
    fecha_compra = db.Column(db.DateTime, default=datetime.utcnow)
    cantidad_empaques = db.Column(db.Integer, nullable=False)
    precio_total = db.Column(db.Float, nullable=False)
    precio_unitario_empaque = db.Column(db.Float, nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    
    # Relaciones
    materia_prima = db.relationship('MateriaPrima', backref='compras')
    usuario = db.relationship('Usuario')
    

    # PROPIEDADES CALCULADAS (se mantienen como respaldo)
    @property
    def peso_total_masa_calculado(self):
        """Peso total de la masa sumando todos los ingredientes"""
        return sum(ing.cantidad_gramos for ing in self.ingredientes)

    @property
    def unidades_obtenidas_calculadas(self):
        """Cantidad de unidades que se obtienen del lote"""
        if self.peso_unidad_gramos > 0:
            return int(self.peso_total_masa / self.peso_unidad_gramos)
        return 0

    @property
    def peso_horneado_unidad_calculado(self):
        """Peso de cada unidad después del horneado (considerando pérdidas)"""
        if self.peso_unidad_gramos > 0:
            perdida_gramos = self.peso_unidad_gramos * (self.porcentaje_perdida / 100)
            return self.peso_unidad_gramos - perdida_gramos
        return 0

    @property
    def costo_unitario_calculado(self):
        """Costo por unidad producida"""
        if self.unidades_obtenidas > 0:
            return self.costo_total / self.unidades_obtenidas
        return 0

# =============================================
# 🆕 NUEVO MODELO CLIENTE PARA FACTURACIÓN ELECTRÓNICA
# =============================================

class Cliente(db.Model):
    __tablename__ = 'clientes'
    
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    
    # ✅ INFORMACIÓN BÁSICA DEL CLIENTE
    documento = db.Column(db.String(20), nullable=False)
    nombre = db.Column(db.String(200), nullable=False)  # Nombre o Razón Social
    tipo_documento = db.Column(db.String(2), default='31')  # 31=NIT, 13=CC, 22=CE, 41=Pasaporte
    tipo_persona = db.Column(db.String(1), default='J')  # J=Jurídica, N=Natural
    
    # ✅ INFORMACIÓN DE CONTACTO Y UBICACIÓN
    direccion = db.Column(db.Text)
    telefono = db.Column(db.String(20))
    email = db.Column(db.String(100))
    ciudad = db.Column(db.String(100))
    departamento = db.Column(db.String(100))
    
    # ✅ INFORMACIÓN TRIBUTARIA
    regimen = db.Column(db.String(50))  # Simplificado, Común, Especial
    responsabilidades = db.Column(db.Text)  # Responsabilidades fiscales separadas por coma
    
    # ✅ CONTROL DEL REGISTRO
    activo = db.Column(db.Boolean, default=True)
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # ✅ RELACIÓN CON VENTAS (una venta puede tener un cliente)
    ventas = db.relationship('Venta', back_populates='cliente', lazy=True)
    
    def __repr__(self):
        return f'<Cliente {self.documento} - {self.nombre}>'
    
    # ✅ PROPIEDADES PARA FACILITAR EL USO
    @property
    def es_persona_juridica(self):
        """Retorna True si es persona jurídica"""
        return self.tipo_persona == 'J'
    
    @property
    def es_persona_natural(self):
        """Retorna True si es persona natural"""
        return self.tipo_persona == 'N'
    
    @property
    def codigo_tipo_documento_dian(self):
        """Retorna el código DIAN para el tipo de documento"""
        codigos = {
            '31': '31',  # NIT
            '13': '13',  # Cédula de ciudadanía
            '22': '22',  # Cédula de extranjería
            '41': '41',  # Pasaporte
            '11': '11'   # Registro civil
        }
        return codigos.get(self.tipo_documento, '13')
    
    @property
    def nombre_tipo_documento(self):
        """Retorna el nombre del tipo de documento"""
        nombres = {
            '31': 'NIT',
            '13': 'Cédula de Ciudadanía', 
            '22': 'Cédula de Extranjería',
            '41': 'Pasaporte',
            '11': 'Registro Civil'
        }
        return nombres.get(self.tipo_documento, 'Cédula')
    
    @property
    def nombre_tipo_persona(self):
        """Retorna el nombre del tipo de persona"""
        return 'Persona Jurídica' if self.es_persona_juridica else 'Persona Natural'
    
    def obtener_responsabilidades_lista(self):
        """Convierte las responsabilidades de string a lista"""
        if self.responsabilidades:
            return [r.strip() for r in self.responsabilidades.split(',')]
        return []
    
    def to_dict(self):
        """Convierte el cliente a diccionario para JSON"""
        return {
            'id': self.id,
            'documento': self.documento,
            'nombre': self.nombre,
            'tipo_documento': self.tipo_documento,
            'tipo_persona': self.tipo_persona,
            'direccion': self.direccion,
            'telefono': self.telefono,
            'email': self.email,
            'ciudad': self.ciudad,
            'departamento': self.departamento,
            'regimen': self.regimen,
            'responsabilidades': self.responsabilidades,
            'nombre_tipo_documento': self.nombre_tipo_documento,
            'nombre_tipo_persona': self.nombre_tipo_persona
        }

# =============================================
# FIN NUEVO MODELO CLIENTE
# =============================================

class Venta(db.Model):
    __tablename__ = 'ventas'
    id = db.Column(db.Integer, primary_key=True)
    fecha_hora = db.Column(db.DateTime, default=datetime.now) 
    total = db.Column(db.Float, nullable=False)
    metodo_pago = db.Column(db.String(20), nullable=False)  # 'efectivo', 'transferencia'
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    cliente_id = db.Column(db.Integer, db.ForeignKey('clientes.id'), nullable=True) 
    
    # === 🆕 NUEVOS CAMPOS PARA MODULARIDAD ===
    tipo_documento = db.Column(db.String(20), default='POS')  # 'POS' o 'ELECTRONICA'
    consecutivo_pos = db.Column(db.Integer)  # Número de recibo POS
    cufe = db.Column(db.String(100))  # Para factura electrónica (UUID DIAN)
    estado_dian = db.Column(db.String(50), default='NO_APLICA')  # 'ACEPTADA', 'RECHAZADA', 'PENDIENTE', 'NO_APLICA'
    qr_factura = db.Column(db.Text)  # QR para factura electrónica
    respuesta_dian = db.Column(db.Text)  # JSON respuesta DIAN/proveedor
    texto_legal = db.Column(db.Text, default='Documento equivalente POS – No válido como factura electrónica de venta')
    es_donacion = db.Column(db.Boolean, default=False)
    motivo_donacion = db.Column(db.String(200), nullable=True)
    
    # === 🆕 FEATURE ANULACIÓN POS (2026-10-26) ===
    estado = db.Column(db.String(20), nullable=False, default='COMPLETADA')
    motivo_anulacion = db.Column(db.String(50), nullable=True)
    observacion_anulacion = db.Column(db.Text, nullable=True)
    fecha_anulacion = db.Column(db.DateTime, nullable=True)
    usuario_anulacion_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)

    # Constantes de dominio
    ESTADOS_VALIDOS = ('COMPLETADA', 'ANULADA')
    MOTIVOS_ANULACION = (
        'error_registro',        # El cajero registró mal producto/cantidad
        'arrepentimiento',       # Cliente se arrepiente antes de salir
        'cobro_duplicado',       # Misma transacción cobrada dos veces
    )
    
    # ✅ NUEVO: Relación con panadería para multicliente
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    panaderia = db.relationship('Panaderia', backref=db.backref('ventas_list', lazy=True))
    
    # ✅✅✅ RELACIONES CORREGIDAS - SIN CONFLICTOS
    # NO necesitas: usuario = db.relationship(...) - ya lo crea Usuario.ventas_realizadas
    cliente = db.relationship('Cliente', back_populates='ventas')  # ← back_populates COINCIDE
    
    # 🆕 Feature Anulación POS: relación con el usuario que anuló (opcional)
    usuario_anulacion = db.relationship(
        'Usuario',
        foreign_keys=[usuario_anulacion_id],
        lazy=True
    )

    def __repr__(self):
        return f'<Venta {self.id} - ${self.total} - {self.tipo_documento} - {self.estado}>'

    @property
    def numero_consumo_interno(self):
        """Número interno de una donación / consumo interno: CI-AÑO-000001.
        No usa la numeración del POS (es de ventas). Es la posición de esta
        donación entre las donaciones del año de la panadería que no tomaron
        número POS (las anteriores al 26 Dic 2026 conservan su número POS).
        Las ventas nunca se borran (se anulan), así que no quedan huecos."""
        if not self.es_donacion or not self.fecha_hora:
            return None
        anio = self.fecha_hora.year
        n = Venta.query.filter(
            Venta.panaderia_id == self.panaderia_id,
            Venta.es_donacion.is_(True),
            Venta.consecutivo_pos.is_(None),
            extract('year', Venta.fecha_hora) == anio,
            Venta.id <= self.id
        ).count()
        return f"CI-{anio}-{n:06d}"

    @property
    def numero_documento(self):
        """Número para mostrar en pantallas y recibos."""
        if self.consecutivo_pos:
            return f"POS-{self.consecutivo_pos:06d}"
        if self.es_donacion:
            return self.numero_consumo_interno
        if self.tipo_documento == 'ELECTRONICA':
            return f"FE-{self.id}"
        return f"#{self.id}"

    def puede_anularse(self, usuario=None):
        """
        Determina si esta venta puede anularse en este momento.
        
        Retorna: (bool, str|None)
          - (True, None) si se puede anular.
          - (False, motivo_legible) si no se puede (para mostrar al usuario).
        
        Reglas de negocio (DT-Anulación POS):
          1. Estado debe ser 'COMPLETADA'.
          2. Debe estar dentro de las últimas 24 horas.
          3. No debe existir cierre diario confirmado para el día de la venta.
          4. Si el usuario es 'cajero', la venta debe ser suya (venta.usuario_id == usuario.id).
        
        Si se llama sin 'usuario', se omiten las validaciones de rol
        (útil para templates donde current_user aún no está disponible).
        """
        from datetime import datetime, timedelta
        
        # Regla 1: estado
        if self.estado != 'COMPLETADA':
            return (False, f"La venta ya está en estado '{self.estado}'")
        
        # Regla 2: ventana de 24h
        if not self.fecha_hora:
            return (False, "La venta no tiene fecha registrada")
        ahora = datetime.now(self.fecha_hora.tzinfo) if self.fecha_hora.tzinfo else datetime.now()
        transcurrido = ahora - self.fecha_hora
        if transcurrido > timedelta(hours=24):
            return (False, "Han pasado más de 24 horas desde la venta")
        
        # (Fase F, 13 Nov) Regla 3 eliminada: cierre diario legacy, nunca se activa.
        
        # Regla 4: cajero solo anula sus propias ventas
        if usuario is not None:
            rol = getattr(usuario, 'rol', None)
            if rol == 'cajero' and self.usuario_id != usuario.id:
                return (False, "Solo puedes anular ventas registradas por ti")
        
        return (True, None)


class DetalleVenta(db.Model):
    __tablename__ = 'detalle_venta'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    venta_id = db.Column(db.Integer, db.ForeignKey('ventas.id'), nullable=False)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=True)  # Hacer nullable
    producto_externo_id = db.Column(db.Integer, db.ForeignKey('productos_externos.id'), nullable=True)  # ✅ NUEVO
    cantidad = db.Column(db.Integer, nullable=False)
    precio_unitario = db.Column(db.Float, nullable=False)
    subtotal = db.Column(db.Float, nullable=False, default=0) 
    
    # Relaciones
    #producto = db.relationship('Producto', backref='detalles_venta')
    #producto_externo = db.relationship('ProductoExterno', backref='detalles_venta')  #
    #usuario = db.relationship('Usuario', backref='ventas_asociadas', lazy=True)

    venta = db.relationship('Venta', backref='detalles')
    producto = db.relationship('Producto', backref='detalles_venta')
    producto_externo = db.relationship('ProductoExterno', backref='detalles_venta_externa')
    
class Compra(db.Model):
    __tablename__ = 'compras'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.DateTime, default=datetime.utcnow)
    proveedor = db.Column(db.String(200), nullable=False)
    total = db.Column(db.Float, nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)

class DetalleCompra(db.Model):
    __tablename__ = 'detalle_compras'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    compra_id = db.Column(db.Integer, db.ForeignKey('compras.id'), nullable=False)
    materia_prima_id = db.Column(db.Integer, db.ForeignKey('materias_primas.id'), nullable=False)
    cantidad = db.Column(db.Float, nullable=False)
    precio_unitario = db.Column(db.Float, nullable=False)
    
# ⚠️ DT-5-bis: ORM NO USADO actualmente por código activo.
# Verificado el 7 Oct 2026:
#   - No hay ningún `from models import Gasto` en app.py, reportes.py, middleware_saas.py ni utilidades/.
#   - No hay llamadas a `Gasto.query`, `Gasto(...)` ni similar en código activo.
#   - Templates NO acceden a este ORM (los gastos se manejan vía RegistroFinanciero).
# SE MANTIENE porque:
#   1. Documenta la estructura canónica de `gastos` post-DT-38.
#   2. Se usará como referencia para alinear `tenant_1.gastos` (DT-5-quinquies).
#   3. Costo de mantenerlo: 0 (no se importa, no se ejecuta).
# Decisión: reevaluar tras cerrar DT-5-quinquies.
class Gasto(db.Model):
    __tablename__ = 'gastos'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    concepto = db.Column(db.String(100), nullable=False)  # ✅ DT-38: renombrado desde 'descripcion'
    fecha_gasto = db.Column(db.DateTime, default=datetime.utcnow)  # ✅ DT-38: renombrado desde 'fecha'
    categoria = db.Column(db.String(50), nullable=True)  # ✅ DT-38: nullable ajustado (BD permite NULL)
    monto = db.Column(db.Float, nullable=False)
    observaciones = db.Column(db.Text, nullable=True)  # ✅ DT-38: agregado
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)  # ✅ DT-38: agregado

class RecetaIngrediente(db.Model):
    __tablename__ = 'receta_ingredientes'
    
    # =============================================
    # CAMPOS EXISTENTES
    # =============================================
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    receta_id = db.Column(db.Integer, db.ForeignKey('recetas.id'), nullable=False)
    materia_prima_id = db.Column(db.Integer, db.ForeignKey('materias_primas.id'), nullable=False)
    cantidad = db.Column(db.Float, nullable=False, default=0) 
    porcentaje_aplicado = db.Column(db.Float, nullable=False)  # % sobre el total
    cantidad_gramos = db.Column(db.Float, nullable=False, default=0)
    costo_ingrediente = db.Column(db.Float, default=0)
    
    # =============================================
    # 🆕 NUEVOS CAMPOS - Costo histórico
    # =============================================
    unidad_medida = db.Column(db.String(20), nullable=True)  # Unidad usada (g, kg, etc.)
    costo_unitario = db.Column(db.Float, default=0)  # Costo por gramo en el momento de la receta
    costo_total = db.Column(db.Float, default=0)  # Costo total del ingrediente en la receta
    
    # =============================================
    # RELACIONES
    # =============================================
    materia_prima = db.relationship('MateriaPrima', backref='recetas_ingredientes')
    
class RecetaTopping(db.Model):
    """
    Toppings de receta: ingredientes decorativos o adicionales que se agregan
    a un producto SIN afectar el peso total de la masa ni las unidades obtenidas.

    Afectan:
    - Costo real de la receta (para rentabilidad y utilidad).
    - Descuento de stock en producción diaria.
    - NO afectan el precio de venta (que ya está fijado en el POS).
    - NO afectan el peso_total_masa ni unidades_obtenidas.

    Puede ser:
    - Materia prima directa (ej. chispas de chocolate) → materia_prima_id
    - Sub-receta (ej. crema pastelera) → sub_receta_id
    Solo una de las dos debe estar seteada.
    """
    __tablename__ = 'receta_toppings'

    id = db.Column(db.Integer, primary_key=True)
    receta_id = db.Column(db.Integer, db.ForeignKey('recetas.id'), nullable=False)
    materia_prima_id = db.Column(db.Integer, db.ForeignKey('materias_primas.id'), nullable=True)
    sub_receta_id = db.Column(db.Integer, db.ForeignKey('recetas.id'), nullable=True)

    # ✅ IMPORTANTE: cantidad_por_unidad se interpreta como GRAMOS TOTALES DEL LOTE.
    # (Aunque el nombre diga "por unidad", la semántica es: gramos necesarios para
    # producir el lote completo de la receta, igual que los ingredientes base).
    # Ejemplo: 450g de bocadillo para un lote de 26 almojábanas.
    # Todo el sistema maneja gramos para consistencia con ingredientes base.
    cantidad_por_unidad = db.Column(db.Float, nullable=False, default=0)
    unidad_medida = db.Column(db.String(20), nullable=True, default='g')

    # Snapshot de costos al momento de agregar el topping
    costo_unitario = db.Column(db.Float, default=0)
    costo_total = db.Column(db.Float, default=0)

    # Multi-tenant
    panaderia_id = db.Column(db.Integer, nullable=False)

    # Soft delete
    activo = db.Column(db.Boolean, default=True)

    # Relaciones (foreign_keys explícito porque hay 2 FKs a 'recetas')
    receta = db.relationship(
        'Receta',
        foreign_keys=[receta_id],
        backref=db.backref('toppings', lazy=True, cascade='all, delete-orphan')
    )
    materia_prima = db.relationship(
        'MateriaPrima',
        foreign_keys=[materia_prima_id],
        backref='toppings_como_materia_prima'
    )
    sub_receta = db.relationship(
        'Receta',
        foreign_keys=[sub_receta_id],
        backref='toppings_como_sub_receta'
    )

    def __repr__(self):
        tipo = 'MP' if self.materia_prima_id else ('SR' if self.sub_receta_id else 'SIN')
        return f'<RecetaTopping receta={self.receta_id} tipo={tipo} cant/u={self.cantidad_por_unidad}>'

class OrdenProduccion(db.Model):
    __tablename__ = 'ordenes_produccion'
    
    id = db.Column(db.Integer, primary_key=True)
    receta_id = db.Column(db.Integer, db.ForeignKey('recetas.id'), nullable=False)
    cantidad_producir = db.Column(db.Integer, nullable=False)
    cantidad_real = db.Column(db.Integer, default=0)  # ✅ Fase C.3: cantidad realmente producida
    fecha_produccion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_orden = db.Column(db.DateTime, default=datetime.utcnow)  # ✅ Fase C.3: fecha de creación de la orden
    
    estado = db.Column(db.String(20), default='PENDIENTE')
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    usuario_creacion_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)  # ✅ Fase C.3: quién creó la orden
    
    fecha_inicio = db.Column(db.DateTime)
    fecha_fin = db.Column(db.DateTime)
    observaciones = db.Column(db.Text)
    costo_real = db.Column(db.Float, default=0)
    stock_generado = db.Column(db.Boolean, default=False)
    
    # ✅ FILTRO MULTICLIENTE
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    
    # RELACIONES
    receta = db.relationship('Receta', backref='ordenes_produccion')
    usuario = db.relationship('Usuario', foreign_keys=[usuario_id])
    usuario_creacion = db.relationship('Usuario', foreign_keys=[usuario_creacion_id])
    panaderia = db.relationship('Panaderia', backref=db.backref('ordenes_produccion_list', lazy=True))
    
    def __repr__(self):
        return f'<OrdenProduccion {self.id} - {self.receta.nombre if self.receta else "Sin receta"} - {self.estado}>'
    
    @property
    def producto(self):
        """Devuelve el producto asociado a esta receta"""
        return self.receta.producto if self.receta else None
    
    def calcular_consumos(self):
        """Materias primas que consume la orden: ingredientes y toppings activos (puede no haber).

        Las recetas, el stock y los costos se manejan en gramos, sin importar la
        unidad de medida de la materia prima.
        """
        if not self.receta or not self.receta.unidades_obtenidas or self.receta.unidades_obtenidas <= 0:
            return []

        factor = self.cantidad_producir / self.receta.unidades_obtenidas
        consumos = [(i.materia_prima, i.cantidad_gramos * factor) for i in self.receta.ingredientes]
        consumos += [(t.materia_prima, t.cantidad_por_unidad * factor) for t in self.receta.toppings if t.activo]
        return [(materia, gramos) for materia, gramos in consumos if materia]

    def verificar_ingredientes_disponibles(self):
        """Verifica si alcanzan las materias primas (ingredientes + toppings) para esta orden"""
        necesarios = {}
        for materia, gramos in self.calcular_consumos():
            # Se suma por materia prima: puede repetirse, o ser ingrediente y topping a la vez
            necesarios[materia] = necesarios.get(materia, 0) + gramos

        faltantes = [{
            'nombre': materia.nombre,
            'necesario': round(gramos, 2),
            'disponible': round(materia.stock_actual or 0, 2),
            'unidad': 'g'
        } for materia, gramos in necesarios.items() if (materia.stock_actual or 0) < gramos - 0.001]

        return len(faltantes) == 0, faltantes
    
    def iniciar_produccion(self):
        """Marca la orden como en producción y registra fecha de inicio"""
        if self.estado == 'PENDIENTE':
            self.estado = 'EN_PRODUCCION'
            self.fecha_inicio = datetime.utcnow()
            return True
        return False
    
    @property
    def unidades_producidas(self):
        """Unidades que realmente salieron. Las órdenes anteriores a este dato valen por lo ordenado."""
        if self.cantidad_real:
            return self.cantidad_real
        return self.cantidad_producir if self.stock_generado else 0

    def completar_produccion(self, cantidad_real=None):
        """
        Marca la orden como completada: suma al stock las unidades que realmente salieron
        y descuenta los ingredientes de lo ordenado (la mezcla se gastó completa).
        """
        if self.estado == 'EN_PRODUCCION':
            self.cantidad_real = self.cantidad_producir if cantidad_real is None else cantidad_real
            self.estado = 'COMPLETADA'
            self.fecha_fin = datetime.now()
            
            print(f"🔍 DEBUG: Completando producción - Receta: {self.receta.nombre if self.receta else 'N/A'}")
            print(f"🔍 DEBUG: Ordenadas: {self.cantidad_producir} - Salieron: {self.cantidad_real}")
        
            # ✅ ACTUALIZAR STOCK DEL PRODUCTO
            if self.receta and self.receta.producto:
                producto = self.receta.producto
                stock_antes = producto.stock_actual
                print(f"🔍 DEBUG: Producto antes de actualizar: {producto.nombre} - Stock: {producto.stock_actual}")

                producto.stock_actual += self.cantidad_real
                self.stock_generado = self.cantidad_real > 0

                print(f"🔍 DEBUG: Producto después de actualizar: {producto.nombre} - Stock: {producto.stock_actual}")
                print(f"✅ Stock actualizado: +{self.cantidad_real} unidades de {producto.nombre}")

                # ✅ NUEVO (Fase E): Registrar movimiento de producto terminado en HistorialInventario
                movimiento_producto = HistorialInventario(
                    panaderia_id=self.panaderia_id,
                    producto_id=producto.id,
                    materia_prima_id=None,
                    cantidad_anterior=stock_antes,
                    cantidad_nueva=producto.stock_actual,
                    cantidad_utilizada=self.cantidad_real,
                    tipo_movimiento='produccion',
                    observaciones=(
                        f"Producción confirmada — orden #{self.id} — "
                        f"receta: {self.receta.nombre}"
                        + (f" — ordenadas: {self.cantidad_producir}"
                           if self.cantidad_real != self.cantidad_producir else "")
                    )
                )
                db.session.add(movimiento_producto)
            
            else:
                print(f"⚠️  Advertencia: Receta '{self.receta.nombre if self.receta else 'N/A'}' no tiene producto asociado")
                # ✅ MANTENER: Crear producto automáticamente como respaldo
                if self.receta and not self.receta.producto:
                    try:
                        self._crear_producto_desde_receta()
                        print(f"✅ Producto creado automáticamente para receta: {self.receta.nombre}")
                    except Exception as e:
                        print(f"❌ Error creando producto automático: {e}")
            
            # Descontar ingredientes utilizados
            self._descontar_ingredientes()
                
            return True
        return False

    def _descontar_ingredientes(self):
        """Descuenta las materias primas utilizadas en la producción (ingredientes base + toppings)"""
        for materia, gramos in self.calcular_consumos():
            materia.stock_actual = (materia.stock_actual or 0) - gramos
            
            # ✅ Registrar en historial de inventario
            db.session.add(HistorialInventario(
                materia_prima_id=materia.id,
                orden_produccion_id=self.id,
                cantidad_utilizada=gramos,
                tipo_movimiento='produccion',
                panaderia_id=self.panaderia_id
            ))

    # ✅ MANTENER ESTE MÉTODO COMO RESPALDO
    def _crear_producto_desde_receta(self):
        """Crea un producto automáticamente a partir de la receta si no existe (RESPALDO)"""
        if not self.receta or self.receta.producto:
            return False
        
        try:
            # Buscar categoría existente o crear una nueva
            nombre_categoria = self.receta.categoria.strip().title()
            categoria = Categoria.query.filter_by(nombre=nombre_categoria).first()
            
            if not categoria:
                # Crear categoría si no existe
                categoria = Categoria(nombre=nombre_categoria)
                db.session.add(categoria)
                db.session.flush()
            
            # Crear producto automático
            producto_automatico = Producto(
                nombre=self.receta.nombre,
                descripcion=self.receta.descripcion,
                categoria_id=categoria.id,
                precio_venta=self.receta.precio_venta_efectivo,
                stock_actual=self.cantidad_real,
                stock_minimo=10,
                codigo_barras=f"PROD{self.receta.id:06d}",
                tipo_producto='produccion',
                es_pan=self.receta.es_pan,
                receta_id=self.receta.id,
                activo=True,
                panaderia_id=self.panaderia_id  # ✅ AGREGAR FILTRO MULTICLIENTE
            )
            
            db.session.add(producto_automatico)
            db.session.flush()
            
            # Asignar el producto a la receta
            self.receta.producto_id = producto_automatico.id
            self.stock_generado = True
            
            print(f"✅ Producto automático creado: {producto_automatico.nombre} con {self.cantidad_real} unidades")
            return True
            
        except Exception as e:
            print(f"❌ Error en _crear_producto_desde_receta: {e}")
            return False

# NUEVA CLASE PARA HISTORIAL DE DESCUENTO DE INVENTARIO
class HistorialInventario(db.Model):
    __tablename__ = 'historial_inventario'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    
    # ✅ producto_id: nullable (la BD ya fue alterada para permitir NULL)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=True)
    
    materia_prima_id = db.Column(db.Integer, db.ForeignKey('materias_primas.id'), nullable=False)
    orden_produccion_id = db.Column(db.Integer, db.ForeignKey('ordenes_produccion.id'), nullable=False)
    cantidad_utilizada = db.Column(db.Float, nullable=False)
    
    # ✅ Campos preexistentes en la BD que faltaban en el modelo
    cantidad_anterior = db.Column(db.Integer, nullable=True)
    cantidad_nueva = db.Column(db.Integer, nullable=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)
    observaciones = db.Column(db.Text, nullable=True)
    
    fecha_movimiento = db.Column(db.DateTime, default=datetime.utcnow)
    tipo_movimiento = db.Column(db.String(20), default='produccion')
    
    # Relaciones
    materia_prima = db.relationship('MateriaPrima', backref='movimientos_inventario')
    orden_produccion = db.relationship('OrdenProduccion', backref='movimientos_inventario')




# =============================================
# BAJA DE INVENTARIO (Feature 28 Oct 2026)
# =============================================
class BajaInventario(db.Model):
    """
    Baja de inventario: registra pérdidas de productos de VITRINA
    (solo tipo_producto='produccion') por VENCIMIENTO o ROTURA/Daño.

    ⚠️ NO confundir con:
    - Consumo Interno / Donaciones (flujo POS existente, uso autorizado).
    - Merma de fórmulas/recetas (pérdida en producción, otro módulo).

    Impacto:
    - Descuenta stock de productos (vitrina).
    - Registra movimiento 'BAJA_INVENTARIO' en historial_inventario.
    - Alimenta el gasto "Pérdidas por Baja de Inventario" en estado_resultados.
    - NO afecta efectivo físico (no entra al cierre de caja como movimiento).

    Multi-tenant: cada baja tiene panaderia_id.
    """
    __tablename__ = 'bajas_inventario'

    id = db.Column(db.Integer, primary_key=True)
    panaderia_id = db.Column(db.Integer, nullable=False)

    # FK al producto de vitrina dado de baja
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)

    # Motivo: solo VENCIMIENTO o ROTURA (CHECK en BD)
    # ❌ PROHIBIDO: 'DONADO', 'CONSUMO_INTERNO' (esos van por POS)
    motivo = db.Column(db.String(20), nullable=False)

    # Snapshot de costos al momento de la baja
    # (no se recalcula si el producto cambia de costo_compra después)
    costo_unitario = db.Column(db.Float, nullable=False, default=0)
    costo_total = db.Column(db.Float, nullable=False, default=0)

    # Trazabilidad
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)
    fecha_baja = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    observaciones = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    # ⚠️ NO declaramos relationship('Producto') ni relationship('Usuario') aquí.
    # Razón: evitar AmbiguousForeignKeysError (lección del 28 Oct).
    # Si en el futuro se necesita navegación (baja.producto.nombre), se agrega
    # con foreign_keys='BajaInventario.producto_id' explícito.
    #
    # Navegación por FK en query explícita cuando se necesite:
    #   BajaInventario.query.join(Producto, BajaInventario.producto_id == Producto.id)


# =============================================
# =============================================
# NUEVOS MODELOS PARA STOCK Y PRODUCCIÓN DIARIA
# =============================================

class StockProducto(db.Model):
    __tablename__ = 'stock_productos'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)  # ✅ DT-38: renombrado desde 'receta_id'
    stock_actual = db.Column(db.Integer, default=0)
    stock_minimo = db.Column(db.Integer, default=0)  # ✅ DT-38: default alineado con BD (antes 10)
    stock_maximo = db.Column(db.Integer, default=0)  # ✅ DT-38: agregado
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relación con producto
    producto = db.relationship('Producto', backref=db.backref('stock_info', lazy=True))  # ✅ DT-38: renombrado

# MANTENER ESTA (elimina la otra)
class ConfiguracionProduccion(db.Model):
    __tablename__ = 'configuracion_produccion'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    receta_id = db.Column(db.Integer, db.ForeignKey('recetas.id'), nullable=False)
    
    # ✅ CONFIGURACIÓN PERSONALIZABLE POR PRODUCTO
    stock_objetivo = db.Column(db.Integer, default=50)
    stock_minimo = db.Column(db.Integer, default=10)  # ✅ NUEVO: Stock mínimo personalizado
    stock_maximo = db.Column(db.Integer, default=100) # ✅ NUEVO: Stock máximo
    
    # Parámetros de alertas
    porcentaje_critico = db.Column(db.Float, default=20.0)    # ≤ 20% = CRÍTICO
    porcentaje_bajo = db.Column(db.Float, default=50.0)       # ≤ 50% = BAJO  
    porcentaje_medio = db.Column(db.Float, default=80.0)      # ≤ 80% = MEDIO
    
    # Métricas de ventas
    tendencia_ventas = db.Column(db.Float, default=1.0)  # Factor de tendencia
    rotacion_diaria_esperada = db.Column(db.Float, default=10.0)  # ✅ NUEVO: Rotación esperada por día
    
    activo = db.Column(db.Boolean, default=True)
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.now)
    # El panadero ya puso el mínimo; si no, los valores son los que puso el sistema
    configurado = db.Column(db.Boolean, nullable=False, default=False)
    
    receta = db.relationship('Receta', backref=db.backref('config_produccion', lazy=True))
    
    def __repr__(self):
        return f'<ConfiguracionProduccion {self.receta_id}>'
    
    # ✅ NUEVO: Método mejorado para calcular estado
    def calcular_estado_stock(self, stock_actual):
        """Calcula el estado del stock basado en stock mínimo personalizado"""
        if stock_actual <= self.stock_minimo:
            return "CRÍTICO"
        elif stock_actual <= (self.stock_minimo * 2):
            return "BAJO"
        elif stock_actual <= self.stock_objetivo:
            return "MEDIO"
        else:
            return "ÓPTIMO"
    
    # ✅ NUEVO: Calcular días de inventario
    def calcular_dias_inventario(self, stock_actual, ventas_promedio):
        """Calcula cuántos días de inventario quedan"""
        if ventas_promedio > 0:
            return stock_actual / ventas_promedio
        return 999  # Si no hay ventas, inventario infinito
    
# =============================================
# ✅ NUEVOS MODELOS PARA APRENDIZAJE AUTOMÁTICO
# =============================================

class HistorialRotacionProducto(db.Model):
    __tablename__ = 'historial_rotacion_producto'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    fecha = db.Column(db.Date, nullable=False, default=datetime.utcnow().date)
    ventas_dia = db.Column(db.Integer, default=0)
    rotacion_real = db.Column(db.Float, default=0.0)
    tendencia_semanal = db.Column(db.Float, default=1.0)
    
    producto = db.relationship('Producto', backref='historial_rotacion')
    
    __table_args__ = (db.UniqueConstraint('producto_id', 'fecha', name='unique_rotacion_diaria'),)

class ControlVidaUtil(db.Model):
    __tablename__ = 'control_vida_util'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    fecha_produccion = db.Column(db.Date, nullable=False, default=datetime.utcnow().date)
    stock_inicial = db.Column(db.Integer, nullable=False)
    stock_actual = db.Column(db.Integer, nullable=False)
    dias_sin_rotacion = db.Column(db.Integer, default=0)
    estado = db.Column(db.String(20), default='FRESCO')  # FRESCO, ALERTA, RIESGO, PERDIDA
    
    producto = db.relationship('Producto', backref='control_vida_util')

class Factura(db.Model):
    __tablename__ = 'facturas'
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    venta_id = db.Column(db.Integer, db.ForeignKey('ventas.id'), nullable=False)
    numero_factura = db.Column(db.String(50), unique=True, nullable=False)
    fecha_emision = db.Column(db.DateTime, default=datetime.utcnow)
    subtotal = db.Column(db.Float, nullable=False)
    iva = db.Column(db.Float, default=0.0)  # ✅ CERO para pan
    total = db.Column(db.Float, nullable=False)
    # Info de la panadería (se llena al emitir desde ConfiguracionSistema)
    nombre_panaderia = db.Column(db.String(200))
    nit_panaderia = db.Column(db.String(50))
    direccion_panaderia = db.Column(db.Text)
    telefono_panaderia = db.Column(db.String(20))
    
    venta = db.relationship('Venta', backref='factura')
    
    
# =============================================
# NUEVAS TABLAS PARA CIERRE DIARIO - AGREGAR ANTES DE LAS FUNCIONES ML
# =============================================

class JornadaVentas(db.Model):
    """Control de jornadas comerciales diarias"""
    __tablename__ = 'jornadas_ventas'
    
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.Date, nullable=False, unique=True)
    estado = db.Column(db.String(20), default='ACTIVA')  # ACTIVA, CERRADA
    total_ventas = db.Column(db.Float, default=0)
    total_efectivo = db.Column(db.Float, default=0)
    total_transferencia = db.Column(db.Float, default=0)
    total_tarjeta = db.Column(db.Float, default=0)  # ✅ DT-38
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    cerrada_at = db.Column(db.DateTime)
    
    def __repr__(self):
        return f'<Jornada {self.fecha} - {self.estado}>'

class PermisoUsuario(db.Model):
    __tablename__ = 'permisos_usuario'
    
    panaderia_id = db.Column(db.Integer, nullable=False)
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    modulo = db.Column(db.String(50), nullable=False)
    accion = db.Column(db.String(50), nullable=False)
    permitido = db.Column(db.Boolean, default=True)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<Permiso {self.modulo}.{self.accion}: {self.permitido}>'

# =============================================
# FUNCIONES DE APOYO PARA ANÁLISIS ML (agregar al final de models.py)
# =============================================

def analizar_productos_periodo(detalles):
    """Análisis básico de productos en un período (sin categorías)"""
    productos = {}
    
    for detalle in detalles:
        try:
            if detalle.producto:
                key = f"P{detalle.producto.id}"
                nombre = detalle.producto.nombre
                categoria = "Producción"
            elif detalle.producto_externo:
                key = f"E{detalle.producto_externo.id}"
                nombre = detalle.producto_externo.nombre
                categoria = "Externo"
            else:
                continue
            
            if key not in productos:
                productos[key] = {
                    'nombre': nombre,
                    'categoria': categoria,
                    'cantidad': 0,
                    'ingresos': 0,
                    'frecuencia': 0
                }
            
            productos[key]['cantidad'] += detalle.cantidad
            productos[key]['ingresos'] += detalle.cantidad * detalle.precio_unitario
            productos[key]['frecuencia'] += 1
                
        except Exception as e:
            print(f"Error procesando detalle: {e}")
            continue
    
    return productos

def calcular_rotacion_automatica(producto_id, panaderia_id=None):
    """Calcula la rotación automática de un producto basado en ventas históricas"""
    try:
        # Obtener ventas de los últimos 30 días
        fecha_inicio = datetime.now() - timedelta(days=30)
        
        query = DetalleVenta.query.join(Venta).filter(
            DetalleVenta.producto_id == producto_id,
            Venta.fecha_hora >= fecha_inicio,
            Venta.estado == 'COMPLETADA',       # ✅ excluye anuladas
            Venta.es_donacion == False          # ✅ excluye donaciones
        )
        if panaderia_id is not None:
            query = query.filter(Venta.panaderia_id == panaderia_id)  # ✅ multi-tenant
        
        ventas = query.all()
        
        # Calcular total vendido en el período
        total_vendido = sum(detalle.cantidad for detalle in ventas)
        
        # Calcular rotación diaria promedio
        rotacion_diaria = total_vendido / 30.0  # Promedio de 30 días
        
        return round(rotacion_diaria, 2)
        
    except Exception as e:
        print(f"Error calculando rotación automática para producto {producto_id}: {e}")
        return 0
    
def actualizar_rotaciones_automaticas():
    """Actualiza las rotaciones automáticas para todos los productos activos"""
    try:
        productos_activos = Producto.query.filter_by(activo=True).all()
        actualizaciones = 0
        
        for producto in productos_activos:
            rotacion = calcular_rotacion_automatica(producto.id)
            
            # Buscar o crear registro en HistorialRotacionProducto
            historial = HistorialRotacionProducto.query.filter_by(
                producto_id=producto.id,
                fecha=datetime.now().date()
            ).first()
            
            if not historial:
                historial = HistorialRotacionProducto(
                    producto_id=producto.id,
                    fecha=datetime.now().date(),
                    rotacion_calculada=rotacion,
                    tipo_calculo='automático'
                )
                db.session.add(historial)
            else:
                historial.rotacion_calculada = rotacion
            
            actualizaciones += 1
        
        db.session.commit()
        return actualizaciones
        
    except Exception as e:
        db.session.rollback()
        print(f"Error actualizando rotaciones automáticas: {e}")
        return 0

def calcular_proyeccion_ventas(producto_id, dias_proyeccion=7, panaderia_id=None, dias_historial=60):
    """
    Proyecta las ventas de un producto con su promedio diario de los últimos días.
    El promedio cuenta todos los días, también los que no tuvieron ventas, desde
    la primera venta del producto si es más reciente que el historial.
    dias_stock es None cuando no hay ventas con qué calcularlo. 'accion' resume qué
    hacer: producir_hoy, producir_pronto, bien, no_producir o sin_ventas.
    """
    try:
        hoy = datetime.now().date()
        producto = Producto.query.get(producto_id)
        stock_actual = (producto.stock_actual or 0) if producto else 0
        stock_minimo = (producto.stock_minimo or 0) if producto else 0
        
        # Una torta también se vende por porciones: 10 porciones de una partida en 10 = 1 torta
        ids, unidades = [producto_id], DetalleVenta.cantidad
        porcion = producto.porcion if producto else None
        if porcion and porcion.porciones_habituales:
            ids.append(porcion.id)
            unidades = db.case((DetalleVenta.producto_id == porcion.id,
                                DetalleVenta.cantidad * 1.0 / porcion.porciones_habituales),
                               else_=DetalleVenta.cantidad)
            stock_actual = max(stock_actual, 0) + max(porcion.stock_actual or 0, 0) / porcion.porciones_habituales
        
        filtros = [
            DetalleVenta.producto_id.in_(ids),
            Venta.estado == 'COMPLETADA',       # ✅ excluye anuladas
            Venta.es_donacion == False          # ✅ excluye donaciones
        ]
        if panaderia_id is not None:
            filtros.append(Venta.panaderia_id == panaderia_id)  # ✅ multi-tenant
        
        fecha_inicio = hoy - timedelta(days=dias_historial - 1)
        total_vendido = float(db.session.query(db.func.sum(unidades)).join(Venta).filter(
            *filtros, Venta.fecha_hora >= fecha_inicio
        ).scalar() or 0)
        
        primera_venta, ultima_venta = db.session.query(
            db.func.min(Venta.fecha_hora), db.func.max(Venta.fecha_hora)
        ).join(DetalleVenta).filter(*filtros).one()
        
        promedio_ventas = 0
        dias_stock = None
        if total_vendido > 0:
            dias_contados = max((hoy - max(primera_venta.date(), fecha_inicio)).days + 1, 1)
            promedio_ventas = total_vendido / dias_contados
            dias_stock = max(stock_actual, 0) / promedio_ventas
        
        if dias_stock is None:
            accion = 'sin_ventas'
        elif stock_actual <= 0 or dias_stock < 2:
            accion = 'producir_hoy'
        elif dias_stock > 60:
            accion = 'no_producir'      # Excedente: hay para más de dos meses
        elif dias_stock < 5 or (stock_actual <= stock_minimo and dias_stock < 14):
            accion = 'producir_pronto'
        else:
            accion = 'bien'
        
        return {
            'proyeccion': round(promedio_ventas * dias_proyeccion),
            'rotacion_actual': round(promedio_ventas, 2),
            'dias_stock': round(dias_stock, 1) if dias_stock is not None else None,
            'ultima_venta': ultima_venta.date() if ultima_venta else None,
            'stock': stock_actual,  # En tortas: las enteras más las que hay en porciones
            'accion': accion
        }
        
    except Exception as e:
        print(f"Error en proyección para producto {producto_id}: {e}")
        return {'proyeccion': 0, 'rotacion_actual': 0, 'dias_stock': None, 'ultima_venta': None, 'accion': 'error'}

def generar_alertas_inteligentes(panaderia_id=None):
    """
    Genera alertas inteligentes basadas en análisis ML
    ✅ INCLUYE productos internos Y externos
    Args:
        panaderia_id: ID del tenant (si no se pasa, se intenta obtener del contexto)
    """
    alertas = []
    
    # 🔍 Si no se pasa panaderia_id, intentar obtener del contexto
    if panaderia_id is None:
        from flask import session
        if 'panaderia_id' in session:
            panaderia_id = session['panaderia_id']
        else:
            return alertas
    
    try:
        # 📊 1. Alertas de stock crítico - PRODUCTOS INTERNOS
        productos_bajo_stock = Producto.query.filter(
            Producto.panaderia_id == panaderia_id,
            Producto.activo == True,
            Producto.torta_id.is_(None),  # Las porciones no se producen: salen de partir la torta
            Producto.stock_actual <= Producto.stock_minimo
        ).all()
        
        for producto in productos_bajo_stock:
            alertas.append({
                'tipo': 'STOCK_CRITICO',
                'mensaje': f'🔴 Stock crítico: {producto.nombre} ({producto.stock_actual} unidades)',
                'prioridad': 'ALTA',
                'producto': producto.nombre,
                'producto_id': producto.id,
                'stock_actual': producto.stock_actual,
                'stock_minimo': producto.stock_minimo,
                'origen': 'interno'
            })
        
        # 📊 1.b Alertas de stock crítico - PRODUCTOS EXTERNOS (🆕 NUEVO)
        try:
            from models import ProductoExterno
            productos_externos_bajo_stock = ProductoExterno.query.filter(
                ProductoExterno.panaderia_id == panaderia_id,
                ProductoExterno.activo == True,
                ProductoExterno.stock_actual <= ProductoExterno.stock_minimo
            ).all()
            
            for producto in productos_externos_bajo_stock:
                alertas.append({
                    'tipo': 'STOCK_CRITICO',
                    'mensaje': f'🔴 Stock crítico: {producto.nombre} ({producto.stock_actual} unidades)',
                    'prioridad': 'ALTA',
                    'producto': producto.nombre,
                    'producto_id': producto.id,
                    'stock_actual': producto.stock_actual,
                    'stock_minimo': producto.stock_minimo,
                    'origen': 'externo'
                })
        except Exception as e:
            print(f"Error generando alertas de productos externos: {e}")
        
        # 📊 2. Alertas de productos sin movimiento
        try:
            # Si el producto ya salió por stock, se anota ahí: cada producto aparece una sola vez
            ya_alertados = {(a['origen'], a['producto_id']): a for a in alertas}
            productos_sin_ventas = obtener_productos_sin_ventas_recientes(panaderia_id)
            for producto in productos_sin_ventas:
                origen = 'externo' if isinstance(producto, ProductoExterno) else 'interno'
                if (origen, producto.id) in ya_alertados:
                    ya_alertados[(origen, producto.id)]['sin_ventas'] = True
                    continue
                alertas.append({
                    'tipo': 'SIN_MOVIMIENTO',
                    'mensaje': f'🟡 Sin ventas recientes: {producto.nombre}',
                    'prioridad': 'MEDIA',
                    'producto': producto.nombre,
                    'producto_id': producto.id,
                    'origen': origen
                })
        except Exception as e:
            print(f"Error generando alertas de productos sin movimiento: {e}")
        
        # 📊 3. Resumen
        if alertas:
            total_criticas = sum(1 for a in alertas if a.get('prioridad') == 'ALTA')
            total_media = sum(1 for a in alertas if a.get('prioridad') == 'MEDIA')
            alertas.insert(0, {
                'tipo': 'RESUMEN',
                'mensaje': f'📋 {len(alertas)} alertas activas ({total_criticas} críticas, {total_media} media)',
                'prioridad': 'INFO'
            })
        else:
            alertas.append({
                'tipo': 'EXITO',
                'mensaje': '✅ Todo en orden. No hay alertas activas para esta panadería.',
                'prioridad': 'INFO'
            })
        
        return alertas
        
    except Exception as e:
        print(f"Error general en generar_alertas_inteligentes: {e}")
        import traceback
        traceback.print_exc()
        return [{
            'tipo': 'ERROR',
            'mensaje': '⚠️ Error al generar alertas. Intenta nuevamente.',
            'prioridad': 'INFO'
        }]
    

def obtener_productos_sin_ventas_recientes(panaderia_id=None, dias=7):
    """
    Identifica productos (internos y externos) sin ventas en los últimos días - Versión segura
    Args:
        panaderia_id: ID del tenant (obligatorio para filtrar)
        dias: Número de días a considerar
    """
    from datetime import datetime, timedelta
    
    # 🔍 Si no se pasa panaderia_id, intentar obtener del contexto
    if panaderia_id is None:
        from flask import session
        if 'panaderia_id' in session:
            panaderia_id = session['panaderia_id']
        else:
            # Si no hay contexto, retornar lista vacía
            return []
    
    fecha_limite = datetime.now() - timedelta(days=dias)
    
    try:
        productos_sin_ventas = []
        for modelo, columna in ((Producto, DetalleVenta.producto_id),
                                (ProductoExterno, DetalleVenta.producto_externo_id)):
            # 🔍 IDs que SÍ tienen ventas recientes (del tenant actual)
            con_ventas = db.session.query(columna).join(
                Venta, Venta.id == DetalleVenta.venta_id
            ).filter(
                Venta.panaderia_id == panaderia_id,
                Venta.fecha_hora >= fecha_limite,
                Venta.estado == 'COMPLETADA',       # ✅ excluye anuladas
                Venta.es_donacion == False,         # ✅ excluye donaciones
                columna.isnot(None)
            )
            # 🔍 Productos activos del tenant que NO están en esa lista
            productos_sin_ventas += modelo.query.filter(
                modelo.panaderia_id == panaderia_id,  # ✅ FILTRO POR TENANT
                modelo.activo == True,
                ~modelo.id.in_(con_ventas),
                # Porciones agotadas: no hay nada quieto en vitrina. Y si se venden
                # las porciones, la torta sí tiene ventas
                *([db.or_(Producto.torta_id.is_(None), Producto.stock_actual > 0),
                   ~Producto.porcion.has(Producto.id.in_(con_ventas))] if modelo is Producto else [])
            ).order_by(modelo.nombre).all()
        
        return productos_sin_ventas
        
    except Exception as e:
        print(f"Error en obtener_productos_sin_ventas_recientes: {e}")
        # En caso de error, retornar lista vacía para no romper el sistema
        return []



# =============================================
# FUNCIONES PARA CIERRE DIARIO - AGREGAR DESPUÉS DE LAS FUNCIONES ML
# =============================================

def obtener_jornada_activa(panaderia_id=None):
    """Obtiene o crea la jornada activa del día actual (multi-tenant)"""
    from flask_login import current_user
    
    # Detectar panaderia_id automáticamente
    if panaderia_id is None:
        try:
            panaderia_id = current_user.panaderia_id
        except Exception:
            panaderia_id = None
    
    if not panaderia_id:
        raise Exception("No se pudo determinar panaderia_id para la jornada")
    
    hoy = datetime.now().date()
    jornada = JornadaVentas.query.filter_by(
        fecha=hoy,
        panaderia_id=panaderia_id
    ).first()
    
    if not jornada:
        jornada = JornadaVentas(
            fecha=hoy,
            estado='ACTIVA',
            panaderia_id=panaderia_id
        )
        db.session.add(jornada)
        db.session.commit()
    
    return jornada



class RegistroDiario(db.Model):
    """Registro diario simplificado para el usuario"""
    __tablename__ = 'registros_diarios'
    # Un solo cierre por panadería y fecha (evita duplicados por doble clic)
    __table_args__ = (
        db.Index('uq_registros_diarios_panaderia_fecha', 'panaderia_id', 'fecha', unique=True),
    )
    id = db.Column(db.Integer, primary_key=True)
    panaderia_id = db.Column(db.Integer, nullable=False)
    fecha = db.Column(db.Date, nullable=False, default=datetime.now().date)
    
    # INGRESOS
    venta_total = db.Column(db.Float, default=0)
    efectivo = db.Column(db.Float, default=0)
    transferencias = db.Column(db.Float, default=0)
    
    
    # EGRESOS
    gasto_proveedores = db.Column(db.Float, default=0)
    gasto_servicios = db.Column(db.Float, default=0)
    gasto_nomina = db.Column(db.Float, default=0)
    gasto_alquiler = db.Column(db.Float, default=0)
    gasto_otros = db.Column(db.Float, default=0)
    
    # INFORMACIÓN ADICIONAL
    descripcion_gastos = db.Column(db.String(300))
    numero_factura = db.Column(db.String(100))
    
    # CÁLCULOS AUTOMÁTICOS
    total_ingresos = db.Column(db.Float, default=0)
    total_egresos = db.Column(db.Float, default=0)
    saldo_dia = db.Column(db.Float, default=0)
    
    # Cuánto sumó este cierre al saldo bancario.
    # NULL = cierre anterior al 10 Dic 2026 (dato desconocido). NO poner default=0.
    monto_aplicado_saldo = db.Column(db.Float, nullable=True)
    
    fecha_creacion = db.Column(db.DateTime, default=datetime.now)
    
    def calcular_totales(self):
        """Calcula automáticamente los totales con manejo seguro de None"""
        try:
            # Convertir None a 0 para evitar errores
            self.efectivo = self.efectivo or 0
            self.transferencias = self.transferencias or 0            # self.tarjetas = self.tarjetas or 0  # campo eliminado
            self.total_ingresos = self.efectivo + self.transferencias
            
            # Convertir None a 0 en gastos
            self.gasto_proveedores = self.gasto_proveedores or 0
            self.gasto_servicios = self.gasto_servicios or 0
            self.gasto_nomina = self.gasto_nomina or 0
            self.gasto_alquiler = self.gasto_alquiler or 0
            self.gasto_otros = self.gasto_otros or 0
            
            self.total_egresos = (self.gasto_proveedores + self.gasto_servicios + 
                                self.gasto_nomina + self.gasto_alquiler + self.gasto_otros)
            self.saldo_dia = self.total_ingresos - self.total_egresos
        except Exception as e:
            print(f"Error en calcular_totales: {e}")
            # Valores por defecto en caso de error
            self.total_ingresos = 0
            self.total_egresos = 0
            self.saldo_dia = 0
    
    def validar_cierre_caja(self):
        """Valida que los métodos de pago coincidan con el total vendido"""
        try:
            suma_metodos = (self.efectivo or 0) + (self.transferencias or 0) 
            diferencia = abs(suma_metodos - (self.venta_total or 0))
            
            # Permitir pequeñas diferencias por redondeo (menos de $1)
            return diferencia <= 1, suma_metodos, diferencia
        except Exception as e:
            print(f"Error en validar_cierre_caja: {e}")
            return False, 0, 0
    
    def __repr__(self):
        return f'<RegistroDiario {self.fecha} - Ingresos: ${self.total_ingresos}>'

class SaldoBanco(db.Model):
    """Seguimiento del saldo bancario actual"""
    __tablename__ = 'saldos_banco'
    id = db.Column(db.Integer, primary_key=True)
    banco = db.Column(db.String(100), nullable=False, default='Principal')  # ✅ AGREGADO
    panaderia_id = db.Column(db.Integer, nullable=False)
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.now)
    saldo_actual = db.Column(db.Float, default=0)
    comentario = db.Column(db.String(200))
    
    def __repr__(self):
        return f'<SaldoBanco ${self.saldo_actual}>'

# ✅ DT-nueva-MEDIA (9 Nov): whitelist de estados para DepositoBancario
# Se usa en app.py para validar `estado` en crear/editar y evitar strings libres.
ESTADOS_DEPOSITO_VALIDOS = {'REGISTRADO', 'CONCILIADO', 'ANULADO'}

class DepositoBancario(db.Model):
    """Modelo para registrar depósitos bancarios - 100% MULTI-TENANT"""
    __tablename__ = 'depositos_bancarios'
    
    id = db.Column(db.Integer, primary_key=True)
    
    # ✅ CRÍTICO: Aislamiento multi-tenant
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    
    # Información básica del depósito
    banco = db.Column(db.String(100), nullable=True)
    fecha_deposito = db.Column(db.Date, nullable=False)
    monto = db.Column(db.Float, nullable=False)
    descripcion = db.Column(db.String(200))
    referencia = db.Column(db.String(50))
    cuenta_bancaria = db.Column(db.String(100))
    metodo_deposito = db.Column(db.String(50))
    
    # Estado del depósito
    estado = db.Column(db.String(20), default='REGISTRADO')
    fecha_conciliacion = db.Column(db.Date)
    # Cuánto sumó este depósito al saldo bancario al conciliarse (0 si es transferencia).
    # NULL = sin conciliar, o conciliado antes del 11 Dic 2026 (no sumó). NO poner default=0.
    monto_aplicado_saldo = db.Column(db.Float, nullable=True)
    
    # ✅ Fase C.3: auditoría
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=True)
    
    # ✅ DT-nueva-MEDIA (9 Nov): auditoría de anulación y desconciliación
    motivo_anulacion = db.Column(db.Text, nullable=True)
    fecha_anulacion = db.Column(db.DateTime, nullable=True)
    motivo_desconciliacion = db.Column(db.Text, nullable=True)
    fecha_desconciliacion = db.Column(db.DateTime, nullable=True)
    
    # Auditoría
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relaciones
    panaderia = db.relationship('Panaderia', backref=db.backref('depositos_bancarios', lazy=True))
    
    def __repr__(self):
        return f'<DepositoBancario {self.id}: ${self.monto} - {self.fecha_deposito}>'
    
    def to_dict(self):
        """Convierte el modelo a diccionario para JSON"""
        return {
            'id': self.id,
            'panaderia_id': self.panaderia_id,
            'fecha_deposito': self.fecha_deposito.isoformat() if self.fecha_deposito else None,
            'monto': self.monto,
            'descripcion': self.descripcion,
            'referencia': self.referencia,
            'banco': self.banco,
            'cuenta_bancaria': self.cuenta_bancaria,
            'metodo_deposito': self.metodo_deposito,
            'estado': self.estado,
            'fecha_conciliacion': self.fecha_conciliacion.isoformat() if self.fecha_conciliacion else None,
            'usuario_id': self.usuario_id,
            'motivo_anulacion': self.motivo_anulacion,
            'fecha_anulacion': self.fecha_anulacion.isoformat() if self.fecha_anulacion else None,
            'motivo_desconciliacion': self.motivo_desconciliacion,
            'fecha_desconciliacion': self.fecha_desconciliacion.isoformat() if self.fecha_desconciliacion else None,
            'fecha_creacion': self.fecha_creacion.isoformat() if self.fecha_creacion else None,
            'fecha_actualizacion': self.fecha_actualizacion.isoformat() if self.fecha_actualizacion else None
        }
    
# === NUEVA CLASE PARA PAGOS INDIVIDUALES ===

class PagoIndividual(db.Model): 
    """Registro individual de cada pago"""
    __tablename__ = 'pagos_individuales'
    id = db.Column(db.Integer, primary_key=True)
    panaderia_id = db.Column(db.Integer, nullable=False)
    fecha_registro = db.Column(db.DateTime, default=datetime.now)
    fecha_pago = db.Column(db.Date, nullable=False)
    
    # Información del pago
    concepto = db.Column(db.String(100), nullable=False)   
    categoria = db.Column(db.String(50), nullable=False)
    proveedor_id = db.Column(db.Integer, db.ForeignKey('proveedor.id'), nullable=True)
    monto = db.Column(db.Float, nullable=False)
    metodo_pago = db.Column(db.String(50))                  
    referencia = db.Column(db.String(100))
    observaciones = db.Column(db.Text)                      
    descripcion = db.Column(db.String(300))
    numero_factura = db.Column(db.String(100))
    
    # Relaciones
    proveedor = db.relationship('Proveedor', backref='pagos')
    
    def __repr__(self):
        return f'<Pago {self.categoria} - ${self.monto}>'
    
# ============================================ MODELO DE ACTIVOS FIJOS ========================================================
# === MODELO DE ACTIVOS FIJOS ===
class ActivoFijo(db.Model):
    __tablename__ = 'activos_fijos'
    
    id = db.Column(db.Integer, primary_key=True)
    panaderia_id = db.Column(db.Integer, nullable=False)
    nombre = db.Column(db.String(200), nullable=False)
    categoria = db.Column(db.String(100), nullable=False)
    descripcion = db.Column(db.Text)
    numero_serie = db.Column(db.String(100))
    fecha_compra = db.Column(db.Date, nullable=False)
    proveedor = db.Column(db.String(200))
    valor_compra = db.Column(db.Float, nullable=False)
    metodo_pago = db.Column(db.String(100))
    vida_util = db.Column(db.Integer)  # en años
    valor_residual = db.Column(db.Float, default=0)
    metodo_depreciacion = db.Column(db.String(50), default='LINEAL')
    ubicacion = db.Column(db.String(200))
    estado = db.Column(db.String(50), default='ACTIVO')  # ACTIVO, MANTENIMIENTO, BAJA
    responsable = db.Column(db.String(200))
    fecha_registro = db.Column(db.DateTime, default=datetime.now)
    fecha_baja = db.Column(db.Date)
    
    def calcular_depreciacion_mensual(self):
        if self.vida_util and self.vida_util > 0:
            depreciacion_anual = (self.valor_compra - self.valor_residual) / self.vida_util
            return depreciacion_anual / 12
        return 0
    
    def depreciacion_acumulada(self):
        """
        Calcula la depreciación acumulada usando meses calendario exactos.
        ✅ Usa relativedelta para contar meses completos transcurridos.
        ✅ Tope en valor_compra - valor_residual (100% depreciado).
        """
        if not self.fecha_compra:
            return 0
        
        try:
            from dateutil.relativedelta import relativedelta
            delta = relativedelta(datetime.now().date(), self.fecha_compra)
            meses_transcurridos = delta.years * 12 + delta.months
        except ImportError:
            # Fallback si dateutil no está instalado
            meses_transcurridos = (datetime.now().date() - self.fecha_compra).days // 30
        
        depreciacion = meses_transcurridos * self.calcular_depreciacion_mensual()
        tope = self.valor_compra - self.valor_residual
        return min(depreciacion, tope)
    
    def valor_actual(self):
        return self.valor_compra - self.depreciacion_acumulada()

# Categorías predefinidas para activos fijos
CATEGORIAS_ACTIVOS = {
    # Categorías generales
    "MAQUINARIA_EQUIPOS": "Maquinaria y Equipos",
    "EQUIPOS_TECNOLOGICOS": "Equipos Tecnológicos", 
    "MOBILIARIO": "Mobiliario y Mesas",
    "HERRAMIENTAS": "Herramientas de Panadería",
    "VEHICULOS": "Vehículos de Reparto",
    "INSTALACIONES": "Instalaciones y Mejoras",
    "SOFTWARE": "Software y Licencias",
    "LICENCIAS_PERMISOS": "Licencias y Permisos",
    "SEÑALETICA": "Señalética y Publicidad",
    "SEGURIDAD": "Equipos de Seguridad",
    # ✅ NUEVAS: Específicas de panadería
    "HORNOS": "Hornos Industriales",
    "AMASADORAS": "Amasadoras y Mezcladoras",
    "REFRIGERACION": "Equipos de Refrigeración",
    "BALANZAS": "Básculas y Balanzas",
    "MOLINOS": "Molinos y Trituradoras",
    "CORTADORAS": "Cortadoras y Rebanadoras",
    "EMPAQUE": "Equipos de Empaque",
    "EXHIBIDORES": "Exhibidores y Vitrinas",
}

# ============================================
# VIDA ÚTIL SUGERIDA POR CATEGORÍA (NIIF PYMES)
# ============================================
# Basado en NIIF para PYMES (Sección 17) y práctica contable colombiana.
# El usuario puede modificarlo según política contable de su empresa.
VIDA_UTIL_SUGERIDA = {
    # Categorías generales
    "MAQUINARIA_EQUIPOS":    10,   # Maquinaria industrial
    "EQUIPOS_TECNOLOGICOS":   5,   # Computadores, POS, tablets
    "MOBILIARIO":            10,   # Mesas, sillas, estanterías
    "HERRAMIENTAS":           5,   # Herramientas manuales
    "VEHICULOS":              5,   # Motos, camionetas de reparto
    "INSTALACIONES":         20,   # Adecuaciones locativas
    "SOFTWARE":               3,   # Licencias de software
    "LICENCIAS_PERMISOS":     5,   # Permisos, licencias de funcionamiento
    "SEÑALETICA":             5,   # Avisos, publicidad exterior
    "SEGURIDAD":             10,   # Extintores, cámaras, alarmas
    # ✅ NUEVAS: Específicas de panadería
    "HORNOS":                15,   # Hornos industriales (vida larga)
    "AMASADORAS":            10,   # Amasadoras profesionales
    "REFRIGERACION":         10,   # Neveras, cuartos fríos
    "BALANZAS":               5,   # Básculas electrónicas
    "MOLINOS":               10,   # Molinos industriales
    "CORTADORAS":             5,   # Cortadoras de pan
    "EMPAQUE":                7,   # Selladoras, empacadoras
    "EXHIBIDORES":           10,   # Vitrinas, exhibidores
}



# ====================================== 🆕 NUEVOS MODELOS PARA SISTEMA POS/FACTURACIÓN =====================================



# ============================================
# HISTORIAL DE MANTENIMIENTO DE ACTIVOS
# ============================================
class HistorialMantenimiento(db.Model):
    """Registro de mantenimientos y reparaciones de activos fijos"""
    __tablename__ = 'historial_mantenimientos'
    
    id = db.Column(db.Integer, primary_key=True)
    activo_fijo_id = db.Column(db.Integer, db.ForeignKey('activos_fijos.id'), nullable=False)  # ✅ DT-38: renombrado desde 'activo_id'
    fecha_mantenimiento = db.Column(db.Date, nullable=False)
    tipo = db.Column(db.String(50), nullable=False)  # PREVENTIVO, CORRECTIVO, REPARACION
    descripcion = db.Column(db.String(500), nullable=False)
    costo = db.Column(db.Float, default=0)
    tecnico = db.Column(db.String(100))
    notas = db.Column(db.String(500))
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)
    panaderia_id = db.Column(db.Integer, nullable=False)
    
    activo = db.relationship('ActivoFijo', backref='mantenimientos', foreign_keys=[activo_fijo_id])  # ✅ DT-38: foreign_keys explícito
    
    def __repr__(self):
        return f'<HistorialMantenimiento {self.activo.nombre} - {self.tipo} - {self.fecha_mantenimiento}>'
    
class ConsecutivoPOS(db.Model):
    """Maneja el consecutivo persistente para recibos POS"""
    __tablename__ = 'consecutivos_pos'
    
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)  # ✅ MOVER A PRIMERO Y autoincrement
    panaderia_id = db.Column(db.Integer, nullable=False)
    numero_actual = db.Column(db.Integer, default=0)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<ConsecutivoPOS: {self.numero_actual}>'

class DocumentoEmitido(db.Model):
    """Registro de cada reporte contable emitido (consecutivo real por panadería).
    Numeración: TIPO-AÑO-000001, por panadería y tipo, reinicia cada 1 de enero.
    La restricción única impide que dos documentos tengan el mismo número."""
    __tablename__ = 'documentos_emitidos'
    __table_args__ = (
        db.UniqueConstraint('panaderia_id', 'tipo', 'anio', 'numero', name='uq_documento_emitido'),
    )

    id = db.Column(db.Integer, primary_key=True)
    panaderia_id = db.Column(db.Integer, nullable=False)
    tipo = db.Column(db.String(5), nullable=False)        # ER, TES, CB, AG, HP, HD
    anio = db.Column(db.Integer, nullable=False)
    numero = db.Column(db.Integer, nullable=False)
    fecha_emision = db.Column(db.DateTime, nullable=False, default=datetime.now)
    usuario_id = db.Column(db.Integer, nullable=True)
    fecha_inicio = db.Column(db.Date, nullable=True)      # período del reporte (o fecha de corte)
    fecha_fin = db.Column(db.Date, nullable=True)

    @property
    def consecutivo(self):
        return f"{self.tipo}-{self.anio}-{self.numero:06d}"


class ConfiguracionSistema(db.Model):
    """Configuración global del sistema"""
    __tablename__ = 'configuracion_sistema'
    panaderia_id = db.Column(db.Integer, nullable=False)
    
    id = db.Column(db.Integer, primary_key=True)
    tipo_facturacion = db.Column(db.String(20), default='POS')  # 'POS' o 'ELECTRONICA'
    nombre_empresa = db.Column(db.String(200), default='Mi Panadería')
    nit_empresa = db.Column(db.String(20), default='')
    direccion_empresa = db.Column(db.String(300), default='')
    telefono_empresa = db.Column(db.String(20), default='')
    ciudad_empresa = db.Column(db.String(100), default='')
    regimen_empresa = db.Column(db.String(100), default='Simplificado')
    
    # 🆕 CONFIGURACIÓN DE MONEDA (MULTI-PAÍS)
    moneda = db.Column(db.String(3), default='COP')  # COP, MXN, USD, EUR, ARS, CLP, BRL, PEN, ANG
    usa_centavos = db.Column(db.Boolean, default=False)  # False = enteros, True = 2 decimales
    simbolo_moneda = db.Column(db.String(5), default='$')  # $, €, R$, S/, ƒ
    
    # 🆕 CONFIGURACIÓN DE IDIOMA (DT-37 - i18n reportes)
    idioma = db.Column(db.String(5), default='es', nullable=False)  # es, en, pt
    
    # 🆕 SaaS: Control de versión y mantenimiento (DT-Fase C-3-resto)
    nombre_sistema = db.Column(db.String(100), default='PanaderíaPro')
    version = db.Column(db.String(20), default='1.9.4')
    modo_mantenimiento = db.Column(db.Boolean, default=False)
    ultima_actualizacion = db.Column(db.DateTime, default=datetime.utcnow)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<ConfiguracionSistema: {self.tipo_facturacion} - {self.moneda}>'
    
# =============================================
# 🆕 FUNCIONES DE VERIFICACIÓN DE LÍMITES
# =============================================

def obtener_configuracion_panaderia(panaderia_id=1):
    """
    Obtiene la configuración de la panadería por panaderia_id (no por id).
    ✅ Usa SQL directo calificado para respetar multi-tenant.
    ✅ NO crea configuración si no existe (solo lectura).
    ✅ NO hace commit (evita disparar event listeners).
    """
    from sqlalchemy import text
    
    if panaderia_id is None:
        return None
    
    try:
        schema_name = f"tenant_{panaderia_id}"
        
        # ✅ SQL DIRECTO CALIFICADO - Lee de CUALQUIER tenant sin tocar search_path
        result = db.session.execute(
            text(f"""
                SELECT id, panaderia_id, nombre_panaderia, tipo_licencia, 
                       max_usuarios, fecha_expiracion, estado_suscripcion,
                       dias_gracia, activo, sistema_activo, ventas_ilimitadas
                FROM {schema_name}.configuracion_panaderia
                WHERE panaderia_id = :pid
                LIMIT 1
            """),
            {'pid': panaderia_id}
        ).fetchone()
        
        if not result:
            return None
        
        # ✅ Crear objeto DETACHED (no se persiste)
        config = ConfiguracionPanaderia(
            id=result[0],
            panaderia_id=result[1],
            nombre_panaderia=result[2],
            tipo_licencia=result[3],
            max_usuarios=result[4],
            fecha_expiracion=result[5],
            estado_suscripcion=result[6],
            dias_gracia=result[7],
            activo=result[8],
            sistema_activo=result[9],
            ventas_ilimitadas=result[10]
        )
        # ⚠️ NO hacer db.session.add() - es solo lectura
        
        return config
        
    except Exception as e:
        print(f"⚠️ Error en obtener_configuracion_panaderia({panaderia_id}): {e}")
        return None

def verificar_limite_usuarios():
    """Verifica si se ha alcanzado el límite de usuarios"""
    config = obtener_configuracion_panaderia()
    return not config.puede_crear_usuario

def obtener_limites_panaderia():
    """Obtiene información de límites actuales"""
    config = obtener_configuracion_panaderia()
    return {
        'max_usuarios': config.max_usuarios,
        'usuarios_actuales': config.usuarios_activos_count,
        'usuarios_restantes': config.usuarios_restantes,
        'puede_crear_usuario': config.puede_crear_usuario,
        'tipo_licencia': config.tipo_licencia,
        'suscripcion_activa': config.suscripcion_activa
    }
    
# ============================================
# MODELO: LogSistema - REGISTRO DE ACTIVIDADES
# ============================================

class LogSistema(db.Model):
    __tablename__ = 'logs_sistema'
    
    id = db.Column(db.Integer, primary_key=True)
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'), nullable=False)
    accion = db.Column(db.String(50), nullable=False)  # 'cierre_diario', 'login', 'crear_venta', etc.
    modulo = db.Column(db.String(30))  # 'finanzas', 'ventas', 'inventario', etc.
    descripcion = db.Column(db.String(500))
    fecha_hora = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.String(500))
    datos_adicionales = db.Column(db.JSON)    # Datos adicionales en formato JSON
    
    # Relaciones
    panaderia = db.relationship('Panaderia', backref='logs_sistema', lazy=True)
    usuario = db.relationship('Usuario', backref='logs_sistema', lazy=True)
    def __repr__(self):
        return f'<LogSistema {self.id}: {self.accion} - {self.fecha_hora}>'


# ============================================
# MODELO: RegistroFinanciero - CONTROL DE SALDOS
# ============================================



# ============================================
# HISTORIAL DE PRECIOS DE RECETAS
# ============================================
class HistorialPrecioReceta(db.Model):
    """Registro del historial de precios de recetas"""
    __tablename__ = 'historial_precios_recetas'
    
    id = db.Column(db.Integer, primary_key=True)
    receta_id = db.Column(db.Integer, db.ForeignKey('recetas.id'), nullable=False)
    precio_anterior = db.Column(db.Float, nullable=False)
    precio_nuevo = db.Column(db.Float, nullable=False)
    usuario_id = db.Column(db.Integer, nullable=False)
    fecha_cambio = db.Column(db.DateTime, default=datetime.utcnow)
    motivo = db.Column(db.String(200))
    panaderia_id = db.Column(db.Integer, nullable=False)
    
    receta = db.relationship('Receta', backref='historial_precios')
    
    def __repr__(self):
        return f'<HistorialPrecioReceta {self.receta_id} ${self.precio_anterior} → ${self.precio_nuevo}>'
class RegistroFinanciero(db.Model):
    __tablename__ = 'registros_financieros'
    
    id = db.Column(db.Integer, primary_key=True)
    panaderia_id = db.Column(db.Integer, db.ForeignKey('panaderias.id'), nullable=False, unique=True)
    
    # Saldos actuales
    saldo_disponible = db.Column(db.Float, default=0.0)  # Dinero en cuentas bancarias
    saldo_pendiente = db.Column(db.Float, default=0.0)   # Efectivo por depositar
    saldo_tarjetas = db.Column(db.Float, default=0.0)    # Tarjetas por cobrar
    saldo_total = db.Column(db.Float, default=0.0)       # Suma de todos los saldos
    
    # Control de cierres
    ultimo_cierre_fecha = db.Column(db.Date)
    ultimo_cierre_monto = db.Column(db.Float, default=0.0)
    
    # Estadísticas
    ventas_mes_actual = db.Column(db.Float, default=0.0)
    gastos_mes_actual = db.Column(db.Float, default=0.0)
    
    # Auditoría
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relación
    panaderia = db.relationship('Panaderia', backref='registro_financiero', lazy=True)
    
    def actualizar_saldos(self):
        """Actualiza automáticamente los saldos totales"""
        self.saldo_total = self.saldo_disponible + self.saldo_pendiente + self.saldo_tarjetas
        self.fecha_actualizacion = datetime.utcnow()
    
    def __repr__(self):
        return f'<RegistroFinanciero Panadería {self.panaderia_id}: ${self.saldo_total}>'

# =============================================
# ANÁLISIS DE TENDENCIAS (NIVEL 2)
# =============================================

def analizar_tendencias_ventas(panaderia_id, dias_historial=30):
    """
    Analiza tendencias de ventas usando estadísticas básicas y patrones
    Args:
        panaderia_id: ID del tenant
        dias_historial: Número de días a analizar
    Returns:
        dict: Información de tendencias y patrones
    """
    from datetime import datetime, timedelta
    from sqlalchemy import func, extract
    import statistics
    
    try:
        # 1. Obtener ventas diarias del período
        fecha_inicio = datetime.now() - timedelta(days=dias_historial)
        
        ventas_diarias = db.session.query(
            func.date(Venta.fecha_hora).label('fecha'),
            func.sum(Venta.total).label('total')
        ).filter(
            Venta.panaderia_id == panaderia_id,
            Venta.estado == 'COMPLETADA',       # ✅ excluye anuladas
            Venta.es_donacion == False,         # ✅ excluye donaciones
            Venta.fecha_hora >= fecha_inicio
        ).group_by(
            func.date(Venta.fecha_hora)
        ).order_by(
            func.date(Venta.fecha_hora)
        ).all()
        
        # 2. Si no hay suficientes datos
        if len(ventas_diarias) < 7:
            return {
                'tiene_datos_suficientes': False,
                'mensaje': f'En los últimos {dias_historial} días hay {len(ventas_diarias)} con ventas. Se necesitan al menos 7 para analizar tendencias.',
                'dias_analizados': len(ventas_diarias),
                'tendencia': 'insuficiente_datos',
                'recomendacion': 'Continúa registrando ventas para generar análisis más precisos.'
            }
        
        # 3. Calcular métricas básicas
        valores_ventas = [v.total for v in ventas_diarias]
        promedio = statistics.mean(valores_ventas) if valores_ventas else 0
        maximo = max(valores_ventas) if valores_ventas else 0
        minimo = min(valores_ventas) if valores_ventas else 0
        mediana = statistics.median(valores_ventas) if valores_ventas else 0
        
        # 4. Calcular tendencia (comparar última semana con semana anterior)
        mitad = len(valores_ventas) // 2
        primera_mitad = valores_ventas[:mitad]
        segunda_mitad = valores_ventas[mitad:]
        
        promedio_primera = statistics.mean(primera_mitad) if primera_mitad else 0
        promedio_segunda = statistics.mean(segunda_mitad) if segunda_mitad else 0
        
        cambio_porcentaje = ((promedio_segunda - promedio_primera) / promedio_primera * 100) if promedio_primera > 0 else 0
        
        # 5. Identificar días con mayor venta
        dias_con_mayor_venta = []
        for i, venta in enumerate(ventas_diarias):
            if venta.total > promedio * 1.4:  # 40% por encima del promedio
                dias_con_mayor_venta.append(i)
        
        # 6. Identificar días con menor venta
        dias_con_menor_venta = []
        for i, venta in enumerate(ventas_diarias):
            if venta.total < promedio * 0.6:  # 40% por debajo del promedio
                dias_con_menor_venta.append(i)
        
        # 7. Determinar tendencia general
        if cambio_porcentaje > 10:
            tendencia_general = 'creciente'
            icono_tendencia = '📈'
            color_tendencia = 'success'
        elif cambio_porcentaje < -10:
            tendencia_general = 'decreciente'
            icono_tendencia = '📉'
            color_tendencia = 'danger'
        else:
            tendencia_general = 'estable'
            icono_tendencia = '➡️'
            color_tendencia = 'warning'
        
        # 8. Generar recomendaciones
        recomendaciones = []
        if dias_con_mayor_venta:
            recomendaciones.append(
                f"Los días {', '.join([str(i+1) for i in dias_con_mayor_venta[:3]])} tuvieron ventas excepcionales. "
                "Considera aumentar inventario para esos días."
            )
        if dias_con_menor_venta:
            recomendaciones.append(
                "Hay días con ventas por debajo del promedio. "
                "Considera promociones especiales o descuentos para esos días."
            )
        if cambio_porcentaje > 15:
            recomendaciones.append(
                f"📈 Las ventas están creciendo un {cambio_porcentaje:.1f}%. "
                "¡Excelente tendencia! Mantén el ritmo."
            )
        elif cambio_porcentaje < -15:
            recomendaciones.append(
                f"📉 Las ventas están disminuyendo un {abs(cambio_porcentaje):.1f}%. "
                "Revisa estrategias de marketing o promociones."
            )
        
        if not recomendaciones:
            recomendaciones.append("✅ Las ventas se mantienen estables. Sigue así.")
        
        return {
            'tiene_datos_suficientes': True,
            'dias_analizados': len(ventas_diarias),
            'promedio_diario': promedio,
            'maximo_diario': maximo,
            'minimo_diario': minimo,
            'mediana_diaria': mediana,
            'cambio_porcentaje': cambio_porcentaje,
            'tendencia_general': tendencia_general,
            'icono_tendencia': icono_tendencia,
            'color_tendencia': color_tendencia,
            'dias_pico': len(dias_con_mayor_venta),
            'dias_bajos': len(dias_con_menor_venta),
            'recomendaciones': recomendaciones,
            'ventas_diarias': [{'fecha': v.fecha, 'total': v.total} for v in ventas_diarias],
            'mensaje': f"📊 Análisis de {len(ventas_diarias)} días de actividad."
        }
        
    except Exception as e:
        print(f"Error en analizar_tendencias_ventas: {e}")
        return {
            'tiene_datos_suficientes': False,
            'mensaje': f"Error al analizar tendencias: {str(e)}",
            'tendencia': 'error'
        }
        
# =============================================
# PREDICCIONES CON ML (NIVEL 3)
# =============================================

def predecir_ventas_futuras(panaderia_id, dias_a_predecir=7, dias_historial=30):
    """
    Predice ventas futuras usando regresión lineal simple
    Args:
        panaderia_id: ID del tenant
        dias_a_predecir: Número de días a predecir
        dias_historial: Número de días de historial a usar
    Returns:
        dict: Predicciones y métricas de confianza
    """
    from datetime import datetime, timedelta
    from sqlalchemy import func
    import statistics
    import math
    
    try:
        # 1. Obtener ventas diarias del historial
        fecha_inicio = datetime.now() - timedelta(days=dias_historial)
        
        ventas_historial = db.session.query(
            func.date(Venta.fecha_hora).label('fecha'),
            func.sum(Venta.total).label('total')
        ).filter(
            Venta.panaderia_id == panaderia_id,
            Venta.estado == 'COMPLETADA',       # ✅ excluye anuladas
            Venta.es_donacion == False,         # ✅ excluye donaciones
            Venta.fecha_hora >= fecha_inicio
        ).group_by(
            func.date(Venta.fecha_hora)
        ).order_by(
            func.date(Venta.fecha_hora)
        ).all()
        
        # 2. Verificar suficiencia de datos
        if len(ventas_historial) < 7:
            return {
                'disponible': False,
                'mensaje': f'En los últimos {dias_historial} días hay {len(ventas_historial)} con ventas. Se necesitan al menos 7 para hacer predicciones.',
                'dias_historial': len(ventas_historial)
            }
        
        # 3. Preparar datos para regresión lineal
        valores = [v.total for v in ventas_historial]
        dias = list(range(len(valores)))
        
        # 4. Calcular regresión lineal simple
        n = len(dias)
        sum_x = sum(dias)
        sum_y = sum(valores)
        sum_xy = sum(dias[i] * valores[i] for i in range(n))
        sum_x2 = sum(x**2 for x in dias)
        
        # Pendiente (m) e intercepto (b)
        m = (n * sum_xy - sum_x * sum_y) / (n * sum_x2 - sum_x**2) if (n * sum_x2 - sum_x**2) != 0 else 0
        b = (sum_y - m * sum_x) / n if n > 0 else 0
        
        # 5. Calcular error estándar (confianza)
        if n > 2:
            predicciones_historial = [m * x + b for x in dias]
            errores = [valores[i] - predicciones_historial[i] for i in range(n)]
            mse = sum(e**2 for e in errores) / (n - 2) if n > 2 else 0
            std_error = math.sqrt(mse) if mse > 0 else 0
        else:
            std_error = 0
        
        # 6. Generar predicciones
        predicciones = []
        for i in range(1, dias_a_predecir + 1):
            dia = len(valores) + i
            valor_predicho = max(0, round(m * dia + b, 0))  # No puede ser negativo
            
            # Calcular intervalo de confianza (68-95-99.7 rule)
            if std_error > 0:
                intervalo_inferior = max(0, round(valor_predicho - std_error, 0))
                intervalo_superior = round(valor_predicho + std_error, 0)
            else:
                intervalo_inferior = round(valor_predicho * 0.8, 0)
                intervalo_superior = round(valor_predicho * 1.2, 0)
            
            fecha_predicha = datetime.now() + timedelta(days=i)
            
            predicciones.append({
                'dia': i,
                'fecha': fecha_predicha.strftime('%d/%m/%Y'),
                'prediccion': valor_predicho,
                'intervalo_inferior': intervalo_inferior,
                'intervalo_superior': intervalo_superior,
                'confianza': 'Alta' if std_error < valor_predicho * 0.1 else 'Media' if std_error < valor_predicho * 0.2 else 'Baja'
            })
        
        # 7. Determinar tendencia general
        tendencia = 'creciente' if m > 5 else 'decreciente' if m < -5 else 'estable'
        mensaje_tendencia = '📈 Tendencia creciente' if tendencia == 'creciente' else '📉 Tendencia decreciente' if tendencia == 'decreciente' else '➡️ Tendencia estable'
        
        return {
            'disponible': True,
            'predicciones': predicciones,
            'tendencia': tendencia,
            'mensaje_tendencia': mensaje_tendencia,
            'dias_historial': len(ventas_historial),
            'pendiente': m,
            'intercepto': b,
            'error_estandar': std_error,
            'promedio_historico': statistics.mean(valores) if valores else 0,
            'mensaje': f"📊 Predicciones basadas en {len(ventas_historial)} días de datos históricos."
        }
        
    except Exception as e:
        print(f"Error en predecir_ventas_futuras: {e}")
        return {
            'disponible': False,
            'mensaje': f"Error al generar predicciones: {str(e)}",
            'tendencia': 'error'
        }
# =============================================
# RECOMENDACIONES PERSONALIZADAS (NIVEL 4)
# =============================================

def generar_recomendaciones_personalizadas(panaderia_id, dias_historial=30):
    """
    Genera recomendaciones personalizadas basadas en análisis de datos
    Args:
        panaderia_id: ID del tenant
        dias_historial: Número de días a analizar
    Returns:
        dict: Recomendaciones personalizadas por categoría
    """
    from datetime import datetime, timedelta
    from sqlalchemy import func
    
    try:
        fecha_inicio = datetime.now() - timedelta(days=dias_historial)
        recomendaciones = []
        tiene_datos = False
        
        # 1. RECOMENDACIÓN: Productos con stock crítico (INTERNOS + EXTERNOS)
        productos_criticos = Producto.query.filter(
            Producto.panaderia_id == panaderia_id,
            Producto.stock_actual <= Producto.stock_minimo,
            Producto.torta_id.is_(None),
            Producto.activo == True
        ).all()
        
        productos_externos_criticos = ProductoExterno.query.filter(
            ProductoExterno.panaderia_id == panaderia_id,
            ProductoExterno.stock_actual <= ProductoExterno.stock_minimo,
            ProductoExterno.activo == True
        ).all()
        
        total_criticos = len(productos_criticos) + len(productos_externos_criticos)
        
        if total_criticos > 0:
            tiene_datos = True
            nombres_criticos = (
                [p.nombre for p in productos_criticos[:3]] +
                [p.nombre for p in productos_externos_criticos[:2]]
            )
            recomendaciones.append({
                'categoria': 'stock_critico',
                'titulo': '🔴 Stock Crítico',
                'mensaje': f'Tienes {total_criticos} productos con stock por debajo del mínimo.',
                'accion': 'Revisa y reabastece estos productos urgentemente.',
                'productos': nombres_criticos,
                'prioridad': 'alta'
            })
        
        # 2. RECOMENDACIÓN: Productos más vendidos (INTERNOS + EXTERNOS)
        productos_rentables = db.session.query(
            Producto,
            db.func.sum(DetalleVenta.cantidad).label('total_vendido')
        ).join(DetalleVenta).join(Venta).filter(
            Venta.panaderia_id == panaderia_id,
            Venta.estado == 'COMPLETADA',
            Venta.es_donacion == False,
            Venta.fecha_hora >= fecha_inicio,
            DetalleVenta.producto_id.isnot(None)
        ).group_by(Producto.id).order_by(
            db.desc('total_vendido')
        ).limit(5).all()
        
        # 🆕 Productos externos más vendidos
        productos_externos_rentables = db.session.query(
            ProductoExterno,
            db.func.sum(DetalleVenta.cantidad).label('total_vendido')
        ).join(DetalleVenta).join(Venta).filter(
            Venta.panaderia_id == panaderia_id,
            Venta.estado == 'COMPLETADA',
            Venta.es_donacion == False,
            Venta.fecha_hora >= fecha_inicio,
            DetalleVenta.producto_externo_id.isnot(None)
        ).group_by(ProductoExterno.id).order_by(
            db.desc('total_vendido')
        ).limit(5).all()
        
        total_rentables = len(productos_rentables) + len(productos_externos_rentables)
        
        if total_rentables > 0:
            tiene_datos = True
            nombres_populares = (
                [p.nombre for p, t in productos_rentables[:2]] +
                [p.nombre for p, t in productos_externos_rentables[:2]]
            )
            recomendaciones.append({
                'categoria': 'productos_populares',
                'titulo': '📈 Productos Más Vendidos',
                'mensaje': 'Estos productos generan la mayoría de tus ingresos.',
                'accion': 'Asegura suficiente stock y considera promociones cruzadas.',
                'productos': nombres_populares,
                'prioridad': 'media'
            })
        
        # 3. RECOMENDACIÓN: Productos sin ventas recientes (INTERNOS + EXTERNOS)
        productos_olvidados = Producto.query.filter(
            Producto.panaderia_id == panaderia_id,
            Producto.activo == True
        ).all()
        
        productos_sin_ventas = []
        for producto in productos_olvidados:
            ventas_recientes = DetalleVenta.query.join(Venta).filter(
                Venta.panaderia_id == panaderia_id,
                DetalleVenta.producto_id.in_([p.id for p in (producto, producto.porcion) if p]),
                Venta.estado == 'COMPLETADA',
                Venta.es_donacion == False,
                Venta.fecha_hora >= fecha_inicio
            ).count()
            if ventas_recientes == 0 and producto.stock_actual > 0:
                productos_sin_ventas.append(producto)
        
        # 🆕 Productos externos sin ventas
        productos_externos_olvidados = ProductoExterno.query.filter(
            ProductoExterno.panaderia_id == panaderia_id,
            ProductoExterno.activo == True
        ).all()
        
        productos_externos_sin_ventas = []
        for producto in productos_externos_olvidados:
            ventas_recientes = DetalleVenta.query.join(Venta).filter(
                Venta.panaderia_id == panaderia_id,
                DetalleVenta.producto_externo_id == producto.id,
                Venta.estado == 'COMPLETADA',
                Venta.es_donacion == False,
                Venta.fecha_hora >= fecha_inicio
            ).count()
            if ventas_recientes == 0 and producto.stock_actual > 0:
                productos_externos_sin_ventas.append(producto)
        
        total_sin_ventas = len(productos_sin_ventas) + len(productos_externos_sin_ventas)
        
        if total_sin_ventas > 0:
            tiene_datos = True
            nombres_sin_movimiento = (
                [p.nombre for p in productos_sin_ventas[:2]] +
                [p.nombre for p in productos_externos_sin_ventas[:2]]
            )
            recomendaciones.append({
                'categoria': 'productos_inactivos',
                'titulo': '📉 Productos Sin Movimiento',
                'mensaje': f'Tienes {total_sin_ventas} productos que no han vendido en {dias_historial} días.',
                'accion': 'Considera promociones especiales o descuentos para reactivarlos.',
                'productos': nombres_sin_movimiento,
                'prioridad': 'media'
            })
        
                # 4. RECOMENDACIÓN: Días de mayor venta (basado en tendencias)
        ventas_por_dia = db.session.query(
            func.extract('dow', Venta.fecha_hora).label('dia_semana'),
            func.sum(Venta.total).label('total')
        ).filter(
            Venta.panaderia_id == panaderia_id,
            Venta.estado == 'COMPLETADA',       # ✅ excluye anuladas
            Venta.es_donacion == False,         # ✅ excluye donaciones
            Venta.fecha_hora >= fecha_inicio
        ).group_by(
            func.extract('dow', Venta.fecha_hora)  # ✅ CORREGIDO: Usar EXTRACT en lugar de strftime
        ).order_by(
            func.sum(Venta.total).desc()
        ).all()
        
        if ventas_por_dia:
            dias_semana = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']
            mejores_dias = []
            for dia, total in ventas_por_dia[:3]:
                if total > 0:
                    mejores_dias.append(dias_semana[int(dia)])
            
            if mejores_dias:
                tiene_datos = True
                recomendaciones.append({
                    'categoria': 'mejores_dias',
                    'titulo': '📅 Mejores Días de Ventas',
                    'mensaje': f'Los mejores días para tus ventas son: {", ".join(mejores_dias)}.',
                    'accion': 'Aumenta inventario y personal en estos días clave.',
                    'productos': mejores_dias,
                    'prioridad': 'baja'
                })
        
        # 5. RECOMENDACIÓN: Análisis de tendencia general (INTERNOS + EXTERNOS)
        if total_rentables > 0 or total_sin_ventas > 0:
            tendencia_recomendacion = {
                'categoria': 'tendencia_general',
                'titulo': '📊 Resumen de Análisis',
                'mensaje': 'Basado en el análisis de tus datos, te recomendamos:',
                'accion': 'Mantén el enfoque en productos populares y reactiva productos inactivos.',
                'productos': [],
                'prioridad': 'media'
            }
            
            # ✅ Productos más vendidos (internos + externos)
            if total_rentables > 0:
                nombres_top = (
                    [p.nombre for p, _ in productos_rentables[:2]] +
                    [p.nombre for p, _ in productos_externos_rentables[:2]]
                )
                tendencia_recomendacion['productos'].append(
                    f'✅ Mantén stock de: {", ".join(nombres_top)}'
                )
            
            # ⚠️ Productos sin movimiento (internos + externos)
            if total_sin_ventas > 0:
                nombres_sin_mov = (
                    [p.nombre for p in productos_sin_ventas[:2]] +
                    [p.nombre for p in productos_externos_sin_ventas[:2]]
                )
                tendencia_recomendacion['productos'].append(
                    f'⚠️ Revisa promociones para: {", ".join(nombres_sin_mov)}'
                )
            
            # 🔴 Productos críticos (internos + externos)
            if total_criticos > 0:
                nombres_crit = (
                    [p.nombre for p in productos_criticos[:2]] +
                    [p.nombre for p in productos_externos_criticos[:2]]
                )
                tendencia_recomendacion['productos'].append(
                    f'🔴 Urgente: Reabastece {", ".join(nombres_crit)}'
                )
            
            if len(tendencia_recomendacion['productos']) > 0:
                tiene_datos = True
                recomendaciones.append(tendencia_recomendacion)
        
        # 6. RECOMENDACIÓN: Si no hay datos suficientes
        if not tiene_datos:
            return {
                'disponible': False,
                'mensaje': 'No hay suficientes datos para generar recomendaciones personalizadas.',
                'recomendaciones': [],
                'sugerencia': 'Continúa registrando ventas y productos para recibir recomendaciones.'
            }
        
        return {
            'disponible': True,
            'recomendaciones': recomendaciones,
            'total_recomendaciones': len(recomendaciones),
            'mensaje': f'📊 {len(recomendaciones)} recomendaciones generadas para tu negocio.'
        }
        
    except Exception as e:
        print(f"Error en generar_recomendaciones_personalizadas: {e}")
        return {
            'disponible': False,
            'mensaje': f"Error al generar recomendaciones: {str(e)}",
            'recomendaciones': [],
            'sugerencia': 'Intenta nuevamente más tarde.'
        }
# =============================================
# HELPER PARA FILTRAR POR TENANT
# =============================================

def filtrar_por_tenant(query, panaderia_id):
    """
    Filtra una consulta por panaderia_id si el modelo tiene ese campo
    Args:
        query: Consulta de SQLAlchemy
        panaderia_id: ID del tenant
    Returns:
        Consulta filtrada
    """
    if panaderia_id is None:
        return query
    
    # Verificar si el modelo tiene la columna panaderia_id
    model = query.column_descriptions[0]['entity']
    if hasattr(model, 'panaderia_id'):
        return query.filter(model.panaderia_id == panaderia_id)
    return query
        
# =============================================
# MODELO PARA GESTIÓN DE TENANTS (SAAS)
# =============================================

class Tenant(db.Model):
    __tablename__ = 'tenants'
    __table_args__ = {'schema': 'public'}
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    subdominio = db.Column(db.String(50), nullable=False, unique=True)
    base_datos = db.Column(db.String(100), nullable=False)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    activo = db.Column(db.Boolean, default=True)
    plan = db.Column(db.String(20), default='basico')
    fecha_vencimiento = db.Column(db.DateTime, nullable=True)
    fecha_expiracion = db.Column(db.DateTime, nullable=True)  # ✅ CAMBIADO A DateTime
    
    
    
    def __repr__(self):
        return f'<Tenant {self.nombre}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'nombre': self.nombre,
            'subdominio': self.subdominio,
            'base_datos': self.base_datos,
            'fecha_creacion': self.fecha_creacion.strftime('%Y-%m-%d %H:%M:%S') if self.fecha_creacion else None,
            'activo': self.activo,
            'plan': self.plan,
            'fecha_vencimiento': self.fecha_vencimiento.strftime('%Y-%m-%d %H:%M:%S') if self.fecha_vencimiento else None,
            'fecha_expiracion': self.fecha_expiracion.strftime('%Y-%m-%d %H:%M:%S') if self.fecha_expiracion else None
            # ✅ ELIMINADO: 'configuracion_id': self.configuracion_id
        }
        
    def dias_para_expiracion(self):
        """Calcular días restantes para expiración"""
        if not self.fecha_expiracion:
            return None
        from datetime import datetime
        dias = (self.fecha_expiracion - datetime.now()).days
        return dias if dias > 0 else 0
    
    
    
# =============================================
# ✅ REGISTRAR TODOS LOS MODELOS EN EL METADATA
# =============================================
# Esto asegura que SQLAlchemy conozca todos los modelos
__all__ = [
    'ConfiguracionPanaderia',
    'Tenant',
    'Usuario',
    'Panaderia',
    # ... todos los demás modelos
]
# =============================================
# FIN DE MODELS.PY
# ============================================= 