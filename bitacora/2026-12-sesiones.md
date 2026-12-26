# 📅 Bitácora de Sesiones — Diciembre 2026

## Sesión 1 de Diciembre, 2026 — Migración Módulo Activos Fijos y Financiero (Fase G-Responsive)

**Contexto:** Se retomó la Fase G-Responsive para migrar los templates que aún no estaban en `layout_erp.html`. Se priorizó el módulo de Activos Fijos (completo) y el Financiero (`gestion_financiera.html`), que eran los más críticos para el cierre de la fase.

**Logros principales:**
1. **Migración de 6 templates a `layout_erp.html`:**
   - `activos_fijos.html` (buscador y filtros reparados; ahora busca en todos los activos, no solo en 6).
   - `lista_activos.html` (tabla responsive y botones de acción).
   - `editar_activo.html` (formulario responsive).
   - `registrar_activo.html` (formulario con fecha automática y campo `metodo_pago` agregado).
   - `detalle_mantenimiento.html` (se corrigió un `</div>` faltante que rompía el layout).
   - `gestion_financiera.html` (CSS aislado, script globalizado, tabla responsive, modales al final).
2. **Reactivación del CSRF:**
   - Se volvió a `WTF_CSRF_ENABLED = True` en `app.py`.
   - Se restauró `csrf-auto-inject.js` en `_csrf_head.html`. Ahora todos los formularios y `fetch` envían el token.
   - Los formularios de registro y edición de activos ahora tienen su `<input type="hidden" name="csrf_token">` manual para evitar conflictos.
3. **Limpieza de UI:**
   - Se eliminaron los botones "Volver al Dashboard" innecesarios en los templates migrados (la casita del navbar cumple esa función).
4. **Diagnóstico de templates restantes:**
   - **42 templates** ya están en `layout_erp.html`.
   - **9 templates** pendientes de migrar: `dashboard.html`, `agregar_materia_prima.html`, `crear_receta.html`, `configurar_stock_producto.html`, `produccion_diaria.html`, `reporte_activos.html`, `reporte_produccion.html`, `stock_vitrina.html`, `ventas_periodo.html`.
   - **Standalone por diseño (NO migrar):** `login.html`, `punto_venta.html`, `recibo_pos.html`, `recuperar_password.html`, `solicitar_demo.html`.
   - **Parciales (NO migrar):** `secciones/*.html` (4 archivos).
   - **DT-BAJA:** `control_diario.html` (huérfano, no usado en `app.py`).
5. **Commits:**
   - `79cb903` — feat(responsive): migrar módulo activos fijos y reactivar CSRF.
   - `2c117fa` — docs(handoff): cierre sesión 10 Dic.

**Estado de la Fase G:** 42/42 templates de `layout_erp.html` (el resto son standalone o parciales). Quedan 9 templates pendientes de migrar (el más crítico es `dashboard.html`).

**Working tree:** Limpio (salvo `control_diario.html` que se dejó modificado para diagnosticar en otra sesión).

---

## Sesión 2 de Diciembre, 2026 (10-18 Dic) — Saldo bancario, contadores de ID y contraseñas en el log

**Contexto:** Antes de seguir con la Fase G-Responsive se revisaron los pendientes del módulo financiero. Al diagnosticar el saldo bancario aparecieron dos fallas de lógica, y al revisarlas, dos problemas más: contadores de ID atrasados en `tenant_1` y contraseñas escritas en el log. Todo se resolvió de raíz, para los tenants actuales y los futuros.

**Logros principales:**
1. **Pantalla legacy `control_diario` eliminada** (`347938c`). Se verificó que ninguna ruta, template ni JS la usaba antes de borrarla.
2. **Repetir un cierre de caja ya no duplica el saldo bancario** (`ff7c2a0`):
   - Nueva columna `registros_diarios.monto_aplicado_saldo` + índice único (panadería, fecha).
   - Al repetir un cierre, el saldo se corrige solo por la diferencia. El mensaje lo explica: "(este cierre ya había sumado $X y ahora suma $Y)".
   - `IntegrityError` se distingue por el nombre de la restricción (`uq_registros_diarios_panaderia_fecha`) y ya no se reporta todo como "doble clic".
   - Migración aplicada en tenant_1, 27, 31 y 34. `_test_tenant_schema.py` ✅ en los 4.
3. **El efectivo suma al saldo al conciliar su depósito, no en el cierre** (`ce94bae`). Regla de negocio acordada:
   - Cierre de caja: las **transferencias** suman al saldo al instante; el **efectivo no** (todavía no está en el banco).
   - Conciliar un depósito: **efectivo, cheque y otros** suman al saldo; **transferencia no** (ya sumó en el cierre).
   - Pagos: restan al saldo al instante.
   - `mover_saldo_banco()` es ahora el **único punto** que modifica el saldo (advisory lock por panadería). Nueva columna `depositos_bancarios.monto_aplicado_saldo` (NULL = sin conciliar o conciliado antes del 11 Dic).
   - Se quitó el selector `accion_efectivo` de `gestion_financiera.html` y se eliminó `GeneradorReportes.conciliar_deposito` (sin uso).
   - Verificado con 190 comprobaciones automáticas (4 tenants + tenant futuro simulado) y prueba de 5 pasos en navegador con tenant_34.
