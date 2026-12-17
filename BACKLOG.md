# Backlog — Provincia Ops

Historias de usuario. Se agrupan por épica. Cada sprint activo enlaza a las historias que agarra desde [SPRINTS.md](SPRINTS.md).

**Convenciones**
- **Prioridad:** 🔴 Crítica · 🟡 Alta · 🟢 Media · ⚪ Baja
- **Tamaño:** XS (<2h) · S (medio día) · M (1-2 días) · L (3-5 días) · XL (partir)
- **Estado:** 📋 Backlog · 🚧 En curso · ✅ Hecho (con versión) · 🧊 Fría
- **Origen:** `[usuario]` pedido explícito del usuario · `[propuesta]` sugerencia de la auditoría (Claude, Sprint 1). Toda `[propuesta]` requiere aprobación del usuario antes de arrancarse; se puede descartar sin discusión.
- La [DoD](DOD.md) aplica a todas.

---

## Épica: Estabilización crítica

### HU-01 `[propuesta]`
**Como** supervisor, **quiero** ver el dashboard con métricas correctas para mi rol, **para** no tener que pedirle a un admin que me pase los números.

- Prioridad: 🔴 Crítica · Tamaño: S · Estado: ✅ v1.7.8
- Épica: Estabilización · Sprint: 1

**Criterios de aceptación**
- [x] `Dashboard.jsx` usa `supervisor` (no `analista_senior`).
- [x] Se elimina el bloque de `ultimo_operador` (backend ya no lo devuelve).
- [x] `MODULES` incluye Eventos y Configuración, Usuarios abierto a admin + supervisor.
- [ ] Login con un usuario `supervisor` real muestra KPIs y el bloque de Usuarios accesible. *(pendiente verificación manual en app)*

**Notas:** `frontend/src/pages/Dashboard.jsx:9-27,99-106`.

---

### HU-02 `[propuesta]`
**Como** admin de seguridad, **quiero** que la API rechace requests de orígenes no autorizados, **para** que un JWT robado no sea usable desde otro origin.

- Prioridad: 🔴 Crítica · Tamaño: S · Estado: ✅ v1.7.8
- Épica: Estabilización · Sprint: 1

