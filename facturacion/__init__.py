"""Facturación electrónica."""


def facturacion_electronica_disponible():
    """
    Indica si el sistema ya puede enviar facturas a la DIAN.

    Devuelve False mientras no exista un proveedor conectado: así ninguna
    panadería puede activar la opción ni entregar documentos sin validez.
    """
    return False