4. **Contadores de ID de `tenant_1` corregidos** (`32754cd`):
   - 22 de 41 contadores estaban atrasados (facturas, detalle_venta, pagos, depósitos, clientes...): el siguiente INSERT habría fallado por llave duplicada.
   - Causa: los datos antiguos se copiaron con sus ID puestos. Ya estaba así en el respaldo del 16 Sep. Los tenants nuevos no lo repiten (nacen vacíos).
   - `migrations/sql/2026-12-11_contadores_id.sql`: recorre todos los tenants y solo adelanta contadores atrasados. Idempotente. Resultado: 0 atrasados en los 4 tenants.
5. **Contraseñas fuera del log** (`37e0d4f`):
   - 8 líneas escribían contraseñas en texto plano en `logs/panaderia.log` (crear tenant, crear super/cajero, reseteo, generador y el mensaje `SaaS:` de `/crear_cliente`), más un `print` en `middleware_saas.py`.
   - Ahora el log dice que se generó, sin el valor. La contraseña se sigue mostrando en pantalla igual que antes (flujos de dev_master, Mi Perfil y Gestión de Usuarios sin cambios).
   - Probado en navegador: crear tenant, entrar, resetear desde dev_master, entrar con la nueva.
   - Las 42 contraseñas que ya estaban en `logs/panaderia.log` se reemplazaron por `[OCULTA]` (servidor apagado, resto del archivo verificado idéntico). El log está en `.gitignore`: nunca estuvo en GitHub.

**Lecciones:**
- `nextval()` **no se deshace con ROLLBACK**: las pruebas que insertan filas gastan números de ID reales. En pruebas, guardar el contador y restaurarlo con `ALTER SEQUENCE` (que sí se deshace).
- No escribir en el log mensajes completos que puedan contener una contraseña (el caso `SaaS: {mensaje}` se escapó a la primera revisión y apareció en la prueba real).

**DTs nuevas anotadas en HANDOFF (sección 7):** fecha UTC con `toISOString()`, conciliación sin el día de corte, editar depósito sin fecha/banco, integridad de `tenant_1`, `url_for('ventas')`, flash duplicado, "Panadería Semillas" fijo, `/api/cierre_diario` inexistente, reutilización de ID de tenants, `panaderias` sin contador, saldo demo de tenant_27.

**Tenants:** `tenant_38` (prueba) creado y eliminado. `tenant_35` ("pan contrase") creado el 18 Dic para probar el log: es de prueba y se puede borrar.

**Commits:** `347938c`, `ff7c2a0`, `ce94bae`, `32754cd`, `37e0d4f`.

**Working tree:** limpio.

---

## Sesión 3 de Diciembre, 2026 (18-26 Dic) — Responsive cerrado, Recetas, Producción/tortas y Reportes profesionales

**Contexto:** Se cerró la Fase G-Responsive y, al revisar cada pantalla, se rehicieron con cifras reales las de Recetas, Producción y Reportes. Regla de la sesión: diagnóstico primero y aprobación de Mauricio antes de cualquier cambio; todo aplica a tenants actuales y futuros.

**Logros principales:**
1. **Seguridad y responsive (18-19 Dic):** Gestión de Clientes exclusiva de super_admin (`070ee88`). Dashboard en el layout (`66d544b`). CSS aislado en ~20 pantallas (materias primas, recetas, proveedores, cierre de caja, factura electrónica, mantenimientos…). Flash duplicados fuera de 14 pantallas (`0c1219b`). Factura electrónica sin enviar a la DIAN ya no se muestra como válida (`56249f8`).
2. **Recetas (20 Dic):** el precio real de la receta es el que cobra el POS; el costo, el margen y el precio teórico nunca lo cambian solos (`8f6a18d`). Aviso de utilidad real vs deseada (`6b8b8e1`). Toppings al verificar y descontar en producción (`b36addf`). Merma, costo unitario y punto de equilibrio corregidos; recetas existentes recalculadas con respaldo (`b570cde`). Validaciones y nombre/categoría sincronizados con el POS (`12e2387`).
3. **Producción y tortas (20-23 Dic):** ordenar desde las alertas y confirmar lo que salió (`f98afe6`); moldes (`ae54ceb`); "Partir torta" en porciones, deshacer corte (`30798c0`, `56ae9f9`); varios tamaños de una torta (`7d6989a`); vitrina por categorías (`073e548`); `produccion_diaria` en el layout (`30f3988`); reporte de producción compacto (`bd16ed6`); configurar cantidades en vitrina más simple (`ddff91e`).
4. **Reportes operativos (19-24 Dic):** "¿Qué debo producir?" agrupado por acción (`f2ceb3f`); ventas avanzado con datos reales (`3bf9890`, `b227c63`, `9709b03`); ventas por período con cifras reales y `stock_vitrina` retirado (`8005754`); activos con ficha por equipo (`4455440`, `b1aff52`); textos sin "IA/Machine Learning" (`10b69f8`); "¿Cómo está mi inventario?" reemplaza el PDF de inventarios (`131930d`).
5. **Botones que no funcionaban (`1cf4467`):** `reportes.html`, `mi_perfil.html` y `ventas_del_dia.html` ponían su JS en `{% block extra_js %}`, que `layout_erp.html` no tiene desde `8f663f0` (1 Dic). Retirados además ~1.400 líneas de PDFs viejos de `reportes.py`.
6. **Sección Contable profesional (24-26 Dic):**
   - Estado de Resultados (ventas netas − costo de ventas − gastos operacionales − otros gastos) y Tesorería (flujo de efectivo) desde una sola fuente: `_datos_contables_periodo` (`b7c1e18`). Pagos a proveedores de materias primas se informan sin sumar (no duplicar compras).
   - Conciliación bancaria con partidas conciliatorias y antigüedad; Análisis de Gastos con participación (`9112036`). Flujo de Caja y Libro Diario retirados (fallaban y no tenían botón).
   - Encabezado fiscal con los datos de Configuración → Facturación, firmas de representante legal y contador, y aclaración de que no sustituye estados certificados.
   - Historiales de pagos (proveedor, N° factura) y depósitos (estado; anulados no suman) (`48de118`).
   - Consecutivo real `TIPO-AÑO-000001` por panadería, reinicio anual, sin huecos: tabla `documentos_emitidos` con restricción única y bloqueo por panadería y tipo; el número se confirma solo si el PDF se genera (`c771e03`).
