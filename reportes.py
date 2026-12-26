# reportes.py - VERSIÓN 100% MULTI-TENANT
import os
from datetime import datetime, timedelta
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch
from models import db, RegistroDiario, PagoIndividual, SaldoBanco, Venta, Producto, Proveedor, DepositoBancario, ConfiguracionPanaderia
from sqlalchemy import func, extract, text

# Importación para multi-tenant
from flask_login import current_user

# 🌐 DT-37: i18n — alias estándar `_` para traducciones
from flask_babel import gettext as _

# Agrega al inicio del archivo, después de las otras importaciones
try:
    from models import db
except ImportError:
    # Para compatibilidad si no está disponible
    db = None


def costo_unitario_donado(detalle):
    """Costo de una unidad regalada (donación / consumo interno). Misma regla en
    el Estado de Resultados y en el comprobante de consumo interno: costo de la
    receta; si no se conoce, 30% del precio de venta; reventa: precio de compra."""
    if detalle.producto:
        return detalle.producto.costo_real or (detalle.producto.precio_venta or 0) * 0.3
    if detalle.producto_externo:
        return detalle.producto_externo.precio_compra or 0
    return 0


class GeneradorReportes:
    def __init__(self, panaderia_id=None):
        self.styles = getSampleStyleSheet()
        self.panaderia_id = panaderia_id
        self.nombre_empresa = self._obtener_nombre_empresa()
        
        self.estilo_titulo = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            textColor=colors.HexColor('#2c3e50'),
            alignment=1  # Centrado
        )
        self.estilo_subtitulo = ParagraphStyle(
            'CustomSubtitle',
            parent=self.styles['Heading2'],
            fontSize=12,
            spaceAfter=12,
            textColor=colors.HexColor('#34495e')
        )
    
    def _obtener_nombre_empresa(self):
        """Obtiene el nombre de la empresa desde la configuración del tenant"""
        try:
            from models import ConfiguracionPanaderia
            from flask_login import current_user
            
            # ✅ DT-12 fix: verificar current_user de forma segura antes de acceder.
            # Flask-Login puede devolver None cuando no hay contexto de request
            # (ej. al instanciar GeneradorReportes fuera de una petición HTTP).
            panaderia_id = self.panaderia_id
            if not panaderia_id and current_user is not None and hasattr(current_user, 'is_authenticated') and current_user.is_authenticated:
                panaderia_id = current_user.panaderia_id
            
            if panaderia_id:
                # ✅ DT-1 fix: eliminar el filtro redundante por tenant_id.
                # La columna tenant_id es residuo histórico y está NULL en
                # varios tenants (tenant_1, tenant_26), lo que hacía que la
                # primera query SIEMPRE fallara y cayera al fallback.
                # Ahora se hace un solo filtro por panaderia_id (siempre seteado).
                config = ConfiguracionPanaderia.query.filter_by(
                    panaderia_id=panaderia_id
                ).first()
                if config and config.nombre_panaderia:
                    return config.nombre_panaderia.upper()
        except Exception as e:
            print(f"⚠️ Error obteniendo nombre de empresa: {e}")
        
        return "PANADERIA - POS"  # Fallback
    
    # =========================================================================
    # DATOS DEL PERÍODO — una sola fuente para Estado de Resultados y Tesorería
    # =========================================================================
    # Regla contable: cada hecho se cuenta UNA vez en cada reporte.
    #  - Estado de Resultados (¿gané o perdí?): las compras van a la bodega,
    #    no son gasto; se cuentan cuando se vende (costo de lo vendido).
    #  - Tesorería (¿cuánta plata entró y salió?): las compras sí son salida
    #    de plata; las bajas y donaciones no, porque no sacan plata de la caja.
    #  - Los pagos a proveedores de mercancía (MATERIAS_PRIMAS, o 'insumos'
    #    en datos antiguos) se muestran, pero no se suman en ninguno de los
    #    dos: esa compra ya está contada en la bodega.

    CATEGORIAS_PROVEEDOR = {'MATERIAS_PRIMAS', 'INSUMOS'}

    CATEGORIAS_PAGO = {
        'MATERIAS_PRIMAS': 'Proveedores - Materias Primas',
        'SERVICIOS_PUBLICOS': 'Servicios Públicos',
        'NOMINA': 'Nómina y Salarios',
        'ALQUILER': 'Alquiler del Local',
        'SERVICIOS_EXTERNOS': 'Servicios Externos',
        'MANTENIMIENTO': 'Mantenimiento y Reparaciones',
        'IMPUESTOS': 'Impuestos y Tributos',
        'GASTOS_ADMINISTRATIVOS': 'Gastos Administrativos',
        'INVERSIONES': 'Inversiones y Mejoras',
        'OTROS': 'Otros Gastos',
    }

    def _nombre_categoria(self, categoria):
        if not categoria:
            return _('Sin categoría')
        return _(self.CATEGORIAS_PAGO.get(categoria, categoria.replace('_', ' ').capitalize()))

    def _m(self, valor):
        """Monto con el formato de moneda del tenant ($12.779.200)."""
        try:
            from flask import current_app
            texto = current_app.jinja_env.filters['currency'](abs(valor or 0))
        except Exception:
            texto = '$' + f"{abs(valor or 0):,.0f}".replace(',', '.')
        return ('-' + texto) if (valor or 0) < 0 else texto

    def _costo_unitario_detalle(self, detalle):
        """Costo de una unidad vendida: receta (o costo guardado) del producto,
        o precio de compra si es de reventa. 0 si no se conoce."""
        if detalle.producto:
            return detalle.producto.costo_real or 0
        if detalle.producto_externo:
            return detalle.producto_externo.precio_compra or 0
        return 0

    def _datos_contables_periodo(self, panaderia_id, fecha_inicio, fecha_fin):
        """Reúne en un solo lugar todo lo que necesitan ambos reportes."""
        from models import BajaInventario, HistorialCompra, CompraExterna

        ini = datetime.combine(fecha_inicio, datetime.min.time())
        fin = datetime.combine(fecha_fin, datetime.max.time())

        ventas = Venta.query.filter(
            Venta.panaderia_id == panaderia_id,
            Venta.fecha_hora >= ini,
            Venta.fecha_hora <= fin,
            Venta.estado == 'COMPLETADA'
        ).all()
        ventas_normales = [v for v in ventas if not v.es_donacion]
        donaciones = [v for v in ventas if v.es_donacion]

        total_ventas = sum(v.total or 0 for v in ventas_normales)

        # Costo de lo vendido (con el costo actual de cada producto)
        costo_vendido = 0
        vendido_sin_costo = {}
        for v in ventas_normales:
            for d in v.detalles:
                costo = self._costo_unitario_detalle(d)
                costo_vendido += costo * (d.cantidad or 0)
                if not costo:
                    nombre = (d.producto.nombre if d.producto else
                              d.producto_externo.nombre if d.producto_externo else _('Producto sin identificar'))
                    vendido_sin_costo[nombre] = vendido_sin_costo.get(nombre, 0) + (d.subtotal or 0)

        # Costo de lo regalado (misma regla que ya usaba Tesorería)
        consumo_por_producto = {}
        costo_donaciones = 0
        unidades_donadas = 0
        for v in donaciones:
            for d in v.detalles:
                if d.producto:
                    nombre = d.producto.nombre
                elif d.producto_externo:
                    nombre = d.producto_externo.nombre
                else:
                    nombre = _('Producto sin identificar')
                costo_unit = costo_unitario_donado(d)
                info = consumo_por_producto.setdefault(nombre, {'cantidad': 0, 'costo_unitario': costo_unit, 'costo_total': 0})
                info['cantidad'] += d.cantidad
                info['costo_total'] += costo_unit * d.cantidad
                costo_donaciones += costo_unit * d.cantidad
                unidades_donadas += d.cantidad

        # Pagos registrados (Gestión Financiera)
        pagos = PagoIndividual.query.filter(
            PagoIndividual.panaderia_id == panaderia_id,
            PagoIndividual.fecha_pago >= fecha_inicio,
            PagoIndividual.fecha_pago <= fecha_fin
        ).all()
        gastos_negocio = {}
        pagos_proveedores = 0
        for p in pagos:
            if (p.categoria or '').strip().upper() in self.CATEGORIAS_PROVEEDOR:
                pagos_proveedores += p.monto or 0
            else:
                nombre = self._nombre_categoria(p.categoria)
                gastos_negocio[nombre] = gastos_negocio.get(nombre, 0) + (p.monto or 0)

        # Bajas de inventario
        bajas = db.session.query(func.sum(BajaInventario.costo_total)).filter(
            BajaInventario.panaderia_id == panaderia_id,
            func.date(BajaInventario.fecha_baja) >= fecha_inicio,
            func.date(BajaInventario.fecha_baja) <= fecha_fin
        ).scalar() or 0

        # Compras (entran a la bodega)
        compras_ingredientes = db.session.query(func.sum(HistorialCompra.precio_total)).filter(
            HistorialCompra.panaderia_id == panaderia_id,
            HistorialCompra.fecha_compra >= ini,
            HistorialCompra.fecha_compra <= fin
        ).scalar() or 0
        compras_reventa = db.session.query(func.sum(CompraExterna.total)).filter(
            CompraExterna.panaderia_id == panaderia_id,
            CompraExterna.fecha_compra >= ini,
            CompraExterna.fecha_compra <= fin
        ).scalar() or 0

        return {
            'ventas_normales': ventas_normales,
            'total_ventas': total_ventas,
            'recibos': len(ventas_normales),
            'costo_vendido': costo_vendido,
            'vendido_sin_costo': vendido_sin_costo,
            'consumo_por_producto': consumo_por_producto,
            'costo_donaciones': costo_donaciones,
            'unidades_donadas': unidades_donadas,
            'gastos_negocio': gastos_negocio,
            'total_gastos_negocio': sum(gastos_negocio.values()),
            'pagos_proveedores': pagos_proveedores,
            'bajas': float(bajas),
            'compras_ingredientes': float(compras_ingredientes),
            'compras_reventa': float(compras_reventa),
        }

    # =========================================================================
    # ENCABEZADO FISCAL Y PIE FORMAL — compartidos por los reportes contables
    # =========================================================================

    def _datos_fiscales(self, panaderia_id):
        """Razón social, NIT y contacto del tenant.
        Fuente principal: ConfiguracionSistema; respaldo: ConfiguracionPanaderia."""
        from models import ConfiguracionSistema
        config_sis = ConfiguracionSistema.query.filter_by(panaderia_id=panaderia_id).first()
        if config_sis and config_sis.nombre_empresa:
            return {
                'nombre': config_sis.nombre_empresa,
                'nit': config_sis.nit_empresa or '',
                'direccion': config_sis.direccion_empresa or '',
                'ciudad': config_sis.ciudad_empresa or '',
                'telefono': config_sis.telefono_empresa or '',
                'regimen': config_sis.regimen_empresa or '',
            }
        config_pan = ConfiguracionPanaderia.query.filter_by(panaderia_id=panaderia_id).first()
        if config_pan:
            return {
                'nombre': config_pan.nombre_panaderia or 'Panaderia',
                'nit': config_pan.nit or '',
                'direccion': config_pan.direccion or '',
                'ciudad': '',
                'telefono': config_pan.telefono_contacto or '',
                'regimen': '',
            }
        return {'nombre': 'Panaderia', 'nit': '', 'direccion': '', 'ciudad': '', 'telefono': '', 'regimen': ''}

    def _emitir_documento(self, panaderia_id, tipo, fecha_inicio, fecha_fin):
        """Toma el siguiente consecutivo real (TIPO-AÑO-000001) y deja el registro
        del documento SIN confirmar: _construir() lo confirma solo si el PDF se
        genera bien; si algo falla se deshace y el número no se gasta."""
        import zlib
        from models import DocumentoEmitido
        try:
            from flask_login import current_user as _usuario
            usuario_id = _usuario.id if getattr(_usuario, 'is_authenticated', False) else None
        except Exception:
            usuario_id = None
        anio = datetime.now().year
        # Un número a la vez por panadería y tipo (se libera en commit/rollback)
        db.session.execute(text("SELECT pg_advisory_xact_lock(:a, :b)"),
                           {'a': int(panaderia_id), 'b': zlib.crc32(tipo.encode()) % 2147483647})
        ultimo = db.session.query(func.max(DocumentoEmitido.numero)).filter(
            DocumentoEmitido.panaderia_id == panaderia_id,
            DocumentoEmitido.tipo == tipo,
            DocumentoEmitido.anio == anio
        ).scalar() or 0
        registro = DocumentoEmitido(panaderia_id=panaderia_id, tipo=tipo, anio=anio, numero=ultimo + 1,
                                    usuario_id=usuario_id, fecha_inicio=fecha_inicio, fecha_fin=fecha_fin)
        db.session.add(registro)
        db.session.flush()
        return registro.consecutivo

    def _construir(self, doc, elementos):
        """Arma el PDF y, si sale bien, confirma el registro del documento emitido."""
        try:
            doc.build(elementos)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

    def _encabezado_fiscal(self, panaderia_id, titulo, fecha_inicio, fecha_fin, prefijo, linea_fecha=None):
        """Encabezado formal: razón social, NIT, dirección, título, período, consecutivo y emisión."""
        f = self._datos_fiscales(panaderia_id)
        ahora = datetime.now()
        e_negrita = ParagraphStyle('EncNegrita', parent=self.styles['Normal'], fontSize=13,
                                   alignment=1, spaceAfter=4, fontName='Helvetica-Bold')
        e_normal = ParagraphStyle('EncNormal', parent=self.styles['Normal'], fontSize=10,
                                  alignment=1, spaceAfter=2)
        e_meta = ParagraphStyle('EncMeta', parent=self.styles['Normal'], fontSize=9, alignment=1,
                                spaceAfter=2, textColor=colors.HexColor('#555555'))
        e_titulo = ParagraphStyle('EncTitulo', parent=self.styles['Heading1'], fontSize=16,
                                  alignment=1, spaceAfter=8)
        e_periodo = ParagraphStyle('EncPeriodo', parent=self.styles['Normal'], fontSize=10, alignment=1)

        out = [Paragraph(f['nombre'], e_negrita)]
        # Sin NIT registrado en Facturación no se muestra la línea (antes salía "NIT: N/A")
        partes = []
        if f['nit']:
            partes.append(f"NIT: {f['nit']}")
        if f['regimen']:
            partes.append(f"{_('Régimen')}: {f['regimen']}")
        if partes:
            out.append(Paragraph(' | '.join(partes), e_normal))
        if f['direccion']:
            out.append(Paragraph(f['direccion'] + (f", {f['ciudad']}" if f['ciudad'] else ''), e_normal))
        if f['telefono']:
            out.append(Paragraph(f"{_('Teléfono')}: {f['telefono']}", e_normal))
        out.append(Spacer(1, 10))
        out.append(Paragraph("_" * 70, e_meta))
        out.append(Spacer(1, 15))
        out.append(Paragraph(titulo, e_titulo))
        if linea_fecha is None:
            linea_fecha = _("Período: %(ini)s a %(fin)s") % {
                'ini': fecha_inicio.strftime('%d/%m/%Y'), 'fin': fecha_fin.strftime('%d/%m/%Y')}
        out.append(Paragraph(linea_fecha, e_periodo))
        consecutivo = self._emitir_documento(panaderia_id, prefijo, fecha_inicio, fecha_fin)
        out.append(Paragraph(_("Consecutivo: %(val)s") % {'val': consecutivo}, e_meta))
        out.append(Paragraph(_("Emitido: %(fecha)s") % {'fecha': ahora.strftime('%d/%m/%Y %H:%M')}, e_meta))
        out.append(Spacer(1, 20))
        return out

    def _pie_formal(self):
        """Firmas del representante legal y del contador, y aclaración del alcance."""
        p_firma = ParagraphStyle('PieFirma', parent=self.styles['Normal'], fontSize=9,
                                 alignment=1, textColor=colors.HexColor('#333333'))
        p_aclara = ParagraphStyle('PieAclara', parent=self.styles['Normal'], fontSize=7.5,
                                  alignment=1, textColor=colors.HexColor('#777777'))
        linea = "_" * 34
        firmas = Table([
            [Paragraph(linea, p_firma), Paragraph(linea, p_firma)],
            [Paragraph(_("Representante legal"), p_firma), Paragraph(_("Contador público"), p_firma)],
            [Paragraph(_("C.C."), p_firma), Paragraph(_("T.P. ____________"), p_firma)],
        ], colWidths=[3.1*inch, 3.1*inch])
        firmas.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                    ('TOPPADDING', (0, 0), (-1, -1), 1),
                                    ('BOTTOMPADDING', (0, 0), (-1, -1), 1)]))
        return [
            Spacer(1, 40),
            firmas,
            Spacer(1, 18),
            Paragraph(_("Informe de gestión generado por el sistema a partir de los registros de la panadería. "
                        "No sustituye los estados financieros certificados."), p_aclara),
        ]

    def _neg(self, valor):
        """Valor restado, en formato contable: ($300.158)."""
        return '(' + self._m(abs(valor or 0)) + ')'

    def generar_reporte_estado_resultados(self, panaderia_id, fecha_inicio, fecha_fin):
        """Estado de Resultados (Pérdidas y Ganancias) del período - CON FILTRO MULTI-TENANT"""
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.8*inch, bottomMargin=0.8*inch)
        elements = self._encabezado_fiscal(panaderia_id, _("ESTADO DE RESULTADOS"), fecha_inicio, fecha_fin, 'ER')
        m, neg = self._m, self._neg

        datos = self._datos_contables_periodo(panaderia_id, fecha_inicio, fecha_fin)
        ventas = datos['total_ventas']
        costo_ventas = datos['costo_vendido']
        utilidad_bruta = ventas - costo_ventas
        gastos_op = datos['total_gastos_negocio']
        utilidad_operacional = utilidad_bruta - gastos_op
        otros_gastos = datos['bajas'] + datos['costo_donaciones']
        resultado = utilidad_operacional - otros_gastos

        estilo_nota = ParagraphStyle('NotaER', parent=self.styles['Normal'], fontSize=8,
                                     textColor=colors.HexColor('#444444'), spaceAfter=3)

        if not any([ventas, gastos_op, otros_gastos, datos['pagos_proveedores']]):
            elements.append(Paragraph(_('SIN MOVIMIENTOS EN EL PERÍODO'), self.estilo_subtitulo))
            elements.append(Paragraph(_("No se encontraron ventas, gastos ni pérdidas registradas en las fechas seleccionadas."), self.styles['Normal']))
            elements += self._pie_formal()
            self._construir(doc, elements)
            buffer.seek(0)
            return buffer

        def monto_resultado(v):
            return m(v) if v >= 0 else neg(v)

        filas = []        # (texto, monto, tipo)  tipo: 'titulo' | 'linea' | 'subtotal' | 'total'
        filas.append((_('INGRESOS OPERACIONALES'), '', 'titulo'))
        filas.append(('   ' + _('Ventas netas'), m(ventas), 'linea'))
        filas.append((_('Menos: COSTO DE VENTAS'), '', 'titulo'))
        filas.append(('   ' + _('Costo de los productos vendidos'), neg(costo_ventas), 'linea'))
        filas.append((_('UTILIDAD BRUTA'), monto_resultado(utilidad_bruta), 'subtotal'))
        filas.append((_('Menos: GASTOS OPERACIONALES'), '', 'titulo'))
        if datos['gastos_negocio']:
            for nombre, monto in sorted(datos['gastos_negocio'].items(), key=lambda x: x[1], reverse=True):
                filas.append(('   ' + nombre, neg(monto), 'linea'))
        else:
            filas.append(('   ' + _('Sin gastos operacionales registrados'), m(0), 'linea'))
        filas.append((_('UTILIDAD OPERACIONAL') if utilidad_operacional >= 0 else _('PÉRDIDA OPERACIONAL'),
                      monto_resultado(utilidad_operacional), 'subtotal'))
        filas.append((_('Menos: OTROS GASTOS'), '', 'titulo'))
        filas.append(('   ' + _('Pérdida por baja de inventario'), neg(datos['bajas']), 'linea'))
        filas.append(('   ' + _('Costo de donaciones y consumo interno'), neg(datos['costo_donaciones']), 'linea'))
        filas.append((_('UTILIDAD ANTES DE IMPUESTOS') if resultado >= 0 else _('PÉRDIDA ANTES DE IMPUESTOS'),
                      monto_resultado(resultado), 'total'))

        tabla = Table([[f[0], f[1]] for f in filas], colWidths=[4.3*inch, 1.9*inch])
        estilo = [
            ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LINEBELOW', (0, -1), (-1, -1), 1, colors.HexColor('#2c3e50')),
        ]
        color_total = colors.HexColor('#1e7e44') if resultado >= 0 else colors.HexColor('#a93226')
        for i, f in enumerate(filas):
            if f[2] == 'titulo':
                estilo += [('FONTNAME', (0, i), (-1, i), 'Helvetica-Bold'),
                           ('TEXTCOLOR', (0, i), (-1, i), colors.HexColor('#34495e')),
                           ('TOPPADDING', (0, i), (-1, i), 8)]
            elif f[2] == 'subtotal':
                estilo += [('FONTNAME', (0, i), (-1, i), 'Helvetica-Bold'),
                           ('BACKGROUND', (0, i), (-1, i), colors.HexColor('#ecf0f1')),
                           ('LINEABOVE', (0, i), (-1, i), 0.5, colors.grey)]
            elif f[2] == 'total':
                estilo += [('FONTNAME', (0, i), (-1, i), 'Helvetica-Bold'),
                           ('FONTSIZE', (0, i), (-1, i), 11),
                           ('BACKGROUND', (0, i), (-1, i), color_total),
                           ('TEXTCOLOR', (0, i), (-1, i), colors.white),
                           ('TOPPADDING', (0, i), (-1, i), 7),
                           ('BOTTOMPADDING', (0, i), (-1, i), 7)]
        tabla.setStyle(TableStyle(estilo))
        elements.append(tabla)
        elements.append(Spacer(1, 18))

        # Indicadores
        elements.append(Paragraph(_("INDICADORES"), self.estilo_subtitulo))
        dias = (fecha_fin - fecha_inicio).days + 1

        def pct(v):
            return (f"{(v / ventas * 100):.1f}%".replace('.', ',')) if ventas else 'N/A'
        indicadores = [
            [_('Margen bruto'), pct(utilidad_bruta)],
            [_('Margen operacional'), pct(utilidad_operacional)],
            [_('Margen antes de impuestos'), pct(resultado)],
            [_('Número de transacciones de venta'), f"{datos['recibos']:,}".replace(',', '.')],
            [_('Venta promedio diaria (%(d)s días)') % {'d': dias}, m(ventas / dias)],
        ]
        t_ind = Table(indicadores, colWidths=[4.3*inch, 1.9*inch])
        t_ind.setStyle(TableStyle([('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                                   ('FONTSIZE', (0, 0), (-1, -1), 9.5),
                                   ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.HexColor('#dddddd'))]))
        elements.append(t_ind)

        # Notas
        elements.append(Spacer(1, 16))
        elements.append(Paragraph(_("NOTAS AL ESTADO DE RESULTADOS"), self.estilo_subtitulo))
        notas = [
            _('Las compras de materias primas y de mercancía se registran como inventario y se reconocen en el costo de ventas cuando el producto se vende.'),
            _('El costo de ventas se calcula con el costo estándar vigente de cada receta o producto.'),
        ]
        if datos['pagos_proveedores'] > 0:
            notas.append(_('Pagos a proveedores de materias primas por %(x)s: no se registran como gasto, para evitar doble registro con el costo de ventas.') % {'x': m(datos['pagos_proveedores'])})
        if datos['vendido_sin_costo']:
            nombres = ', '.join(sorted(datos['vendido_sin_costo'].keys())[:5])
            notas.append(_('Productos sin costo registrado, incluidos con costo cero: %(n)s.') % {'n': nombres})
        notas.append(_('Las ventas excluyen las anuladas; las donaciones no se reconocen como ingreso.'))
        notas.append(_('Para el movimiento de efectivo del período, ver el Reporte de Tesorería.'))
        for i, nota in enumerate(notas, 1):
            elements.append(Paragraph(f'{i}. ' + nota, estilo_nota))

        elements += self._pie_formal()
        self._construir(doc, elements)
        buffer.seek(0)
        return buffer

    #=======================================libro contable=================================================
    #==========================================Conciliacion Bancaria=========================================================
    def generar_reporte_conciliacion_bancaria(self, fecha_corte, saldo_extracto):
        """Conciliación bancaria a una fecha de corte - CON FILTRO MULTI-TENANT.

        Cómo se forma el saldo según libros (ver mover_saldo_banco en app.py):
        - Transferencias: suman al guardar el cierre de caja.
        - Consignaciones de efectivo: suman cuando se confirman (CONCILIADO).
        - Pagos: restan al registrarse.
        Por eso las consignaciones REGISTRADO (no transferencias) son partida
        conciliatoria, y las transferencias REGISTRADO no (ya están en el saldo).
        """
        try:
            panaderia_id = current_user.panaderia_id
            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.8*inch, bottomMargin=0.8*inch)
            m = self._m
            corte_txt = fecha_corte.strftime('%d/%m/%Y')
            elements = self._encabezado_fiscal(
                panaderia_id, _("CONCILIACIÓN BANCARIA"), fecha_corte, fecha_corte, 'CB',
                linea_fecha=_("Fecha de corte: %(fecha)s") % {'fecha': corte_txt})
            hasta = datetime.combine(fecha_corte + timedelta(days=1), datetime.min.time())

            # Saldo según libros al cierre del día de corte
            saldo_obj = SaldoBanco.query.filter(
                SaldoBanco.panaderia_id == panaderia_id,
                SaldoBanco.fecha_actualizacion < hasta
            ).order_by(SaldoBanco.fecha_actualizacion.desc()).first()
            saldo_libros = (saldo_obj.saldo_actual or 0) if saldo_obj else 0

            # Consignaciones registradas y aún no confirmadas
            registrados = DepositoBancario.query.filter(
                DepositoBancario.panaderia_id == panaderia_id,
                DepositoBancario.estado == 'REGISTRADO',
                DepositoBancario.fecha_deposito < hasta
            ).order_by(DepositoBancario.fecha_deposito).all()
            pendientes, transferencias = [], []
            for d in registrados:
                es_transferencia = (d.metodo_deposito or '').strip().lower() == 'transferencia'
                (transferencias if es_transferencia else pendientes).append(d)

            def fecha_de(d):
                f = d.fecha_deposito
                return f.date() if isinstance(f, datetime) else f

            total_pendientes = sum(d.monto or 0 for d in pendientes)
            saldo_libros_ajustado = saldo_libros + total_pendientes
            cheques_pendientes = self._obtener_cheques_pendientes(fecha_corte)
            total_cheques = sum(c['monto'] for c in cheques_pendientes)
            saldo_extracto_ajustado = saldo_extracto - total_cheques
            diferencia = saldo_extracto_ajustado - saldo_libros_ajustado
            conciliada = abs(diferencia) <= 1

            def monto_signo(v):
                return m(v) if v >= 0 else self._neg(v)

            # 1. Conciliación
            elements.append(Paragraph(_("CONCILIACIÓN"), self.estilo_subtitulo))
            filas = [
                [_('Saldo según libros al %(f)s') % {'f': corte_txt}, monto_signo(saldo_libros)],
                [_('Más: consignaciones registradas pendientes de confirmar'), m(total_pendientes)],
                [_('SALDO EN LIBROS AJUSTADO'), monto_signo(saldo_libros_ajustado)],
                [_('Saldo según extracto bancario al %(f)s') % {'f': corte_txt}, monto_signo(saldo_extracto)],
            ]
            if cheques_pendientes:
                filas.append([_('Menos: cheques girados pendientes de cobro'), self._neg(total_cheques)])
            filas.append([_('SALDO SEGÚN EXTRACTO AJUSTADO'), monto_signo(saldo_extracto_ajustado)])
            filas.append([_('DIFERENCIA'), monto_signo(diferencia)])
            tabla = Table(filas, colWidths=[4.3*inch, 1.9*inch])
            fila_libros = 2
            fila_extracto = len(filas) - 2
            tabla.setStyle(TableStyle([
                ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('FONTNAME', (0, fila_libros), (-1, fila_libros), 'Helvetica-Bold'),
                ('BACKGROUND', (0, fila_libros), (-1, fila_libros), colors.HexColor('#ecf0f1')),
                ('FONTNAME', (0, fila_extracto), (-1, fila_extracto), 'Helvetica-Bold'),
                ('BACKGROUND', (0, fila_extracto), (-1, fila_extracto), colors.HexColor('#ecf0f1')),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#1e7e44') if conciliada else colors.HexColor('#a93226')),
                ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
                ('LINEBELOW', (0, 0), (-1, -2), 0.25, colors.HexColor('#dddddd')),
            ]))
            elements.append(tabla)
            elements.append(Spacer(1, 8))
            estado = _('CONCILIADA') if conciliada else _('CON DIFERENCIA POR CONCILIAR')
            elements.append(Paragraph('<b>' + _('Estado:') + '</b> ' + estado, self.styles['Normal']))
            elements.append(Spacer(1, 18))

            # 2. Detalle de consignaciones pendientes
            dias_transito = 5
            if pendientes:
                elements.append(Paragraph(_("CONSIGNACIONES REGISTRADAS PENDIENTES DE CONFIRMAR"), self.estilo_subtitulo))
                estilo_celda = ParagraphStyle('CeldaCB', parent=self.styles['Normal'], fontSize=8, leading=9)
                data = [[_('Fecha'), _('Medio / descripción'), _('Referencia'), _('Días'), _('Monto'), _('Situación')]]
                for d in pendientes:
                    f = fecha_de(d)
                    dias = (fecha_corte - f).days
                    descripcion = d.descripcion or (d.metodo_deposito or _('Consignación')).capitalize()
                    data.append([
                        f.strftime('%d/%m/%Y'),
                        Paragraph(descripcion, estilo_celda),
                        d.referencia or f'DEP#{d.id}',
                        str(dias),
                        m(d.monto),
                        _('En tránsito') if dias <= dias_transito else _('Verificar en extracto'),
                    ])
                data.append([_('TOTAL'), '', '', '', m(total_pendientes), ''])
                t = Table(data, colWidths=[0.8*inch, 1.9*inch, 1.0*inch, 0.5*inch, 1.0*inch, 1.2*inch], repeatRows=1)
                t.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, -1), 8),
                    ('ALIGN', (3, 0), (4, -1), 'RIGHT'),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                    ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                    ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
                ]))
                elements.append(t)
                elements.append(Spacer(1, 15))

            # 3. Cheques pendientes (cuando exista el módulo de cheques)
            if cheques_pendientes:
                elements.append(Paragraph(_("CHEQUES GIRADOS PENDIENTES DE COBRO"), self.estilo_subtitulo))
                data = [[_('Fecha'), _('Beneficiario'), _('N° Cheque'), _('Monto')]]
                for c in cheques_pendientes:
                    data.append([c['fecha'].strftime('%d/%m/%Y'), c['beneficiario'], c['numero_cheque'], m(c['monto'])])
                data.append([_('TOTAL'), '', '', m(total_cheques)])
                t = Table(data, colWidths=[1*inch, 2.4*inch, 1.4*inch, 1.4*inch])
                t.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                    ('FONTSIZE', (0, 0), (-1, -1), 8),
                    ('ALIGN', (3, 0), (3, -1), 'RIGHT'),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                    ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ]))
                elements.append(t)
                elements.append(Spacer(1, 15))

            # 4. Notas
            estilo_nota = ParagraphStyle('NotaCB', parent=self.styles['Normal'], fontSize=8,
                                         textColor=colors.HexColor('#444444'), spaceAfter=3)
            elements.append(Paragraph(_("NOTAS A LA CONCILIACIÓN"), self.estilo_subtitulo))
            notas = [
                _('El saldo según libros incluye las transferencias de los cierres de caja, las consignaciones de efectivo confirmadas y los pagos registrados.'),
                _('Las consignaciones de efectivo se incorporan al saldo según libros cuando se confirman en Gestión Financiera; mientras tanto se presentan como partida conciliatoria.'),
                _('Consignaciones con más de %(d)s días: verificar si ya aparecen en el extracto y, en ese caso, confirmarlas en Gestión Financiera.') % {'d': dias_transito},
            ]
            if transferencias:
                notas.append(_('Transferencias registradas como depósito (%(n)s, por %(x)s): ya están incluidas en el saldo según libros a través del cierre de caja; no constituyen partida conciliatoria.') % {
                    'n': len(transferencias), 'x': m(sum(d.monto or 0 for d in transferencias))})
            if not conciliada:
                notas.append(_('La diferencia puede corresponder a consignaciones aún no abonadas por el banco, comisiones bancarias o GMF (4x1000) no registrados, o errores de registro.'))
            for i, nota in enumerate(notas, 1):
                elements.append(Paragraph(f'{i}. ' + nota, estilo_nota))

            elements += self._pie_formal()
            self._construir(doc, elements)
            buffer.seek(0)
            return buffer

        except Exception as e:
            db.session.rollback()  # no gastar el consecutivo si el reporte falla
            print(f"Error en generar_reporte_conciliacion_bancaria: {str(e)}")
            # Crear un PDF de error mínimo
            error_buffer = BytesIO()
            doc = SimpleDocTemplate(error_buffer, pagesize=A4)
            elements = [Paragraph(_("Error al generar reporte: %(error)s") % {'error': str(e)}, self.styles['Normal'])]
            doc.build(elements)
            error_buffer.seek(0)
            return error_buffer

    def _obtener_cheques_pendientes(self, fecha_corte):
        """Obtiene cheques pendientes de cobro"""
        # Por ahora retornar lista vacía - puedes expandir esto cuando implementes módulo de cheques
        return []

    def _obtener_otros_ajustes(self, fecha_corte):
        """Obtiene otros ajustes para conciliación"""
        # Por ahora retornar lista vacía - puedes expandir esto
        return []
    
    
        # ========================================== FUNCIONES PARA DEPÓSITOS BANCARIOS ===========================================

    def registrar_deposito_automatico(self, fecha, monto_efectivo, descripcion=None):
        """Registra automáticamente un depósito bancario basado en cierre de caja - MULTI-TENANT"""
        try:
            # Verificar si ya existe un depósito para esta fecha
            deposito_existente = DepositoBancario.query.filter(
                DepositoBancario.fecha_deposito == fecha,
                DepositoBancario.panaderia_id == current_user.panaderia_id,
                DepositoBancario.metodo_deposito == 'efectivo'
            ).first()
            
            if deposito_existente:
                print(f"ℹ️ Depósito para {fecha} ya existe. Actualizando monto...")
                deposito_existente.monto = monto_efectivo
                deposito_existente.descripcion = descripcion or f"Depósito automático de cierre {fecha}"
                deposito_existente.fecha_actualizacion = datetime.utcnow()
                db.session.commit()
                return deposito_existente
            
            # Crear nuevo depósito
            nuevo_deposito = DepositoBancario(
                panaderia_id=current_user.panaderia_id,
                fecha_deposito=fecha,
                monto=monto_efectivo,
                descripcion=descripcion or f"Depósito automático de cierre {fecha}",
                referencia=f"AUTO-{fecha.strftime('%Y%m%d')}",
                cuenta_bancaria="Cuenta Principal",  # Esto se debería configurar
                metodo_deposito='efectivo',
                estado='REGISTRADO'
            )
            
            db.session.add(nuevo_deposito)
            db.session.commit()
            
            print(f"✅ Depósito automático registrado: ${monto_efectivo:,.0f} para {fecha}")
            return nuevo_deposito
            
        except Exception as e:
            print(f"❌ Error al registrar depósito automático: {e}")
            db.session.rollback()
            return None

    def obtener_depositos_por_rango(self, fecha_inicio, fecha_fin):
        """Obtiene todos los depósitos en un rango de fechas - MULTI-TENANT"""
        try:
            depositos = DepositoBancario.query.filter(
                DepositoBancario.fecha_deposito.between(fecha_inicio, fecha_fin),
                DepositoBancario.panaderia_id == current_user.panaderia_id
            ).order_by(DepositoBancario.fecha_deposito.desc()).all()
            
            return depositos
            
        except Exception as e:
            print(f"❌ Error al obtener depósitos por rango: {e}")
            return []

