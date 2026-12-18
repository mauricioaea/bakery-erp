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