7. **POS:** `url_for('ventas')` (inexistente) cambiado por `punto_venta` en 6 redirecciones de error; `/producir_receta` y `produccion.html` retirados (`4c64005`, `02befcb`).
8. **tenant_1 en cero (BD local, 26 Dic):** respaldo `../backups_bd/antes_limpieza_tenant1_20261226_0830.dump` (esquemas tenant_1 y public). Borrados 377 registros (otras panaderías + datos de prueba) en una sola transacción, ensayada antes. Quedan la panadería, 3 usuarios, 4 categorías, contadores del POS y configuración; nombre de Facturación → "Panadería Principal". Verificado: `_test_tenant_schema.py 1` OK; dev_master, admin_1 y tenant_27 abren sus pantallas.

9. **Fechas, depósitos y BD (26 Dic):** `fechaLocalISO()` en `static/js/fecha-local.js`: "hoy" con la hora de la panadería, no UTC (`5f62131`). Editar un depósito guarda fecha y banco (`cd032e7`). 70 llaves foráneas faltantes agregadas a los tenants antiguos con `migrations/sql/2026-12-26_llaves_foraneas.sql` (`52c0fea`).
10. **Punto de Venta (26 Dic):**
   - Método de pago: desde `41c8faa` el radio oculto del celular (siempre efectivo) pisaba lo elegido; ahora computador, tableta y celular envían lo elegido (`eea82ce`). La transferencia NO suma sola al banco: se suma a mano en el cierre de caja (decisión de Mauricio).
   - Donación / consumo interno: sin número POS, `CI-AÑO-000001`, tipo INTERNO, comprobante valorado al costo con firmas. Calculadora de cambio solo con efectivo. Montos con formato de moneda (`5d11160`).
   - Categorías reales en el POS (Pastelería no aparecía) y lector de código de barras: escanear un externo vendía otro producto; ahora busca propios y externos, el cajero puede escanear, funciona en el buscador y no roba el cursor (`5d11160`).
   - Código muerto retirado: 913 líneas de `pos-moderno.js`, `/api/calcular_precio_receta`, `calcular_precio_venta`, `factura.html`.
11. **Productos Externos:** escáner para compras (abre la compra con último precio y proveedor de siempre; código desconocido ofrece crear el producto).

**Lecciones:**
- Un bloque Jinja que el layout no define no da error: el contenido simplemente no aparece. Revisar `{% block %}` al migrar.
- Un "parche automático" que inserta `rollback()` en todos los `except` es peligroso: en un reporte con consecutivo deshace el número a mitad del PDF. Revisar cada bloque a mano.
- Verificar el commit con `git log --stat`: un commit entró solo con el archivo borrado y sin `app.py`.

**DTs nuevas anotadas en HANDOFF (sección 7):** migrar-produccion (ALTA, al desplegar), ConfiguracionProduccion sin panaderia_id, calcular_precio_receta sin uso, filtro `round`, unidad de stock de ingredientes, ventas_avanzado "IA", `tenant_actual` en dashboard, NIT vacío, labels de produccion_diaria, `</div>` de gestion_financiera, categorías "Pan" duplicadas, licencia de tenant_1.

**⚠️ Producción:** correr `python _migrar_tenants.py` al desplegar y diagnosticar tenant_1 del servidor antes de limpiarlo.

**Commits:** `66d544b` … `5d11160` (70 commits; lista en HANDOFF sección 6) + commit de cierre (código muerto y escáner de compras).

**Working tree:** limpio.

---
