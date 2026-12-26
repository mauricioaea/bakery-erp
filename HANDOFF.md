# 🗂️ CONTEXTO MAESTRO — PanaderíaPro (Bakery ERP) — v9.28

**Última actualización:** 26 de Diciembre, 2026
**Último commit:** `02befcb` (fix(pos): url_for punto_venta y retiro de la ruta producir_receta)
**HANDOFF anterior:** `HANDOFF_v9.5.md` (histórico congelado, ver raíz del proyecto)
**Bitácoras históricas:** `bitacora/2026-10-sesiones.md`, `bitacora/2026-11-sesiones.md`, `bitacora/2026-12-sesiones.md`
**Tenants de prueba:** `bitacora/tenants_prueba.md` (incluye `tenant_31` y `tenant_34`)

---

▼▼▼ INICIO DEL BLOQUE DE SESIONES (AQUÍ SE AGREGA LA SESIÓN NUEVA ARRIBA DEL TODO) ▼▼▼
**Sesión 18-26 Dic:** **Fase G-Responsive cerrada (todos los templates en el layout) + Recetas, Producción/tortas y Reportes rehechos con cifras reales + sección Contable profesional.** Gestión de Clientes exclusiva de super_admin (`070ee88`). CSS aislado en ~20 pantallas y flash duplicados fuera (`0c1219b`). Recetas: precio real = precio del POS, utilidad deseada, toppings al producir, merma/punto de equilibrio corregidos (`8f6a18d`…`12e2387`). Producción: moldes, partir tortas en porciones, varios tamaños, vitrina por categorías, `produccion_diaria` en el layout (`ae54ceb`…`ddff91e`). Reportes operativos sin textos de IA falsos y con cifras reales: ¿Qué debo producir?, ventas por período, activos, ¿Cómo está mi inventario? (`f2ceb3f`…`131930d`). Botones que no funcionaban por `{% block extra_js %}` inexistente en el layout (`1cf4467`). Contable: Estado de Resultados, Tesorería, Conciliación y Análisis de Gastos con lenguaje de contador, encabezado fiscal, firmas y consecutivo real por panadería (`b7c1e18`, `9112036`, `c771e03`); Flujo de Caja y Libro Diario retirados. Historiales de pagos/depósitos profesionales, anulados no suman (`48de118`). `url_for('ventas')` corregido y `/producir_receta` retirada (`4c64005`, `02befcb`). tenant_1 limpiado en la BD local (377 registros, con respaldo). POS 26 Dic: método de pago respeta lo elegido en cualquier dispositivo (`eea82ce`), comprobante de consumo interno/donación y calculadora solo con efectivo, categorías reales y lector de código de barras corregido (`5d11160`), código muerto retirado y escáner para compras de externos. ⚠️ En producción: correr `python _migrar_tenants.py` y `migrations/sql/2026-12-26_llaves_foraneas.sql`. Detalle: `bitacora/2026-12-sesiones.md` (Sesión 3).
**Sesión 10-18 Dic:** **Saldo bancario + contadores de ID + contraseñas en el log.** Eliminada la pantalla legacy `control_diario` (`347938c`). Repetir un cierre de caja ya no duplica el saldo: se corrige por la diferencia (`ff7c2a0`). Nueva regla: las transferencias del cierre suman al instante, el efectivo suma al **conciliar su depósito**, los pagos restan al instante; `mover_saldo_banco()` es el único punto que toca el saldo (`ce94bae`). 22 contadores de ID atrasados en `tenant_1` corregidos con migración para todos los tenants (`32754cd`). Las contraseñas ya no se escriben en el log (8 líneas) y las 42 que había en `logs/panaderia.log` se reemplazaron por `[OCULTA]` (`37e0d4f`). 11 DTs nuevas anotadas (sección 7). Detalle: `bitacora/2026-12-sesiones.md` (Sesión 2).
**Sesión 10 Dic:** **Migración Módulo Activos Fijos + Financiero (Fase G).** Se migraron a `layout_erp.html`: `activos_fijos`, `lista_activos`, `editar_activo`, `registrar_activo`, `detalle_mantenimiento` y `gestion_financiera`. Se reactivó el CSRF (`WTF_CSRF_ENABLED = True`) y se restauró `csrf-auto-inject.js` en `_csrf_head.html` (los formularios y fetch ahora envían el token). Fix del buscador de activos (ahora busca en todos los activos, no solo en 6). Fix del formulario de registro (faltaba `metodo_pago`). Se eliminaron botones "Volver al Dashboard" innecesarios. **DT-BAJA:** `control_diario.html` quedó sin migrar (huérfano, no usado en `app.py`), pendiente de diagnosticar/borrar. Commits: `79cb903` y `9435a15`.
**Sesión 1 Dic:** **Cierre Fase G-Responsive (parcial) + fixes POS + Login.** 
- POS: arreglado menú hamburguesa (div mal cerrado), scroll offcanvas (flexbox), 
  restaurado modal de venta (#confirmModal borrado en 41c8faa), botones visibles en escritorio.
- Login: responsive CSS (media queries), JS blindado, CSRF desactivado temporalmente 
  en app.py (WTF_CSRF_ENABLED = False). **NOTA DOCKER: reactivar en producción con HTTPS.**
- Migrados 6 templates de base.html a layout_erp.html: ventas_del_dia, baja_inventario, 
  historial_depositos, historial_pagos, mi_perfil, reportes.
- Nuevas utilidades: _auditoria_responsive.py, _auditoria_layouts.py, _auditoria_huerfanos.py.
- **Pendiente Fase G-Responsive:** 15 templates huérfanos con HTML completo 
  (control_diario, gestion_financiera, activos_fijos, dashboard, produccion_diaria, etc.).
- Commits: 7ca3e4b, 78e8453, f6e3b05, 8f663f0.
**Sesión 29 Nov:** **Cierre Fase G-Responsive (12/12).** Migración completa de los 12 templates restantes. Mejoras UX en POS: grid de 2 columnas en móvil, lógica del botón (+) arreglada (evita duplicación exponencial), offcanvas unificado con selector de pago/donación, código de barras oculto en móvil. **Bug pendiente:** El menú hamburguesa del POS se despliega pero no se contrae (DT-MEDIA-Menu-hamburguesa-POS). Commits: `55c38c4` a `41c8faa` (sin commitear cambios locales del menú).
**Sesión 20 Nov:** DT-Fase G-Responsive (Parte 2). Migración masiva de 37 templates fáciles al `layout_erp.html`. ... Se estandarizó el uso de lupa en buscadores, se eliminaron botones redundantes ("Volver al Dashboard"), se cargó Chart.js globalmente y se aisló el CSS de facturas/recibos para no romper el layout. Commits: `a8b0374` a `829cd26`.

**Sesión 16 Nov:** DTs BAJAS de Fase C/E. C-3-resto: implementada feature de healthcheck (`/api/health`) + mapeo de 4 columnas al ORM. C-4, C-6, E-5: cerradas como falso positivo (columnas ya alineadas ORM ↔ BD). Commit: `34b449e`.
**Sesión 15 Nov:** Cierre de DT-Fase F-I18N (traducciones cruzadas corregidas a mano), `docs/ESTRUCTURA_TENANT.md` creado (42 tablas), y DT-Fase F-BAK (81 archivos `.bak` movidos a `_BACKUP_BAKS`). Commits: `e2333cc`, `8f7e227`, `6ddcc91`.
**Sesión 14 Nov:** Fase F (parte 2). 3 DTs cerradas: C-2 parcial (7 columnas muertas), C-5 (panaderia_id), C-3 parcial (idioma en DDL). Bug preexistente (bloque vacío en crear_tablas_en_orden) y bug del recibo POS (moneda hardcodeada) fixeados. Test de moneda con decimales (florín ANG) exitoso. Commits: `179fb0b`, `d8f703d`, `34dbc84`.

**Sesión 13 Nov:** Fase F (parte 1). 7 DTs cerradas: B-1 (`_test_tenant_schema.py`), B-2/B-3 (centralizar DDL + eliminar auto-reparación en runtime), B-4 (`_cleanup_tenants_huerfanos.py`), E-1 (cierre diario legacy eliminado, 563 líneas), E-2/E-4 (no reproducido). Commits: `15bc439`, `6905d84`, `9ad0030`, `99bb28f`.
**Sesión 12 Nov:** Fases A + B + C (auditorías de alineación ORM ↔ BD ↔ modelo) 100% cerradas. DT-Fase C-1 (`total_anulaciones` faltaba en DDL de `crear_tenant_saas()`) resuelta y validada empíricamente con `tenant_34`. Commit `1ef3579`.
**Sesión 12 Nov (tarde):** Fase E cerrada (`tenant_34` smoke test completo: login → POS → venta → anulación → producción → reportes → PDFs). Bug A no reproducido. Bug `HistorialInventario` de producto fixeado (`9b71016`). 6 DTs nuevas de Fase E.
**Sesión 11 Nov (noche):** CRÍTICA-2 (`d32a7f3`) + MEDIA-F2.5 (`e50f992`) cerradas. Fase D 100% cerrada.
**Sesión 11 Nov (tarde/noche):** MEDIA-BAJA (cierre jornada) + limpieza JS huérfano. Commit `7ce0156`.
**Sesión 11 Nov (mañana):** DT-nueva-MEDIA (desconciliación + ANULADO + whitelist) 100% + DT-nueva-BAJA (endpoint huérfano). 6 commits: `6b5485f`, `17d0b83`, `5368b1a`, `a403c90`, `b0efa27`, `29a4e03`.
**Sesión 8 Nov (tarde):** DT-nueva-MEDIA-F2.6 reformulada a BAJA (falso positivo: werkzeug no ensucia `panaderia.log`). Código limpio, solo docs.
**Sesión 8 Nov:** F3 logging — hash de contraseña truncado. Commit `53fc3f3`. DT-nueva-MEDIA-logging-ruido cerrada al 100%.
**Sesión 7 Nov:** DT-nueva-MEDIA-logging-ruido (F1: `buscar_producto` + F1.5: `consultas_filtradas.py`). Commits `51000fc` + `68f8856`.
**Sesión 6 Nov:** Commit 2 COMPLETO — rediseño "menos es más" + filtro `?producto=` en `/reporte/ventas` + i18n en/pap. 5 commits.
**Sesión 5 Nov:** Fix CRÍTICA-4 (colisión IDs int/ext en Productos Populares) + Bug B (rotación <7d → "—") + IA KeyError. Commit `6e7dbbf`. Tenant_31 conservado.
**Sesión 4 Nov:** Fix MEDIA-BAJA (Ventas del Día no distingue donaciones). Commit `607ac75`.
**Sesión 3 Nov:** Fix MEDIA-ALTA (donaciones en "Ingresos") + auditoría completa de cadena financiera (15 fixes). Commit `8304a16`.
**Sesión 1 Nov (noche):** Fix CRÍTICA-1 (depósitos CONCILIADOS editables). Commit `5d289fd`.
**Sesión 1 Nov (mañana):** Fix de raíz `current_user` detached (`db.session.merge()` en `load_user`). Commit `6173cfe`.
**Sesión 31 Oct:** Feature Baja de Inventario + fix FK diferida en `crear_tenant_saas()`. Commits `ba48503` + `52696be`.
▲▲▲ FIN DEL BLOQUE DE SESIONES ▲▲▲

> Este archivo es **contexto actual** (liviano). Detalle de sesiones, tablas de DT resueltas y registros de features: `bitacora/`. Todo lo anterior al 1 Nov, completo: `HANDOFF_v9.5.md`.

---

▼▼▼ INICIO DE LA SECCIÓN 1 ▼▼▼
## 1️⃣ Información general y próximos pasos

- **Nombre:** PanaderíaPro (bakery-erp) — **Repo:** https://github.com/mauricioaea/bakery-erp
- **Estado:** v1.9.4 — **11/11 módulos completos (100%)** + i18n PDF/HTML 100% + Features Toppings, Anulación POS, Baja de Inventario, Commit 2 (rediseño Productos Populares), Tortas y porciones, y Reportes contables profesionales 100%.
- **Arquitectura:** Multi-tenant con PostgreSQL (un schema por tenant).
- **Seguridad:** Producción-ready (CSRF con tokens firmados + Origin/Referer). ✅ CRÍTICA-1 resuelta. ✅ CRÍTICA-2 resuelta (`d32a7f3`).
- **Observabilidad:** logger con rotación + `LOG_LEVEL` configurable vía `.env`. ✅ DT-nueva-MEDIA-logging-ruido cerrada al 100% (4 fases).
- **i18n:** es/en/pap operativos. Diccionarios Python pendientes (deuda baja).
- **Fases pre-Docker:** ✅ Fases A + B + C + D + E cerradas. Fase F parte 1 (13 Nov) y parte 2 (14 Nov) cerradas.

### 📋 Próximos pasos

1. **Producción (servidor):** correr `python _migrar_tenants.py` (sin la tabla `documentos_emitidos` los 6 reportes contables fallan) y `psql ... -f migrations/sql/2026-12-26_llaves_foraneas.sql` (leer los NOTICE: avisa si hay datos viejos huérfanos, no borra nada); luego diagnosticar `tenant_1` antes de limpiarlo allá.
2. **DTs MEDIAS:** al montar Docker, zona horaria del servidor (sección 7).
3. **Fase G — Dockerización** (~22-32 h).
4. **Features en espera (decisión de Mauricio):** factura electrónica (plan fases 0-4, proveedor intercambiable), encargos con abono, paso "Decorar"/nombre de Toppings.
▲▲▲ FIN DE LA SECCIÓN 1 ▲▲▲

---

▼▼▼ INICIO DE LA SECCIÓN 2 ▼▼▼
## 2️⃣ Stack y estructura

- **Backend:** Python 3.10+, Flask 3.1.2, SQLAlchemy 2.0, PostgreSQL 17.10 (puerto **5433**), Flask-Login, Flask-WTF, Werkzeug, ReportLab, Matplotlib, **Flask-Babel 4.0.0** + **Babel 2.18.0**, logging con `RotatingFileHandler`.
- **BD:** `panaderia_master` — credenciales en `.env` (la contraseña local de postgres está en `HANDOFF_v9.5.md`; ⚠️ no copiarla a documentos públicos).
- **Frontend:** HTML5/CSS3, JS vanilla, Bootstrap 5.1.3, Chart.js, Font Awesome 6.

**Archivos clave**
- `app.py` (~13.840 líneas), `models.py` (~3.500), `reportes.py` (~1.540, solo reportes contables vigentes), `seed_demo.py` + `seeds/`.
- Multi-tenant: `middleware_saas.py`, `tenant_decorators.py`, `tenant_context.py`, `security_utils.py`.
- `migrations/sql/` — scripts SQL versionados.
- `db/schema_tenant_canonical.sql` — **NUEVO** (Fase F): fuente única de verdad del DDL de un tenant (migración progresiva).
- `babel.cfg`, `locales/{es,en,pap}/LC_MESSAGES/messages.{po,mo}`.
- Utilidades: `_limpiar_fuzzy.py`, `_ver_untraducciones.py`, `_audit_schema.py`, `_test_jinja.py` (solo nombre, no ruta), `_test_mo.py`, `_test_descuento.py`.
- **Nuevas utilidades Fase F:** `_test_tenant_schema.py` (test ORM ↔ BD), `_migrar_tenants.py` (script de migración), `_cleanup_tenants_huerfanos.py` (limpieza de tenants huérfanos).
▲▲▲ FIN DE LA SECCIÓN 2 ▲▲▲

---

▼▼▼ INICIO DE LA SECCIÓN 3 ▼▼▼
## 3️⃣ Tenants

| ID | Nombre | Subdominio | Plan | Licencia | Estado | Notas |
|----|--------|-----------|------|----------|--------|-------|
| 1 | Panadería Principal | principal | basico | local | Producción | Casa de dev_master. **BD local en cero desde el 26 Dic** (377 registros de prueba/otras panaderías borrados; respaldo `../backups_bd/antes_limpieza_tenant1_20261226_0830.dump`). Los tenants nuevos NO copian datos de tenant_1. Producción: pendiente de diagnóstico. |
| 27 | **Panadería Demo** | panadería_demo | premium | nube_premium | Producción | Demo comercial, `demo2026`. `base_datos=tenant_27` (saneado `d32a7f3`). |
| 31 | **Diagnóstico Productos Populares** | diagnóstico_producto | basico | nube_basica | **Pruebas** | **Tenant de pruebas** (diagnóstico 5 Nov). Usuario `admin_31`. |
| 34 | **Test Fase C Fix** | test_fase_c_fix | basico | nube_basica | **Pruebas** | **Tenant virgen** (12 Nov), creado con `crear_tenant_saas()` fixeado. Usuario `admin_34`. |
| 35 | **pan contrase** | — | — | nube_premium | **Pruebas (temporal)** | Creado el 18 Dic para probar que el log no guarda contraseñas. **Se puede borrar.** (El ID 35 se reutilizó: ver DT-BAJA-reutilizacion-ID-tenant.) |

- **Producción real:** `tenant_1` + `tenant_27` (Demo, ~9.972 filas, `idioma = pap`).
- **Pruebas:** `tenant_31` + `tenant_34`.
- `public` tiene SOLO 3 tablas: `tenants`, `usuarios` (fallback `dev_master`), `configuracion_panaderia`.
- `idioma` vive en `tenant_X.configuracion_sistema` (`VARCHAR(5) NOT NULL DEFAULT 'es'`).
▲▲▲ FIN DE LA SECCIÓN 3 ▲▲▲

---

▼▼▼ INICIO DE LA SECCIÓN 4 ▼▼▼
## 4️⃣ Usuarios

- **Roles:** `super_admin` (dev_master, todos los tenants), `admin_cliente` (total en su tenant), `supervisor` (producción, recetas, MP, proveedores, reportes), `cajero` (POS y cierre).
- **Usuarios:** tenant 1 → `dev_master`, `admin`, `admin_1`. Tenant 27 → `admin_27`, `super_27`, `cajero_27`. Tenant 31 → `admin_31`, `super_31`, `cajero_31`. Tenant 34 → `admin_34`, `super_34`, `cajero_34`.
- **Demo:** todos los usuarios del tenant_27 usan **`demo2026`**. `admin_27` tiene nombre `Administrador Panadería Demo`.
- **Contraseñas:** `/mi_perfil` (✅ arreglado 1 Nov) y `POST /resetear_password/<id>`.
▲▲▲ FIN DE LA SECCIÓN 4 ▲▲▲

---

▼▼▼ INICIO DE LA SECCIÓN 5 ▼▼▼
## 5️⃣ Módulos y Features

**Módulos (11/11):**

| # | Módulo | Estado |
|---|--------|--------|
| 1 | Punto de Venta | ✅ (anulación + baja de inventario + donación con guard de rol) |
| 2 | Producción Diaria | ✅ (toppings) |
| 3 | Productos Externos | ✅ |
| 4 | Recetas y Fórmulas | ✅ (toppings) |
| 5 | Materias Primas | ✅ |
| 6 | Proveedores | ✅ |
| 7 | Gestión de Clientes (solo dev_master) | ✅ |
| 8 | Activos Fijos | ✅ |
| 9 | Gestión de Usuarios + Mi Perfil | ✅ |
| 10 | Gestión Financiera | ✅ (CRÍTICA-1 resuelta + desconciliación + ANULADO + auditoría) |
| 11 | Reportes Profesionales | ✅ (i18n 100% + donaciones separadas + rotación <7d + rediseño Productos Populares) |

**Features recientes (AQUÍ SE AGREGA EL COMMIT NUEVO ARRIBA DEL TODO):**
- **Reportes contables profesionales (24-26 Dic):** `b7c1e18` (Estado de Resultados + Tesorería), `9112036` (Conciliación + Análisis de Gastos; retirados Flujo de Caja y Libro Diario), `48de118` (historiales de pagos y depósitos), `c771e03` (consecutivo real `TIPO-AÑO-000001` por panadería, tabla `documentos_emitidos`). Una sola fuente de cifras: `GeneradorReportes._datos_contables_periodo`. Encabezado con los datos de Configuración → Facturación.
- **Reportes operativos con cifras reales (19-24 Dic):** `f2ceb3f` (¿Qué debo producir?), `b227c63`/`9709b03` (ventas avanzado), `8005754` (ventas por período; `stock_vitrina` retirado), `4455440`/`b1aff52` (activos), `10b69f8`, `131930d` (¿Cómo está mi inventario?), `1cf4467` (botones rotos + PDFs viejos).
- **Producción y tortas (20-23 Dic):** `f98afe6`, `ae54ceb` (moldes), `30798c0`/`56ae9f9` (partir tortas en porciones), `7d6989a` (varios tamaños), `073e548`, `27a38da`, `30f3988` (en layout), `bd16ed6`, `ddff91e`.
- **Recetas (20 Dic):** `aad1dd7`, `8f6a18d` (precio real = POS; el costo nunca cambia el precio solo), `6b8b8e1` (utilidad deseada), `b36addf` (toppings en producción), `b570cde`, `12e2387`.
- **Seguridad (18 Dic):** `070ee88` — rutas de Gestión de Clientes exclusivas de super_admin.
- **Seguridad — contraseñas fuera del log (18 Dic):** `37e0d4f`.
- **BD — contadores de ID de tenant_1 (17 Dic):** `32754cd` (`migrations/sql/2026-12-11_contadores_id.sql`).
- **Finanzas — saldo bancario (10-11 Dic):** `347938c` (eliminar `control_diario`), `ff7c2a0` (cierre repetido no duplica el saldo), `ce94bae` (efectivo suma al conciliar su depósito).
- **Fase G-Responsive (10 Dic):** `79cb903` (activos fijos + financiero + CSRF reactivado).
- **Fase G-Responsive (29 Nov):** `55c38c4` a `41c8faa` (migración 12 templates, mejoras UX POS, fix lógica carrito).
- **Fase F (14 Nov):** `179fb0b` (8 columnas muertas), `d8f703d` (idioma en DDL), `34dbc84` (bloque vacío + recibo POS con moneda dinámica).
- **Fase F (13 Nov):** `15bc439` (`_test_tenant_schema.py`), `6905d84` (DDL canónico + `_migrar_tenants.py` + eliminar auto-reparación en runtime), `9ad0030` (`_cleanup_tenants_huerfanos.py`), `99bb28f` (eliminar cierre diario legacy: 563 líneas).
- **Fase E + fix HistorialInventario (12 Nov):** `9b71016` — `OrdenProduccion.completar_produccion()` ahora registra movimiento de producto terminado en `HistorialInventario`.
- **Fase A+B+C (12 Nov):** `1ef3579` — DT-Fase C-1 resuelta (`total_anulaciones` en DDL de `cierres_diarios`).
- **CRÍTICA-2 + F2.5 (11 Nov noche):** `d32a7f3` + `e50f992` — `base_datos` saneado + `LOG_LEVEL` configurable.
- **Cierre jornada + JS huérfano (11 Nov):** `7ce0156` — código muerto eliminado + filtro `es_donacion`.
- **Depósitos bancarios (11 Nov):** `6b5485f`, `17d0b83`, `5368b1a`, `a403c90`.
- **Commit 2 — rediseño Productos Populares (6 Nov):** `320881b`, `5d8e2b4`, `b6a1908`, `e3b48e0`, `7ff556f`.
- **Fix CRÍTICA-4 + Bug B + IA (5 Nov):** `6e7dbbf`.
- **Fix MEDIA-BAJA (4 Nov):** `607ac75`.
- **Fix MEDIA-ALTA (3 Nov):** `8304a16`.
- **Fix CRÍTICA-1 (1 Nov):** `5d289fd`.
▲▲▲ FIN DE LA SECCIÓN 5 ▲▲▲

---

▼▼▼ INICIO DE LA SECCIÓN 6 ▼▼▼
## 6️⃣ Últimos commits (AQUÍ SE AGREGA EL COMMIT NUEVO ARRIBA DEL TODO)
```text
5d11160 feat(pos): comprobante de donacion, calculadora solo efectivo, categorias reales y lector de codigo de barras
a1dac0e fix(ui): nombre real de cada panaderia, textos ajenos y NIT vacio
eea82ce fix(pos): el metodo de pago y la donacion respetan lo elegido en cualquier dispositivo
52c0fea fix(bd): llaves foraneas faltantes en tenants antiguos
cd032e7 fix(depositos): editar un deposito guarda la fecha y el banco
5f62131 fix(fechas): "hoy" con la hora de la panaderia, no UTC
971269c refactor(produccion): retira /configurar_stock y /api/configuracion_stock
663d4e6 refactor(produccion): retira /configurar_stock y /api/configuracion_stock
a17f000 docs(handoff): HANDOFF v9.27 + bitacora sesion 3 Dic (18-26 Dic)
02befcb fix(pos): url_for punto_venta y retiro de la ruta producir_receta
4c64005 fix(pos): volver al Punto de Venta ante errores; retira /producir_receta
c771e03 feat(reportes): consecutivo real por panaderia en los reportes contables
48de118 fix(gestion-financiera): historiales de pagos y depositos profesionales; anulados no suman
9112036 fix(reportes): Conciliacion y Analisis de Gastos profesionales; retira Flujo de Caja y Libro Diario
b7c1e18 fix(reportes): Estado de Resultados y Tesoreria con criterio y lenguaje contable
1cf4467 fix(reportes): botones que no funcionaban, PDFs viejos y textos de IA
131930d feat(reportes): "Como esta mi inventario?" reemplaza el PDF de inventarios
10b69f8 fix(reportes): textos honestos, volver a Reportes y palabras claras
b1aff52 fix(activos): pantalla principal con cifras reales y textos claros
4455440 feat(activos): reporte con cifras reales y ficha de cada equipo
8005754 feat(reportes): ventas por periodo con cifras reales
ddff91e feat(produccion): pantalla de cantidades en vitrina mas simple
bd16ed6 feat(produccion): reporte de produccion compacto y ejecutivo
30f3988 feat(produccion): produccion diaria en el diseno general
ae9f602 fix(produccion): renglon de porciones en el consolidado de vitrina
27a38da feat(produccion): tarjetas mas limpias, productos sin configurar y consolidado imprimible
073e548 feat(produccion): vitrina por categorias, resumen y buscador
7d6989a feat(produccion): varios tamanos de una misma torta
56ae9f9 feat(produccion): deshacer corte, proyeccion con porciones y busqueda sin tildes
30798c0 feat(produccion): partir tortas en porciones
ae54ceb feat(recetas): elegir el molde y cuantos se llenan con la mezcla
f98afe6 fix(produccion): ordenar desde las alertas, elegir receta y confirmar lo que salio
12e2387 fix(recetas): validaciones y datos coherentes con el Punto de Venta
b570cde fix(recetas): unidades, costos y punto de equilibrio correctos
b36addf fix(produccion): los toppings cuentan al verificar y descontar materias primas
6b8b8e1 feat(recetas): comparar la utilidad real con la utilidad deseada
8f6a18d feat(recetas): el precio real de la receta es el que cobra el Punto de Venta
aad1dd7 fix(crear_receta): costos reales en pantalla y guardado sin perder datos
83c6530 fix(nuevo_mantenimiento): aislar CSS y guardar con el costo vacio
000f117 fix(mantenimientos): aislar CSS, estado del activo y tabla en movil
56249f8 fix(facturacion): no mostrar como valida una factura sin enviar a la DIAN
2854b28 fix(factura_electronica): aislar CSS, impresion limpia y boton XML
66d4bb5 fix(ventas_avanzado): barra de aprendizaje de la IA coherente
9709b03 feat(ventas_avanzado): resumen en una frase y alertas sin repetir
b227c63 feat(ventas_avanzado): plan de accion con datos reales y desempeno comparado
f2ceb3f feat(analisis_predictivo): reporte simple, agrupado por accion
303f27f fix(analisis_predictivo): corregir datos de proyeccion y riesgo
41dcc4e fix(analisis_predictivo): aislar CSS, graficas, PDF y movil
3bf9890 fix(ventas_avanzado): corregir datos del reporte
a7d15b0 fix(ventas_avanzado): aislar CSS, graficas completas, PDF y movil
859edbc fix(productos_populares): periodo y rotacion segun las fechas elegidas
faac47d fix(reportes): aislar productos_populares, su grafica y los PDF
eb74bb5 fix(cierre_caja): PDF sin la barra del sistema y tabla a todo el ancho
3682c61 fix(responsive): aislar CSS de cierre_caja para no afectar el layout
0c1219b fix(ui): quitar mensajes flash duplicados en 14 pantallas
f518ae1 fix(responsive): aislar CSS de proveedores para no afectar el layout
201cc1d fix(responsive): aislar CSS de editar_proveedor para no afectar el layout
fa3d2f6 fix(responsive): aislar CSS de agregar_proveedor para no afectar el layout
5870eb9 fix(responsive): aislar CSS de configurar_stock para no afectar el layout
51e496f fix(responsive): aislar CSS de recetas para no pintar la barra superior
2ad20f2 fix(responsive): aislar CSS de editar_materia_prima
f94b632 fix(responsive): aislar CSS de materias_primas y corregir su estructura
ac7ebe4 fix(responsive): aislar CSS de licencia_expirada para no romper el layout
f0e00db fix(responsive): aislar CSS de acceso_denegado para no romper el layout
b8f1ba3 feat(responsive): migrar agregar_materia_prima a layout_erp
6bda487 fix(responsive): barra superior en una fila con nombre largo en movil
5031096 fix(responsive): aislar CSS de suscripcion_vencida para no romper el layout
070ee88 fix(seguridad): rutas de Gestion de Clientes exclusivas de super_admin
66d544b feat(responsive): migrar dashboard a layout_erp y colorear avisos por tipo
115dc90 docs(handoff): HANDOFF v9.26 + bitacora sesion 2 Dic (10-18 Dic)
37e0d4f fix(seguridad): no escribir contraseñas en texto plano en el log
32754cd fix(bd): poner al dia los contadores de ID atrasados de tenant_1
ce94bae fix(finanzas): el efectivo suma al saldo al conciliar su deposito
ff7c2a0 fix(finanzas): repetir un cierre de caja ya no duplica el saldo bancario
347938c refactor(finanzas): eliminar pantalla legacy control_diario
a3a049a docs(bitacora): crear bitacora de diciembre 2026 y sesion 1
2c117fa docs(handoff): cierre sesion 10 Dic - modulo activos fijos y CSRF
79cb903 feat(responsive): migrar modulo de activos fijos y reactivar CSRF
...
829cd26 feat(responsive): ajustes finales en editar_materia_prima y factura
c91fd84 feat(responsive): optimizar suscripcion_vencida para movil
7eb52b9 fix(responsive): aislar CSS de factura_electronica para no romper el layout global
b4a76db fix(responsive): cargar Chart.js globalmente en layout y corregir sintaxis en ventas_avanzado
...
34b449e feat(saas): implementar healthcheck y control de versión (DT-Fase C-3-resto)
34b449e feat(saas): implementar healthcheck y control de versión (DT-Fase C-3-resto)
6ddcc91 chore(gitignore): agregar _BACKUP_BAKS/ a la lista de ignorados
8f7e227 docs(fase-f): agregar docs/ESTRUCTURA_TENANT.md
e2333cc fix(i18n): completar traducciones de tarjetas en reportes.html (en/pap)
34dbc84 fix(fase-f): bloque vacío en crear_tablas_en_orden + recibo POS con moneda
d8f703d fix(fase-f): agregar idioma al DDL de configuracion_sistema
179fb0b refactor(fase-f): eliminar 8 columnas muertas del DDL (Grupo 2)
99bb28f refactor(fase-f): eliminar cierre diario legacy (CierreDiario + endpoints + tabla)
9ad0030 feat(fase-f): _cleanup_tenants_huerfanos.py + .gitignore excepciones
6905d84 refactor(fase-f): eliminar auto-reparación de esquema en runtime + migraciones manuales
15bc439 feat(fase-f): _test_tenant_schema.py — test de verificación ORM ↔ BD
b798950 docs(handoff): Fase E cerrada + HistorialInventario producto fixeado
9b71016 fix(fase-e): registrar movimiento de producto en HistorialInventario al completar producción
17c1033 docs(bitacora): agregar sesión 12 Nov — Fases A/B/C cerradas
a314682 docs(handoff): HANDOFF v9.18 + bitácora sesión 12 Nov — Fases A/B/C cerradas
1ef3579 fix(fase-c): agregar total_anulaciones al DDL de cierres_diarios
a85e8d1 docs(handoff): actualizar roadmap a producción (Fases A/B/C antes de Docker)
02ed322 docs: HANDOFF v9.16 + bitácora sesión 11 Nov (noche) — Fase D cerrada
29a4e03 fix(reportes): corregir cierre de etiqueta <a> en boton Ver Reporte
b0efa27 refactor(reportes): renombrar reporte_ventas a reporte_ventas_periodo
a403c90 feat(depositos): desconciliacion con auditoria y control de rol
5368b1a feat(depositos): anulacion con motivo, auditoria visual y fix de totales
17d0b83 feat(depositos): auditoria de usuario_id en crear/editar/conciliar
6b5485f fix(depositos): whitelist de estados + auditoría (4 columnas nuevas)
7fd0cbd docs(handoff): F2.6 reformulada a BAJA — falso positivo
c36bbca docs: HANDOFF v9.13 + bitacora sesion 8 Nov (F3 logging cerrada)
53fc3f3 fix(logging): F3/3 — truncar hash de contrasena en logs (seguridad)
▲▲▲ FIN DE LA SECCIÓN 6 ▲▲▲

▼▼▼ INICIO DE LA SECCIÓN 7 ▼▼▼

7️⃣ Deuda Técnica (DTs)
✅ DTs Cerradas (AQUÍ SE AGREGA LA SESIÓN NUEVA ARRIBA DEL TODO)
Cerradas del 18 al 26 Dic:

Prioridad	DT	Descripción	Commit
✅ ALTA	Lector de código de barras vendía otro producto	Escanear un externo mandaba su id sin +10000 y el servidor vendía el producto de panadería con ese id (Coca-Cola -> Pan de Yema). La API devuelve la numeración del POS, busca también productos propios y usa permiso punto_venta (el cajero puede escanear).	5d11160
✅ MEDIA	Categorías del POS	/buscar_producto leía producto.categoria (no existe, es categoria_rel): todo salía "Panadería"; Pastelería no aparecía.	5d11160
✅ MEDIA	Selector de método de pago	Desde 41c8faa el radio oculto del celular (siempre efectivo) pisaba lo elegido en computador; el interruptor de donación del celular se ignoraba. Ahora los controles de los dos dispositivos se reflejan.	eea82ce
✅ MEDIA	Comprobante de consumo interno / donación	La donación no toma número POS: CI-AÑO-000001, tipo INTERNO, valorada al costo, con firmas. Calculadora de cambio solo con efectivo.	5d11160
✅ BAJA	Código muerto del POS y de recetas	pos-moderno.js −913 líneas (configTicket, generarTicketHTML, configurador de tickets, cierre diario, donación vieja); /api/calcular_precio_receta, calcular_precio_venta y factura.html retirados.	(este commit)
✅ BAJA	Escáner para compras de externos	Productos Externos: escanear abre la compra con último precio y proveedor de siempre; código desconocido ofrece crear el producto; Enter del lector ya no envía los formularios.	(este commit)
✅ MEDIA	Llaves foráneas de tenant_1 y tenant_27	Migración 2026-12-26_llaves_foraneas.sql (todos los tenants, idempotente, NOT VALID + VALIDATE: no borra datos). 70 agregadas en local.	(este commit)
✅ MEDIA	DT-MEDIA-fecha-UTC-toISOString	fechaLocalISO() en static/js/fecha-local.js (layout + POS); 29 usos cambiados.	5f62131
✅ MEDIA	DT-MEDIA-editar-deposito-fecha-banco	Editar depósito guarda fecha y banco; to_dict() devuelve el banco y el modal lo muestra.	(este commit)
✅ MEDIA	DT-MEDIA-ConfiguracionProduccion-sin-panaderia_id	Rutas huérfanas /configurar_stock y /api/configuracion_stock retiradas con su template.	663d4e6, 971269c
✅ ALTA	Botones sin funcionar (extra_js)	reportes.html, mi_perfil.html y ventas_del_dia.html ponían su JS en un bloque que layout_erp.html no tiene (desde 8f663f0).	1cf4467
✅ ALTA	Gestión de Clientes accesible	Rutas de tenants exclusivas de super_admin.	070ee88
✅ MEDIA	DT-MEDIA-Migrar-produccion_diaria	En layout con clases pd-*.	30f3988
✅ MEDIA	DT-MEDIA-conciliacion-dia-corte	La conciliación incluye el día de corte (< corte + 1 día).	9112036
✅ MEDIA	DT-MEDIA-tenant_1-integridad (datos, BD local)	377 registros de otras panaderías y de prueba borrados con respaldo. Pendiente: producción y llaves foráneas (ver abajo).	— (datos)
✅ MEDIA	ER vs Tesorería con ventas distintas	Una sola fuente de cifras para los reportes contables.	b7c1e18
✅ BAJA	DT-BAJA-url_for-ventas	Los 6 casos vuelven al Punto de Venta.	02befcb
✅ BAJA	DT-BAJA-Acceso-produccion.html	/producir_receta y produccion.html retirados (sin enlaces, siempre fallaba).	4c64005, 02befcb
✅ BAJA	DT-BAJA-flash-duplicado	14 pantallas.	0c1219b
✅ BAJA	DT-BAJA-extra_js-block	Los templates usan {% block scripts %}.	1cf4467
✅ BAJA	DT-BAJA-Tabla-Mantenimientos	Tabla en móvil.	000f117
✅ BAJA	Flujo de Caja y Libro Diario rotos	Retirados (rutas + 15 métodos).	9112036
✅ —	Fase G-Responsive Parte 5	Todos los templates migrados o aislados (dashboard, crear_receta, produccion_diaria, reporte_activos, ventas_periodo…).	66d544b…b1aff52
Cerradas del 1 al 18 Dic:

Prioridad	DT	Descripción	Commit
✅ ALTA	Contraseñas en el log	8 líneas escribían contraseñas en texto plano en logs/panaderia.log. 42 existentes reemplazadas por [OCULTA].	37e0d4f
✅ ALTA	Contadores de ID de tenant_1	22 secuencias atrasadas (INSERT fallaría por llave duplicada). Migración para todos los tenants.	32754cd
✅ ALTA	Saldo duplicado por cierre repetido	Repetir un cierre sumaba otra vez al saldo bancario.	ff7c2a0
✅ MEDIA	Efectivo en el saldo	El efectivo sumaba al saldo en el cierre; ahora suma al conciliar su depósito.	ce94bae
✅ BAJA	control_diario.html huérfano	Pantalla legacy eliminada.	347938c
✅ MEDIA	DT-MEDIA-Menu-hamburguesa-POS	Resuelta en la sesión del 1 Dic (div mal cerrado).	7ca3e4b-8f663f0
Cerradas el 14 Nov (Fase F, parte 2):

Prioridad	DT	Descripción	Commit
✅ BAJA	DT-Fase C-2 (parcial)	7 columnas muertas en configuracion_produccion.	179fb0b
✅ BAJA	DT-Fase C-5	panaderias.panaderia_id (auto-referencia).	179fb0b
✅ BAJA	DT-Fase C-3 (parcial)	idioma agregado al DDL de configuracion_sistema.	d8f703d
✅ BAJA	Bug preexistente (bloque vacío)	db.session.execute(text('')) vacío en crear_tablas_en_orden.	34dbc84
✅ Media	Bug recibo POS (moneda hardcodeada)	recibo_pos.html usaba $ y 0f. Ahora usa config_moneda.	34dbc84
Cerradas el 13 Nov (Fase F, parte 1):

Prioridad	DT	Descripción	Commit
✅ Media	DT-Fase B-1	_test_tenant_schema.py compara models.py ↔ BD real por tenant con exit code 0/1.	15bc439
✅ BAJA	DT-Fase B-2	consecutivos_pos centralizado en db/schema_tenant_canonical.sql.	6905d84
✅ Media	DT-Fase B-3	Auto-reparación de esquema en runtime eliminada.	6905d84
✅ BAJA	DT-Fase B-4	_cleanup_tenants_huerfanos.py (limpieza de tenants huérfanos).	9ad0030
✅ BAJA	DT-Fase E-1	Cierre diario legacy eliminado (563 líneas).	99bb28f
✅ BAJA	DT-Fase E-2	configuracion_sistema vacía (no reproducido, lazy init).	—
✅ Media	DT-Fase E-4	Cantidades inconsistentes (no reproducido, fórmula correcta).	—
Cerradas el 12 Nov (Fases A + B + C):

Prioridad	DT	Descripción	Commit
✅ Alta	DT-Fase C-1	total_anulaciones faltaba en el DDL de cierres_diarios.	1ef3579
Cerradas el 11 Nov (noche):

Prioridad	DT	Descripción	Commits
✅ CRÍTICA	DT-nueva-CRÍTICA-2	base_datos huérfano saneado.	d32a7f3
✅ MEDIA	DT-nueva-MEDIA-F2.5	LOG_LEVEL configurable.	e50f992
✅ MEDIA-BAJA	DT-nueva-MEDIA-BAJA (cierre jornada)	Código muerto eliminado.	7ce0156
✅ BAJA	DT-nueva-BAJA (JS huérfano)	Polling eliminado.	7ce0156
✅ MEDIA	DT-nueva-MEDIA (desconciliación)	Endpoint agregado.	a403c90
✅ MEDIA	DT-nueva-MEDIA (estado ANULADO)	Endpoint dedicado.	5368b1a
✅ MEDIA	DT-nueva-MEDIA (whitelist)	Validación agregada.	6b5485f
✅ BAJA	DT-nueva-BAJA (endpoint huérfano)	Renombrado.	b0efa27, 29a4e03
Cerradas el 8 Nov (DT logging ruidoso):

Prioridad	DT	Descripción	Commits
✅ Media	DT-nueva-MEDIA-logging-ruido	Logging ruidoso (F1 + F1.5 + F2 + F3)	51000fc, 68f8856, 620a177, 53fc3f3
Cerradas el 6 Nov (Commit 2):

Prioridad	DT	Descripción
✅ Media	Commit 2 (rediseño)	Rediseño "menos es más" + recomendaciones dinámicas.
✅ Media	i18n cadenas nuevas	Strings de Commit 2 traducidos en en/pap.


🟡 DTs BAJAS Fase F pendientes (AQUÍ SE AGREGA LO NUEVO DEBAJO)
Prioridad	DT	Descripción	Estimación
🟡 MEDIA | DT-MEDIA-IVA-por-producto | El POS maneja IVA 0% global. Para producción fiscal, agregar `tasa_iva` a `ProductoExterno`, migrar BD y actualizar lógica. | ~2-3 h |
~~🟢 BAJA~~ ✅ | ~~DT-BAJA-Auditar-factura.html~~ (cerrada: huérfana, retirada 26 Dic) | `templates/factura.html` es sospechoso de huérfano. El `git log` muestra modificaciones recientes. Auditar antes de borrar. | ~15 min |
🟢 BAJA | DT-BAJA-i18n-templates-externos | `dashboard_externos.html` y otros no tienen `{{ _() }}` en sus cadenas. | ~30 min |
🟢 BAJA | DT-BAJA-Auditar-permisos-personalizados | Auditar `permisos_requeridos()` en `app.py` para confirmar que prioriza `permisos_usuario` sobre el rol. | ~30 min |
🟢 BAJA | DT-BAJA-Banner-demo-tapa-offcanvas | El banner amarillo del demo (solo en tenant_27) tapa el offcanvas del carrito móvil. | ~15 min |
✅ | ~~DT-BAJA-Auditar-configurar_stock~~ (retirada 663d4e6, 971269c) | Confirmado huérfano: `/configurar_stock/<id>` (`app.py:6314`) + `configurar_stock.html` solo se abren por URL; `produccion_diaria` usa `configurar_stock_producto`. Retirar con aprobación. | ~15 min |
🟢 BAJA | DT-Fase E-6 | Mojibake en commit messages (usar VS Code para guardar el _commit_msg.txt en UTF-8). | ~5 min |
🟢 BAJA	DT-Fase E-6	Mojibake en commit messages (CMD).	~5 min
🟢 BAJA	DT-nueva-BAJA-F2.6	Post-Docker: auditar WSGI basicConfig.	~30 min
🟢 BAJA	DT-unificar-productos-populares	Unificar _obtener_datos_productos_populares.	~2-3 h
🟢 BAJA	DT-unificar-prefijos-int-ext	Unificar analizar_productos_periodo.	~1-2 h
🟢 BAJA	DT-formato-numerico-es-CO	Formato $20.000.00 → $20.000,00.	~1 h

🆕 DTs nuevas (10-18 Dic) — con sesión objetivo
| Prioridad | DT | Descripción | Estimación | Sesión objetivo |
|---|---|---|---|---|
| ~~🟡 MEDIA~~ ✅ | ~~DT-MEDIA-fecha-UTC-toISOString~~ (cerrada 5f62131) | `new Date().toISOString()` devuelve la fecha UTC: desde las 7 p. m. en Colombia propone el día siguiente. 10 archivos (templates + `static/js`). | ~1-2 h | Antes de Docker |
| ~~🟡 MEDIA~~ ✅ | ~~DT-MEDIA-editar-deposito-fecha-banco~~ (cerrada) | Editar un depósito no guarda el banco; `to_dict()` tampoco lo devuelve (la fecha ya se guarda, `app.py` ~10604; volver a probar). | ~45 min | Antes de Docker |
| 🟡 MEDIA | DT-MEDIA-tenant_1-integridad | BD local limpia y con llaves foráneas (26 Dic: tenant_1 78/79, la 79 es `pagos_individuales.usuario_id`, columna que tenant_1 no tiene y el ORM no usa; tenant_27 79/79). Falta: diagnosticar y limpiar tenant_1 en el servidor de producción. | ~1-2 h | Antes de Docker |
| ~~🟢 BAJA~~ ✅ | ~~DT-BAJA-Semillas-fijo~~ (cerrada a1dac0e + retiro configTicket 26 Dic) | "Panadería Semillas" escrito fijo en `gestion_financiera.html:375` y `static/js/pos-moderno.js:31`. Quitar también "Volver al Dashboard" (`gestion_financiera.html:377`). | ~10 min | Fase G-Responsive |
| ~~🟢 BAJA~~ ✅ | ~~DT-BAJA-api-cierre_diario~~ (cerrada: código muerto retirado de pos-moderno.js 26 Dic) | `static/js/pos-moderno.js` (líneas 1585 y 1691) llama a `/api/cierre_diario/...`, que no existe. | ~20 min | Fase G-Responsive |
| 🟢 BAJA | DT-BAJA-reutilizacion-ID-tenant | Al eliminar un tenant, `setval('tenants_id_seq', MAX(id))` (`app.py:12577`) hace que el siguiente reutilice un ID ya usado (pasó con el 35). Verificar que no herede restos. | ~30 min | Antes de Docker |
| 🟢 BAJA | DT-BAJA-panaderias-sin-contador | En tenant_27, 31 y 34 `panaderias.id` no tiene secuencia (el ID lo pone `crear_tenant_saas`). Confirmar que es intencional. | ~15 min | Antes de Docker |
| 🟢 BAJA | DT-BAJA-saldo-demo-tenant_27 | tenant_27 tiene 20.000 de más en el saldo por el cierre repetido del 2 Dic (antes del fix). Dato demo. | ~10 min | Al regenerar el demo |

🆕 DTs nuevas (18-26 Dic) — con sesión objetivo
| Prioridad | DT | Descripción | Estimación | Sesión objetivo |
|---|---|---|---|---|
| 🔴 ALTA | DT-ALTA-migrar-produccion | En el servidor de producción, tras desplegar: (1) `python _migrar_tenants.py` (sin `documentos_emitidos` los 6 reportes contables ER, TES, CB, AG, HP, HD fallan); (2) `migrations/sql/2026-12-26_llaves_foraneas.sql` y revisar sus NOTICE; (3) `_test_tenant_schema.py` por tenant. | ~15 min | Al desplegar |
| ~~🟡 MEDIA~~ ✅ | ~~DT-MEDIA-ConfiguracionProduccion-sin-panaderia_id~~ (cerrada 971269c) | `ConfiguracionProduccion(receta_id=...)` sin `panaderia_id` (NOT NULL) en `configurar_stock` (`app.py` ~6327) y `api_configuracion_stock` (~6427): probable 500 con receta sin configuración. Probar en tenant de pruebas antes de corregir. | ~30 min | Antes de Docker |
| 🟡 MEDIA | DT-MEDIA-zona-horaria-servidor | El servidor usa su hora local (`date.today()`, `datetime.now()`), p. ej. al rechazar depósitos con fecha futura y en los reportes. En Docker el contenedor arranca en UTC: fijar `TZ=America/Bogota` (o zona por tenant para multi-país). | ~1 h | Fase G — Docker |
| ~~🟢 BAJA~~ ✅ | ~~DT-BAJA-calcular_precio_receta~~ (cerrada: ruta y función retiradas 26 Dic) | `/api/calcular_precio_receta` (`app.py` ~5199) y `Receta.calcular_precio_venta` (`models.py` ~1115) sin uso, con la fórmula vieja 45/45. Retirar con aprobación. | ~20 min | Limpieza |
| ~~🟢 BAJA~~ ✅ | ~~DT-BAJA-filtro-round~~ (cerrada a1dac0e) | `app.py` ~7700 define un filtro Jinja `round` propio que pisa el estándar (`1.8|round|int` da 1). | ~30 min | Limpieza |
| 🟢 BAJA | DT-BAJA-unidad-stock-ingredientes | El stock de ingredientes se guarda en gramos/ml aunque `unidad_medida` diga kg/litro/unidad. Funciona, pero confunde al leer la BD. | ~1 h (diagnóstico) | Post-lanzamiento |
| 🟢 BAJA | DT-BAJA-ventas_avanzado-IA | `ventas_avanzado.html:473` aún dice "Inteligencia Artificial"; su PDF solo incluye la pestaña abierta. Proponer a Mauricio. | ~30 min | Limpieza |
| 🟢 BAJA | DT-BAJA-tenant_actual-dashboard | `dashboard.html:454` lee `session['tenant_actual']`, que el login no guarda. | ~15 min | Limpieza |
| ~~🟢 BAJA~~ ✅ | ~~DT-BAJA-NIT-vacio~~ (cerrada a1dac0e) | Si la panadería no llenó el NIT en Facturación, los PDF contables muestran "NIT: N/A" (tenant_31). Decidir si ocultar la línea. | ~15 min | Limpieza |
| 🟢 BAJA | DT-BAJA-labels-produccion_diaria | 2 campos sin label (aviso de DevTools). | ~10 min | Limpieza |
| ~~🟢 BAJA~~ ✅ | ~~DT-BAJA-div-gestion_financiera~~ (cerrada a1dac0e) | `gestion_financiera.html` tiene 85 `<div` y 83 `</div>`. Corregir al revisar esa pantalla. | ~20 min | Limpieza |
| 🟢 BAJA | DT-BAJA-categorias-Pan-duplicadas | Categorías "Pan" repetidas en algunos tenants. | ~20 min | Limpieza |
| 🟢 BAJA | DT-BAJA-categorias-fijas-externos | `productos_externos.html`: el formulario de crear y los filtros tienen categorías fijas (Bebidas, Helados, Snacks, Otros). La Demo tiene externos en "Pasabocas" que no se pueden filtrar ni crear. Tomar la lista de la BD. | ~30 min | Limpieza |
| 🟢 BAJA | DT-BAJA-tenant_31-licencia-vencida | tenant_31 (pruebas) tiene la licencia vencida desde 2026-12-04: todo redirige. Renovar si se va a usar para pruebas. | ~5 min | Al probar |
| 🟢 BAJA | DT-BAJA-tenant_1-licencia | tenant_1 es licencia básica: dev_master es redirigido en reportes Premium. Confirmar que es lo deseado. | ~5 min | Decisión |
▲▲▲ FIN DE LA SECCIÓN 7 ▲▲▲			
▼▼▼ INICIO DE LA SECCIÓN 8 ▼▼▼

8️⃣ Metodología de trabajo
Reglas de oro
Un paso a la vez con confirmación antes de continuar.

Diagnóstico ANTES de modificar. Soluciones de raíz, no parches.

TODO debe funcionar para futuros tenants.

Verificación con psql / findstr antes de avanzar. Commit después de cada fix verificado.

Backup (pg_dump) antes de cada cambio grande.

git status antes de commitear; git add <archivo> explícito; push tras el commit.

Detener el servidor antes de reiniciar. Verificar con tasklist | findstr python. netstat -ano | findstr :5000 → 1 sola línea LISTENING.

Antes de testear templates, modo incógnito + servidor reiniciado.

Insertar bloques mostrando ANTES → DESPUÉS con número de línea exacto; compilar tras cada inserción (python -m py_compile app.py).

Deuda técnica detectada: anotarla (no tocarla), priorizar, decidir después.

Windows: findstr /c:"patrón" para literales; PowerShell Select-String para tildes. Preferir scripts Python al copy-paste.

git commit -F _commit_msg.txt (UTF-8) para mensajes con tildes/emojis.

No acumular DT. Si el fix descubre un problema nuevo: si es mismo concern → mismo commit; si es distinto → DT nueva.

Cero DT "en el aire". Toda DT debe tener: prioridad, estimación, y sesión objetivo.

Script de auditoría con ❌ uniforme = bug de matching. Verificar el diagnóstico del script.

No poner texto decorativo dentro de text(f'''...'''). El SQL se ejecuta tal cual.

Nunca pegar contraseñas reales en el chat del instructor.

Antes de cualquier cambio: diagnóstico + aprobación explícita de Mauricio (la lógica actual puede ser correcta).

Gestión de Clientes es exclusiva de dev_master (super_admin): ningún tenant ni perfil la ve.

Reportes del panadero: agrupar por acción, sin ruido, sin quitar información; proponer lista y esperar su elección. Sección Contable: lenguaje profesional de contador (lo usan contadores, bancos y fines legales).

El costo nunca cambia solo el precio al cliente: el precio real de la receta ES el precio del POS. Los toppings pueden ser cero. El cajero no parte tortas.

Encabezado de los PDF: nombre, NIT, etc. salen de Configuración → Facturación (ConfiguracionSistema) de cada tenant; ConfiguracionPanaderia solo como respaldo.

Reportes contables: cifras solo desde GeneradorReportes._datos_contables_periodo. Todo PDF contable usa _encabezado_fiscal (emite consecutivo con flush) y _construir (commit tras doc.build, rollback si falla).

Los templates que extienden layout_erp.html ponen su JS en {% block scripts %} (no existe extra_js: el JS se pierde sin error).

Después de cada commit verificar con git log --stat que entraron TODOS los archivos (git add explícito de cada uno).

Nunca escribir contraseñas en el log ni con print, tampoco dentro de un mensaje completo (ej. logger.info(f"... {mensaje}") cuando mensaje lleva la contraseña). Se muestran solo en pantalla.

nextval() NO se deshace con ROLLBACK: una prueba que inserta filas gasta IDs reales. En pruebas, guardar el contador y restaurarlo con ALTER SEQUENCE (sí se deshace).

db.create_all() solo en public, no en tenant_X. El DDL de tenant_X es raw (crear_tablas_en_orden).

Antes de git add de un archivo _*, verificar .gitignore. Si es utilidad permanente, agregar excepción !<archivo>.

Para borrar bloques de código, NO usar regex. Usar borrado por líneas exactas o cortar/pegar en el editor con verificación después de cada bloque. La regex es frágil con decoradores, indentación, strings multilínea.

i18n / Babel
Flask-Babel 4.0: default_translation_directories va en el constructor Babel(app, ...).

pybabel extract con lista explícita. babel.cfg: [jinja2: **.html].

pybabel NO extrae _() dentro de f-strings ni después de emoji.

pybabel update marca #, fuzzy → SIEMPRE _limpiar_fuzzy.py. Los .mo se commitean.

El % NUNCA va dentro de _(). % sueltos → %%.

Templates: proteger <style>/<script> antes de reemplazos masivos.

Reiniciar servidor + modo incógnito tras pybabel compile.

config.nombre_panaderia ya está global en templates.

Modelos, schema y multi-tenant
ORM ↔ BD DEBEN estar alineados. Al agregar columna al modelo, verificar con information_schema.columns.

tenant_1, tenant_27, tenant_31, tenant_34 DEBEN tener la misma estructura.

Las migraciones de migrations/sql/ deben recorrer TODOS los schemas ^tenant_[0-9]+$ (no un tenant fijo) y ser idempotentes. Ejemplo: 2026-12-11_contadores_id.sql.

FK diferida: si una tabla referencia a otra creada DESPUÉS en crear_tenant_saas(), agregar la FK al final con ALTER TABLE ... ADD CONSTRAINT.

Todo cambio de schema se prueba con un tenant nuevo (tenant_31 o tenant_34).

search_path DEBE estar seteado antes de consultar modelos fuera de request.

producto_id puede ser NULL en historial_inventario. _descontar_ingredientes() DEBE registrar en HistorialInventario.

FKs ambiguas en SQLAlchemy: declarar foreign_keys='Tabla.columna' en el relationship.

load_user() debe devolver un objeto ATTACHED (db.session.merge(user)).

Antes de cambiar un patrón global, auditar con grep quién lo toca y correr un test de regresión.

Colisión de IDs int/ext: usar prefijos (int_, ext_) al armar claves de diccionarios.

Diagnóstico pre-commit: si git diff --stat muestra más líneas de las esperadas, verificar el diff completo antes de commitear.

crear_tenant_saas() usa DDL raw, no db.create_all(). Cualquier columna nueva en models.py DEBE agregarse también al CREATE TABLE correspondiente en app.py. Verificar con _test_tenant_schema.py.

Dinero, ventas y bajas
Soft-delete siempre: las ventas nunca se borran (COMPLETADA / ANULADA).

Toda consulta de Venta para reportes/dinero DEBE filtrar Venta.estado == 'COMPLETADA'; las donaciones (es_donacion=TRUE) se excluyen de ingresos.

Queries de reportes con fecha_fin: usar fecha_fin_inclusive = fecha_fin + timedelta(days=1) y Venta.fecha_hora < fecha_fin_inclusive.

No se anula una venta si el día ya tiene CierreDiario confirmado (esta regla se eliminó en Fase F, porque CierreDiario es legacy).

Las facturas ELECTRONICA NUNCA se anulan en el POS.

Donaciones: solo admin_cliente o super_admin pueden anularlas (backend 403). El cajero puede registrarlas pero no anularlas.

Toppings: siempre en gramos; factor_escala = cantidad_producir / unidades_obtenidas.

Al agregar una nueva fuente de pérdidas/gastos (como bajas), actualizar estado_resultados y analisis_gastos en el MISMO commit.

Verificar los print y strings de JS en templates: el mojibake puede romper el JS.

Depósitos bancarios: CONCILIADO es inmutable (CRÍTICA-1). Editar un depósito conciliado → 403.

Saldo bancario (ce94bae): SOLO mover_saldo_banco() modifica el saldo. Cierre de caja: las transferencias suman al instante, el efectivo NO. Conciliar un depósito: efectivo, cheque y otros suman; transferencia NO (ya sumó en el cierre). Pagos: restan al instante. Repetir un cierre corrige solo la diferencia (registros_diarios.monto_aplicado_saldo).

Rotación <7 días: si el tenant tiene <7 días de vida, rotacion_promedio = None (template muestra —). Criterio: dias_reales_tenant desde la primera venta.

Filtro ?producto= en /reporte/ventas: aplica a ventas_periodo (Python) y a detalles_periodo + donaciones_periodo (SQLAlchemy .has()).

Comandos útiles
cmd
chcp 65001
psql -U postgres -p 5433 -h localhost -d panaderia_master
python -m py_compile app.py
python -m py_compile models.py
python -m py_compile reportes.py
python app.py
findstr /n /c:"patrón exacto" archivo.py
powershell -Command "Select-String -Path archivo.py -Pattern 'patrón con tildes'"
git commit -F _commit_msg.txt && del _commit_msg.txt
pg_dump -U postgres -p 5433 -h localhost -d panaderia_master -F c -f backup_pre_XXX.backup

:: Verificar procesos Python corriendo
tasklist | findstr python
netstat -ano | findstr :5000

:: Pipeline i18n
pybabel extract -F babel.cfg -o locales/messages.pot app.py models.py reportes.py templates
pybabel update -i locales/messages.pot -d locales
python _limpiar_fuzzy.py
pybabel compile -d locales --statistics

:: Estructura / constraints de una tabla
psql -U postgres -p 5433 -h localhost -d panaderia_master -c "SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_schema = 'tenant_34' AND table_name = 'historial_inventario' ORDER BY ordinal_position;"

:: Diagnóstico (Fase F)
python _test_tenant_schema.py 34           (test ORM ↔ BD, exit 0/1)
python _migrar_tenants.py --dry-run        (migración de esquema, dry-run)
python _migrar_tenants.py 34               (migración de esquema, real)
python _cleanup_tenants_huerfanos.py       (dry-run)
python _cleanup_tenants_huerfanos.py --fix (limpieza real)
python _audit_schema.py
python _test_jinja.py ventas_del_dia.html  (SOLO nombre, NO ruta)
python _test_mo.py
python _ver_untraducciones.py
▲▲▲ FIN DE LA SECCIÓN 8 ▲▲▲

▼▼▼ INICIO DE LA SECCIÓN 9 ▼▼▼

9️⃣ Plan pre-Dockerización (Fases A-G)
Objetivo: que models.py ↔ app.py ↔ BD estén sincronizados y que un tenant nuevo nazca 100% funcional.

Fase	Alcance	Estimación	Estado
A — Auditoría de modelos	Mapear modelos, detectar huérfanos, FKs mal definidas	~2 h	✅ 12 Nov
B — Auditoría de app.py	Queries a tablas/columnas inexistentes, crear_tenant_saas()	~2 h	✅ 12 Nov
C — Auditoría de BD	information_schema en tenant_1 vs tenant_27, modelos vs BD real	~2 h	✅ 12 Nov
D — Sincronización + DT abiertas	Script SQL para alinear tenants, resolver DTs	~8-10 h	✅ 11 Nov noche
E — Tenant virgen	tenant_34, flujo login → POS → venta → cierre → reporte	~2 h	✅ 12 Nov (tarde)
F — Documentación y limpieza	docs/ESTRUCTURA_TENANT.md, eliminar código huérfano, DTs BAJAS	~6-8 h	🟡 Parte 1 y 2 cerradas (13-14 Nov) — continuación pendiente
F — Documentación y limpieza | ... | ~6-8 h | 🟡 Parte 1 y 2 cerradas (13-14 Nov) — continuación pendiente |
G — Responsive | Auditoría y migración al `layout_erp.html`. 12/12 templates migrados. POS standalone con mejoras UX. | ~2-3 h | ✅ 29 Nov |
| G — Responsive (Parte 5) | Todos los templates migrados o aislados; `stock_vitrina` retirado. | ~6-8 h | ✅ 23 Dic |
| G — Dockerización | requirements.txt completo, .mo commiteados, .env.example, Dockerfile + docker-compose.yml | ~22-32 h | ⏸️ Pendiente |
▲▲▲ FIN DE LA SECCIÓN 9 ▲▲▲			
▼▼▼ INICIO DE LA SECCIÓN 10 ▼▼▼

🔟 Notas estratégicas
Objetivo: ERP SaaS multi-tenant multi-país: POS, inventario, producción, recetas (toppings), activos fijos, reportes con IA, finanzas, i18n (es/en/pap), anulación de ventas, bajas de inventario, donaciones con auditoría; base para API REST + IA avanzada.

Mercado: 3.000-5.000 panaderías en Colombia · 10.000-30.000 en LATAM · Curazao-Antillas Holandesas (Papiamentu). Precio $60k-$600k COP/mes.

Licencias: Premium 3 usuarios · Básica 1 usuario.

Demo: fases 1-12 completas (~9.972 filas), contraseña demo2026, idioma = pap.
▲▲▲ FIN DE LA SECCIÓN 10 ▲▲▲

▼▼▼ INICIO DE LA SECCIÓN 11 (AQUÍ SE ACTUALIZA EL RESUMEN EJECUTIVO) ▼▼▼

1️⃣1️⃣ Estado actual (resumen ejecutivo)
Aspecto	Estado
Último commit	`02befcb` en origin/main (pusheado)
Módulos	11/11 completos (100%)
Fase A (auditoría modelos)	✅ 12 Nov — 43 modelos ↔ 42 tablas, cero huérfanos
Fase B (auditoría app.py)	✅ 12 Nov — 229 queries raw clasificadas, 0 huérfanas
Fase C (auditoría BD)	✅ 12 Nov — DT-Fase C-1 resuelta + 12 DTs BAJAS anotadas
Fase E (tenant virgen)	✅ 12 Nov (tarde) — tenant_34 smoke test completo
Fase F (parte 1)	✅ 13 Nov — 7 DTs cerradas (B-1, B-2, B-3, B-4, E-1, E-2, E-4)
Fase F (parte 2)	✅ 14 Nov — 3 DTs cerradas (C-2 parcial, C-5, C-3 parcial) + 2 bugs fixeados (bloque vacío, recibo POS)
Test de moneda (florín)	✅ Exitoso: ƒ1,25 en POS y recibo con usa_centavos=true
Fix DT-Fase C-1 (total_anulaciones)	✅ 1ef3579
Fix DT-Fase E-3 (HistorialInventario producto)	✅ 9b71016
Fix DT-Fase B-1 (_test_tenant_schema.py)	✅ 15bc439
Fix DT-Fase B-2/B-3 (DDL + auto-reparación)	✅ 6905d84
Fix DT-Fase B-4 (_cleanup_tenants_huerfanos.py)	✅ 9ad0030
Fix DT-Fase E-1 (cierre diario legacy)	✅ 99bb28f
Bug A (producto_externo_id NULL)	✅ NO reproducido en tenant_34 (cerrado)
Bug B (rotación <7d → "—")	✅ Validado en tenant_34
Anulación POS	✅ Validado end-to-end (venta → anulada → stock revertido → reporte excluye)
Demo	✅ admin_27 / demo2026
Tenants productivos	tenant_1 + tenant_27
Tenants de pruebas	tenant_31 + tenant_34
DT críticas abiertas	0
DT medias abiertas	0
Fase F (continuación)	✅ 15 Nov — DT-Fase F-I18N cerrada (commit e2333cc) + docs/ESTRUCTURA_TENANT.md (8f7e227) + DT-Fase F-BAK cerrada (6ddcc91)
DTs BAJAS C/E (16 Nov)	✅ 16 Nov — C-3-resto implementada como feature (34b449e). C-4, C-6, E-5 cerradas como falso positivo.
| **Fase G-Responsive (Parte 3)** | ✅ 29 Nov — 12/12 templates migrados. POS standalone mejorado (grid 2 col, offcanvas unificado, botón + arreglado). |
| **Fase G-Responsive (Parte 4)** | ✅ 10 Dic — Módulo Activos Fijos y Financiero migrados. CSRF reactivado. |
| **Finanzas — saldo bancario** | ✅ 10-11 Dic — cierre repetido no duplica el saldo + efectivo suma al conciliar (`ff7c2a0`, `ce94bae`). `control_diario` eliminado (`347938c`). |
| **BD + Seguridad** | ✅ 17-18 Dic — contadores de ID de tenant_1 (`32754cd`) + contraseñas fuera del log (`37e0d4f`). |
| **Fase G-Responsive (Parte 5)** | ✅ 18-23 Dic — todos los templates en el layout o aislados. |
| **Recetas + Producción/tortas** | ✅ 20-23 Dic — precio real = POS, moldes, porciones, varios tamaños. |
| **Reportes** | ✅ 19-26 Dic — operativos con cifras reales; sección Contable profesional con consecutivo real. |
| **tenant_1 local** | ✅ 26 Dic — en cero (producción pendiente). |
...
| **DT críticas abiertas** | 0 |
| **DT altas abiertas** | 1 (migrar-produccion: correr `_migrar_tenants.py` al desplegar) |
| **DT medias abiertas** | 3 (IVA-por-producto, tenant_1-integridad solo en producción, zona-horaria-servidor para Docker) |
| **DT bajas abiertas** | ver sección 7 (11 nuevas del 18-26 Dic). |
| **Siguiente tarea** | DTs MEDIAS antes de Docker (sección 1, próximos pasos). |
| **Working tree** | limpio. |

Fase actual	Fase F (parte 1 cerrada, parte 2 cerrada, continuación pendiente)
Dockerización	Fase G, ~22-32 h (post Fase F parte 2)

### ✅ Nota de Seguridad: CSRF (Actualizado 10 Dic)
- **Estado actual:** El CSRF está **activo** (`WTF_CSRF_ENABLED = True` en `app.py`).
- **Cómo funciona:** El script `csrf-auto-inject.js` (incluido en `_csrf_head.html`) inyecta el token en todos los formularios y en los `fetch` (POST, PUT, DELETE, PATCH).
- **Para Docker (producción con HTTPS):** No hay que hacer nada extra. El CSRF seguirá funcionando correctamente. Si algún formulario falla, asegurarse de que tenga el `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">` dentro del `<form>`.

### 📊 Estado de Fase G-Responsive (actualizado 26 Dic)
- ✅ **Todos los templates** están en `layout_erp.html` o aislados con prefijo de clase (cerrada el 23 Dic). `stock_vitrina.html` retirado (`/stock_vitrina` redirige a `produccion_diaria?ver=stock`). `reporte_produccion.html` sigue standalone imprimible a propósito.
- ⚪ **Standalone por diseño (NO migrar):** `login.html`, `punto_venta.html`, `recibo_pos.html`, `recuperar_password.html`, `solicitar_demo.html`.
- ⚪ **Parciales (NO migrar):** `secciones/*.html` (4 archivos, incluidos en `dashboard.html`).
- ✅ `control_diario.html` eliminado (`347938c`).

▲▲▲ FIN DE LA SECCIÓN 11 ▲▲▲


▼▼▼ INICIO DE LA SECCIÓN 12 (AQUÍ SE ACTUALIZA LA INSTRUCCIÓN PARA EL CHAT NUEVO) ▼▼▼

📞 Cómo continuar en un chat nuevo
Pegar este archivo como contexto inicial con esta instrucción:

"Soy Mauricio, desarrollador de PanaderíaPro (Bakery ERP). Adjunto el HANDOFF.md v9.27 con el contexto actual. Por favor actúa como instructor guiando paso a paso, con la metodología del HANDOFF: un paso a la vez, diagnóstico antes de modificar, soluciones de raíz, verificación con psql/PowerShell Select-String, commit tras cada fix verificado. Al insertar bloques, muéstrame ANTES → DESPUÉS con número de línea exacto. Tú me das LUZ VERDE cuando los cambios estén 100% validados. Yo aplico los cambios en mi editor. "Primera tarea: revisar con Mauricio qué sigue: Fase G — Dockerización (sección 9) o las DTs BAJAS de limpieza (sección 7). Empieza con un diagnóstico sin tocar nada y pídeme aprobación antes de cualquier cambio. El working tree está limpio."
▲▲▲ FIN DE LA SECCIÓN 12 ▲▲▲

▼▼▼ INICIO DE LA SECCIÓN 13 (AQUÍ SE ACTUALIZA EL ROADMAP) ▼▼▼

1️⃣2️⃣ Roadmap a Producción
Objetivo: lanzar PanaderíaPro a producción en enero 2027.
Modalidad: part-time (~10-15 h/semana).

Estado actual (14 Nov 2026)
Aspecto	% Listo
Funcionalidad (features)	~92%
Producción-ready (infra)	~40% (Fases A-F cerradas, sube de 35%)
Deuda técnica	✅ 0 DTs críticas, 1 alta (al desplegar), 5 medias (actualizado 26 Dic)
Bloqueantes críticos	3 (bajó de 4)
Estimación total	~26-40 h (4-5 jornadas de 8 h)
Cronograma propuesto
Semana	Foco	Estado
1 (5-11 Nov)	✅ CERRADA: Commit 2 + DTs de Fase D	✅
2 (12-18 Nov)	✅ CERRADA: Fases A + B + C + E + Fase F parte 1 y 2	✅
3 (19-25 Nov)	✅ CERRADA (15-16 Nov): DT-Fase F-I18N + docs + F-BAK + DTs C/E (C-3-resto, C-4, C-6, E-5)	✅
4 (26-2 Dic)	Fase G: Dockerfile + docker-compose.yml + .env.example	⏸️ (se usó para Fase G-Responsive y fixes de finanzas/seguridad, 29 Nov-18 Dic)
5 (3-9 Dic)	Fase G: WSGI production + SSL + Nginx	⏸️
6 (10-16 Dic)	Fase G: Backup automático + /health + logging	⏸️
7 (17-23 Dic)	Fase G: Deploy a VPS real + hardening	⏸️
8 (24-30 Dic)	Fase G: Smoke test producción + docs	⏸️
31 Dic - 1 Ene	Buffer + lanzamiento	⏸️
Prioridades
P0 (sin esto no hay producción):

✅ Fases A + B + C (auditorías). Cerradas.

✅ Fase E (tenant virgen + Bug A). Cerrada.

🟡 Fase F parte 2 (continuación: I18N + docs). Pendiente.

☐ Docker + WSGI + SSL.

☐ Backup automático.

☐ /health endpoint.

P1 (post-lanzamiento 1-2 semanas):

CI/CD (GitHub Actions).

Monitoreo avanzado (Sentry, Prometheus).

Rate limiting.

Tests automatizados (pytest).

P2 (deseables):

i18n de diccionarios Python.

API REST.

Dashboard de admin.

Rotación automática de contraseñas.

Criterios de "listo para producción"
☑ Tenants con schema correcto (tenant_{id}). ✅ (11 Nov)

☑ Fases A/B/C completadas. ✅ (12 Nov)

☑ Fase E OK. ✅ (12 Nov)

☐ Fase F parte 2 OK (DTs BAJAS cerradas).

☐ docker-compose up levanta sin errores.

☐ HTTPS funciona.

☐ /health responde 200 OK.

☐ Backup automático corriendo.

☐ Logs a stdout + rotación.

☐ Smoke test de producción OK.

☐ dev_master + 2 tenants productivos.

☐ Documentación de deploy en docs/DEPLOY.md.

☐ Rollback plan documentado.

Decisiones pendientes
Proveedor de VPS (Hetzner, DigitalOcean, AWS Lightsail).

Dominio y subdominios por tenant.

SSL (Let's Encrypt).

Backup (pg_dump diario + retención + copia externa).

tenant_27 (demo): migrar a la nube o demo nueva.

Precio final de licencias.

🎯 Recomendación para no atrasarte
Fase F parte 2: priorizá DT-Fase F-I18N (strings sin _()) y docs/ESTRUCTURA_TENANT.md. Las DTs BAJAS restantes (C-3-resto, C-4, C-6, F-BAK) pueden esperar a Fase G.

Fase G (Docker): empezá por el docker-compose.yml más simple (Flask + Postgres). Después agregá Nginx + SSL. No intentes hacer todo perfecto el día 1.

No acumules .bak: agregá *.bak* a .gitignore antes de empezar Fase G.
▲▲▲ FIN DE LA SECCIÓN 13 ▲▲▲

Fin del HANDOFF.md — v9.27