**Criterios de aceptación**
- [x] `allow_origins` lista explícita con orígenes Tauri (http/https tauri.localhost + tauri://localhost) + dev (localhost:5173, 127.0.0.1:5173).
- [x] `allow_credentials=False` mantenido (auth por Bearer).
- [x] Test de regresión en `tests/test_cors.py`: request con `Origin: https://malicioso.com` no incluye headers CORS. 5/5 passing.
- [ ] .exe instalado sigue funcionando post-cambio. *(pendiente verificación manual)*

**Notas:** `backend/app/main.py:62-68`. Ver `RETRO.md` → "CORS reabierto".

---

### HU-03 `[propuesta]`
**Como** dev, **quiero** que el sync marketplace no bloquee el startup de la app, **para** que Railway no mate el pod si Marketplace está lento.

- Prioridad: 🔴 Crítica · Tamaño: M · Estado: ✅ v1.7.8
- Épica: Estabilización · Sprint: 1

**Criterios de aceptación**
- [x] Startup sync fuera del `lifespan`: `asyncio.create_task(_run_marketplace_sync("startup"))` corre en background.
- [x] Cleanup del startup task en shutdown con timeout de 2s (cancel + wait_for).
- [x] `httpx.Timeout(10.0, connect=5.0)` explícito en `Marketplace_client.py`.
- [x] Tests de regresión en `tests/test_lifespan.py`: health responde <2s con Marketplace colgado + app arranca si sync tira excepción. 2/2 passing.

**Notas:** `backend/app/main.py:25-49`. Ver `RETRO.md` → "Startup sync en lifespan".

---

### HU-04 `[propuesta]`
**Como** dev, **quiero** que el scheduler no dispare tareas duplicadas si Railway escala a >1 réplica, **para** no hacer doble PATCH contra Marketplace.

- Prioridad: 🔴 Crítica · Tamaño: M · Estado: ✅ v1.7.8
- Épica: Estabilización · Sprint: 1

**Criterios de aceptación**
- [x] Tabla `scheduler_locks` (`job_name` PK, `locked_until`, `locked_by`) + migración Alembic `d4e5f6a7b8c9`.
- [x] Helpers `try_acquire_lock` / `release_lock` / `job_lock` en `app/core/scheduler.py` con UPSERT atómico (INSERT ... ON CONFLICT ... WHERE locked_until < NOW()) — Postgres-native.
- [x] `_run_marketplace_sync` corre bajo `job_lock` con TTL de 30 min. Si no toma el lock, loguea y sale.
- [x] 4 tests unit del context manager + gate del sync (`tests/test_scheduler_lock.py`). Suite completa 49/49 verde.
- [ ] Test manual con 2 workers uvicorn locales. *(pendiente, requiere BD local)*

**Notas:** ver `RETRO.md` → "APScheduler in-process".

---

### HU-05 `[propuesta]`
**Como** admin, **quiero** que el export de sellers con credenciales VTEX quede protegido y auditado, **para** que un archivo filtrado no exponga las claves de todos los sellers.

- Prioridad: 🔴 Crítica · Tamaño: M · Estado: ✅ v1.7.8
- Épica: Estabilización · Sprint: 1

**Criterios de aceptación**
- [x] Endpoint `/sellers/export?include_credentials=<bool>`. Por defecto `false` (xlsx plano, admin+supervisor). Con `true` requiere rol admin.
- [x] Con credenciales: genera `.zip` cifrado AES-256 (`pyzipper`). Password random `secrets.token_urlsafe(12)` en header `X-Export-Password` (expuesto vía CORS `expose_headers`).
- [x] `ExportSellersModal.jsx` con doble confirmación (checkbox "confirmo el riesgo") antes de descargar con credenciales. Password se muestra una sola vez con botón copiar y no se puede reabrir.
- [x] Cada export queda logueado con user + user_id + bytes en logger `sellers.export` (nivel INFO sin creds, WARNING con creds). Se reemplazará por `audit_log` cuando exista (HU-08).
- [x] Verificado: sin password el zip no abre, password random distinto por request.

---

### HU-06 `[propuesta]`
**Como** dev, **quiero** ver traces con contexto cuando algo falla en producción, **para** no depender de que el usuario reporte el bug.

- Prioridad: 🟡 Alta · Tamaño: M · Estado: ✅ v1.7.8 (parcial)
- Épica: Observabilidad · Sprint: 1

**Criterios de aceptación**
- [x] Backend: `sentry-sdk[fastapi]` + `app/core/observability.py` con `init_sentry()` gated por env var `SENTRY_DSN`. Integrations FastAPI + Starlette + SQLAlchemy. Sin DSN → no-op.
- [x] Frontend: `@sentry/react` + `src/core/observability.js` con `initSentry()` gated por `VITE_SENTRY_DSN`. Release = `provincia-ops-frontend@<VITE_APP_VERSION>`.
- [x] User context: `set_sentry_user(user_id, username, role)` en `get_current_user` (backend) y en `AuthContext.login/restore/logout` (frontend). Path/IP/status vienen automáticos de las integrations FastAPI.
- [x] `SENTRY_DSN` y `VITE_SENTRY_DSN` documentados en README.
- [ ] Verificar en prod con DSN real forzando un raise. *(pendiente crear cuenta Sentry + cargar DSN en Railway)*

---

### HU-07 `[propuesta]`
**Como** dev, **quiero** una matriz de tests que verifique permisos de cada endpoint por rol, **para** no romper autorización sin darme cuenta al renombrar un rol.

- Prioridad: 🟡 Alta · Tamaño: L · Estado: ✅ v1.7.8
- Épica: Observabilidad · Sprint: 1

**Criterios de aceptación**
- [x] `tests/test_role_permissions.py` con fixture de `TestClient` + overrides de `get_current_user` y `get_db`. Sin BD real (approach de "verificar solo el guard").
- [x] Matriz declarativa `(method, path, body, {rol: "ok"|"deny"})` — 18 endpoints × 4 roles = 72 tests parametrizados + 1 test de 401 sin auth. Total 73.
- [x] Cubre: users CRUD (6 endpoints), sellers CRUD + marketplace (11 endpoints), crud-medios cleanup (1 endpoint).
- [x] Convención: "ok" = status ≠ 401/403; "deny" = status == 403. `raise_server_exceptions=False` para que fallas de mock DB no propaguen a pytest.
- [x] Suite completa 122/122 verde.
- [ ] CI que corra pytest en cada PR. *(pendiente HU-11 en Sprint 2)*

---

## Épica: Observabilidad + Auditoría

### HU-08 `[propuesta]`
**Como** admin, **quiero** un log auditable de quién hizo qué en el sistema, **para** poder investigar incidentes y cumplir con requisitos internos.

- Prioridad: 🟡 Alta · Tamaño: L · Estado: ✅ v1.7.11
- Sprint: 2

**Criterios de aceptación**
- [x] Tabla `audit_log` (id, timestamp, user_id, username, role, action, entity, entity_id, ip, request_id, payload JSONB) + migración `e5f6a7b8c9d0`. 5 índices (timestamp, user_id, action, entity, entity_id).
- [x] Helper `record_audit()` en `core/audit.py`. Best-effort: si falla, loguea warning y no rompe la operación.
- [x] Redacción automática de campos sensibles (`password`, `app_key`, `app_token`, `token`, `secret`) en el payload.
- [x] Aplicado en:
  - `auth.login` (éxito + `auth.login.failed`)
  - `auth.logout`
  - `user.create` / `user.update` / `user.deactivate` / `user.reset_password`
  - `seller.create` / `seller.update` / `seller.deactivate` / `seller.marketplace_toggle`
  - `sellers.export` / `sellers.export.with_credentials`
  - `crud_medios.c` / `.u` / `.d` (solo no-dry-run)
  - `evento.create` / `evento.update` / `evento.toggle_active` / `evento.delete`
- [x] `client_ip()` respeta `X-Forwarded-For` para IP correcta detrás de proxy Railway.
- [x] `request_id` propagado automáticamente desde context var (HU-10).

**Notas técnicas:** decidimos NO usar interceptor SQLAlchemy genérico. Es frágil con async/expire_on_commit=False, y captura demasiado (reads triviales, migraciones, etc.). El approach explícito (call `record_audit()` en cada endpoint sensible) es más largo pero determinístico.

---

### HU-09 `[propuesta]`
**Como** admin, **quiero** una página `/auditoria` con filtros, **para** buscar acciones específicas rápido.

- Prioridad: 🟡 Alta · Tamaño: M · Estado: ✅ v1.7.11
- Sprint: 2

**Criterios de aceptación**
- [x] Ruta `/auditoria` solo admin (RoleRoute + require_role backend + link en sidebar oculto para no-admin).
- [x] Endpoint `GET /api/auditoria` con paginación (limit/offset, max 500) + filtros: username, action, entity, entity_id, from_date, to_date.
- [x] Endpoint `GET /api/auditoria/actions` — lista distinct de actions para autocompletar.
- [x] Endpoint `GET /api/auditoria/export.csv` — export CSV con filtros aplicados (max 10k filas).
- [x] Tabla paginada (50/página) con timestamp, usuario+rol, action, entidad, entity_id, IP.
- [x] Fila expandible → muestra payload JSON formateado + request_id (para cross-ref con logs backend).
- [x] Datalist en filtro `action` con autocompletado desde el endpoint `/actions`.

---

### HU-10 `[propuesta]`
**Como** dev, **quiero** logs JSON estructurados en el backend, **para** filtrar en Railway sin regex.

- Prioridad: 🟢 Media · Tamaño: S · Estado: ✅ v1.7.11
- Sprint: 2

**Criterios de aceptación**
- [x] `JsonFormatter` custom en `core/logging_config.py` (sin dependencia externa, ~130 LOC).
- [x] Campos: timestamp ISO UTC, level, logger, message, request_id, user_id, username, role, exception.
- [x] `RequestIdMiddleware` inyecta `X-Request-ID` (uuid v4 o el que venga del cliente) por request y lo expone en response header.
- [x] `set_log_user()` invocado desde `get_current_user` — enrichece logs autenticados.
- [x] Formato legible en `APP_ENV=development` (no rompe uvicorn --reload); JSON solo en prod.
- [x] Silencia `sqlalchemy.engine` y `httpx` a WARNING en prod (evita spam).

---

### HU-11 `[propuesta]`
**Como** dev, **quiero** que CI corra tests + `alembic check` antes de mergear, **para** no romper prod con model drift.

- Prioridad: 🟡 Alta · Tamaño: M · Estado: ✅ v1.7.9
- Sprint: 2

**Criterios de aceptación**
- [x] GitHub Action en `.github/workflows/ci.yml`.
- [x] Job backend: instala deps, `alembic upgrade head`, `alembic check`, `pytest -v`.
- [x] Job frontend: instala deps, `npm run build`.
- [x] Falla el push/PR si alguno falla.
- [x] Postgres 16 como service para tests que necesitan DB real.
- [x] Registra los modelos faltantes en `alembic/env.py` (eventos, scheduler).
- [ ] Ruff/lint como step separado. *(pendiente — HU chica futura)*
- [ ] Badge de CI en README. *(pendiente)*

**Bugs encontrados al implementar**
- Migración `c3d4e5f6a7b8` duplicaba columna `marketplace_seller_id` (arreglado convirtiéndola en no-op).
- Modelo `Evento.created_at` sin `nullable=False` — drift con la migración `f1a2b3c4d5e6` (arreglado).

---

## Épica: Dashboard funcional v2

### HU-12 `[propuesta]`
**Como** frontend, **quiero** un único endpoint `/dashboard/summary` con toda la data del dashboard, **para** no hacer 5 requests en paralelo.

- Prioridad: 🟢 Media · Tamaño: L · Estado: 📋
- Sprint: 3

**Criterios de aceptación**
- [ ] `GET /dashboard/summary?rol=<role>` devuelve: kpis, series (ops_by_day, sellers_by_integracion), alerts, recent_activity.
- [ ] Respuesta cacheada 60s server-side (evita recalcular por polling).
- [ ] Payload distinto según rol (admin ve todo, analista solo su scope).

---

### HU-13 `[propuesta]`
**Como** cualquier usuario, **quiero** un dashboard con gráficos útiles adaptados a mi rol, **para** entender el estado de mi trabajo sin abrir cada módulo.

- Prioridad: 🟢 Media · Tamaño: L · Estado: 📋
- Sprint: 3

**Criterios de aceptación**
- [ ] Admin/supervisor: KPIs con delta, torta de integración, barras de top analistas, línea de ops últimos 30 días.
- [ ] Analista: mis sellers, mis ops de la semana, mis sellers "A corregir" en eventos, próximos eventos con conteo mío.
- [ ] Viewer: KPIs read-only + eventos vigentes.
- [ ] Recharts (ya en el stack), no una librería nueva.

---

### HU-14 `[propuesta]`
**Como** usuario, **quiero** que los datos del dashboard se actualicen sin tener que recargar, **para** ver estado en tiempo cuasi-real.

- Prioridad: 🟢 Media · Tamaño: M · Estado: 📋
- Sprint: 3

**Criterios de aceptación**
- [ ] TanStack Query instalado y usado al menos en Dashboard.
- [ ] Polling cada 60s.
- [ ] Al volver a la pestaña (`visibilitychange`) refetch inmediato.
- [ ] Loading states no parpadean (stale-while-revalidate).

---

### HU-15 `[propuesta]`
**Como** admin/supervisor, **quiero** ver alertas accionables desde cualquier página, **para** no perderme cosas importantes.

- Prioridad: 🟢 Media · Tamaño: M · Estado: 📋
- Sprint: 3

**Criterios de aceptación**
- [ ] Bell icon en header con contador de alertas no leídas.
- [ ] Dropdown con últimas 10 alertas + link a la página relevante.
- [ ] Fuentes: keys por vencer, marketplace desincronizado, eventos con sellers A corregir, sync fallido.
- [ ] "Marcar todas como leídas" persistente por usuario.

---

## Épica: Sellers pro

### HU-16 `[propuesta]` — Alertas de keys por vencer
Prioridad 🟢 · Tamaño M · Sprint 4 · Estado 📋

### HU-17 `[propuesta]` — Bulk actions en tabla de sellers
Prioridad 🟢 · Tamaño L · Sprint 4 · Estado 📋

### HU-18 `[propuesta]` — Test-connection agendado + auto-mark vencido
Prioridad 🟢 · Tamaño M · Sprint 4 · Estado 📋

### HU-19 `[propuesta]` — Historial de cambios en seller
Prioridad 🟢 · Tamaño M · Sprint 4 · Estado 📋

## Épica: CRUD pro

### HU-20 `[propuesta]` — Plantillas de filtros guardables por analista
Prioridad 🟢 · Tamaño M · Sprint 5 · Estado 📋

### HU-21 `[propuesta]` — Diff preview real (no solo dry-run)
Prioridad 🟢 · Tamaño L · Sprint 5 · Estado 📋

### HU-22 `[propuesta]` — Undo/rollback última operación
Prioridad 🟢 · Tamaño L · Sprint 5 · Estado 📋

### HU-23 `[propuesta]` — Programar operaciones diferidas
Prioridad 🟢 · Tamaño L · Sprint 5 · Estado 📋

## Épica: Eventos pro

### HU-24 `[propuesta]` — Calendario visual mensual/semanal
Prioridad 🟢 · Tamaño L · Sprint 6 · Estado 📋

### HU-25 `[propuesta]` — Estado computado del evento
Prioridad 🟢 · Tamaño S · Sprint 6 · Estado 📋

### HU-26 `[propuesta]` — Snapshot post-mortem al finalizar evento
Prioridad 🟢 · Tamaño M · Sprint 6 · Estado 📋

## Épica: UX post-update

### HU-42 `[usuario]`
**Como** admin, **quiero** que las fechas de creación de sellers estén normalizadas a `dd/mm/aaaa`, **para** que el Excel exportado sea consistente y no tenga mezcla de formatos US/ISO.

- Prioridad: 🟡 Alta · Tamaño: S · Estado: ✅ v1.7.9
- Sprint: 2

**Criterios de aceptación**
- [x] Helper `normalize_fecha()` en `sellers/service.py` con reglas:
  - `aaaa-mm-dd[...]` (ISO) → convierte a `dd/mm/aaaa`.
  - `m/d/aaaa` con día > 12 → detecta US, da vuelta a `dd/mm/aaaa`.
  - `d/m/aaaa` con día > 12 → ya está en AR, sin cambios.
  - `A/B/aaaa` con ambos ≤ 12 (ambiguo) → deja intacto, reporta para revisar.
  - Basura (doble `//`, letras, etc.) → deja intacto.
  - Nunca lanza excepción.
- [x] Aplicado en 5 puntos: `create_seller`, `update_seller`, `import_sellers_from_file`, `import_update_sellers`, `_build_sellers_xlsx`.
- [x] Script one-time `backend/scripts/normalize_fecha_sellers.py` con dry-run + `--apply`, reporta convertidos / ya-normalizados / ambiguos / sin-parsear.
- [ ] Correr en prod después del deploy de v1.7.9. *(pendiente para el operador)*

**Notas técnicas:** el campo sigue siendo `String(64)` en la BD — no se migra a tipo `Date`. Cambiar el tipo requeriría migración destructiva y no aporta valor operativo. La normalización server-side garantiza consistencia sin cambio de schema.

---

### HU-45 `[usuario]`
**Como** analista/admin, **quiero** poder crear/buscar/actualizar/eliminar reglas VTEX **sin level** para tarjetas de 1 pago, **para** cumplir con el nuevo manual de medios de pago (las tarjetas de 1 pago aplican a cualquier tipo).

- Prioridad: 🟡 Alta · Tamaño: S · Estado: ✅ v1.7.12
- Sprint: sin sprint (hotfix operativo)

**Contexto**
Nuevo manual VTEX indica que las reglas de 1 pago no llevan `cardLevel` (aplican a cualquier tarjeta). El sistema previo obligaba a seleccionar un level en Crear, y en los filtros no había forma de matchear reglas sin cardLevel.

**Criterios de aceptación**
- [x] Chip **"Sin level"** en filtros (R/U/D) y en Crear (solo habilitado con cuotas = 1).
- [x] Backend: sentinel `"__no_level__"` en `filtros.levels` matchea reglas sin cardLevel.
- [x] Backend: `execute_create` con `"__no_level__"` (o levels vacío) crea regla con `cardLevel: null` y nombre sin segmento de level.
- [x] Backend: `execute_update` con `level = "__no_level__"` limpia el cardLevel de la regla.
- [x] Validación frontend: rechaza "Sin level" combinado con cuotas ≠ [1] con mensaje claro.
- [x] Chip **Corporate** renombrado a **Corporate T** (valor `"corporate t"`) — coincide con el nombre real en VTEX.
- [x] Sin migración de BD (cambio de lógica solamente).

**Notas técnicas:** sentinel string `"__no_level__"` compartido entre schemas y frontend. La regla "1 pago = sin level" es soft (frontend), backend acepta cualquier combinación.

---

### HU-49 `[usuario]`
**Como** admin, **quiero** el logo de Provincia Ops con recuadro celeste Bapro fijo (independiente del tema) y bordes blancos elegantes en el wordmark, **para** que la marca visual sea reconocible y profesional.

- Prioridad: 🟢 Media · Tamaño: XS · Estado: ✅ v1.7.14
- Sprint: sin sprint (branding)

**Criterios de aceptación**
- [x] Logo SVG con "PO" en cuadro verde `#279D2E` + wordmark "Provincia Ops" verde, ambos con contorno blanco fino (`paint-order: stroke`).
- [x] Contenedor con fondo celeste `#009EE0` fijo en sidebar y login (no cambia con tema).
- [x] Tipografía peso 600 (elegante, no chunky).

---

### HU-48 `[usuario]`
**Como** admin, **quiero** que la validación "Tarjetas en 1 pago" sea OK cuando el seller tiene Visa 1 cuota sin level + Mastercard 1 cuota sin level + Visa Electron habilitada, **para** alinear el dashboard con el nuevo manual VTEX.

- Prioridad: 🟡 Alta · Tamaño: S · Estado: ✅ v1.7.14
- Sprint: sin sprint (regla operativa)

**Criterios de aceptación**
- [x] Nueva `check_1pago_group()` en `service.py` que valida las 3 reglas obligatorias por PS id (2, 4, 10).
- [x] "Visa Electron" no requiere cuotas (por naturaleza es débito).
- [x] Motivos claros cuando falta alguna: "Visa: falta regla habilitada con cuota 1 y sin level", etc.
- [x] `build_seller_dashboard` rutea al nuevo check cuando `col_name == "Tarjetas en 1 pago"`.

---

### HU-47 `[usuario]`
**Como** admin, **quiero** poder ejecutar operaciones CRUD sobre "todos los sellers" (~658) sin que la app tire "Error al ejecutar operación" a los 5 minutos, **para** no tener que dividir manualmente en tandas.

- Prioridad: 🔴 Crítica · Tamaño: L · Estado: ✅ v1.7.14
- Sprint: sin sprint (hotfix operativo)

**Contexto**
Railway HTTP proxy tiene un timeout duro de 300s. Las operaciones write contra 658 sellers × N reglas × VTEX API serial se pasaban de largo. El backend seguía procesando pero el frontend perdía la conexión → toast "Error al ejecutar operación" sin resultados.

**Criterios de aceptación**
- [x] Migración `f7a8b9c0d1e2` agrega `status`, `total_units`, `processed_units`, `error_message` a `crud_operations` + índice.
- [x] Nueva ruta `POST /crud-medios/execute-async` que devuelve 202 con `operation_id` y arranca la operación en background con sesión de BD propia.
- [x] `execute_create/update/delete` paralelizadas con `asyncio.Semaphore(16)` — antes eran serial.
- [x] `fetch_all_sellers_parallel` concurrency 8 → 20.
- [x] `GET /operations/{id}` incluye `status`/`processed_units`/`total_units` para polling.
- [x] Frontend: para C/U/D no-dry-run usa `/execute-async` + poll cada 2s. Progress bar visible con contador "X de Y sellers procesados".
- [x] Frontend: R y dry-runs mantienen el flujo sync (rápido, no necesita async).
- [x] Cancellation seguro: si el task background falla, marca `status='error'` con `error_message` para que el frontend lo muestre.

**Notas técnicas:** el patrón background task en FastAPI es intencionalmente simple (`asyncio.create_task`). Si el pod de Railway se reinicia mid-op, la op queda en `status='running'` para siempre — habría que sumarle un timeout/watchdog en versiones futuras.

---

### HU-46 `[usuario]`
**Como** admin, **quiero** que el repo se pueda abrir al público sin exponer info de la empresa ni datos personales, **para** liberar el código y destrabar el auto-updater (que fallaba porque el repo era privado y GitHub no sirve assets sin auth).

- Prioridad: 🔴 Crítica · Tamaño: M · Estado: ✅ v1.7.13
- Sprint: sin sprint (rebrand + apertura)

**Contexto**
El auto-updater venía fallando desde v1.7.9 (usuarios instalando manual). Causa raíz: assets de releases de un repo privado devuelven 404 para requests no autenticadas. Solución: abrir el repo, pero antes limpiar cualquier referencia a la empresa o a personas.

**Criterios de aceptación**
- [x] Renombrado `sellers/baproar_client.py` → `sellers/marketplace_client.py`. Env vars `BAPROAR_*` → `MARKETPLACE_*` + nueva `MARKETPLACE_URL` (URL antes hardcodeada).
- [x] Tauri: publisher `Provincia NET` → `Provincia Ops`, identifier `com.provincianet.*` → `com.provinciaops.*`.
- [x] Frontend: `logo_provincia_compras-02.svg` → `logo_provincia_ops.svg` (wordmark simple). Alt tags y textos actualizados en `Login`, `Sidebar`, `Dashboard`.
- [x] Barrido de MDs: sin "BaproAR" ni "Provincia Compras/NET".
- [x] Password default de import: hardcoded `Provincia.2026` → env var `DEFAULT_INITIAL_PASSWORD`.
- [x] `MANUAL_USUARIO.md` sanitizado (contraseña genérica "la que te dé el administrador").
- [x] Verificado: `CREDENTIALS.md`, `Provincia Ops - Documentación/`, `.claude/settings.local.json` nunca committeados.
- [x] Git history verificada: sin `Benjamin.00`, DB password ni tokens de GH en ningún commit.

**Notas técnicas:** el nuevo identifier rompe el upgrade path automático desde v1.7.12 (Windows los ve como apps distintas). Aceptable — el updater ya venía roto igual. Post v1.7.13, updates fluyen normal contra el repo público.

---

### HU-44 `[usuario]`
**Como** usuario, **quiero** que el updater no se cuelgue en "Descargando..." indefinido, **para** saber si falló y tener un plan B.

- Prioridad: 🟡 Alta · Tamaño: S · Estado: ✅ v1.7.13
- Sprint: sin sprint

**Contexto**
En v1.7.11 se detectó que `update.downloadAndInstall()` puede quedarse colgado indefinidamente (probablemente Windows Defender / SAC bloqueando la descarga background sin devolver error). El toast "Descargando…" desaparece a los 20s y el usuario no ve más nada.

**Criterios de aceptación**
- [x] `useAutoUpdate.js`: envolver `downloadAndInstall()` con `Promise.race` + timeout de 60s.
- [x] Barra de progreso visible durante la descarga (event listener con `onEvent` — Started/Progress/Finished).
- [x] Si timeout o error, toast con acción "Abrir descarga" que abre `github.com/.../releases/latest` en el browser (vía `@tauri-apps/plugin-opener`).
- [x] Log a Sentry con tag `reason: download-failed` + bytes descargados vs. total para poder trackear.

**Notas técnicas:** el plugin `@tauri-apps/plugin-updater` v2 soporta `downloadAndInstall(onEvent)` donde `onEvent` recibe `{event: 'Started'|'Progress'|'Finished', data?}`.

---

### HU-43 `[usuario]`
**Como** admin, **quiero** que el `.exe` de la app se instale sin advertencias de Windows Smart App Control / SmartScreen, **para** no tener que enseñarle a cada usuario nuevo el workaround de desbloquear el archivo.

- Prioridad: 🟡 Alta · Tamaño: M (setup) + costo mensual · Estado: 🧊 (decisión: no se paga por ahora)
- Sprint: sin asignar

**Contexto**
Todos los `.exe` releaseados hasta v1.7.10 están firmados con `rsign` (formato Tauri para verificar updates), pero NO con un certificado de code-signing de un CA reconocido. Windows 11 con SAC activo bloquea la instalación. Cada usuario nuevo tiene que:
1. Click derecho al `.exe` → Propiedades → Desbloquear, o
2. Desactivar SAC temporalmente en Seguridad de Windows.

**Opciones (por costo)**
- **Azure Trusted Signing** (~USD 10/mes): recomendado. Setup con Azure account + GitHub Actions. Sin warnings tras ganar reputación (rápido). Integración vía workflow.
- **Sectigo/DigiCert OV** (~USD 100-300/año): certificado estándar. SmartScreen warning inicial que desaparece tras varias descargas — poco útil para app interna con pocos users.
- **Sectigo/DigiCert EV** (~USD 300-700/año): sin warnings desde el primer install. Requiere hardware USB token — complica CI/CD.

**Criterios de aceptación**
- [ ] Decidir opción (Azure Trusted Signing recomendado).
- [ ] Comprar/setupear el certificado.
- [ ] Integrar firma en `npm run tauri build` (local) y en `.github/workflows/ci.yml` (CI opcional).
- [ ] Documentar el proceso de firma en `RUNBOOK.md`.
- [ ] Validar: instalar `.exe` firmado en Windows 11 con SAC activo — sin bloqueo.
- [ ] Actualizar `MANUAL_USUARIO.md` sacando el workaround (ya no aplica).

**Notas técnicas**
Este proceso es INDEPENDIENTE de la firma rsign para el updater — son dos firmas distintas. La rsign sigue siendo necesaria para que el updater Tauri verifique la integridad del binario descargado. El code-signing MS es para que Windows confíe al ejecutar.

---

### HU-41 `[usuario]`
**Como** admin, **quiero** que el modal de export con credenciales me advierta que Windows no puede extraer el zip, **para** no perder tiempo probando con el explorador nativo.

- Prioridad: 🟡 Alta · Tamaño: XS · Estado: ✅ v1.7.11
- Sprint: 2

**Criterios de aceptación**
- [x] Después de mostrar el password one-shot en `ExportSellersModal.jsx`, agregar un aviso visible: *"⚠️ Windows no puede extraer este .zip. Usá WinRAR o 7-Zip."*
- [x] Aviso con link a 7-Zip (`https://www.7-zip.org/`) para que quien no tenga WinRAR pueda instalar la alternativa gratis.

**Notas técnicas:** solo tocar `frontend/src/modules/sellers/ExportSellersModal.jsx`. El export server-side (pyzipper AES-256) queda igual — es el estándar correcto de seguridad, la limitación es del Explorer de Windows. El manual ya fue actualizado con el mismo aviso.

---

### HU-40 `[usuario]`
**Como** dev, **quiero** que el auto-updater sea diagnosticable, **para** saber por qué falla cuando no avisa al usuario de una nueva versión.

- Prioridad: 🔴 Crítica · Tamaño: S · Estado: ✅ v1.7.10
- Sprint: 2 (hotfix)

**Criterios de aceptación**
- [x] `useAutoUpdate.js`: reportar a Sentry en el `catch` con contexto (versión actual, endpoint, mensaje de error).
- [x] Toast al usuario si el check falla (no bloqueante).
- [x] Botón "Buscar actualizaciones ahora" en `/configuracion` que fuerza el check.
- [x] Mostrar en la consola del updater el status: chequeando / al día / disponible / instalando.
- [x] Dialog nativo Tauri (`ask()`) en vez de `window.confirm()` — más confiable en WebView2.
- [x] Sentry breadcrumbs en cada paso.
- [ ] Indicador visual en el sidebar si hay update disponible (badge en un ícono). *(pendiente, no crítico)*

**Notas técnicas:** el auto-updater v1.7.5→v1.7.9 nunca avisó al usuario. Con el fix de v1.7.10 la próxima falla se manda a Sentry con contexto y aparece en pantalla del usuario. Solo tras instalar v1.7.10 manualmente empieza a haber diagnóstico (v1.7.5 y v1.7.8 quedan silenciosas).

---

### HU-39 `[usuario]`
**Como** usuario, **quiero** ver la versión de la app en un lugar visible, **para** saber si estoy en la última cuando repongo algo o pido soporte.

- Prioridad: 🟡 Alta · Tamaño: XS · Estado: ✅ v1.7.9
- Sprint: 2

**Criterios de aceptación**
- [x] Badge de versión (`v1.7.8` estilo) al pie del sidebar, debajo de "Cerrar sesión".
- [x] Fuente única de la versión: `frontend/src-tauri/tauri.conf.json`. `vite.config.js` la lee y la inyecta como `import.meta.env.VITE_APP_VERSION` en build.
- [x] Selectable con el mouse (para copiar y pegar en un reporte de soporte).
- [x] Frontend sigue compilando.

**Notas técnicas:** `frontend/src/core/layout/Sidebar.jsx` + `frontend/vite.config.js`. Al bumpear la versión en `tauri.conf.json` para el próximo release, la UI se actualiza sola.

---

### HU-37 `[usuario]`
**Como** usuario, **quiero** ver un cartel emergente la primera vez que abro la app después de una actualización, **para** enterarme de qué cambió sin tener que buscar el changelog.

- Prioridad: 🟡 Alta · Tamaño: S · Estado: ✅ v1.7.11
- Épica: UX post-update · Sprint: 2

**Criterios de aceptación**
- [x] Nuevo hook `useVersionAnnouncement()` en `frontend/src/core/hooks/`.
- [x] Compara `import.meta.env.VITE_APP_VERSION` contra `localStorage.last_seen_version`.
- [x] Si son distintos, muestra `<WhatsNewModal />` con la versión nueva + notas de release.
- [x] Al cerrar el modal ("Entendido"), se guarda `last_seen_version` en localStorage → no vuelve a aparecer hasta el próximo update.
- [x] Las notas se toman de `GET /api/updates/latest` (campo `notes`) — no requiere endpoint nuevo.
- [x] En primera instalación (sin `last_seen_version` previo), NO se muestra el modal — solo se persiste la versión actual silenciosamente.
- [x] El modal es estético (usa componentes shadcn/ui existentes), no bloqueante (Esc/X cierran).
- [x] Solo se muestra cuando el user está logueado (no interfiere con pantalla de login).

---

## 🧊 Backlog frío (sin sprint)

- HU-27 `[propuesta]` API pública con API keys · ⚪ · L
- HU-28 `[propuesta]` Multi-tenant / multi-cuenta VTEX · ⚪ · XL
- HU-29 `[propuesta]` Módulo Catálogo VTEX · ⚪ · XL
- HU-30 `[propuesta]` Módulo Shipping Policies · ⚪ · L
- HU-31 `[propuesta]` Módulo Prices Simulator · ⚪ · L
- HU-32 `[propuesta]` Panel admin de cron jobs configurables · ⚪ · M
- HU-33 `[propuesta]` Webhooks salientes · ⚪ · L
- HU-34 `[propuesta]` Forzar cambio de contraseña en primer login · 🟢 · S
- HU-35 `[propuesta]` Bloqueo de cuenta tras N intentos fallidos · 🟢 · S
- HU-36 `[propuesta]` Dashboard personalizable (reordenar/ocultar cards) · ⚪ · M

---

## ✅ Historial cerrado

Historias completadas antes del formalizar este backlog (v1.0.0 → v1.7.7). Se mantienen para trazabilidad.

### Dashboard v1
- ✅ Últimas 5 operaciones del usuario logueado — v1.1.0
- ✅ Accesos rápidos a módulos según rol — v1.1.0
- ✅ Contador sellers activos/inactivos/keys vencidas — v1.1.0
- ✅ Total operaciones del día — v1.1.0
- ✅ Total usuarios activos — v1.1.0

### Sellers — fixes
- ✅ Fix límite 200 en `GET /sellers` (subido a 10.000) — 2026-10-23
- ✅ Fix scope CRUD excluía sellers con keys vencidas (`estado_keys` filter eliminado) — 2026-10-23

### Sellers v1
- ✅ Buscador global + filtros por columna — v1.1.0
- ✅ Scroll interno fijo — v1.1.1
- ✅ Seller ID visible y editable — v1.1.0
- ✅ Campo Analista como select — v1.2.0
- ✅ Campo Fecha de creación con DatePicker — v1.2.0
- ✅ Campo Integración + Especificación con crear nueva — v1.2.0
- ✅ Export/Import Excel — v1.3.0
- ✅ Export con credenciales VTEX (solo admin) — v1.7.1
- ✅ Sync marketplace Marketplace + toggle — v1.7.7

### CRUD Medios de Pago v1
- ✅ Filtros por columna en tabla resultados — v1.2.1
- ✅ Rediseño Create (múltiples reglas por firma×level) — v1.3.2
- ✅ Filtros bloqueados en C/U/D — v1.3.2
- ✅ Filtro por analista en scope selector — v1.7.0
- ✅ Dashboard grupos por seller + validación eventos — v1.4.0
- ✅ Export Excel completo con dashboard + gráfico — v1.6.5
- ✅ Id Ecommerce en resultados + Excel — v1.7.6
- ✅ Botones C/U/D deshabilitados por rol — v1.7.6

### Módulo Eventos
- ✅ Crear/administrar eventos — v1.6.0
- ✅ Validación integrada en CRUD Read — v1.6.0
- ✅ Eventos próximos visibles — v1.6.1

### Seguridad
- ✅ Eliminar bootstrap endpoint con credenciales hardcodeadas — v1.7.3
- ✅ CORS restringido (regresionó luego, ver HU-02) — v1.7.3
- ✅ CSP habilitado en Tauri — v1.7.3
- ✅ Guards de ruta consistentes con backend — v1.7.3
- ✅ setup-server.sh sin password en claro — v1.7.3
- ✅ httpx cliente compartido — v1.7.3
- ✅ Updater firmado Ed25519 — v1.7.5
- ✅ Rate limiting en /auth/login — v1.7.4
- ✅ 38 tests unitarios para filtros CRUD — v1.7.4

### Rediseño de roles
- ✅ Rol `analista_senior` → `supervisor` — v1.7.2

### Brand redesign
- ✅ Encode Sans + colores de marca + dark/light — v1.5.0
- ✅ Migración completa a tokens semánticos — v1.5.1

### General
- ✅ Auto-update de Tauri 2 — v1.1.1
- ✅ Limpieza automática de historial >90 días — v1.2.1
- ✅ Cambio de contraseña propio en sidebar — v1.2.1

---

## 📥 Ideas propuestas (por definir)

Ideas capturadas del usuario, sin sprint asignado todavía. Cuando maduren se transforman en HU con formato completo (criterios de aceptación, tamaño, sprint).

### HU-38 `[usuario]` — Sistema de permisos con roles múltiples
Propuesto por: `usuario` (commit `76ec65f`, 2026-07-27) · Prioridad: 🟡 Alta · Tamaño: L · Sprint: v2.0

**Progreso v2.0 (infra listo, guards pendientes)**
- [x] Constante `ROLES_V2` en `auth/models.py` con 6 roles: owner, admin, categorías, catálogo, activación, administrativo
- [x] Constante `LEGACY_ROLE_MAPPING` para fallback runtime desde rol único
- [x] Columna `users.roles` (ARRAY String(32) nullable) — migración `b1c2d3e4f5a6` con backfill desde `role` legacy
- [x] JWT incluye `roles: []` además del `role` legacy (tokens viejos siguen validando)
- [x] `UserOut.effective_roles` computed field que resuelve el fallback
- [x] Frontend `hasRole()` con any-overlap match — funciona con rol único y con array
- [x] Ruta `/payway` con guard `["admin", "supervisor", "administrativo"]` — primer módulo gated por rol v2
- [x] Guards de Payway extendidos a `analista` (todos los endpoints) — 2026-09-24
- [ ] Migrar el resto de `require_role()` del backend al chequeo any-match sobre `user.roles` (v2.0.1+)
- [ ] Multi-select de roles en `UserFormModal` (v2.0.1+)
- [ ] Endpoint `GET /roles` que devuelve la matriz de permisos declarativa
- [ ] Deprecar `UserRole` legacy cuando se completen los guards

---

### HU-50 `[usuario]` — Módulo Automatización Payway
Prioridad: 🟢 Media · Tamaño: L · Sprint: v2.0 (skeleton) + v2.1 (lógica real)

**Contexto**
Rotación programada de contraseñas de acceso Payway con verificación end-to-end y auditoría. Uso primario del rol nuevo "administrativo".

**Progreso v2.1**
- [x] Página skeleton `/payway` con hero de placeholder + tarjetas de features — v2.0
- [x] Entrada en sidebar sección "Automatización" (visible para admin/supervisor/analista) — v2.0
- [x] Fase 1: validación de credenciales SAC (`POST /validate`) — v2.1.0
- [x] Fase 2: descarga masiva de reportes como ZIP con polling (`POST /reports/generate`) — v2.1.0 / v2.1.2
- [x] Acceso extendido a rol `analista` en todos los endpoints — 2026-09-24
- [x] Validación async con progress bar + polling (evita timeout Railway 300s con 650+ sellers) — v2.1.3
- [x] Persistencia de jobs en localStorage: validación y reporte sobreviven navegación entre módulos — v2.1.4
- [x] Fix crash pantalla blanca al iniciar validación — v2.1.3/v2.1.4
- [x] Estados SAC completos (57 estados, incluye Devolución Confirmada) — v2.1.5
- [ ] Fase 3: rotación de contraseñas (tab visible pero disabled, badge "v2.2")
- [ ] Schema `payway_rotations` (id, seller_id, scheduled_at, status, prev_hash, new_hash, error_msg)
- [ ] Cron scheduler (bajo `job_lock` como el sync marketplace)
- [ ] Cliente API Payway con retry + backoff
- [ ] Formulario de programación por seller o batch
- [ ] Integración con `audit_log` (record por rotación)
- [ ] Tests de rotación con mock Payway

**Idea original**
Reemplazar el sistema actual de rol único por un sistema de **roles múltiples por usuario** (un usuario puede tener 2 o más roles activos simultáneamente, ej. "Categorías + Activación").

**Roles propuestos**
- **Owner**: acceso máximo, incluye user management.
- **Admin**: acceso a todo menos user management.
- **Categorías**: CRUD Medios de Pago solo lectura · Sellers acceso completo excepto import/export general (sí crear seller nuevo con credenciales) · Eventos solo visual (sin editar, sin toggle, sin crear).
- **Catálogo**: sin módulos propios todavía · Eventos solo visual.
- **Activación**: acceso al futuro módulo "Proceso de alta de Sellers" · Sellers como Categorías · Eventos solo visual.
- **Administrativo**: acceso al futuro módulo "Automatización de cambio de contraseñas Payway" · Eventos solo visual.

**Preguntas abiertas antes de implementar**
- ¿Migración desde los 4 roles actuales? Mapping tentativo: admin→Owner+Admin, supervisor→Admin, analista→Categorías, viewer→Categorías (solo lectura).
- ¿Cómo se resuelven conflictos entre roles? (unión de permisos parece lo natural).
- ¿UI para asignar múltiples roles? Multi-select en el módulo Users.
- Depende de HU-08 (audit_log) para trazar quién cambió qué rol y cuándo.
- Depende de que existan los nuevos módulos "Alta de Sellers" y "Automatización Payway" (aún no en backlog).

**Próximo paso:** convertir en HU formal cuando se planifique el sprint que la incluya. Antes de eso, definir con el usuario las preguntas abiertas.

---

### HU-55 `[usuario]` — CRUD Medios de Pago: soporte Samsung Mirgor y Samsung Línea Hogar
Prioridad: 🟡 Alta · Tamaño: M · Estado: ✅ 2026-10-23

**Contexto**
Samsung opera sus reglas VTEX dentro de la cuenta `baproar` pero diferenciadas por `condition.id`. Se necesitaba poder crear/leer/actualizar/eliminar esas reglas desde la plataforma usando los sellers `samsungar` y `samsungarvisuar` como scope independiente.

**Resuelto**
- [x] `_SAMSUNG_CONFIG` en `crud_medios/service.py`: mapea los dos sellers a cuenta `baproar`, condition_id, y IDs de afiliación (conector + antifraud)
- [x] `fetch_seller_rules` filtra reglas por `condition.id` cuando el seller es Samsung
- [x] `execute_create` usa conector Payway Samsung / Payway Samsung Visuar, antifraud Koin (`d31729c1-…`), `salesChannels: [{id: ":ALL:"}]` y la condición comercial correspondiente
- [x] `execute_update` y `execute_delete` ruteados a cuenta `baproar`
- [x] DELETE en dos pasos para reglas con antifraud (PUT antifraud→null, luego DELETE)
- [x] Sellers creados en BD: `samsungar` (Samsung) y `samsungarvisuar` (Samsung Línea Hogar), credenciales = vtexappkey-baproar-NEZIFK
- [x] Sin migración de BD ni cambios en frontend

**Notas técnicas**
- `condition.id = "2"` → Samsung Mirgor ("Samsung > 0%"), `condition.id = "3"` → Samsung Visuar ("Samsung Visuar > 0%")
- Ambos usan `salesChannels: [{id: ":ALL:"}]` en lugar del canal 1 estándar
- El DELETE con antifraud falla con 400 en VTEX si se intenta directo — el paso de neutralizar antifraud es obligatorio

---

### HU-59 `[usuario]` — CRUD Medios de Pago: validación de fechas/horario de evento + motivos visibles
Prioridad: 🔴 Crítica · Tamaño: S · Estado: ✅ post-v2.1.7

**Contexto**
Dos problemas independientes pero relacionados con la validación de eventos:
1. El backend no chequeaba si las reglas de un seller cubren **exactamente** el rango de fechas y horarios del evento (podían vencer antes que el evento o empezar después).
2. El frontend descartaba los motivos del `validate-evento`: se guardaba solo `estado_general` en `resultMap` y nunca los `motivos`, por lo que los sellers marcados "A corregir" no mostraban el por qué (ej. sommiercenter CyberWeek aparecía como "A corregir" sin explicación).

**Resuelto**

**Backend — validación de rango de fecha/horario exacto** (`service.py:_run_evento_core`)
- [x] Nuevo bloque post-conector en `_run_evento_core`: itera las reglas activas del evento (`lc_active`) y compara `r_begin > event_ini` (inicio tardío) y `r_end < event_fin` (cierre anticipado)
- [x] Si hay reglas con inicio incorrecto: motivo `"Fecha/horario de inicio incorrecto — el evento abre DD/MM/YYYY HH:MM: <nombre regla> (inicia DD/MM HH:MM), ..."`
- [x] Si hay reglas con cierre incorrecto: motivo `"Fecha/horario de cierre incorrecto — el evento cierra DD/MM/YYYY HH:MM: <nombre regla> (vence DD/MM HH:MM), ..."`
- [x] Fechas comparadas siempre en hora Argentina (UTC-3) via `_normalize_to_ar()`
- [x] Solo aplica cuando el evento tiene `fecha_ini_art` / `fecha_fin_art` configurados

**Frontend — motivos de evento visibles en dashboard** (`CrudMediosPage.jsx` + `DashboardTable.jsx`)
- [x] `_loadEventoColumns`: además de `resultMap` (seller_id → estado), ahora construye `motivosMap` (seller_id → string[]) con los motivos de cada resultado
- [x] `motivosMap` se guarda en `eventoColumns` junto al `resultMap`
- [x] `DashboardTable.allMotivos()`: incluye motivos de eventos prefijados con el nombre del evento (`"CyberWeek: Cuotas faltantes: [12, 18]"`)
- [x] El botón de expand (chevron) aparece cuando hay motivos de grupos O de eventos
- [x] Sellers con "A corregir" en evento ahora muestran la razón exacta al expandir

**Frontend — motivos de evento en Excel export** (`ResultsTable.jsx` + `router.py` + `excel_export.py`) — v2.1.9
- [x] `downloadBackendExcel` ahora envía `motivos_map` (seller_id → string[]) por cada evento en `evento_resultados`
- [x] `EventoResultadoExport` schema extendido con `motivos_map: dict[str, list[str]]`
- [x] `_write_dashboard_sheet` usa `evento_motivos_maps` para enriquecer la columna "Motivo" con motivos de eventos
- [x] `router.py` incluye `motivos_map` al convertir el schema a dict (bug inicial: se omitía en esta conversión)

**Notas técnicas**
- Los motivos de evento se muestran junto a los motivos de grupos (un solo expand por seller)
- El prefijo `"<NombreEvento>: "` evita ambigüedad cuando hay varios eventos validados en simultáneo
- `fecha_ini_art` / `fecha_fin_art` se convierten en el frontend con `_utcToArtStr()` antes de enviarse al backend
- En el Excel, motivos de eventos se concatenan al campo "Motivo" con formato `[NombreEvento] motivo`, separados por ` | `

---

### HU-58 `[usuario]` — CRUD Medios de Pago: correcciones de bugs y dashboard incompleto
Prioridad: 🔴 Crítica · Tamaño: M · Estado: 🚧 Parcial (v2.1.8)

**Bugs confirmados**

**1. CRÍTICO — Samsung pierde condition_id al crear reglas** (`service.py:841,850`)
Clave `"condition"` duplicada en el dict `body` de `execute_create`. Python toma el último valor (`None`), descartando el `condition_id` de Samsung. Las reglas Samsung se crean sin condición comercial. Afecta a `samsungar` (condition_id=2) y `samsungarvisuar` (condition_id=3). Las reglas creadas sin condition_id son huérfanas: existen en `baproar` pero el READ no las ve (filtro por condition_id no las encuentra).
- [x] Eliminada la línea duplicada `"condition": None` — v2.1.8

**2. Dashboard frontend — 5 columnas calculadas pero no renderizadas** (`DashboardTable.jsx`)
El backend envía y el Excel incluye: `inactivas`, `vigentes_hoy`, `firmas`, `conectores`, `emisores`. El frontend solo muestra Total, Activas, Max cuotas.
- [ ] Agregar columnas Inactivas, Vigentes hoy, Firmas, Conectores, Emisores al dashboard UI

**3. Excel RESUMEN — "Sellers sin reglas configuradas" siempre 0** (`router.py:270`)
`build_excel()` nunca recibe `zero_rules`. El KPI está roto en el Excel.
- [ ] Calcular y pasar `zero_rules` al llamar a `build_excel()`

**4. `vigente_hoy` ignora si la regla está habilitada** (`service.py:190,472`)
`_is_vigente()` solo mira fechas. Una regla deshabilitada (enabled=false) dentro del rango de fecha se cuenta como vigente hoy en el dashboard y en el Excel.
- [x] `parse_rule_enriched`: reglas deshabilitadas en rango de fecha retornan `"No (deshabilitada)"` en lugar de `"Sí"` — v2.1.8
- [x] `build_seller_dashboard`: contador `vigentes_hoy` filtra por `habilitada == "Sí"` — v2.1.8

**5. NUEVO — "Ok (vigente)" para sellers con reglas correctas pero todas deshabilitadas**
`check_cuota_group` usaba las reglas deshabilitadas como base de vigencia cuando `matching` (reglas habilitadas con cuotas correctas) estaba vacío. Si esas reglas deshabilitadas tenían fechas en rango, el grupo aparecía como "Ok (vigente)" en lugar de "Ok (inactiva)".
- [x] Cuando `matching` es vacío se retorna `"Ok (inactiva)"` directamente, sin leer vigencia de reglas deshabilitadas — v2.1.8

**6. NUEVO — Dashboard del Excel construido sobre reglas filtradas**
`fetch_enriched_for_export` armaba el dashboard solo con las reglas que pasaban los filtros. Con filtros activos, los grupos de cuotas en el Excel podían mostrar "No configurado" para grupos que el seller sí tenía (solo que no entraron en el filtro).
- [x] Dashboard siempre sobre todas las reglas del seller; solo el contenido (PAGOS_CONSOLIDADO) usa los filtros — v2.1.8

**7. NUEVO — Sellers con error de fetch contados como "A corregir" en validación de evento**
`sellers_a_corregir` se incrementaba para errores de red/credenciales. Los totales del resumen de evento eran incorrectos (un error de red aparecía como "A corregir").
- [x] Contador `sellers_error` separado en `EventoValidateResponse` — v2.1.8

---

### HU-57 `[usuario]` — CRUD Medios de Pago: creación correcta de Visa Electron
Prioridad: 🟡 Alta · Tamaño: S · Estado: 🚧 Parcial (v2.1.9)

**Contexto**
Visa Electron es una tarjeta especial en VTEX que no admite cuotas ni niveles. Su formulario de creación debe ser diferente al de Visa/Mastercard: solo pide los campos obligatorios fijos y nada más. Es análoga a la regla de 1 cuota de Visa/Mastercard pero sin el campo de cuota.

**Comportamiento esperado del formulario al seleccionar Electron**
- Solo se muestran: país (fijo: Argentina), emisor (fijo: Banco de la Provincia de Buenos Aires), política comercial (fija: Main / salesChannel 1)
- NO se muestra ni se pide: cuotas, nivel de tarjeta, mínimo de cuota, ningún otro campo
- El botón Crear genera la regla directamente con esos valores fijos

**Criterios de aceptación**
- [x] Formulario simplificado para Electron: info box bloqueado con config fija, sin cuotas ni niveles — v2.1.9
- [x] No se envía ningún `installmentOptions` a VTEX: `cuotas=[]` → `installments=[]` → campo omitido — v2.1.9
- [x] Nombre de regla generado automáticamente como `ELECTRON` o `PREFIX_ELECTRON` — v2.1.9
- [x] Validación de frontend salteada (`levels` y `__no_level__`) cuando `isElectronOnly` — v2.1.9
- [ ] Validación en backend (`execute_create`): si `paymentSystemId = 10` y llegan cuotas o nivel → error claro
- [ ] El resto de tarjetas (Visa, Mastercard) no se ven afectadas — pendiente verificar en prod

**Notas técnicas**
- `paymentSystemId = 10` (Visa Electron en VTEX)
- `salesChannels: [{id: "1"}]` fijo — no configurable
- `installmentOptions`: no enviar (ni `null` ni vacío, directamente omitir)
- Diferencia con 1-pago de Visa/Master: esos SÍ tienen `installmentOptions` con cuota 1; Electron no tiene nada

---

### HU-56 `[usuario]` — CRUD Medios de Pago: opción antifraude en sellers al generar tarjetas
Prioridad: 🟢 Media · Tamaño: M · Estado: 📋 Backlog

**Contexto**
Hoy el antifraude (Koin) está hardcodeado en `_SAMSUNG_CONFIG` para los sellers Samsung. Cuando se crea una regla para un seller con antifraude, el proveedor se inyecta automáticamente sin posibilidad de configurarlo por seller desde la plataforma. Se quiere poder asociar un proveedor de antifraude a cualquier seller y que la plataforma lo use al crear/actualizar reglas para ese seller.

**Criterios de aceptación**
- [ ] En la configuración de un seller (BD) se puede indicar qué proveedor de antifraude usar (nombre + ID de afiliación)
- [ ] Al crear una regla para un seller con antifraude configurado, se incluye el bloque `antifraud` en el payload a VTEX
- [ ] Al actualizar, si la regla ya tiene antifraude, se mantiene o actualiza según la config del seller
- [ ] Al eliminar, si la regla tiene antifraude, el flujo de dos pasos (PUT null → DELETE) se aplica automáticamente (ya implementado en v2.1.7)
- [ ] El Excel muestra el proveedor de antifraude en la columna Antifraude (ya implementado en v2.1.7)
- [ ] No rompe sellers sin antifraude

**Notas técnicas**
- DELETE con antifraude ya generalizado desde v2.1.7 (`execute_delete` en `service.py`)
- Columna `antifraude` en Excel ya disponible desde v2.1.7
- Pendiente: migración de BD para columna `antifraud_provider` + `antifraud_affiliation_id` en tabla sellers, y lógica en `execute_create`/`execute_update` para inyectarla

---

### HU-54 `[usuario]` — Fix instalación duplicada + ícono PO + mejoras UX desktop
Prioridad: 🟡 Alta · Tamaño: S · Estado: ✅ v2.1.6

**Contexto**
Al cambiar `productName` en v2.1.5 para arreglar las URLs del auto-updater, Windows registraba la nueva versión como una aplicación distinta → se instalaban dos entradas en "Agregar o quitar programas". Además el ícono de la app seguía siendo el default de Tauri y el texto "PO" del escudo estaba visualmente descentrado.

**Resuelto**
- [x] Hook NSIS (`nsis-hooks.nsi`): desinstala silenciosamente versiones previas ("Provincia Ops" y "Provincia-Ops") antes de instalar — el usuario no ve ningún prompt extra
- [x] `productName` restaurado a `"Provincia Ops"` (display correcto en Start Menu, taskbar, ventana)
- [x] CI renombra el `.exe` spaces→guiones antes de subir el release — URL sigue siendo `Provincia-Ops_X.Y.Z_x64-setup.exe`
- [x] Ícono de app actualizado al escudo PO verde del sistema de diseño (`icon-source.svg` → `tauri icon` en CI)
- [x] `dy` en `ProvinciaMark` ajustado de `0.06em` a `-0.02em` — texto "PO" centrado correctamente
- [x] Rol `analista` habilitado en todos los endpoints de Eventos (antes solo admin/supervisor)

---

### HU-53 `[usuario]` — Fix auto-updater + pipeline de releases automatizado
Prioridad: 🔴 Crítica · Tamaño: M · Estado: ✅ v2.1.5

**Contexto**
El auto-updater estaba roto desde v2.0.0: `RELEASE_URL` en Railway usaba `%20` (espacios) pero GitHub convierte los espacios a puntos en los nombres de archivo → 404 al descargar. Además, cada release requería actualizar manualmente 4 env vars en Railway dashboard.

**Resuelto**
- [x] `productName` cambiado de `"Provincia Ops"` a `"Provincia-Ops"` en `tauri.conf.json` — instaladores futuros sin espacios en el nombre
- [x] `bundle.createUpdaterArtifacts: "v1Compatible"` agregado a `tauri.conf.json`
- [x] GitHub Actions workflow `.github/workflows/release.yml`: build Windows, firma Tauri, GitHub Release, actualiza `release_info.json` y commitea a main
- [x] `backend/release_info.json`: metadata de release versionada en el repo (version, pub_date, notes, signature)
- [x] `updates/router.py`: lee `release_info.json` primero; URL construida desde versión del archivo; env vars como fallback legacy
- [x] Secrets `TAURI_SIGNING_PRIVATE_KEY` y `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` cargados en GitHub
- [x] Smart App Control desactivado en la máquina de desarrollo (bloqueaba build scripts de Rust)
- [x] Para hacer un release: `git tag vX.Y.Z && git push origin vX.Y.Z` — sin tocar Railway

**Notas**
- El cambio de `productName` rompe el upgrade path automático desde v2.1.4 (Windows ve "Provincia-Ops" como app distinta). Aceptable — el updater ya venía roto.
- `RELEASE_URL` en Railway queda obsoleta pero no se elimina (fallback legacy).

---

### HU-52 `[usuario]` — Completar catálogo de estados SAC Payway
Prioridad: 🔴 Crítica · Tamaño: S · Estado: ✅ 2026-10-05

**Contexto**
El selector de estados del reporte Payway tenía solo 8 opciones hardcodeadas en `sac_client.py::SAC_ESTADO_IDS`. El SAC de producción tiene muchos más estados — el usuario no podía filtrar por ellos al descargar el reporte. El más crítico faltante: "Devolución Confirmada".

**Resuelto**
- [x] Relevamiento del catálogo completo desde `descargador_sac.py` (Reporte Transacciones Payway v0.5.0-alfa, Proyecto A)
- [x] `SAC_ESTADO_IDS` ampliado de 8 a 57 estados con todos los IDs reales (`backend/app/modules/payway/sac_client.py`)
- [x] Incluye estados críticos faltantes: Devolución Confirmada (10), Anulación Confirmada (8), Procesada (3), Fallida (37), Reversada (26), y 30+ más
- [x] El endpoint `GET /payway/estados` ya servía el dict dinámicamente — sin cambios en frontend ni migración de BD
- [x] Deploy automático vía Railway al push a `main`

**Notas**
- No requirió rebuild de Tauri ni nueva versión de la app desktop.

---

### HU-51 `[usuario]` — Mantenimiento base de datos Railway
Prioridad: ✅ Hecho · Tamaño: S · Estado: ✅ 2026-09-24

**Contexto**
`crud_operation_rows` creció a 576K filas / 202 MB → 95% del disco del plan $5 Railway (límite 500 MB).

**Resuelto**
- [x] Diagnóstico con Railway dashboard + queries directas a Postgres
- [x] VACUUM ANALYZE en todas las tablas
- [x] Bulk DELETE + TRUNCATE + VACUUM FULL: BD bajó de 213 MB → 12 MB
- [x] `cleanup_old_operations()` reescrita con bulk DELETE (antes ORM row-by-row, muy lento para 576K filas)
- [x] Retención reducida a 3 días (antes 90 días — la historia vieja no se usa)
- [x] Cleanup corre al startup y cada 24h vía scheduler bajo `job_lock`

**Notas**
- `crud_operation_rows` crece ~5K filas/día con uso normal (464 sellers). Con 3 días de retención: ~15K filas / ~1 MB. Margen amplio.
- Con el plan $5 de Railway (500 MB) estamos ahora al ~2% de uso.

---

### HU-60 `[usuario]` — CRUD Medios de Pago: filtros por interés, interés externo, default y emisor + correcciones masivas
Prioridad: 🟡 Alta · Tamaño: M · Estado: ✅ v2.2.0

**Contexto**
Los analistas necesitan poder identificar y corregir reglas con configuración incorrecta: interés habilitado, interés externo activo, `isDefault=true`, o emisor distinto de Banco de la Provincia de Buenos Aires. Para resolverlo en masa, necesitan filtrar esas reglas y aplicar correcciones directamente desde el Update.

**Criterios de aceptación**
- [x] Filtro "Interés": Todos / Sin interés ✓ / Con interés ✗ — evalúa `interestRate > 0` o `interestTax > 0` en cada cuota
- [x] Filtro "Interés externo": Todos / False ✓ / True ✗ — evalúa `externalInterest` con la lógica `_is_interes_externo_val`
- [x] Filtro "Default": Todos / No ✓ / Sí ✗ — evalúa `isDefault`
- [x] Filtro "Emisor": Todos / Banco Provincia ✓ / Otro emisor ✗ — evalúa si "provincia" está en `issuer.name`
- [x] En Actualizar: checkbox "Poner interés a 0" → zeroes `interestRate` + `interestTax` en todas las cuotas
- [x] En Actualizar: checkbox "Interés externo → false" → `externalInterest = false`
- [x] En Actualizar: checkbox "Corregir emisor → Banco Provincia" → `issuer = {"name": "banco de la provincia de buenos aires"}`
- [x] Compatible con dry run y async (sin cambios en flujo de ejecución)
- [x] Badge "activos" en el colapsable de filtros refleja los nuevos filtros

---

## Épica: Profesionalización

### HU-61 `[propuesta]`
**Como** admin, **quiero** que un scope vacío no signifique "todos los sellers", **para** no ejecutar una operación real sobre todos por error.

- Prioridad: 🔴 Crítica · Tamaño: S · Estado: 📋 Backlog

**Notas:** Con "Seller específico" o "Lista de sellers" y nadie elegido, se envía `seller_ids: []`, que el backend interpreta como todos. `ScopeSelector.jsx`.

### HU-62 `[propuesta]`
**Como** admin, **quiero** que la contraseña inicial de usuarios importados no tenga un valor por defecto en el código, **para** que nadie pueda adivinarla.

- Prioridad: 🟡 Alta · Tamaño: S · Estado: 📋 Backlog

**Notas:** `DEFAULT_INITIAL_PASSWORD` en `users/service.py`.

### HU-63 `[propuesta]`
**Como** dev, **quiero** dividir `crud_medios/service.py` y unificar la ejecución sync y async, **para** cambiar una regla en un solo lugar.

- Prioridad: 🟢 Media · Tamaño: L · Estado: 📋 Backlog

**Notas:** Más de 1.700 líneas con lógica repetida.

### HU-64 `[propuesta]`
**Como** usuario, **quiero** que validar un evento desde el CRUD respete los sellers de su scope, **para** no ver sellers que no participan.

- Prioridad: 🟢 Media · Tamaño: S · Estado: 📋 Backlog

**Notas:** `scope_seller_ids` se guarda pero la validación no lo usa.

### HU-65 `[propuesta]`
**Como** admin, **quiero** que el límite de intentos de login use la IP real, **para** que no afecte a todos a la vez.

- Prioridad: 🟢 Media · Tamaño: S · Estado: 📋 Backlog

**Notas:** Detrás del proxy de Railway, verificar qué IP recibe `slowapi`.

### HU-66 `[propuesta]`
**Como** dev, **quiero** quitar archivos y dependencias sin uso, **para** simplificar el mantenimiento.

- Prioridad: ⚪ Baja · Tamaño: S · Estado: 📋 Backlog

**Notas:** Ej.: `ValidacionEventosPage.jsx` no tiene ruta.