#====================================== Análisis de Gastos por Categoría========================================================
    def generar_reporte_analisis_gastos(self, panaderia_id, fecha_inicio, fecha_fin):
        """Análisis de gastos por categoría - CON FILTRO MULTI-TENANT.
        Usa los mismos gastos del Estado de Resultados (gastos operacionales
        y otros gastos), para que los totales cuadren entre ambos reportes."""
        try:
            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.8*inch, bottomMargin=0.8*inch)
            m = self._m
            elements = self._encabezado_fiscal(panaderia_id, _("ANÁLISIS DE GASTOS POR CATEGORÍA"),
                                               fecha_inicio, fecha_fin, 'AG')
            estilo_nota = ParagraphStyle('NotaAG', parent=self.styles['Normal'], fontSize=8,
                                         textColor=colors.HexColor('#444444'), spaceAfter=3)

            datos = self._datos_contables_periodo(panaderia_id, fecha_inicio, fecha_fin)
            gastos = dict(datos['gastos_negocio'])
            if datos['bajas'] > 0:
                gastos[_('Pérdida por baja de inventario')] = datos['bajas']
            if datos['costo_donaciones'] > 0:
                gastos[_('Costo de donaciones y consumo interno')] = datos['costo_donaciones']

            nota_proveedores = None
            if datos['pagos_proveedores'] > 0:
                nota_proveedores = _('Pagos a proveedores de materias primas por %(x)s: no se incluyen, porque corresponden a compras de inventario que se reconocen en el costo de ventas.') % {'x': m(datos['pagos_proveedores'])}

            if not gastos:
                elements.append(Paragraph(_("No se registraron gastos en el período seleccionado."), self.styles['Normal']))
                if nota_proveedores:
                    elements.append(Spacer(1, 10))
                    elements.append(Paragraph(nota_proveedores, estilo_nota))
                elements += self._pie_formal()
                self._construir(doc, elements)
                buffer.seek(0)
                return buffer

            total_gastos = sum(gastos.values())
            ordenadas = sorted(gastos.items(), key=lambda x: x[1], reverse=True)

            def pct(v, base):
                return f"{(v / base * 100):.1f}%".replace('.', ',') if base else 'N/A'

            # Gráficos
            try:
                import matplotlib.pyplot as plt
                from matplotlib.figure import Figure
                import numpy as np
                from reportlab.platypus import Image

                fig = Figure(figsize=(10, 8))
                ax1 = fig.add_subplot(211)
                if len(ordenadas) > 6:
                    principales = ordenadas[:6]
                    etiquetas = [n for n, _v in principales] + [_('Otros')]
                    valores = [v for _n, v in principales] + [sum(v for _n, v in ordenadas[6:])]
                else:
                    etiquetas = [n for n, _v in ordenadas]
                    valores = [v for _n, v in ordenadas]
                colores = plt.cm.Set3(np.linspace(0, 1, len(etiquetas)))
                _w, _t, autotexts = ax1.pie(
                    valores, labels=etiquetas,
                    autopct=lambda p: f'{p:.1f}%'.replace('.', ','),
                    startangle=90, explode=[0.03] * len(etiquetas), colors=colores)
                ax1.set_title(_('Participación por categoría'), fontsize=14, fontweight='bold', pad=20)
                for a in autotexts:
                    a.set_color('#1a2a3a')
                    a.set_fontweight('bold')
                    a.set_fontsize(9)

                ax2 = fig.add_subplot(212)
                top = ordenadas[:10]
                nombres = [n for n, _v in top]
                montos = [v for _n, v in top]
                y = np.arange(len(nombres))
                barras = ax2.barh(y, montos, color=plt.cm.viridis(np.linspace(0, 1, len(nombres))))
                ax2.set_yticks(y)
                ax2.set_yticklabels(nombres, fontsize=9)
                ax2.invert_yaxis()
                ax2.set_xlabel(_('Monto'), fontweight='bold')
                ax2.set_xlim(0, max(montos) * 1.2)
                ax2.set_title(_('Gastos por categoría'), fontsize=12, fontweight='bold', pad=10)
                ax2.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _p: f'{v:,.0f}'.replace(',', '.')))
                for barra, monto in zip(barras, montos):
                    ax2.text(barra.get_width() + max(montos) * 0.01, barra.get_y() + barra.get_height() / 2,
                             m(monto), ha='left', va='center', fontsize=8, fontweight='bold')
                fig.tight_layout(pad=3.0)

                imagen = BytesIO()
                fig.savefig(imagen, format='png', dpi=150, bbox_inches='tight', facecolor='white', edgecolor='none')
                imagen.seek(0)
                elements.append(Image(imagen, width=6.5*inch, height=5*inch))
                elements.append(Spacer(1, 15))
            except Exception as e:
                print(f"⚠️ Error al generar gráfico: {e}. Continuando sin gráfico.")

            # Detalle
            elements.append(Paragraph(_("DETALLE POR CATEGORÍA"), self.estilo_subtitulo))
            data = [[_('Categoría'), _('Monto'), _('Participación')]]
            for nombre, monto in ordenadas:
                data.append([nombre, m(monto), pct(monto, total_gastos)])
            data.append([_('TOTAL GASTOS'), m(total_gastos), '100%'])
            t = Table(data, colWidths=[3.4*inch, 1.6*inch, 1.2*inch])
            t.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
            ]))
            elements.append(t)
            elements.append(Spacer(1, 18))

            # Indicadores
            elements.append(Paragraph(_("INDICADORES"), self.estilo_subtitulo))
            ventas = datos['total_ventas']
            mayor = ordenadas[0]
            top3 = sum(v for _n, v in ordenadas[:3])
            indicadores = [
                [_('Total de gastos'), m(total_gastos)],
                [_('Ventas netas del período'), m(ventas)],
                [_('Gastos sobre ventas netas'), pct(total_gastos, ventas)],
                [_('Categoría de mayor participación'), f"{mayor[0]} ({pct(mayor[1], total_gastos)})"],
                [_('Participación de las 3 categorías principales'), pct(top3, total_gastos)],
            ]
            ti = Table(indicadores, colWidths=[3.4*inch, 2.8*inch])
            ti.setStyle(TableStyle([('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                                    ('FONTSIZE', (0, 0), (-1, -1), 9.5),
                                    ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.HexColor('#dddddd'))]))
            elements.append(ti)

            # Notas
            elements.append(Spacer(1, 16))
            elements.append(Paragraph(_("NOTAS"), self.estilo_subtitulo))
            notas = [_('Incluye los gastos operacionales y los otros gastos del Estado de Resultados del mismo período; los totales coinciden con ese reporte.')]
            if nota_proveedores:
                notas.append(nota_proveedores)
            for i, nota in enumerate(notas, 1):
                elements.append(Paragraph(f'{i}. ' + nota, estilo_nota))

            elements += self._pie_formal()
            self._construir(doc, elements)
            buffer.seek(0)
            return buffer

        except Exception as e:
            db.session.rollback()  # no gastar el consecutivo si el reporte falla
            print(f"❌ Error en generar_reporte_analisis_gastos: {str(e)}")
            import traceback
            traceback.print_exc()

            error_buffer = BytesIO()
            c = canvas.Canvas(error_buffer, pagesize=A4)
            c.drawString(100, 800, _("ERROR AL GENERAR REPORTE DE GASTOS"))
            c.drawString(100, 780, _("Error: %(error)s") % {'error': str(e)})
            c.showPage()
            c.save()
            error_buffer.seek(0)
            return error_buffer

        # ========================================== NUEVAS FUNCIONES PARA REPORTE UNIFICADO DE TESORERÍA ===========================================

    def _generar_reporte_error(self, mensaje):
        """Genera un PDF de error mínimo"""
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4)
        elements = [Paragraph(_('Error: %(msg)s') % {'msg': mensaje}, self.styles['Normal'])]
        doc.build(elements)
        buffer.seek(0)
        return buffer
    
    def generar_reporte_tesoreria_unificado(self, panaderia_id, fecha_inicio, fecha_fin, nivel_detalle='completo'):
        """Genera el Reporte Unificado de Tesorería - INCLUYE GASTOS Y UTILIDAD NETA"""
        try:
            from models import RegistroDiario, PagoIndividual, DepositoBancario
            from sqlalchemy import func
            from datetime import datetime
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import letter
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import inch
            import io
            
            buffer = io.BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=letter)
            styles = getSampleStyleSheet()
            story = []
            
            # =============================================
            # 1. CARGAR VENTAS DEL PERIODO (base para todo)
            # =============================================
            from models import Venta
            from datetime import datetime as _dt_combined
            from datetime import datetime as _dt_now

            _fecha_inicio_dt = _dt_combined.combine(fecha_inicio, _dt_combined.min.time())
            _fecha_fin_dt = _dt_combined.combine(fecha_fin, _dt_combined.max.time())

            registros_ventas = Venta.query.filter_by(panaderia_id=panaderia_id).filter(
                Venta.fecha_hora >= _fecha_inicio_dt,
                Venta.fecha_hora <= _fecha_fin_dt,
                Venta.estado == 'COMPLETADA'  # 🆕 Excluir anuladas
            ).all()

            # Separar ventas normales de donaciones
            ventas_normales = [v for v in registros_ventas if not v.es_donacion]
            donaciones_ventas = [v for v in registros_ventas if v.es_donacion]
            total_ingresos = sum(v.total or 0 for v in ventas_normales)

            # =============================================
            # 3. DATOS COMPARTIDOS CON EL ESTADO DE RESULTADOS
            # =============================================
            datos = self._datos_contables_periodo(panaderia_id, fecha_inicio, fecha_fin)
            m = self._m
            consumo_por_producto = datos['consumo_por_producto']
            total_costo_consumo = datos['costo_donaciones']
            total_unidades_consumo = datos['unidades_donadas']

            # =============================================
            # 4. AGRUPAR INGRESOS POR DIA
            # =============================================
            ingresos_por_dia = {}
            for v in ventas_normales:
                fecha_dia = v.fecha_hora.date()
                ingresos_por_dia[fecha_dia] = ingresos_por_dia.get(fecha_dia, 0) + (v.total or 0)

            # =============================================
            # 5. ENCABEZADO FISCAL DEL TENANT
            # =============================================
            story += self._encabezado_fiscal(panaderia_id, _("REPORTE UNIFICADO DE TESORERÍA"),
                                             fecha_inicio, fecha_fin, 'TES')
            
            # SALIDAS DE PLATA: compras (una sola vez) + pagos del negocio.
            # Los pagos MATERIAS_PRIMAS no se suman: esa compra ya está contada.
            salidas = []
            if datos['compras_ingredientes'] > 0:
                salidas.append((_('Compras de materias primas'), datos['compras_ingredientes']))
            if datos['compras_reventa'] > 0:
                salidas.append((_('Compras de mercancía para la venta'), datos['compras_reventa']))
            for nombre, monto in sorted(datos['gastos_negocio'].items(), key=lambda x: x[1], reverse=True):
                salidas.append((nombre, monto))
            total_gastos = sum(monto for _n, monto in salidas)

            # Lo que quedó en caja (no es la ganancia: eso lo dice el Estado de Resultados)
            flujo_neto = total_ingresos - total_gastos
            
            # =============================================
            # 1. INGRESOS OPERACIONALES
            # =============================================
            story.append(Paragraph(_("1. INGRESOS OPERACIONALES"), styles['Heading2']))
            story.append(Spacer(1, 10))

            cantidad_ventas = len(ventas_normales)
            datos_ingresos = [
                [_('Concepto'), _('Monto')],
                [_('Ventas netas del período'), m(total_ingresos)],
                [_('Número de transacciones de venta'), f'{cantidad_ventas:,}'.replace(',', '.')],
                [_('TOTAL INGRESOS OPERACIONALES'), m(total_ingresos)]
            ]

            tabla_ingresos = Table(datos_ingresos, colWidths=[250, 150])
            tabla_ingresos.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                ('BACKGROUND', (0, -1), (-1, -1), colors.lightblue),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(tabla_ingresos)
            story.append(Spacer(1, 20))

            # =============================================
            # 2. INGRESOS POR METODO DE PAGO
            # =============================================
            ingresos_por_metodo = {}
            for v in ventas_normales:
                metodo = (v.metodo_pago or 'Sin especificar').capitalize()
                ingresos_por_metodo[metodo] = ingresos_por_metodo.get(metodo, 0) + (v.total or 0)

            if ingresos_por_metodo:
                story.append(Paragraph(_("2. INGRESOS POR MÉTODO DE PAGO"), styles['Heading2']))
                story.append(Spacer(1, 10))

                datos_metodos = [[_('Método'), _('Monto'), _('Porcentaje')]]
                for metodo, monto in sorted(ingresos_por_metodo.items(), key=lambda x: x[1], reverse=True):
                    pct = (monto / total_ingresos * 100) if total_ingresos > 0 else 0
                    datos_metodos.append([metodo, m(monto), f'{pct:.1f}%'.replace('.', ',')])
                datos_metodos.append([_('TOTAL'), m(total_ingresos), '100%'])

                tabla_metodos = Table(datos_metodos, colWidths=[150, 150, 100])
                tabla_metodos.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 10),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                    ('BACKGROUND', (0, -1), (-1, -1), colors.lightblue),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black)
                ]))
                story.append(tabla_metodos)
                story.append(Spacer(1, 20))

            # =============================================
            # 3. CONSUMO INTERNO / DONACIONES
            # =============================================
            story.append(Paragraph(_("3. CONSUMO INTERNO Y DONACIONES"), styles['Heading2']))
            story.append(Spacer(1, 10))

            if consumo_por_producto:
                datos_consumo = [[_('Producto'), _('Cant.'), _('Costo Unit.'), _('Total Costo')]]
                for nombre_prod, info in sorted(consumo_por_producto.items(),
                                                 key=lambda x: x[1]['costo_total'],
                                                 reverse=True):
                    datos_consumo.append([
                        nombre_prod[:30],
                        str(info['cantidad']),
                        m(info['costo_unitario']),
                        m(info['costo_total'])
                    ])
                datos_consumo.append([
                    _('TOTAL COSTO CONSUMO'),
                    str(total_unidades_consumo),
                    '',
                    m(total_costo_consumo)
                ])

                tabla_consumo = Table(datos_consumo, colWidths=[200, 60, 90, 90])
                tabla_consumo.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 9),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                    ('BACKGROUND', (0, -1), (-1, -1), colors.lightyellow),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black)
                ]))
                story.append(tabla_consumo)
            else:
                story.append(Paragraph(_("Sin consumo interno ni donaciones en el período."), styles['Normal']))

            story.append(Spacer(1, 8))

            # Nota aclaratoria (terminologia multi-pais)
            nota_style = ParagraphStyle(
                'NotaStyle',
                parent=styles['Normal'],
                fontSize=8,
                textColor=colors.HexColor('#555555'),
                alignment=0,
                spaceAfter=2
            )
            nota_texto = _(
                "<b>Nota:</b> El consumo interno y las donaciones no generan ingresos ni egresos de efectivo, "
                "por lo que no se incluyen en los egresos. Su costo se reconoce como otros gastos en el Estado de Resultados. "
                "Consultar con su asesor tributario local para el tratamiento fiscal aplicable en su país."
            )
            story.append(Paragraph(nota_texto, nota_style))
            story.append(Spacer(1, 20))

            # =============================================
            # 4. GASTOS DEL PERIODO
            # =============================================
            story.append(Paragraph(_("4. EGRESOS DE EFECTIVO DEL PERÍODO"), styles['Heading2']))
            story.append(Spacer(1, 10))

            datos_gastos = [[_('Concepto'), _('Monto')]]
            for nombre, monto in salidas:
                datos_gastos.append([nombre, m(monto)])
            if not salidas:
                datos_gastos.append([_('Sin egresos registrados'), m(0)])
            datos_gastos.append([_('TOTAL EGRESOS DE EFECTIVO'), m(total_gastos)])

            tabla_gastos = Table(datos_gastos, colWidths=[250, 150])
            tabla_gastos.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                ('BACKGROUND', (0, -1), (-1, -1), colors.lightyellow),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(tabla_gastos)
            story.append(Spacer(1, 6))
            if datos['pagos_proveedores'] > 0:
                story.append(Paragraph(_(
                    "<b>Pagos registrados a proveedores de materias primas:</b> %(x)s. No se incluyen en los egresos "
                    "para evitar doble registro con las compras de inventario."
                ) % {'x': m(datos['pagos_proveedores'])}, nota_style))
            story.append(Spacer(1, 20))

            # =============================================
            # 5. RESUMEN EJECUTIVO
            # =============================================
            story.append(Paragraph(_("5. RESUMEN EJECUTIVO"), styles['Heading2']))
            story.append(Spacer(1, 10))

            _etiqueta_caja = _('Flujo neto de efectivo del período')
            datos_resumen = [
                [_('Concepto'), _('Monto')],
                [_('Total ingresos de efectivo'), m(total_ingresos)],
                [_('Total egresos de efectivo'), m(total_gastos)],
                [_etiqueta_caja, m(flujo_neto) if flujo_neto >= 0 else self._neg(flujo_neto)],
            ]

            tabla_resumen = Table(datos_resumen, colWidths=[200, 200])

            estilo_tabla = [
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
                ('BACKGROUND', (0, 3), (-1, 3), colors.pink if flujo_neto < 0 else colors.lightgreen),
                ('TEXTCOLOR', (0, 3), (-1, 3), colors.black),
                ('FONTNAME', (0, 3), (-1, 3), 'Helvetica-Bold'),
            ]

            tabla_resumen.setStyle(TableStyle(estilo_tabla))
            story.append(tabla_resumen)
            story.append(Spacer(1, 6))
            story.append(Paragraph(_(
                "El flujo neto de efectivo no equivale a la utilidad del período. "
                "Para el resultado del período, ver el Estado de Resultados."
            ), nota_style))
            story.append(Spacer(1, 20))

            # =============================================
            # 6. DETALLE DE INGRESOS DIARIOS
            # =============================================
            story.append(Paragraph(_("6. DETALLE DE INGRESOS DIARIOS"), styles['Heading2']))
            story.append(Spacer(1, 10))

            datos_detalle = [[_('Fecha'), _('Ingresos')]]
            if ingresos_por_dia:
                for fecha_dia in sorted(ingresos_por_dia.keys()):
                    datos_detalle.append([
                        fecha_dia.strftime('%d/%m/%Y'),
                        m(ingresos_por_dia[fecha_dia])
                    ])
            else:
                datos_detalle.append([_('Sin ingresos en el período'), m(0)])
            datos_detalle.append([_('TOTAL'), m(total_ingresos)])

            tabla_detalle = Table(datos_detalle, colWidths=[150, 150])
            tabla_detalle.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                ('BACKGROUND', (0, -1), (-1, -1), colors.lightblue),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            story.append(tabla_detalle)
            story.append(Spacer(1, 40))

            story += self._pie_formal()

            # Build PDF
            self._construir(doc, story)
            buffer.seek(0)
            return buffer.getvalue()
            
        except Exception as e:
            db.session.rollback()  # no gastar el consecutivo si el reporte falla
            print(f"Error en generar_reporte_tesoreria_unificado: {e}")
            import traceback
            traceback.print_exc()
            raise
        
    # =========================================================================
    # FASE D2 — Historial de Pagos y Depósitos (export PDF)
    # =========================================================================

    def generar_reporte_historial_pagos(self, panaderia_id, fecha_inicio, fecha_fin,
                                         categoria='', proveedor_id=''):
        """Historial de pagos (PagoIndividual) con los filtros de la vista - CON FILTRO MULTI-TENANT."""
        from models import PagoIndividual, Proveedor

        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.8*inch, bottomMargin=0.8*inch,
                                leftMargin=0.6*inch, rightMargin=0.6*inch)
        m = self._m
        elements = self._encabezado_fiscal(panaderia_id, _("HISTORIAL DE PAGOS"), fecha_inicio, fecha_fin, 'HP')
        estilo_celda = ParagraphStyle('CeldaHP', parent=self.styles['Normal'], fontSize=7, leading=8.5)
        estilo_nota = ParagraphStyle('NotaHP', parent=self.styles['Normal'], fontSize=8,
                                     textColor=colors.HexColor('#444444'), spaceAfter=3)

        # --- Filtros aplicados (informativo) ---
        filtros_texto = []
        if categoria:
            filtros_texto.append(_("<b>Categoría:</b> %(val)s") % {'val': self._nombre_categoria(categoria)})
        if proveedor_id:
            try:
                prov = Proveedor.query.get(int(proveedor_id))
                if prov:
                    filtros_texto.append(_("<b>Proveedor:</b> %(val)s") % {'val': prov.nombre})
            except (ValueError, TypeError):
                pass
        if filtros_texto:
            elements.append(Paragraph(" | ".join(filtros_texto), self.styles['Normal']))
            elements.append(Spacer(1, 10))

        # --- Query base (mismos filtros que la vista HTML) ---
        query = PagoIndividual.query.filter(
            PagoIndividual.panaderia_id == panaderia_id,
            PagoIndividual.fecha_pago >= fecha_inicio,
            PagoIndividual.fecha_pago <= fecha_fin
        )
        if categoria:
            query = query.filter(PagoIndividual.categoria == categoria)
        if proveedor_id:
            try:
                query = query.filter(PagoIndividual.proveedor_id == int(proveedor_id))
            except (ValueError, TypeError):
                pass
        pagos = query.order_by(PagoIndividual.fecha_pago.asc(), PagoIndividual.id.asc()).all()

        if not pagos:
            elements.append(Paragraph(_("No hay pagos para el período y filtros seleccionados."), self.styles['Normal']))
            elements += self._pie_formal()
            self._construir(doc, elements)
            buffer.seek(0)
            return buffer

        ids_prov = {p.proveedor_id for p in pagos if p.proveedor_id}
        proveedores = {pr.id: pr.nombre for pr in Proveedor.query.filter(Proveedor.id.in_(ids_prov)).all()} if ids_prov else {}

        def concepto_limpio(p):
            """El concepto se guarda como 'CATEGORIA - descripción': se muestra solo la descripción."""
            if p.descripcion:
                return p.descripcion
            c = (p.concepto or '').strip()
            cat = (p.categoria or '').strip()
            if cat and c.startswith(cat + ' - '):
                c = c[len(cat) + 3:]
            elif cat and c == cat:
                c = ''
            return c or '-'

        # --- Resumen ---
        total_monto = sum(float(p.monto or 0) for p in pagos)
        total_cantidad = len(pagos)
        promedio = total_monto / total_cantidad if total_cantidad else 0
        kpi = Table([
            [_('Total pagado'), _('Número de pagos'), _('Promedio por pago')],
            [m(total_monto), f"{total_cantidad:,}".replace(',', '.'), m(promedio)],
        ], colWidths=[2.3*inch, 2.3*inch, 2.3*inch])
        kpi.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#f8f9fa')),
            ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, 1), 11),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        elements.append(kpi)
        elements.append(Spacer(1, 20))

        # --- Desglose por categoría ---
        por_cat = {}
        for p in pagos:
            nombre = self._nombre_categoria(p.categoria)
            tot, cant = por_cat.get(nombre, (0, 0))
            por_cat[nombre] = (tot + float(p.monto or 0), cant + 1)
        elements.append(Paragraph(_("DESGLOSE POR CATEGORÍA"), self.estilo_subtitulo))
        desg = [[_('Categoría'), _('Cantidad'), _('Total'), _('Participación')]]
        for nombre, (tot, cant) in sorted(por_cat.items(), key=lambda x: x[1][0], reverse=True):
            pct = f"{(tot / total_monto * 100):.1f}%".replace('.', ',') if total_monto else '-'
            desg.append([nombre, str(cant), m(tot), pct])
        desg.append([_('TOTAL'), str(total_cantidad), m(total_monto), '100%'])
        t = Table(desg, colWidths=[3.1*inch, 1.0*inch, 1.6*inch, 1.2*inch])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
        ]))
        elements.append(t)
        elements.append(Spacer(1, 20))

        # --- Detalle ---
        elements.append(Paragraph(_("DETALLE DE PAGOS"), self.estilo_subtitulo))
        det = [[_('Fecha'), _('Categoría'), _('Concepto'), _('Proveedor'), _('N° factura'), _('Método'), _('Monto')]]
        for p in pagos:
            det.append([
                p.fecha_pago.strftime('%d/%m/%Y') if p.fecha_pago else '-',
                Paragraph(self._nombre_categoria(p.categoria), estilo_celda),
                Paragraph(concepto_limpio(p), estilo_celda),
                Paragraph(proveedores.get(p.proveedor_id, '-'), estilo_celda),
                Paragraph(p.numero_factura or p.referencia or '-', estilo_celda),
                (p.metodo_pago or '-').capitalize(),
                m(p.monto),
            ])
        det.append([_('TOTAL'), '', '', '', '', '', m(total_monto)])
        t = Table(det, colWidths=[0.72*inch, 1.2*inch, 1.65*inch, 1.05*inch, 0.75*inch, 0.8*inch, 0.83*inch], repeatRows=1)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 7.5),
            ('FONTSIZE', (0, 1), (-1, -1), 7),
            ('ALIGN', (6, 0), (6, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, -1), (-1, -1), 8),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
        ]))
        elements.append(t)

        # --- Nota ---
        proveedores_mp = sum(float(p.monto or 0) for p in pagos
                             if (p.categoria or '').strip().upper() in self.CATEGORIAS_PROVEEDOR)
        if proveedores_mp > 0:
            elements.append(Spacer(1, 14))
            elements.append(Paragraph(_("NOTAS"), self.estilo_subtitulo))
            elements.append(Paragraph('1. ' + _('Los pagos a proveedores de materias primas (%(x)s) corresponden a compras de inventario; en el Estado de Resultados se reconocen en el costo de ventas y no como gasto.') % {'x': m(proveedores_mp)}, estilo_nota))

        elements += self._pie_formal()
        self._construir(doc, elements)
        buffer.seek(0)
        return buffer

    def generar_reporte_historial_depositos(self, panaderia_id, fecha_inicio, fecha_fin,
                                             banco='', estado=''):
        """Historial de depósitos bancarios con los filtros de la vista - CON FILTRO MULTI-TENANT.
        Los anulados se listan pero no suman, salvo que se filtre por ANULADO."""
        from models import DepositoBancario

        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.8*inch, bottomMargin=0.8*inch,
                                leftMargin=0.6*inch, rightMargin=0.6*inch)
        m = self._m
        elements = self._encabezado_fiscal(panaderia_id, _("HISTORIAL DE DEPÓSITOS BANCARIOS"),
                                           fecha_inicio, fecha_fin, 'HD')
        estilo_celda = ParagraphStyle('CeldaHD', parent=self.styles['Normal'], fontSize=7, leading=8.5)
        estilo_nota = ParagraphStyle('NotaHD', parent=self.styles['Normal'], fontSize=8,
                                     textColor=colors.HexColor('#444444'), spaceAfter=3)
        NOMBRE_ESTADO = {'REGISTRADO': _('Pendiente de confirmar'),
                         'CONCILIADO': _('Confirmado'),
                         'ANULADO': _('Anulado')}

        filtros_texto = []
        if banco:
            filtros_texto.append(_("<b>Banco:</b> %(val)s") % {'val': banco})
        if estado:
            filtros_texto.append(_("<b>Estado:</b> %(val)s") % {'val': NOMBRE_ESTADO.get(estado, estado)})
        if filtros_texto:
            elements.append(Paragraph(" | ".join(filtros_texto), self.styles['Normal']))
            elements.append(Spacer(1, 10))

        # --- Query base (mismos filtros que la vista HTML) ---
        hasta = datetime.combine(fecha_fin + timedelta(days=1), datetime.min.time())
        query = DepositoBancario.query.filter(
            DepositoBancario.panaderia_id == panaderia_id,
            DepositoBancario.fecha_deposito >= fecha_inicio,
            DepositoBancario.fecha_deposito < hasta
        )
        if banco:
            query = query.filter(DepositoBancario.banco == banco)
        if estado:
            query = query.filter(DepositoBancario.estado == estado)
        depositos = query.order_by(DepositoBancario.fecha_deposito.asc(), DepositoBancario.id.asc()).all()

        if not depositos:
            elements.append(Paragraph(_("No hay depósitos para el período y filtros seleccionados."), self.styles['Normal']))
            elements += self._pie_formal()
            self._construir(doc, elements)
            buffer.seek(0)
            return buffer

        solo_anulados = (estado == 'ANULADO')

        def suma(d):
            return solo_anulados or d.estado != 'ANULADO'

        vigentes = [d for d in depositos if suma(d)]
        anulados = [d for d in depositos if not suma(d)]
        total = sum(float(d.monto or 0) for d in vigentes)
        confirmado = sum(float(d.monto or 0) for d in vigentes if d.estado == 'CONCILIADO')
        pendiente = sum(float(d.monto or 0) for d in vigentes if d.estado == 'REGISTRADO')

        # --- Resumen ---
        if solo_anulados:
            resumen = [[_('Total anulado'), _('Número de depósitos')],
                       [m(total), str(len(vigentes))]]
            anchos = [3.45*inch, 3.45*inch]
        else:
            resumen = [[_('Total consignado'), _('Confirmado'), _('Pendiente de confirmar'), _('Número de depósitos')],
                       [m(total), m(confirmado), m(pendiente), str(len(vigentes))]]
            anchos = [1.75*inch, 1.7*inch, 1.75*inch, 1.7*inch]
        t = Table(resumen, colWidths=anchos)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8.5),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#f8f9fa')),
            ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 1), (-1, 1), 10.5),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        elements.append(t)
        elements.append(Spacer(1, 20))

        # --- Desglose por banco ---
        por_banco = {}
        for d in vigentes:
            nombre = d.banco or _('Sin banco')
            tot, cant = por_banco.get(nombre, (0, 0))
            por_banco[nombre] = (tot + float(d.monto or 0), cant + 1)
        elements.append(Paragraph(_("DESGLOSE POR BANCO"), self.estilo_subtitulo))
        desg = [[_('Banco'), _('Cantidad'), _('Total'), _('Participación')]]
        for nombre, (tot, cant) in sorted(por_banco.items(), key=lambda x: x[1][0], reverse=True):
            pct = f"{(tot / total * 100):.1f}%".replace('.', ',') if total else '-'
            desg.append([nombre, str(cant), m(tot), pct])
        desg.append([_('TOTAL'), str(len(vigentes)), m(total), '100%'])
        t = Table(desg, colWidths=[3.1*inch, 1.0*inch, 1.6*inch, 1.2*inch])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8.5),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
        ]))
        elements.append(t)
        elements.append(Spacer(1, 20))

        # --- Detalle ---
        elements.append(Paragraph(_("DETALLE DE DEPÓSITOS"), self.estilo_subtitulo))
        det = [[_('Fecha'), _('Banco'), _('Descripción'), _('Referencia'), _('Medio'), _('Estado'), _('Monto')]]
        filas_anuladas = []
        for d in depositos:
            f = d.fecha_deposito
            f = f.date() if isinstance(f, datetime) else f
            if not suma(d):
                filas_anuladas.append(len(det))
            det.append([
                f.strftime('%d/%m/%Y'),
                Paragraph(d.banco or '-', estilo_celda),
                Paragraph(d.descripcion or '-', estilo_celda),
                Paragraph(d.referencia or '-', estilo_celda),
                (d.metodo_deposito or '-').capitalize(),
                Paragraph(NOMBRE_ESTADO.get(d.estado, d.estado or '-'), estilo_celda),
                m(d.monto),
            ])
        det.append([_('TOTAL'), '', '', '', '', '', m(total)])
        t = Table(det, colWidths=[0.72*inch, 0.95*inch, 1.45*inch, 0.95*inch, 0.8*inch, 1.0*inch, 1.03*inch], repeatRows=1)
        estilo = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 7.5),
            ('FONTSIZE', (0, 1), (-1, -1), 7),
            ('ALIGN', (6, 0), (6, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, -1), (-1, -1), 8),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#ecf0f1')),
        ]
        for i in filas_anuladas:
            estilo += [('TEXTCOLOR', (0, i), (-1, i), colors.HexColor('#999999')),
                       ('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f4f4f4'))]
        t.setStyle(TableStyle(estilo))
        elements.append(t)

        # --- Notas ---
        notas = []
        if anulados:
            notas.append(_('Depósitos anulados: %(n)s por %(x)s. Se listan para referencia y no suman al total.') % {
                'n': len(anulados), 'x': m(sum(float(d.monto or 0) for d in anulados))})
        if pendiente > 0 and not solo_anulados:
            notas.append(_('Los depósitos de efectivo pendientes de confirmar se incorporan al saldo bancario cuando se confirman en Gestión Financiera.'))
        if notas:
            elements.append(Spacer(1, 14))
            elements.append(Paragraph(_("NOTAS"), self.estilo_subtitulo))
            for i, nota in enumerate(notas, 1):
                elements.append(Paragraph(f'{i}. ' + nota, estilo_nota))

        elements += self._pie_formal()
        self._construir(doc, elements)
        buffer.seek(0)
        return buffer
