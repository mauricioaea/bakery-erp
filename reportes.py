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
from sqlalchemy import func, extract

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
                    costo_unit = d.producto.costo_real or (d.producto.precio_venta or 0) * 0.3
                elif d.producto_externo:
                    nombre = d.producto_externo.nombre
                    costo_unit = d.producto_externo.precio_compra or 0
                else:
                    nombre = _('Producto sin identificar')
                    costo_unit = 0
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
                'nit': config_sis.nit_empresa or 'N/A',
                'direccion': config_sis.direccion_empresa or '',
                'ciudad': config_sis.ciudad_empresa or '',
                'telefono': config_sis.telefono_empresa or '',
                'regimen': config_sis.regimen_empresa or '',
            }
        config_pan = ConfiguracionPanaderia.query.filter_by(panaderia_id=panaderia_id).first()
        if config_pan:
            return {
                'nombre': config_pan.nombre_panaderia or 'Panaderia',
                'nit': config_pan.nit or 'N/A',
                'direccion': config_pan.direccion or '',
                'ciudad': '',
                'telefono': config_pan.telefono_contacto or '',
                'regimen': '',
            }
        return {'nombre': 'Panaderia', 'nit': 'N/A', 'direccion': '', 'ciudad': '', 'telefono': '', 'regimen': ''}

    def _encabezado_fiscal(self, panaderia_id, titulo, fecha_inicio, fecha_fin, prefijo):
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
        linea_nit = f"NIT: {f['nit']}"
        if f['regimen']:
            linea_nit += f" | {_('Régimen')}: {f['regimen']}"
        out.append(Paragraph(linea_nit, e_normal))
        if f['direccion']:
            out.append(Paragraph(f['direccion'] + (f", {f['ciudad']}" if f['ciudad'] else ''), e_normal))
        if f['telefono']:
            out.append(Paragraph(f"{_('Teléfono')}: {f['telefono']}", e_normal))
        out.append(Spacer(1, 10))
        out.append(Paragraph("_" * 70, e_meta))
        out.append(Spacer(1, 15))
        out.append(Paragraph(titulo, e_titulo))
        out.append(Paragraph(_("Período: %(ini)s a %(fin)s") % {
            'ini': fecha_inicio.strftime('%d/%m/%Y'), 'fin': fecha_fin.strftime('%d/%m/%Y')}, e_periodo))
        out.append(Paragraph(_("Consecutivo: %(val)s") % {'val': ahora.strftime(prefijo + '-%Y%m%d-%H%M')}, e_meta))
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
            doc.build(elements)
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
        doc.build(elements)
        buffer.seek(0)
        return buffer

    def generar_reporte_flujo_caja(self, panaderia_id, fecha_inicio, fecha_fin):
        """Genera reporte de Flujo de Caja - CON FILTRO MULTI-TENANT"""
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=1*inch)
        elements = []

        elements.append(Paragraph(self.nombre_empresa, self.estilo_titulo))
        elements.append(Paragraph(_("REPORTE DE FLUJO DE CAJA"), self.estilo_titulo))
        elements.append(Paragraph(_("Período: %(inicio)s a %(fin)s") % {'inicio': fecha_inicio, 'fin': fecha_fin}, self.styles['Normal']))
        elements.append(Spacer(1, 20))

        # ✅ FILTRAR POR TENANT
        flujo_data = self._obtener_flujo_caja_periodo(panaderia_id, fecha_inicio, fecha_fin)

        if not flujo_data:
            elements.append(Paragraph(_("No hay datos de flujo de caja para el período seleccionado."), self.styles['Normal']))
        else:
            data = [[_('Fecha'), _('Ingresos'), _('Gastos'), _('Flujo Neto'), _('Saldo Acumulado')]]
            saldo_acumulado = 0

            for fecha, ingresos, gastos in flujo_data:
                flujo_neto = ingresos - gastos
                saldo_acumulado += flujo_neto
                data.append([
                    fecha.strftime('%d/%m/%Y'),
                    f"${ingresos:,.0f}" if ingresos > 0 else "$0",
                    f"${gastos:,.0f}" if gastos > 0 else "$0",
                    f"${flujo_neto:,.0f}",
                    f"${saldo_acumulado:,.0f}"
                ])

            total_ingresos = sum(item[1] for item in flujo_data)
            total_gastos = sum(item[2] for item in flujo_data)
            data.append([
                _('TOTALES'),
                f"${total_ingresos:,.0f}",
                f"${total_gastos:,.0f}",
                f"${total_ingresos - total_gastos:,.0f}",
                f"${saldo_acumulado:,.0f}"
            ])

            tabla = Table(data, colWidths=[1.2*inch, 1.2*inch, 1.2*inch, 1.2*inch, 1.5*inch])
            tabla.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -2), colors.HexColor('#f8f9fa')),
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#2c3e50')),
                ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, -1), (-1, -1), 9),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ]))
            elements.append(tabla)

            # Análisis
            elements.append(Spacer(1, 20))
            elements.append(Paragraph(_("ANÁLISIS DE FLUJO DE CAJA"), self.estilo_subtitulo))

            promedio_diario = (total_ingresos - total_gastos) / len(flujo_data) if flujo_data else 0
            dias_positivos = sum(1 for _, ingresos, gastos in flujo_data if ingresos - gastos > 0)
            porcentaje_positivos = (dias_positivos / len(flujo_data) * 100) if flujo_data else 0

            # ── i18n: labels extraídos de la f-string (DT-37 F4 parte 2) ──
            lbl_flujo_neto = _('Flujo neto total:')
            lbl_promedio = _('Promedio diario:')
            lbl_dias_pos = _('Días con flujo positivo:')
            lbl_de = _('de')
            lbl_saldo_final = _('Saldo final del período:')
            
            analisis_texto = f"""
            <b>{lbl_flujo_neto}</b> ${total_ingresos - total_gastos:,.0f}<br/>
            <b>{lbl_promedio}</b> ${promedio_diario:,.0f}<br/>
            <b>{lbl_dias_pos}</b> {dias_positivos} {lbl_de} {len(flujo_data)} ({porcentaje_positivos:.1f}%)<br/>
            <b>{lbl_saldo_final}</b> ${saldo_acumulado:,.0f}
            """
            elements.append(Paragraph(analisis_texto, self.styles['Normal']))

        # Pie de página
        elements.append(Spacer(1, 30))
        elements.append(Paragraph(_("Generado el: %(fecha)s") % {'fecha': datetime.now().strftime('%d/%m/%Y %H:%M')}, 
                                ParagraphStyle('Footer', parent=self.styles['Normal'], fontSize=8, textColor=colors.gray)))

        doc.build(elements)
        buffer.seek(0)
        return buffer
    
    def _obtener_ingresos_periodo(self, panaderia_id, fecha_inicio, fecha_fin):
        """Obtiene ingresos combinando ventas directas y registros diarios - CON FILTRO MULTI-TENANT"""
        try:
            from datetime import datetime
            
            if isinstance(fecha_inicio, str):
                fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
            if isinstance(fecha_fin, str):
                fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
            
            print(f"🔍 BUSCANDO INGRESOS ENTRE: {fecha_inicio} Y {fecha_fin}")
            print(f"🔍 PANADERÍA ID: {panaderia_id}")
            
            # ✅ FILTRAR POR TENANT
            registros_cierre = RegistroDiario.query.filter(
                RegistroDiario.fecha.between(fecha_inicio, fecha_fin),
                RegistroDiario.panaderia_id == panaderia_id
            ).all()
            
            print(f"📊 REGISTROS DE CIERRE ENCONTRADOS: {len(registros_cierre)}")
            
            total_efectivo_cierre = 0
            total_transferencias_cierre = 0
            
            for registro in registros_cierre:
                efectivo = registro.efectivo or 0
                transferencias = registro.transferencias or 0
                
                total_efectivo_cierre += efectivo
                total_transferencias_cierre += transferencias
            
            total_cierre = total_efectivo_cierre + total_transferencias_cierre
            
            # ✅ FILTRAR VENTAS POR TENANT
            ventas_normales = Venta.query.filter(
                Venta.fecha_hora.between(fecha_inicio, fecha_fin),
                Venta.es_donacion == False,
                Venta.panaderia_id == panaderia_id,
                Venta.estado == 'COMPLETADA'  # 🆕 Excluir anuladas
            ).all()
            
            ventas_efectivo = 0
            ventas_transferencia = 0
            total_ventas_directas = 0
            
            for venta in ventas_normales:
                total_ventas_directas += venta.total or 0
                if venta.metodo_pago == 'efectivo':
                    ventas_efectivo += venta.total or 0
                elif venta.metodo_pago == 'transferencia':
                    ventas_transferencia += venta.total or 0
            
            # ✅ ESTRATEGIA: Priorizar cierres de caja
            if total_cierre > 0:
                efectivo_final = total_efectivo_cierre
                transferencias_final = total_transferencias_cierre
                total_ventas_final = total_cierre
                fuente_datos = "Cierres de Caja"
            else:
                efectivo_final = ventas_efectivo
                transferencias_final = ventas_transferencia
                total_ventas_final = total_ventas_directas
                fuente_datos = "Ventas Directas"
            
            # ✅ FILTRAR DONACIONES POR TENANT
            ventas_donaciones = Venta.query.filter(
                Venta.fecha_hora.between(fecha_inicio, fecha_fin),
                Venta.es_donacion == True,
                Venta.panaderia_id == panaderia_id,
                Venta.estado == 'COMPLETADA'  # 🆕 Excluir anuladas
            ).all()
            
            total_donaciones = sum(v.total for v in ventas_donaciones) if ventas_donaciones else 0
            
            ingresos = {
            'Ventas Normales': total_ventas_final,
            }
            
            # Solo incluir donaciones si hay alguna
            if total_donaciones > 0:
                ingresos['Donaciones'] = total_donaciones
            
            print(f"✅ INGRESOS CALCULADOS EXITOSAMENTE:")
            for concepto, monto in ingresos.items():
                print(f"   📈 {concepto}: ${monto:,}")
            
            return ingresos
            
        except Exception as e:
            print(f"⚠️ Error al obtener ingresos: {str(e)}")
            import traceback
            traceback.print_exc()
            
            return {
                'Ventas Normales': 0,
                'Efectivo': 0,
                'Transferencias': 0,
                'Donaciones': 0
            }
    
    def _obtener_gastos_periodo(self, panaderia_id, fecha_inicio, fecha_fin):
        """Obtiene gastos agrupados por categoría - CON FILTRO MULTI-TENANT"""
        try:
            # ✅ FILTRAR POR TENANT
            pagos = PagoIndividual.query.filter(
                PagoIndividual.fecha_pago.between(fecha_inicio, fecha_fin),
                PagoIndividual.panaderia_id == panaderia_id
            ).all()
            
            gastos = {}
            for pago in pagos:
                if pago.categoria not in gastos:
                    gastos[pago.categoria] = 0
                gastos[pago.categoria] += pago.monto
            
            return gastos
        except Exception as e:
            print(f"Error al obtener gastos: {e}")
            return {}
    
    def _obtener_bajas_periodo(self, panaderia_id, fecha_inicio, fecha_fin):
        """Obtiene el total de pérdidas por Bajas de Inventario en el período."""
        try:
            from models import BajaInventario
            # Convertimos fechas si vienen como string
            if isinstance(fecha_inicio, str):
                fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
            if isinstance(fecha_fin, str):
                fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()

            # SQLAlchemy 2.0 style
            total = db.session.query(func.sum(BajaInventario.costo_total)).filter(
                BajaInventario.panaderia_id == panaderia_id,
                func.date(BajaInventario.fecha_baja) >= fecha_inicio,
                func.date(BajaInventario.fecha_baja) <= fecha_fin
            ).scalar()
            
            return float(total or 0)
        except Exception as e:
            print(f"Error al obtener bajas: {e}")
            return 0.0
    
    def _obtener_flujo_caja_periodo(self, panaderia_id, fecha_inicio, fecha_fin):
        """Obtiene datos para flujo de caja diario - CON FILTRO MULTI-TENANT"""
        try:
            # ✅ FILTRAR POR TENANT
            registros = RegistroDiario.query.filter(
                RegistroDiario.fecha.between(fecha_inicio, fecha_fin),
                RegistroDiario.panaderia_id == panaderia_id
            ).order_by(RegistroDiario.fecha).all()
            
            flujo_data = []
            for registro in registros:
                ingresos = (registro.efectivo or 0) + (registro.transferencias or 0)
                gastos = registro.total_egresos or 0
                flujo_data.append((registro.fecha, ingresos, gastos))
            
            return flujo_data
        except Exception as e:
            print(f"Error al obtener flujo de caja: {e}")
            return []
        
    #=======================================libro contable=================================================
    def generar_reporte_libro_diario(self, panaderia_id, fecha_inicio, fecha_fin):
        """Genera reporte de Libro Mayor de Caja - CON FILTRO MULTI-TENANT"""
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=1*inch)
        elements = []

        elements.append(Paragraph(self.nombre_empresa, self.estilo_titulo))
        elements.append(Paragraph("LIBRO MAYOR DE CAJA", self.estilo_titulo))
        elements.append(Paragraph(f"Período: {fecha_inicio} a {fecha_fin}", self.styles['Normal']))
        elements.append(Spacer(1, 15))

        # ✅ FILTRAR POR TENANT
        movimientos = self._obtener_movimientos_periodo(panaderia_id, fecha_inicio, fecha_fin)

        if not movimientos:
            elements.append(Paragraph("No hay movimientos de caja para el período seleccionado.", self.styles['Normal']))
        else:
            data = [['Fecha', 'Concepto', 'Referencia', 'Ingresos', 'Egresos', 'Saldo']]
            
            saldo_acumulado = 0
            total_ingresos = 0
            total_egresos = 0

            for movimiento in movimientos:
                fecha, concepto, referencia, ingresos, egresos, tipo = movimiento
                
                saldo_acumulado += ingresos - egresos
                total_ingresos += ingresos
                total_egresos += egresos

                data.append([
                    fecha.strftime('%d/%m/%Y'),
                    concepto,
                    referencia or '-',
                    f"${ingresos:,.0f}" if ingresos > 0 else "$0",
                    f"${egresos:,.0f}" if egresos > 0 else "$0",
                    f"${saldo_acumulado:,.0f}"
                ])

            data.append([
                'TOTALES',
                '',
                '',
                f"${total_ingresos:,.0f}",
                f"${total_egresos:,.0f}",
                f"${saldo_acumulado:,.0f}"
            ])

            tabla = Table(data, colWidths=[0.8*inch, 2.2*inch, 1.2*inch, 1.0*inch, 1.0*inch, 1.2*inch])
            tabla.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 8),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('FONTNAME', (0, 1), (-1, -2), 'Helvetica'),
                ('FONTSIZE', (0, 1), (-1, -1), 7),
                ('ALIGN', (0, 1), (2, -1), 'LEFT'),
                ('ALIGN', (3, 1), (-1, -1), 'RIGHT'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('BACKGROUND', (0, 1), (-1, -2), colors.HexColor('#f8f9fa')),
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#34495e')),
                ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, -1), (-1, -1), 8),
            ]))
            
            elements.append(tabla)
            elements.append(Spacer(1, 20))

            elements.append(Paragraph("RESUMEN DE CAJA", self.estilo_subtitulo))
            
            saldo_caja = total_ingresos - total_egresos
            
            resumen_texto = f"""
            <b>Total Ingresos:</b> ${total_ingresos:,.0f}<br/>
            <b>Total Egresos:</b> ${total_egresos:,.0f}<br/>
            <b>Saldo de Caja:</b> ${saldo_caja:,.0f}<br/>
            <b>Total Movimientos:</b> {len(movimientos)}
            """
            elements.append(Paragraph(resumen_texto, self.styles['Normal']))

        elements.append(Spacer(1, 30))
        elements.append(Paragraph(f"Generado el: {datetime.now().strftime('%d/%m/%Y %H:%M')}", 
                                ParagraphStyle('Footer', parent=self.styles['Normal'], fontSize=8, textColor=colors.gray)))

        doc.build(elements)
        buffer.seek(0)
        return buffer

    def _obtener_movimientos_periodo(self, panaderia_id, fecha_inicio, fecha_fin):
        """Obtiene movimientos de caja (ingresos y egresos) para el libro mayor de caja - CON FILTRO MULTI-TENANT"""
        try:
            movimientos = []
            
            from datetime import datetime
            if isinstance(fecha_inicio, str):
                fecha_inicio = datetime.strptime(fecha_inicio, '%Y-%m-%d').date()
            if isinstance(fecha_fin, str):
                fecha_fin = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
            
            print(f"🔍 BUSCANDO MOVIMIENTOS DE CAJA ENTRE: {fecha_inicio} Y {fecha_fin}")
            print(f"🔍 PANADERÍA ID: {panaderia_id}")
            
            # ✅ FILTRAR POR TENANT
            registros = RegistroDiario.query.filter(
                RegistroDiario.fecha.between(fecha_inicio, fecha_fin),
                RegistroDiario.panaderia_id == panaderia_id
            ).order_by(RegistroDiario.fecha).all()
            
            print(f"📊 REGISTROS DE CIERRE ENCONTRADOS: {len(registros)}")
            
            for registro in registros:
                if registro.efectivo and registro.efectivo > 0:
                    movimientos.append((
                        registro.fecha,
                        "VENTAS EN EFECTIVO",
                        f"CIERRE {registro.fecha}",
                        registro.efectivo,
                        0,
                        'INGRESO'
                    ))
                    print(f"   💰 INGRESO EFECTIVO: ${registro.efectivo:,}")
                
                if registro.transferencias and registro.transferencias > 0:
                    movimientos.append((
                        registro.fecha,
                        "TRANSFERENCIAS RECIBIDAS",
                        f"CIERRE {registro.fecha}",
                        registro.transferencias,
                        0,
                        'INGRESO'
                    ))
                    print(f"   💰 INGRESO TRANSFERENCIA: ${registro.transferencias:,}")
                
                
            
            # ✅ FILTRAR PAGOS POR TENANT
            pagos = PagoIndividual.query.filter(
                PagoIndividual.fecha_pago.between(fecha_inicio, fecha_fin),
                PagoIndividual.panaderia_id == panaderia_id
            ).order_by(PagoIndividual.fecha_pago).all()
            
            print(f"📊 PAGOS ENCONTRADOS: {len(pagos)}")
            
            for pago in pagos:
                categoria_formateada = pago.categoria.replace('_', ' ').title()
                
                movimientos.append((
                    pago.fecha_pago,
                    f"PAGO - {categoria_formateada}",
                    pago.referencia or pago.numero_factura or f"PAGO#{pago.id}",
                    0,
                    pago.monto,
                    'EGRESO'
                ))
                print(f"   💸 EGRESO {categoria_formateada}: ${pago.monto:,}")
            
            movimientos.sort(key=lambda x: x[0])
            
            print(f"✅ TOTAL MOVIMIENTOS DE CAJA GENERADOS: {len(movimientos)}")
            
            total_ingresos = sum(m[3] for m in movimientos)
            total_egresos = sum(m[4] for m in movimientos)
            saldo_caja = total_ingresos - total_egresos
            
            print(f"📊 TOTAL INGRESOS: ${total_ingresos:,}")
            print(f"📊 TOTAL EGRESOS: ${total_egresos:,}") 
            print(f"📊 SALDO DE CAJA: ${saldo_caja:,}")
            
            return movimientos
            
        except Exception as e:
            print(f"❌ ERROR al obtener movimientos de caja: {e}")
            import traceback
            traceback.print_exc()
            return []

    #==========================================Conciliacion Bancaria=========================================================
    def generar_reporte_conciliacion_bancaria(self, fecha_corte, saldo_extracto):
        """Genera reporte de Conciliación Bancaria - CORREGIDO MULTI-TENANT"""
        try:
            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=1*inch)
            elements = []

            # Encabezado
            elements.append(Paragraph(self.nombre_empresa, self.estilo_titulo))
            elements.append(Paragraph(_("CONCILIACIÓN BANCARIA"), self.estilo_titulo))
            elements.append(Paragraph(_("Fecha de Corte: %(fecha)s") % {'fecha': fecha_corte}, self.styles['Normal']))
            elements.append(Spacer(1, 20))

            # Obtener saldo del sistema - ✅ CORREGIDO: Añadido filtro panaderia_id
            saldo_sistema_obj = SaldoBanco.query.filter(
                SaldoBanco.fecha_actualizacion <= fecha_corte,
                SaldoBanco.panaderia_id == current_user.panaderia_id  # ✅ NUEVO FILTRO MULTI-TENANT
            ).order_by(SaldoBanco.fecha_actualizacion.desc()).first()
            
            saldo_sistema = saldo_sistema_obj.saldo_actual if saldo_sistema_obj else 0

            # Obtener movimientos no conciliados
            depositos_pendientes = self._obtener_depositos_pendientes(fecha_corte)
            cheques_pendientes = self._obtener_cheques_pendientes(fecha_corte)

            # 1. TABLA DE COMPARACIÓN DE SALDOS
            elements.append(Paragraph(_("COMPARACIÓN DE SALDOS"), self.estilo_subtitulo))
            
            data_comparacion = [
                [_('Concepto'), _('Monto')],
                [_('Saldo según Extracto Bancario'), f"${saldo_extracto:,.0f}"],
                [_('Saldo según Sistema'), f"${saldo_sistema:,.0f}"],
                [_('Diferencia a Conciliar'), f"${saldo_extracto - saldo_sistema:,.0f}"]
            ]
            
            tabla_comparacion = Table(data_comparacion, colWidths=[4*inch, 2*inch])
            tabla_comparacion.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#e74c3c') if abs(saldo_extracto - saldo_sistema) > 1 else colors.HexColor('#27ae60')),
                ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(tabla_comparacion)
            elements.append(Spacer(1, 20))

            # 2. DEPÓSITOS EN TRÁNSITO
            total_depositos = 0
            if depositos_pendientes:
                elements.append(Paragraph(_("DEPÓSITOS EN TRÁNSITO"), self.estilo_subtitulo))
                data_depositos = [[_('Fecha'), _('Descripción'), _('Referencia'), _('Monto')]]
                
                for deposito in depositos_pendientes:
                    data_depositos.append([
                        deposito['fecha'].strftime('%d/%m/%Y'),
                        deposito['descripcion'],
                        deposito['referencia'],
                        f"${deposito['monto']:,.0f}"
                    ])
                    total_depositos += deposito['monto']
                
                data_depositos.append([_('TOTAL DEPÓSITOS EN TRÁNSITO'), '', '', f"${total_depositos:,.0f}"])
                
                tabla_depositos = Table(data_depositos, colWidths=[1*inch, 2*inch, 1.5*inch, 1*inch])
                tabla_depositos.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#27ae60')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('ALIGN', (3, 0), (3, -1), 'RIGHT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, -1), 8),
                    ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#229954')),
                    ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
                    ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ]))
                elements.append(tabla_depositos)
                elements.append(Spacer(1, 15))

            # 3. CHEQUES PENDIENTES DE COBRO
            total_cheques = 0
            if cheques_pendientes:
                elements.append(Paragraph(_("CHEQUES PENDIENTES DE COBRO"), self.estilo_subtitulo))
                data_cheques = [[_('Fecha'), _('Beneficiario'), _('N° Cheque'), _('Monto')]]
                
                for cheque in cheques_pendientes:
                    data_cheques.append([
                        cheque['fecha'].strftime('%d/%m/%Y'),
                        cheque['beneficiario'],
                        cheque['numero_cheque'],
                        f"${cheque['monto']:,.0f}"
                    ])
                    total_cheques += cheque['monto']
                
                data_cheques.append([_('TOTAL CHEQUES PENDIENTES'), '', '', f"${total_cheques:,.0f}"])
                
                tabla_cheques = Table(data_cheques, colWidths=[1*inch, 2*inch, 1.5*inch, 1*inch])
                tabla_cheques.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e74c3c')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('ALIGN', (3, 0), (3, -1), 'RIGHT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, -1), 8),
                    ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#c0392b')),
                    ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
                    ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ]))
                elements.append(tabla_cheques)
                elements.append(Spacer(1, 15))

            # 4. RESUMEN DE CONCILIACIÓN
            elements.append(Paragraph(_("RESUMEN DE CONCILIACIÓN"), self.estilo_subtitulo))
            
            saldo_conciliado = saldo_sistema + total_depositos - total_cheques
            diferencia_final = saldo_extracto - saldo_conciliado
            conciliacion_exitosa = abs(diferencia_final) <= 1

            data_resumen = [
                [_('Saldo según Sistema'), f"${saldo_sistema:,.0f}"],
                [_('(+) Depósitos en Tránsito'), f"${total_depositos:,.0f}"],
                [_('(-) Cheques Pendientes'), f"-${total_cheques:,.0f}"],
                [_('SALDO CONCILIADO'), f"${saldo_conciliado:,.0f}"],
                [_('Saldo según Extracto'), f"${saldo_extracto:,.0f}"],
                [_('DIFERENCIA FINAL'), f"${diferencia_final:,.0f}"]
            ]
            
            tabla_resumen = Table(data_resumen, colWidths=[3*inch, 2*inch])
            tabla_resumen.setStyle(TableStyle([
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
                ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('FONTNAME', (0, 3), (-1, 3), 'Helvetica-Bold'),
                ('FONTNAME', (0, 5), (-1, 5), 'Helvetica-Bold'),
                ('BACKGROUND', (0, 5), (-1, 5), colors.HexColor('#27ae60') if conciliacion_exitosa else colors.HexColor('#e74c3c')),
                ('TEXTCOLOR', (0, 5), (-1, 5), colors.white),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ]))
            elements.append(tabla_resumen)
            
            # Estado de la conciliación
            elements.append(Spacer(1, 15))
            
            # ── i18n: labels extraídos de la f-string (DT-37 F4 parte 3) ──
            lbl_estado_conc = _('Estado de la Conciliación:')
            lbl_conc_exitosa = _('CONCILIACIÓN EXITOSA')
            lbl_conc_pendiente = _('CONCILIACIÓN PENDIENTE')
            lbl_fecha_gen = _('Fecha de generación:')
            lbl_preparado_por = _('Preparado por:')
            
            color_estado = 'green' if conciliacion_exitosa else 'red'
            texto_estado = lbl_conc_exitosa if conciliacion_exitosa else lbl_conc_pendiente
            sistema_nombre = "Sistema de Gestión Panadería-POS"
            
            estado_texto = f"""
            <b>{lbl_estado_conc}</b> <font color="{color_estado}">{texto_estado}</font><br/>
            <b>{lbl_fecha_gen}</b> {datetime.now().strftime('%d/%m/%Y %H:%M')}<br/>
            <b>{lbl_preparado_por}</b> {sistema_nombre}
            """
            elements.append(Paragraph(estado_texto, self.styles['Normal']))

            # Pie de página
            elements.append(Spacer(1, 30))
            elements.append(Paragraph(_("Documento para fines de auditoría interna"), 
                                    ParagraphStyle('Footer', parent=self.styles['Normal'], fontSize=8, textColor=colors.gray)))

            # Construir el documento
            doc.build(elements)
            buffer.seek(0)
            return buffer

        except Exception as e:
            print(f"Error en generar_reporte_conciliacion_bancaria: {str(e)}")
            # Crear un PDF de error mínimo
            error_buffer = BytesIO()
            doc = SimpleDocTemplate(error_buffer, pagesize=A4)
            elements = [Paragraph(_("Error al generar reporte: %(error)s") % {'error': str(e)}, self.styles['Normal'])]
            doc.build(elements)
            error_buffer.seek(0)
            return error_buffer

    def _obtener_depositos_pendientes(self, fecha_corte):
        """Obtiene depósitos bancarios en tránsito (no conciliados) - ACTUALIZADO CON NUEVO MODELO"""
        try:
            # Buscar depósitos no conciliados hasta la fecha de corte
            depositos = DepositoBancario.query.filter(
                DepositoBancario.fecha_deposito <= fecha_corte,
                DepositoBancario.estado == 'REGISTRADO',
                DepositoBancario.panaderia_id == current_user.panaderia_id
            ).order_by(DepositoBancario.fecha_deposito).all()
            
            depositos_lista = []
            for deposito in depositos:
                # Determinar descripción automática si no hay
                descripcion = deposito.descripcion
                if not descripcion:
                    descripcion = f"Depósito {deposito.metodo_deposito or 'bancario'}"
                    if deposito.cuenta_bancaria:
                        descripcion += f" - Cuenta: {deposito.cuenta_bancaria}"
                
                depositos_lista.append({
                    'id': deposito.id,
                    'fecha': deposito.fecha_deposito,
                    'descripcion': descripcion,
                    'referencia': deposito.referencia or f'DEP#{deposito.id}',
                    'monto': deposito.monto,
                    'cuenta_bancaria': deposito.cuenta_bancaria,
                    'metodo_deposito': deposito.metodo_deposito,
                    'estado': deposito.estado
                })
            
            print(f"📊 Depósitos pendientes encontrados: {len(depositos_lista)}")
            return depositos_lista
            
        except Exception as e:
            print(f"❌ Error al obtener depósitos pendientes: {e}")
            return []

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
        """Genera reporte de Análisis de Gastos por Categoría CON GRÁFICOS - CON FILTRO MULTI-TENANT"""
        try:
            print(f"🎯 Generando análisis de gastos para {fecha_inicio} a {fecha_fin}")
            print(f"🔍 PANADERÍA ID: {panaderia_id}")
            
            buffer = BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=1*inch)
            elements = []

            # Encabezado
            elements.append(Paragraph(self.nombre_empresa, self.estilo_titulo))
            elements.append(Paragraph(_("ANÁLISIS DE GASTOS POR CATEGORÍA"), self.estilo_titulo))
            elements.append(Paragraph(_("Período: %(inicio)s a %(fin)s") % {'inicio': fecha_inicio, 'fin': fecha_fin}, self.styles['Normal']))
            elements.append(Spacer(1, 20))

            # ✅ FILTRAR POR TENANT
            gastos_por_categoria = self._obtener_gastos_por_categoria(panaderia_id, fecha_inicio, fecha_fin)
            
            if not gastos_por_categoria:
                elements.append(Paragraph(_("No hay datos de gastos para el período seleccionado."), self.styles['Normal']))
                doc.build(elements)
                buffer.seek(0)
                return buffer

            total_gastos = sum(gastos_por_categoria.values())
            categorias_ordenadas = sorted(gastos_por_categoria.items(), key=lambda x: x[1], reverse=True)

            # Gráficos
            try:
                import matplotlib.pyplot as plt
                from matplotlib.figure import Figure
                import numpy as np
                
                fig = Figure(figsize=(10, 8))
                ax1 = fig.add_subplot(211)
                
                if len(categorias_ordenadas) > 6:
                    top_categorias = categorias_ordenadas[:6]
                    otros_monto = sum(monto for _, monto in categorias_ordenadas[6:])
                    labels = [cat[0].replace('_', ' ').title() for cat in top_categorias] + [_('Otros')]
                    valores = [cat[1] for cat in top_categorias] + [otros_monto]
                    explode = [0.05] * len(top_categorias) + [0]
                else:
                    labels = [cat[0].replace('_', ' ').title() for cat in categorias_ordenadas]
                    valores = [cat[1] for cat in categorias_ordenadas]
                    explode = [0.05] * len(categorias_ordenadas)
                
                colors_plt = plt.cm.Set3(np.linspace(0, 1, len(labels)))
                
                wedges, texts, autotexts = ax1.pie(
                    valores, 
                    labels=labels, 
                    autopct='%1.1f%%', 
                    startangle=90,
                    explode=explode,
                    colors=colors_plt,
                    shadow=True
                )
                ax1.set_title(_('Distribución de Gastos por Categoría'), fontsize=14, fontweight='bold', pad=20)
                
                for autotext in autotexts:
                    autotext.set_color('darkblue')
                    autotext.set_fontweight('bold')
                    autotext.set_fontsize(9)
                
                ax2 = fig.add_subplot(212)
                top_10 = categorias_ordenadas[:10]
                categorias_barras = [cat[0].replace('_', ' ').title() for cat in top_10]
                montos_barras = [cat[1] for cat in top_10]
                
                y_pos = np.arange(len(categorias_barras))
                colors_barras = plt.cm.viridis(np.linspace(0, 1, len(categorias_barras)))
                bars = ax2.barh(y_pos, montos_barras, color=colors_barras)
                ax2.set_yticks(y_pos)
                ax2.set_yticklabels(categorias_barras, fontsize=9)
                ax2.set_xlabel(_('Monto ($)'), fontweight='bold')
                ax2.set_title(_('Top 10 Categorías por Monto Gastado'), fontsize=12, fontweight='bold', pad=10)
                
                for bar, monto in zip(bars, montos_barras):
                    width = bar.get_width()
                    ax2.text(width + (max(montos_barras) * 0.01), bar.get_y() + bar.get_height()/2,
                            f'${monto:,.0f}', ha='left', va='center', fontsize=8, fontweight='bold')
                
                fig.tight_layout(pad=3.0)
                
                graphic_buffer = BytesIO()
                fig.savefig(graphic_buffer, format='png', dpi=150, bbox_inches='tight', 
                        facecolor='#f8f9fa', edgecolor='none')
                graphic_buffer.seek(0)
                
                from reportlab.platypus import Image
                elements.append(Paragraph(_("ANÁLISIS VISUAL DE GASTOS"), self.estilo_subtitulo))
                elements.append(Image(graphic_buffer, width=6.5*inch, height=5*inch))
                elements.append(Spacer(1, 15))
                
                print("✅ Gráficos de matplotlib generados exitosamente")
                
            except ImportError:
                print("⚠️ matplotlib no disponible. Generando reporte sin gráficos.")
            except Exception as e:
                print(f"⚠️ Error al generar gráfico: {e}. Continuando sin gráfico.")

            # Tabla detallada
            elements.append(Paragraph(_("DISTRIBUCIÓN DETALLADA DE GASTOS"), self.estilo_subtitulo))
            
            data_gastos = [[_('Categoría'), _('Monto'), _('Porcentaje')]]
            
            for categoria, monto in categorias_ordenadas:
                porcentaje = (monto / total_gastos * 100) if total_gastos > 0 else 0
                data_gastos.append([
                    categoria.replace('_', ' ').title(),
                    f"${monto:,.0f}",
                    f"{porcentaje:.1f}%"
                ])
            
            data_gastos.append([
                _('TOTAL GASTOS'),
                f"${total_gastos:,.0f}",
                '100%'
            ])
            
            from reportlab.lib import colors as rl_colors
            
            tabla_gastos = Table(data_gastos, colWidths=[3*inch, 1.5*inch, 1.5*inch])
            tabla_gastos.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), rl_colors.HexColor('#e74c3c')),
                ('TEXTCOLOR', (0, 0), (-1, 0), rl_colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('BACKGROUND', (0, -1), (-1, -1), rl_colors.HexColor('#c0392b')),
                ('TEXTCOLOR', (0, -1), (-1, -1), rl_colors.white),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('GRID', (0, 0), (-1, -1), 0.5, rl_colors.grey),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ]))
            elements.append(tabla_gastos)
            elements.append(Spacer(1, 20))

            # Análisis detallado
            elements.append(Paragraph(_("ANÁLISIS DETALLADO"), self.estilo_subtitulo))
            
            categoria_mayor = categorias_ordenadas[0] if categorias_ordenadas else ('N/A', 0)
            top_3 = categorias_ordenadas[:3]
            porcentaje_top_3 = sum(monto for _, monto in top_3) / total_gastos * 100 if total_gastos > 0 else 0
            
            gasto_promedio = total_gastos / len(gastos_por_categoria) if gastos_por_categoria else 0
            porcentaje_mayor = (categoria_mayor[1] / total_gastos * 100) if total_gastos > 0 else 0
            
            # ── i18n: labels extraídos de la f-string (DT-37 F4 parte 4) ──
            lbl_total_gastos = _('Total de Gastos Analizados:')
            lbl_cat_mayor = _('Categoría con Mayor Gasto:')
            lbl_dominancia = _('Dominancia de Categoría Principal:')
            lbl_del_total = _('del total')
            lbl_top3 = _('Porcentaje de Top 3 Categorías:')
            lbl_num_cat = _('Número de Categorías:')
            lbl_gasto_prom = _('Gasto Promedio por Categoría:')
            
            analisis_texto = f"""
            <b>{lbl_total_gastos}</b> ${total_gastos:,.0f}<br/>
            <b>{lbl_cat_mayor}</b> {categoria_mayor[0].replace('_', ' ').title()} (${categoria_mayor[1]:,.0f})<br/>
            <b>{lbl_dominancia}</b> {porcentaje_mayor:.1f}% {lbl_del_total}<br/>
            <b>{lbl_top3}</b> {porcentaje_top_3:.1f}% {lbl_del_total}<br/>
            <b>{lbl_num_cat}</b> {len(gastos_por_categoria)}<br/>
            <b>{lbl_gasto_prom}</b> ${gasto_promedio:,.0f}
            """
            elements.append(Paragraph(analisis_texto, self.styles['Normal']))
            elements.append(Spacer(1, 15))

            # Recomendaciones
            elements.append(Paragraph(_("RECOMENDACIONES ESTRATÉGICAS"), self.estilo_subtitulo))
            
            recomendaciones = self._generar_recomendaciones_gastos(gastos_por_categoria, total_gastos)
            for recomendacion in recomendaciones:
                elements.append(Paragraph(f"• {recomendacion}", self.styles['Normal']))

            elements.append(Spacer(1, 30))
            elements.append(Paragraph(_("Generado el: %(fecha)s") % {'fecha': datetime.now().strftime('%d/%m/%Y %H:%M')}, 
                                    ParagraphStyle('Footer', parent=self.styles['Normal'], fontSize=8, textColor=rl_colors.gray)))

            doc.build(elements)
            buffer.seek(0)
            print(f"✅ Análisis de gastos con gráficos generado exitosamente. Tamaño: {buffer.getbuffer().nbytes} bytes")
            return buffer

        except Exception as e:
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

    def _obtener_gastos_por_categoria(self, panaderia_id, fecha_inicio, fecha_fin):
        """Obtiene gastos agrupados por categoría - CON FILTRO MULTI-TENANT"""
        try:
            # ✅ FILTRAR POR TENANT
            from models import PagoIndividual
            
            pagos = PagoIndividual.query.filter(
                PagoIndividual.fecha_pago.between(fecha_inicio, fecha_fin),
                PagoIndividual.panaderia_id == panaderia_id
            ).all()
            
            gastos = {}
            for pago in pagos:
                categoria = pago.categoria or 'Otros'
                gastos[categoria] = gastos.get(categoria, 0) + pago.monto
            
            # ✅ INYECCIÓN: Agregar Bajas de Inventario como categoría de gasto
            # El gráfico de torta y la tabla la mostrarán automáticamente.
            try:
                total_bajas = self._obtener_bajas_periodo(panaderia_id, fecha_inicio, fecha_fin)
                if total_bajas > 0:
                    categoria_bajas = _("Pérdidas por Baja de Inventario")
                    gastos[categoria_bajas] = gastos.get(categoria_bajas, 0) + total_bajas
            except Exception as e_bajas:
                print(f"Error al agregar bajas a gastos por categoría: {e_bajas}")
            
            return gastos
        except Exception as e:
            print(f"Error al obtener gastos por categoría: {e}")
            return {}

    def _generar_recomendaciones_gastos(self, gastos_por_categoria, total_gastos):
            """Genera recomendaciones inteligentes basadas en los gastos"""
            recomendaciones = []
            
            if not gastos_por_categoria:
                return [_("No hay suficientes datos para generar recomendaciones.")]
            
            # Encontrar la categoría con mayor gasto
            categoria_mayor = max(gastos_por_categoria.items(), key=lambda x: x[1])
            porcentaje_mayor = (categoria_mayor[1] / total_gastos * 100) if total_gastos > 0 else 0
            
            # Recomendación basada en la categoría con mayor gasto
            if porcentaje_mayor > 50:
                recomendaciones.append(_("La categoría '%(cat)s' representa el %(pct).1f%% de tus gastos totales. Considera optimizar esta área.") % {'cat': categoria_mayor[0].replace('_', ' ').title(), 'pct': porcentaje_mayor})
            
            # Recomendación si hay muchas categorías con montos similares
            if len(gastos_por_categoria) >= 5:
                recomendaciones.append(_("Tus gastos están distribuidos en múltiples categorías. Esto indica una buena diversificación."))
            
            # Recomendación general de análisis
            if total_gastos > 1000000:  # Si los gastos superan 1 millón
                recomendaciones.append(_("Tus gastos totales son significativos. Recomendamos revisar contratos y negociar mejores términos con proveedores."))
            
            # Recomendación de categorías específicas
            categorias_altas = {cat: monto for cat, monto in gastos_por_categoria.items() if monto > total_gastos * 0.2}
            for cat, monto in categorias_altas.items():
                if cat not in [categoria_mayor[0]]:
                    porcentaje = (monto / total_gastos * 100)
                    recomendaciones.append(_("La categoría '%(cat)s' representa el %(pct).1f%% de tus gastos. Vale la pena revisarla.") % {'cat': cat.replace('_', ' ').title(), 'pct': porcentaje})
            
            if not recomendaciones:
                recomendaciones.append(_("Tus gastos parecen estar bien distribuidos. Continúa con el monitoreo regular."))
            
            return recomendaciones[:4]  # Máximo 4 recomendaciones
        
        
    def _agregar_analisis_flujo_tesoreria(self, elements, datos):
        """Agrega el análisis de flujo al reporte"""
        metricas = datos['metricas']
        
        _positivo = _('positivo') if metricas['flujo_neto_total'] >= 0 else _('negativo')
        _pct_dias = (metricas['dias_positivos']/metricas['dias_analizados']*100) if metricas['dias_analizados'] > 0 else 0
        analisis_texto = _(
            "<b>Análisis de Flujo:</b><br/>"
            "- El flujo neto del período es <b>%(estado)s</b>.<br/>"
            "- El %(pct)s%% de los días tuvo flujo positivo.<br/>"
            "- El saldo de caja final es de <b>$%(saldo)s</b>."
        ) % {
            'estado': _positivo,
            'pct': f"{_pct_dias:.1f}",
            'saldo': f"{metricas['saldo_final']:,.0f}",
        }
        elements.append(Paragraph(analisis_texto, self.styles['Normal']))

    def _agregar_detalle_movimientos_tesoreria(self, elements, datos):
        """Agrega el detalle de movimientos al reporte"""
        movimientos = datos['movimientos']
        
        if not movimientos:
            elements.append(Paragraph(_("No hay movimientos para mostrar."), self.styles['Normal']))
            return

        # Crear tabla de movimientos
        data = [[_('Fecha'), _('Concepto'), _('Referencia'), _('Ingresos'), _('Egresos'), _('Saldo')]]
        saldo_acumulado = 0

        for movimiento in movimientos:
            fecha, concepto, referencia, ingresos, egresos, tipo = movimiento
            saldo_acumulado += ingresos - egresos
            data.append([
                fecha.strftime('%d/%m/%Y'),
                concepto,
                referencia or '-',
                f"${ingresos:,.0f}" if ingresos > 0 else "$0",
                f"${egresos:,.0f}" if egresos > 0 else "$0",
                f"${saldo_acumulado:,.0f}"
            ])

        # Totales (fuera del for, una sola vez)
        total_ingresos = sum(mov[3] for mov in movimientos)
        total_egresos = sum(mov[4] for mov in movimientos)
        data.append([
            _('TOTALES'), '', '', 
            f"${total_ingresos:,.0f}", 
            f"${total_egresos:,.0f}", 
            f"${saldo_acumulado:,.0f}"
        ])

        # Crear y agregar tabla (fuera del for, una sola vez)
        tabla = Table(data, colWidths=[0.8*inch, 2.2*inch, 1.2*inch, 1.0*inch, 1.0*inch, 1.2*inch])
        tabla.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('FONTNAME', (0, 1), (-1, -2), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 7),
            ('ALIGN', (0, 1), (2, -1), 'LEFT'),
            ('ALIGN', (3, 1), (-1, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('BACKGROUND', (0, 1), (-1, -2), colors.HexColor('#f8f9fa')),
            ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#34495e')),
            ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, -1), (-1, -1), 8),
        ]))
        elements.append(tabla)

    def _agregar_recomendaciones_tesoreria(self, elements, datos):
        """Agrega recomendaciones estratégicas basadas en el análisis"""
        metricas = datos['metricas']
        recomendaciones = []

        # Análisis de saldo
        if metricas['saldo_final'] < 0:
            recomendaciones.append("• " + _("<b>Atención:</b> Saldo negativo detectado. Se recomienda revisar gastos operativos y considerar ajustes en el flujo de efectivo."))
        elif metricas['saldo_final'] < 100000:  # Umbral ajustable según tu negocio
            recomendaciones.append("• " + _("<b>Monitoreo:</b> Saldo bajo identificado. Se sugiere vigilancia cercana del flujo de caja en los próximos días."))

        # Análisis de consistencia de flujo
        if metricas['dias_analizados'] > 0:
            porcentaje_positivo = (metricas['dias_positivos'] / metricas['dias_analizados']) * 100
            if porcentaje_positivo < 50:
                recomendaciones.append("• " + _("<b>Oportunidad:</b> Menos de la mitad de los días muestran flujo positivo. Evaluar estrategias para mejorar la consistencia de ingresos."))
            elif porcentaje_positivo > 80:
                recomendaciones.append("• " + _("<b>Fortalecimiento:</b> Alta consistencia en flujos positivos. Considerar oportunidades de reinversión o crecimiento."))

        # Recomendación general basada en el volumen
        if metricas['total_movimientos'] < 10:
            recomendaciones.append("• " + _("<b>Observación:</b> Baja actividad transaccional en el período. Validar completitud de registros."))
        
        # Mensaje final positivo si no hay alertas críticas
        if not recomendaciones:
            recomendaciones.append("• " + _("<b>Estabilidad:</b> La posición de tesorería se mantiene estable. Continuar con las prácticas actuales de gestión."))

        # Agregar todas las recomendaciones
        for rec in recomendaciones:
            elements.append(Paragraph(rec, self.styles['Normal']))

        # ========================================== NUEVAS FUNCIONES PARA REPORTE UNIFICADO DE TESORERÍA ===========================================

    def _obtener_datos_tesoreria_combinados(self, panaderia_id, fecha_inicio, fecha_fin):
        """Obtiene datos combinados de tesorería - CON FILTRO MULTI-TENANT"""
        try:
            # ✅ FILTRAR POR TENANT
            movimientos = self._obtener_movimientos_periodo(panaderia_id, fecha_inicio, fecha_fin)
            flujo_data = self._obtener_flujo_caja_periodo(panaderia_id, fecha_inicio, fecha_fin)
            
            # Calcular totales
            total_ingresos = sum(m[3] for m in movimientos) if movimientos else 0
            total_egresos = sum(m[4] for m in movimientos) if movimientos else 0
            saldo_final = total_ingresos - total_egresos
            
            return {
                'movimientos': movimientos,
                'flujo_data': flujo_data,
                'total_ingresos': total_ingresos,
                'total_egresos': total_egresos,
                'saldo_final': saldo_final,
                'total_movimientos': len(movimientos) if movimientos else 0
            }
        except Exception as e:
            print(f"Error al obtener datos de tesorería: {e}")
            return {
                'movimientos': [],
                'flujo_data': [],
                'total_ingresos': 0,
                'total_egresos': 0,
                'saldo_final': 0,
                'total_movimientos': 0
            }

    def _agregar_resumen_ejecutivo_tesoreria(self, elements, datos):
        """Agrega el resumen ejecutivo al reporte"""
        metricas = datos['metricas']
        
        _pct_dias_pos = (metricas['dias_positivos']/metricas['dias_analizados']*100) if metricas['dias_analizados'] > 0 else 0
        resumen_texto = _(
            "<b>Total Ingresos:</b> $%(ingresos)s<br/>"
            "<b>Total Egresos:</b> $%(egresos)s<br/>"
            "<b>Saldo Final:</b> $%(saldo)s<br/>"
            "<b>Flujo Neto Total:</b> $%(flujo)s<br/>"
            "<b>Días Analizados:</b> %(dias)s<br/>"
            "<b>Días con Flujo Positivo:</b> %(dias_pos)s (%(pct_pos)s%%)<br/>"
            "<b>Total Movimientos:</b> %(total_mov)s"
        ) % {
            'ingresos': f"{metricas['total_ingresos']:,.0f}",
            'egresos': f"{metricas['total_egresos']:,.0f}",
            'saldo': f"{metricas['saldo_final']:,.0f}",
            'flujo': f"{metricas['flujo_neto_total']:,.0f}",
            'dias': metricas['dias_analizados'],
            'dias_pos': metricas['dias_positivos'],
            'pct_pos': f"{_pct_dias_pos:.1f}",
            'total_mov': metricas['total_movimientos'],
        }
        elements.append(Paragraph(resumen_texto, self.styles['Normal']))

    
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
            doc.build(story)
            buffer.seek(0)
            return buffer.getvalue()
            
        except Exception as e:
            print(f"Error en generar_reporte_tesoreria_unificado: {e}")
            import traceback
            traceback.print_exc()
            raise
        
    # =========================================================================
    # FASE D2 — Historial de Pagos y Depósitos (export PDF)
    # =========================================================================

    def generar_reporte_historial_pagos(self, panaderia_id, fecha_inicio, fecha_fin,
                                         categoria='', proveedor_id=''):
        """Genera PDF del historial de pagos (PagoIndividual) con filtros opcionales."""
        from models import PagoIndividual, Proveedor
        

        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=1*inch)
        elements = []

        elements.append(Paragraph(self.nombre_empresa, self.estilo_titulo))
        elements.append(Paragraph(_("HISTORIAL DE PAGOS"), self.estilo_titulo))
        elements.append(Paragraph(
            _('Período: %(ini)s a %(fin)s') % {'ini': fecha_inicio, 'fin': fecha_fin},
            self.styles['Normal']
        ))
        elements.append(Spacer(1, 15))

        # --- Filtros aplicados (informativo) ---
        filtros_texto = []
        if categoria:
            filtros_texto.append(_("<b>Categoría:</b> %(val)s") % {'val': categoria})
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

        pagos = query.order_by(
            PagoIndividual.fecha_pago.asc(),
            PagoIndividual.id.asc()
        ).all()

        if not pagos:
            elements.append(Paragraph(
                _("No hay pagos para el período y filtros seleccionados."),
                self.styles['Normal']
            ))
        else:
            # --- KPIs ---
            total_monto = sum(float(p.monto or 0) for p in pagos)
            total_cantidad = len(pagos)
            promedio = total_monto / total_cantidad if total_cantidad > 0 else 0

            kpi_data = [
                [_('Total Pagado'), _('Cantidad de Pagos'), _('Promedio por Pago')],
                [f"${total_monto:,.0f}", f"{total_cantidad}", f"${promedio:,.0f}"]
            ]
            kpi_tabla = Table(kpi_data, colWidths=[2.0*inch, 2.0*inch, 2.0*inch])
            kpi_tabla.setStyle(TableStyle([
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
            elements.append(kpi_tabla)
            elements.append(Spacer(1, 20))

            # --- Desglose por categoría ---
            desglose = query.with_entities(
                PagoIndividual.categoria,
                func.sum(PagoIndividual.monto).label('total'),
                func.count(PagoIndividual.id).label('cantidad')
            ).group_by(PagoIndividual.categoria).order_by(
                func.sum(PagoIndividual.monto).desc()
            ).all()

            if desglose:
                elements.append(Paragraph(_("DESGLOSE POR CATEGORÍA"), self.estilo_subtitulo))
                desg_data = [[_('Categoría'), _('Cantidad'), _('Total')]]
                for cat, tot, cant in desglose:
                    desg_data.append([
                        (cat or '-').replace('_', ' ').title(),
                        str(int(cant or 0)),
                        f"${float(tot or 0):,.0f}"
                    ])
                desg_tabla = Table(desg_data, colWidths=[3.0*inch, 1.5*inch, 1.5*inch])
                desg_tabla.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 9),
                    ('ALIGN', (0, 0), (0, -1), 'LEFT'),
                    ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
                    ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 1), (-1, -1), 8),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8f9fa')),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ]))
                elements.append(desg_tabla)
                elements.append(Spacer(1, 20))

            # --- Detalle de pagos (sin paginar) ---
            elements.append(Paragraph(_("DETALLE DE PAGOS"), self.estilo_subtitulo))

            det_data = [[_('Fecha'), _('Categoría'), _('Concepto'), _('Método'), _('Monto')]]
            for p in pagos:
                det_data.append([
                    p.fecha_pago.strftime('%d/%m/%Y') if p.fecha_pago else '-',
                    (p.categoria or '-').replace('_', ' ').title(),
                    ((p.concepto or p.descripcion or '-'))[:40],
                    (p.metodo_pago or '-'),
                    f"${float(p.monto or 0):,.0f}"
                ])
            det_data.append([
                'TOTAL', '', '', '',
                f"${total_monto:,.0f}"
            ])

            det_tabla = Table(
                det_data,
                colWidths=[0.8*inch, 1.3*inch, 2.2*inch, 1.0*inch, 1.0*inch],
                repeatRows=1
            )
            det_tabla.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 8),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('FONTNAME', (0, 1), (-1, -2), 'Helvetica'),
                ('FONTSIZE', (0, 1), (-1, -1), 7),
                ('ALIGN', (0, 1), (2, -1), 'LEFT'),
                ('ALIGN', (3, 1), (-1, -1), 'RIGHT'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('BACKGROUND', (0, 1), (-1, -2), colors.HexColor('#f8f9fa')),
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#34495e')),
                ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, -1), (-1, -1), 8),
            ]))
            elements.append(det_tabla)

        elements.append(Spacer(1, 30))
        elements.append(Paragraph(
            _('Generado el: %(fecha)s') % {'fecha': datetime.now().strftime('%d/%m/%Y %H:%M')},
            ParagraphStyle('Footer', parent=self.styles['Normal'],
                           fontSize=8, textColor=colors.gray)
        ))

        doc.build(elements)
        buffer.seek(0)
        return buffer

    def generar_reporte_historial_depositos(self, panaderia_id, fecha_inicio, fecha_fin,
                                             banco='', estado=''):
        """Genera PDF del historial de depósitos bancarios (DepositoBancario) con filtros opcionales."""
        from models import DepositoBancario
        

        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=1*inch)
        elements = []

        elements.append(Paragraph(self.nombre_empresa, self.estilo_titulo))
        elements.append(Paragraph(_("HISTORIAL DE DEPÓSITOS BANCARIOS"), self.estilo_titulo))
        elements.append(Paragraph(
            _('Período: %(ini)s a %(fin)s') % {'ini': fecha_inicio, 'fin': fecha_fin},
            self.styles['Normal']
        ))
        elements.append(Spacer(1, 15))

        # --- Filtros aplicados (informativo) ---
        filtros_texto = []
        if banco:
            filtros_texto.append(_("<b>Banco:</b> %(val)s") % {'val': banco})
        if estado:
            filtros_texto.append(_("<b>Estado:</b> %(val)s") % {'val': estado})
        if filtros_texto:
            elements.append(Paragraph(" | ".join(filtros_texto), self.styles['Normal']))
            elements.append(Spacer(1, 10))

        # --- Query base (mismos filtros que la vista HTML) ---
        query = DepositoBancario.query.filter(
            DepositoBancario.panaderia_id == panaderia_id,
            DepositoBancario.fecha_deposito >= fecha_inicio,
            DepositoBancario.fecha_deposito <= fecha_fin
        )
        if banco:
            query = query.filter(DepositoBancario.banco == banco)
        if estado:
            query = query.filter(DepositoBancario.estado == estado)

        depositos = query.order_by(
            DepositoBancario.fecha_deposito.asc(),
            DepositoBancario.id.asc()
        ).all()

        if not depositos:
            elements.append(Paragraph(
                _("No hay depósitos para el período y filtros seleccionados."),
                self.styles['Normal']
            ))
        else:
            total_monto = sum(float(d.monto or 0) for d in depositos)
            total_cantidad = len(depositos)
            promedio = total_monto / total_cantidad if total_cantidad > 0 else 0

            kpi_data = [
                [_('Total Depositado'), _('Cantidad de Depósitos'), _('Promedio por Depósito')],
                [f"${total_monto:,.0f}", f"{total_cantidad}", f"${promedio:,.0f}"]
            ]
            kpi_tabla = Table(kpi_data, colWidths=[2.0*inch, 2.0*inch, 2.0*inch])
            kpi_tabla.setStyle(TableStyle([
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
            elements.append(kpi_tabla)
            elements.append(Spacer(1, 20))

            # --- Desglose por banco ---
            desglose = query.with_entities(
                DepositoBancario.banco,
                func.sum(DepositoBancario.monto).label('total'),
                func.count(DepositoBancario.id).label('cantidad')
            ).group_by(DepositoBancario.banco).order_by(
                func.sum(DepositoBancario.monto).desc()
            ).all()

            if desglose:
                elements.append(Paragraph(_("DESGLOSE POR BANCO"), self.estilo_subtitulo))
                desg_data = [[_('Banco'), _('Cantidad'), _('Total')]]
                for b, tot, cant in desglose:
                    desg_data.append([
                        b or '-',
                        str(int(cant or 0)),
                        f"${float(tot or 0):,.0f}"
                    ])
                desg_tabla = Table(desg_data, colWidths=[3.0*inch, 1.5*inch, 1.5*inch])
                desg_tabla.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#34495e')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 9),
                    ('ALIGN', (0, 0), (0, -1), 'LEFT'),
                    ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
                    ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 1), (-1, -1), 8),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8f9fa')),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ]))
                elements.append(desg_tabla)
                elements.append(Spacer(1, 20))

            # --- Detalle de depósitos ---
            elements.append(Paragraph(_("DETALLE DE DEPÓSITOS"), self.estilo_subtitulo))

            det_data = [[_('Fecha'), _('Banco'), _('Referencia'), _('Método'), _('Monto')]]
            for d in depositos:
                det_data.append([
                    d.fecha_deposito.strftime('%d/%m/%Y') if d.fecha_deposito else '-',
                    d.banco or '-',
                    ((d.referencia or d.descripcion or '-'))[:25],
                    (d.metodo_deposito or '-'),
                    f"${float(d.monto or 0):,.0f}"
                ])
            det_data.append([
                'TOTAL', '', '', '',
                f"${total_monto:,.0f}"
            ])

            det_tabla = Table(
                det_data,
                colWidths=[0.8*inch, 1.5*inch, 2.0*inch, 1.0*inch, 1.0*inch],
                repeatRows=1
            )
            det_tabla.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 8),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('FONTNAME', (0, 1), (-1, -2), 'Helvetica'),
                ('FONTSIZE', (0, 1), (-1, -1), 7),
                ('ALIGN', (0, 1), (2, -1), 'LEFT'),
                ('ALIGN', (3, 1), (-1, -1), 'RIGHT'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                ('BACKGROUND', (0, 1), (-1, -2), colors.HexColor('#f8f9fa')),
                ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#34495e')),
                ('TEXTCOLOR', (0, -1), (-1, -1), colors.white),
                ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
                ('FONTSIZE', (0, -1), (-1, -1), 8),
            ]))
            elements.append(det_tabla)

        elements.append(Spacer(1, 30))
        elements.append(Paragraph(
            _('Generado el: %(fecha)s') % {'fecha': datetime.now().strftime('%d/%m/%Y %H:%M')},
            ParagraphStyle('Footer', parent=self.styles['Normal'],
                           fontSize=8, textColor=colors.gray)
        ))

        doc.build(elements)
        buffer.seek(0)
        return buffer