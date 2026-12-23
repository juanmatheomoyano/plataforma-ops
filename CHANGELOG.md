# Changelog — Provincia Ops

Todos los cambios importantes del proyecto se documentan acá.
Formato: [versión] — fecha — descripción

---

## [Backend] — 2026-12-23 — Fechas del Excel en hora argentina

- **Fix:** `fecha_inicio` y `fecha_fin` de `PAGOS_CONSOLIDADO` salían en UTC, como las manda VTEX. Ahora van siempre en hora argentina (GMT-3) y como fecha real de Excel (`dd/mm/aaaa hh:mm:ss`), para poder ordenarlas y filtrarlas
- **Fix:** también van en hora argentina la `fecha` de la hoja `ERRORES`, el "Generado" de `RESUMEN` y la fecha del nombre del archivo

---

## [Backend] — 2026-12-22 — Motivos de eventos en el Excel

- **Fix:** un seller que durante el evento ofrece más cuotas que el máximo queda "A corregir" aunque no tenga armado el evento (antes figuraba "No configurado")
- Si una tarjeta tiene reglas del evento sin level, el motivo lo dice explícitamente: solo 1 pago puede ir sin level
- **Fix:** las promos largas que siguen corriendo durante un evento (ej. 01/12 al 31/12) ya no se toman como reglas del evento. Una regla que empezó más de 2 días antes del evento no cuenta para controlar sus fechas, conector ni levels; sus cuotas sí cuentan para el máximo. En "Especial reyes 2026" los "A corregir" bajan de 153 a 40
- **Fix:** la columna "Motivos eventos" del Excel salía vacía cuando el export venía de una app 2.1.8 o anterior, que no manda los motivos. Ahora el servidor los recalcula para los sellers "A corregir" que llegan sin motivo. No hace falta actualizar la app

---

## [2.3.0] — 2026-12-17 — Acuerdos de la mesa de cuotas, sesiones, roles y linters

### CRUD Medios de Pago — Validación
- Los grupos fijos pasan a ser solo **1 pago** y **6 cuotas**. Las cuotas de 9 a 24 se validan con un evento
- Tres estados: **Ok**, **A corregir** y **No configurado**. Las reglas deshabilitadas o vencidas no cuentan; las programadas a futuro quedan "A corregir" con su fecha de inicio
- La vigencia se calcula con fecha y hora argentina. Antes usaba el día en UTC y después de las 21 h daba mal el estado y el máximo de cuotas
- Nuevo filtro en pantalla: **Más de 6 cuotas activas**
- **Fix crítico:** con "Por analista", "Seller específico" o "Lista de sellers" sin nadie elegido, la operación corría sobre todos los sellers. Ahora no se puede ejecutar hasta elegir
- Excel: los números se exportan como números, y "Motivo" se divide en "Motivos generales" y "Motivos eventos"

### Eventos
- Eventos superpuestos (ej: Black Friday y su extensión): las reglas de uno ya no generan errores en el otro. El seller que no configuró un evento queda "No configurado"
- Conector, firmas y niveles se evalúan solo sobre las reglas del evento
- **Fix:** "Editar evento" cargaba la hora en formato de 12 h. Al guardar, 00:00 pasaba a 12:00 y 23:59 a 11:59
- Fix: los campos de fecha y hora ya no se superponen al crear o editar

### Sesiones y roles
- Un refresh token ya no sirve para llamar a la API. Las sesiones abiertas se renuevan solas
- Cerrar sesión y resetear la contraseña de un usuario ahora revocan el refresh token
- Fix: con la contraseña incorrecta, el login recargaba la pantalla sin mostrar el error
- El frontend muestra lo mismo que el backend autoriza: el supervisor deja de ver Auditoría y el analista ve Payway
- Cambiar el rol de un usuario actualiza también sus roles v2

### Técnico
- Ruff y ESLint corren en CI. Matriz de permisos ampliada a eventos, dashboard, payway, auditoría y escritura CRUD
- Fix: si falla el resumen del dashboard, se muestra el dashboard básico en vez de una pantalla en blanco

---

## [2.2.3] — 2026-11-27 — Fix: filtro A+B para date-check de eventos

### Validación de eventos — Fix
- **Opción A**: solo se date-checkean reglas cuya fecha de inicio o fin está a ≤2 días del inicio/fin del evento. Reglas de mes entero (ej: 01/11→30/11) ya no aparecen como "A corregir" por fechas incorrectas
- **Opción B**: la regla debe cubrir al menos el 50% de las cuotas requeridas (≥2 de {9,12,18,24}). Reglas con una sola cuota (ej: solo 9 cuotas) quedan excluidas del date-check
- Si ninguna regla del seller pasa ambos filtros → "No configurado" (no tiene reglas específicas del evento)

---

## [2.2.2] — 2026-11-27 — Fix: validación de eventos — No configurado exacto + matching estricto de fechas

### Validación de eventos — Fixes críticos
- **"A corregir" falso positivo eliminado**: sellers sin las cuotas requeridas del evento (9/12/18/24) se marcan correctamente como "No configurado" en lugar de "A corregir". Sellers con reglas amplias de otros eventos que coincidían en ventana de tiempo ya no se ven afectados
- **Matching bidireccional estricto de fechas**: una regla que inicia antes O después del evento, o termina antes O después, se marca "A corregir" con detalle del desfasaje ("inicia temprano", "vence tarde", etc.). Antes solo se detectaban reglas que iniciaban tarde o terminaban antes
- **Reglas sin fecha también son error**: si el evento tiene fecha definida y la regla no tiene fecha de inicio o fin, se indica explícitamente como incorrecto
- **Fechas obligatorias al crear eventos**: el schema `EventoCreate` ahora requiere `fecha_ini_art` y `fecha_fin_art`. Se elimina el fallback a `datetime.now()` que expiraba los eventos inmediatamente al crearlos sin fecha
- **Validación de fechas en "Guardar evento"**: el panel de validación ahora exige fecha de inicio y fin antes de permitir guardar un evento

---

## [2.2.1] — 2026-10-31 — Fix: horario en fechas de Actualizar + conversión AR→UTC correcta

### CRUD Medios de Pago — Fix
- En el formulario de Actualizar, las fechas de inicio y fin ahora incluyen picker de hora (HH:MM) además de la fecha
- Corregido bug donde se enviaba el string de fecha crudo (`"2026-11-01"`) sin convertir a ISO UTC — VTEX recibía una fecha inválida
- La conversión es idéntica al formulario de Crear: la hora ingresada en AR (UTC-3) se convierte correctamente a UTC antes de enviar (`21:00 AR → 2026-11-02T00:00:00.000Z`)
- Sin hora = `00:00` en inicio, `23:59` en fin (mismos defaults que Crear)

---

## [2.2.0] — 2026-10-30 — Filtros por interés, interés externo, default y emisor + correcciones masivas (HU-60)

### CRUD Medios de Pago — Nuevos filtros
- **Interés**: filtra reglas "Sin interés ✓" (ninguna cuota con `interestRate > 0` ni `interestTax > 0`) o "Con interés ✗" (al menos una cuota con interés)
- **Interés externo**: filtra reglas con `externalInterest = false ✓` o `externalInterest = true ✗`
- **Default**: filtra reglas con `isDefault = false ✓` o `isDefault = true ✗`
- **Emisor**: filtra reglas con `issuer.name` conteniendo "provincia" ✓ o cualquier otro emisor ✗
- El badge "activos" en el colapsable de filtros refleja los 4 nuevos filtros

### CRUD Medios de Pago — Nuevas acciones de Actualizar
- **Poner interés a 0**: pone `interestRate = 0.0` e `interestTax = 0.0` en todas las cuotas de `installmentOptions.installments`
- **Interés externo → false**: fuerza `externalInterest = false` en la regla
- **Corregir emisor → Banco Provincia**: sobrescribe `issuer = {"name": "banco de la provincia de buenos aires"}`
- Compatible con dry run (muestra las keys que se van a cambiar) y operación async

---

## [2.1.9] — 2026-10-30 — Visa Electron sin levels/cuotas + motivos de eventos en Excel

### CRUD Medios de Pago — Visa Electron (HU-57, parcial)
- Al seleccionar solo "Electron" en el formulario de creación, se muestra un info box bloqueado con la configuración fija (Política Main · Argentina · Banco de la Provincia de Buenos Aires) en lugar del selector de levels
- El campo de cuotas se oculta automáticamente para Electron
- El nombre de regla se genera como `ELECTRON` o `PREFIX_ELECTRON` automáticamente
- La validación de "al menos un level" y la validación de level `__no_level__` se saltean cuando el único brand es Electron
- El backend ya manejaba correctamente `levels=[]` (→ `[None]` → regla sin cardLevel) y `cuotas=[]` (→ `installmentOptions=null`); el único cambio requerido fue en el frontend

### CRUD Medios de Pago — Fix: motivos de eventos en Excel export
- Al exportar el Excel desde CRUD Read con columnas de eventos, la columna "Motivo" en `DASHBOARD_VENDEDORES` ahora incluye los motivos de los sellers "A corregir" en cada evento (ej: `[CyberWeek] Cuotas faltantes: [12, 18]`)
- Los motivos de eventos se agregan al final del campo Motivo junto a los motivos de grupos de cuotas, separados por ` | `
- Fix en tres capas: `ResultsTable.jsx` (envía `motivos_map`), `schemas.py` (acepta `motivos_map`), `excel_export.py` (usa `motivos_map`)
- **Nota**: en la primera versión del fix faltó incluir `motivos_map` al convertir el schema a dict en `router.py`; corregido en el mismo release

---

## [2.1.8] — 2026-10-30 — 7 bug fixes de validación + dashboard + Samsung + CI auto-bump

### CRUD Medios de Pago — Bugs críticos (HU-58)
- **Samsung condition_id perdido** (`service.py`): clave `"condition"` duplicada en el dict de `execute_create` hacía que Python tomara el último valor (`None`), descartando el `condition_id` correcto. Reglas Samsung se creaban sin condición comercial → huérfanas en VTEX. Corregido eliminando la línea duplicada
- **`vigente_hoy` contaba reglas deshabilitadas** (`service.py`): `_is_vigente()` solo miraba fechas; una regla `enabled=false` dentro del rango se contaba como vigente. Ahora `parse_rule_enriched` asigna `"No (deshabilitada)"` a reglas deshabilitadas que estén en fecha, y `build_seller_dashboard` filtra por `habilitada == "Sí"` al contar `vigentes_hoy`
- **"Ok (vigente)" falso positivo** (`service.py`): `check_cuota_group` usaba reglas deshabilitadas como base de vigencia cuando no había reglas habilitadas con las cuotas correctas. Si esas reglas deshabilitadas tenían fechas en rango, el grupo aparecía "Ok (vigente)". Corregido retornando "Ok (inactiva)" directamente cuando `matching` está vacío
- **Dashboard del Excel con filtros activos** (`service.py`): `fetch_enriched_for_export` armaba el dashboard solo con las reglas que pasaban los filtros. Ahora el dashboard siempre se construye sobre todas las reglas del seller; los filtros aplican solo a `PAGOS_CONSOLIDADO`
- **Sellers con error de red contados como "A corregir"** (`service.py`/`schemas.py`): `sellers_a_corregir` se incrementaba para errores de red/credenciales. Agregado contador `sellers_error` separado en `EventoValidateResponse`

### CRUD Medios de Pago — Validación fecha/horario exacto de evento (HU-59)
- Nuevo bloque en `_run_evento_core`: compara `r_begin > event_ini` (regla empieza después que el evento abre) y `r_end < event_fin` (regla vence antes que el evento cierra)
- Genera motivos descriptivos con nombre de regla y hora real: `"Fecha/horario de inicio incorrecto — el evento abre DD/MM/YYYY HH:MM: <regla> (inicia DD/MM HH:MM)"`
- Solo aplica cuando el evento tiene fechas configuradas; comparación siempre en ART (UTC-3)

### CRUD Medios de Pago — Motivos de evento visibles en dashboard (HU-59)
- `_loadEventoColumns` (antes) solo guardaba `resultMap` (seller_id → estado) y descartaba los motivos. Un seller "A corregir" no mostraba por qué
- Ahora también construye `motivosMap` (seller_id → string[]) y lo guarda en `eventoColumns`
- `DashboardTable.allMotivos()` combina motivos de grupos + motivos de eventos; estos últimos prefijados con el nombre del evento para distinguirlos cuando hay varios eventos cargados en simultáneo

### CI — Auto-bump de versión antes del build
- El workflow `release.yml` ahora actualiza `tauri.conf.json` con la versión del tag antes de compilar. Antes había que actualizar el archivo manualmente o el `.exe` se generaba con la versión anterior, rompiendo el auto-updater (el instalador se llamaba `Provincia-Ops_2.1.7_x64-setup.exe` aunque el release fuera v2.1.8)

---

## [2.1.7] — 2026-10-27 — Excel export mejorado + delete con antifraud + columna antifraude

### CRUD Medios de Pago — Export Excel unificado
- Dos botones de descarga en todos los resultados (R, C, U, D):
  - **"Exportar Excel completo"**: descarga el Excel rico (RESUMEN + DASHBOARD_VENDEDORES + PAGOS_CONSOLIDADO + ERRORES) sin filtros — panorama total del scope
  - **"Exportar Excel con filtros"**: mismo formato pero aplicando los filtros configurados (brands, levels, estado, etc.)
- Para **Read**: ambos botones en el header, ninguno dentro del tab Detalle (sin duplicados)
- Para **C/U/D**: ambos botones en la barra de resultados
- Eliminado el export frontend básico (hoja única, sin formato) — reemplazado por el backend

### CRUD Medios de Pago — Columna Antifraude en Excel
- `PAGOS_CONSOLIDADO` ahora incluye columna **Antifraude** con el nombre del proveedor (ej. `Koin-Antifraud`) o `No` si la regla no tiene antifraud configurado
- Extraído desde el campo `antifraud.implementation` de la regla VTEX — nombre corto (última parte del string de implementación)

### Fix: eliminar reglas con antifraud en cualquier seller
- El borrado en dos pasos (PUT antifraud→null → DELETE) se aplicaba solo a sellers Samsung
- Ahora aplica a **cualquier seller** cuya regla tenga antifraud activo — VTEX rechaza el DELETE directo cuando hay antifraud

---

## [2026-10-23] — Samsung en CRUD Medios de Pago + fix listado de sellers

Cambios backend-only, sin nueva versión del .exe.

### CRUD Medios de Pago — Samsung Mirgor y Samsung Línea Hogar (HU-55)
Dos nuevos sellers (`samsungar` / `samsungarvisuar`) con lógica especial: sus reglas VTEX viven dentro de la cuenta `baproar` pero se distinguen por `condition.id` (2 = Samsung Mirgor, 3 = Samsung Visuar). El CRUD los trata como sellers independientes en el scope selector.

- Nueva constante `_SAMSUNG_CONFIG` en `crud_medios/service.py` que mapea seller ID → cuenta VTEX, `condition_id`, y IDs de afiliación para conector y antifraud
- `fetch_seller_rules`: usa cuenta `baproar` y filtra reglas por `condition.id`
- `execute_create`: sobreescribe conector (Payway Samsung / Payway Samsung Visuar), usa `salesChannels: [{id: ":ALL:"}]`, agrega antifraud Koin (`d31729c1-…`) y la condición comercial correspondiente
- `execute_update` y `execute_delete` ruteados a cuenta `baproar`
- `execute_delete`: borrado en dos pasos para reglas con antifraud (PUT antifraud→null, luego DELETE) — VTEX rechaza DELETE directo con antifraud activo
- Sin migración de BD ni cambios en frontend

### Fix: listado de sellers incompleto
- `GET /sellers` tenía `limit=200` por defecto → subido a `10000`
- `get_active_sellers` (scope selector del CRUD) filtraba por `estado_keys == activo`, excluyendo sellers con keys vencidas → filtro eliminado, ahora retorna todos los `is_active=True`

---

## [2.1.6] — 2026-10-23 — Ícono PO verde + fix instalación duplicada + analistas en Eventos

### Ícono de aplicación actualizado
El ícono de ventana, barra de tareas y acceso directo del Start Menu ahora muestra el escudo PO verde del sistema de diseño actual. Se genera automáticamente en CI desde `icon-source.svg` con `tauri icon`.

### Fix: instalación duplicada al actualizar
Al cambiar `productName` en v2.1.5 (espacios → guiones), Windows lo registraba como app distinta y se instalaban dos versiones en paralelo. Corregido con un hook NSIS (`nsis-hooks.nsi`) que desinstala silenciosamente cualquier versión previa ("Provincia Ops" o "Provincia-Ops") antes de instalar la nueva. El usuario no ve nada — el instalador simplemente reemplaza.

### productName restaurado a "Provincia Ops"
El nombre visible del programa (Start Menu, barra de tareas, título de ventana) vuelve a mostrarse con espacio. El instalador mantiene guiones en el nombre de archivo (`Provincia-Ops_X.Y.Z_x64-setup.exe`) gracias a un paso de renombrado en el CI — las URLs siguen siendo limpias.

### Rol analista: acceso completo a Eventos
Los usuarios con rol `analista` ahora pueden crear, editar, activar/desactivar y eliminar eventos. Antes solo podían ver los eventos vigentes.

### Logo: texto "PO" centrado verticalmente
Ajuste sutil de `dy` en el componente `ProvinciaMark` (0.06em → -0.02em) para corregir el desplazamiento visual hacia abajo del texto en el escudo.

---

## [2.1.5] — 2026-10-05 — Fix auto-updater + estados SAC completos + pipeline de releases

### Fix auto-updater (roto desde v2.0.0)
El auto-updater fallaba silenciosamente en todas las versiones 2.x. Causa raíz: el nombre del instalador usa espacios (`Provincia Ops_X.Y.Z_x64-setup.exe`) que GitHub convierte a puntos al subir el asset, pero `RELEASE_URL` en Railway guardaba `%20` → 404 al descargar. Corregido cambiando `productName` a `"Provincia-Ops"` (con guion) — los instaladores futuros se llaman `Provincia-Ops_X.Y.Z_x64-setup.exe`, sin ambigüedad.

### Pipeline de releases totalmente automatizado
Cada release ahora se dispara con un `git tag vX.Y.Z && git push origin vX.Y.Z`. GitHub Actions se encarga de todo:
- Build en Windows runner (sin restricciones de Smart App Control)
- Firma del instalador con la clave Tauri
- Creación del GitHub Release con `.exe` y `.sig`
- Actualización de `backend/release_info.json` con versión, firma y fecha → commit automático a `main` → Railway redeploy automático

No se requiere ninguna acción manual ni acceso al dashboard de Railway para publicar futuras versiones.

### Backend: metadata de release versionada en el repo
`backend/release_info.json` reemplaza las env vars `RELEASE_URL`, `RELEASE_DATE`, `RELEASE_NOTES` y `RELEASE_SIGNATURE` de Railway. El endpoint `GET /api/updates/latest` lee este archivo primero; las env vars quedan como fallback legacy. La URL se construye automáticamente desde la versión del archivo.

### Estados SAC Payway completos
`SAC_ESTADO_IDS` en `sac_client.py` ampliado de 8 a 57 estados con todos los IDs reales del SAC de producción. Incluye los críticos faltantes: Devolución Confirmada, Anulación Confirmada, Procesada, Fallida, Reversada, entre otros. El selector del frontend se actualiza automáticamente vía `GET /payway/estados`.

---

## [2.1.4] — 2026-09-24 — Jobs Payway en segundo plano + fix crash validación

### Persistencia de jobs al navegar
Tanto la validación de credenciales como la descarga de reportes Payway ahora sobreviven si el usuario navega a otro módulo y vuelve. El `job_id` se guarda en `localStorage` y se restaura al montar el componente — la barra de progreso retoma automáticamente.

### Fix: pantalla en blanco al hacer click en Validar
Al iniciar la validación, `validateJob` era `null` mientras `starting=true`, lo que causaba un acceso nulo en la barra de progreso y crasheaba el componente. Corregido con estado `starting` explícito y optional chaining en el JSX.

### Tab "Descargar reporte" habilitada con job activo
La tab permanece habilitada aunque el usuario no tenga una sesión de validación activa en la pestaña, siempre que haya un job de reporte en curso restaurado desde localStorage.

---

## [2.1.3] — 2026-09-24 — Validación SAC async + localStorage + fix crash

### Validación de credenciales ahora async con progress bar
Con 650+ sellers, la validación sincrónica superaba los 300s de timeout de Railway. Ahora es un job async (202 + polling cada 1s). Concurrencia 5→20, timeout por credencial 10s (fail-fast).

### Fix crash pantalla blanca
`validateJob` nulo durante `starting=true` causaba TypeError en la barra de progreso. Corregido.

---

## [2.1.2+] — 2026-09-24 — Permisos Payway extendidos a rol analista

### Cambio de autorización
- Los 5 endpoints de Payway (`/validate`, `/estados`, `/reports/generate`, `/jobs/{id}`, `/jobs/{id}/download`) ahora aceptan `analista` además de `admin` y `supervisor`.
- `viewer` sigue sin acceso.
- Sin migración de BD — es un cambio de guard en `backend/app/modules/payway/router.py`.

---

## [2026-09-24] — Mantenimiento BD: limpieza `crud_operation_rows` + retención automática

### Problema
`crud_operation_rows` había crecido a 576K filas / 202 MB (95% del disco en el plan $5 Railway).

### Acciones realizadas
- VACUUM ANALYZE en todas las tablas
- Bulk DELETE de 326K filas con más de 30 días (SQL directo, no ORM)
- TRUNCATE de las 249K filas restantes para reclamar espacio físico (VACUUM FULL no podía correr con disco lleno)
- VACUUM FULL post-truncate: BD bajó de **213 MB → 12 MB**

### Cleanup automático implementado
- `cleanup_old_operations()` reescrita con bulk DELETE (antes ORM row-by-row sobre 576K filas)
- Retención: **3 días** (antes 90 días)
- Corre al startup del backend y cada 24h vía `AsyncIOScheduler`, bajo `job_lock` distribuido

---

## [2.1.2] — 2026-09-23 — Reporte Payway como ZIP + IDSITES enriquecido + ambiente hardcoded

### Reporte Payway ahora es un ZIP con estructura completa
Antes bajabas un solo `Consolidado.xlsx`. Ahora bajás un `Payway_Reporte_YYYY-MM-DD_YYYY-MM-DD.zip` con:
- `Logs/descarga_YYYYMMDD_HHMMSS.log` — bitácora legible con timestamps por usuario/site (info/warn/error)
- `Consolidado.xlsx` — todas las transacciones en una hoja
- `Payway_IDSITES.xlsx` — índice por site con 3 estados visuales
- `Transacciones/Payway_{idsite}_{seller}.xlsx` — un archivo por seller (solo los que tienen filas)

### `Payway_IDSITES.xlsx` enriquecido
Antes solo destacaba errores. Ahora tiene 3 estados con color en toda la fila:
- 🟢 **OK** — verde claro con conteo de transacciones descargadas
- 🟡 **SIN FILAS** — amarillo, login OK pero 0 transacciones en el rango
- 🔴 **ERROR** — rojo con mensaje del fallo

Nueva columna `Transacciones` con el conteo alineado a la derecha. Freeze del header.

### Ambiente hardcoded a Producción
El selector Sandbox/Producción quedó fuera — la app siempre apunta a producción (el SAC de sandbox no tiene datos útiles). Constante interna por si en el futuro se reabre.

### Fixes
- Bug latente: `router.py::generate_report` referenciaba `ambiente` (indefinido) en la rama sin `validated_sites_json`. Corregido a `_AMBIENTE`.
- Frontend `handleDownload` renombra `.xlsx` → `.zip` y filtro del diálogo actualizado.

---

## [2.1.1] — 2026-09-23 — Hotfix: descarga XLSX Payway en Tauri

Bug de v2.1.0: al tocar "Descargar XLSX" en el módulo Payway no pasaba nada. El código usaba el patrón `<a download>` del browser que Tauri WebView no soporta.

### Fix
- `PaywayPage.jsx::handleDownload` migrado al patrón nativo Tauri (`save` dialog + `writeFile`), consistente con Sellers/CRUD/Users que ya usan lo mismo.
- Response bajado como `arraybuffer` (antes `blob`) para que `writeFile` reciba `Uint8Array` correctamente.

### Sin otros cambios
Backend Payway idéntico. Solo hotfix frontend.

---

## [2.1.0] — 2026-09-23 — Módulo Payway operativo (validar credenciales + descarga de reporte) + ventana responsive

Primer módulo funcional de Payway. Reemplaza al skeleton que quedó en v2.0. Cero persistencia: todo vive en memoria durante el job.

### Payway — Fase 1 y 2 (Fase 3 rotación queda para v2.2)
- **Backend nuevo** `app/modules/payway/`:
  - `sac_client.py` — cliente async httpx contra `live.decidir.com` (SAC). Login + get sites + descarga día por día + re-login automático si la sesión expira. Portado del standalone `descargador_sac.py`.
  - `excel_io.py` — parseo del `PaywayKeys.xlsx` (columnas usuario/contraseña) + generación del XLSX consolidado en memoria (con "Vencido" calculado client-side).
  - `service.py`:
    - `validate_credentials()` — Semaphore(5), login SAC de prueba por credencial, devuelve estados + sites.
    - `run_report()` — descarga masiva con Semaphore(10) por usuario (los sites de un mismo user van secuenciales para no romper la cookie SAC). Retry x3 por día, dedup por `Id_Operacion`, dedup, actualiza progreso en el job.
  - `jobs.py` — Job store in-memory con TTL 30min, Lock async, auto-purge de jobs terminados. Modelo `Job` con `processed_units`/`total_units`, `result_xlsx` (bytes para stream), `meta` (metadata para UI).
- **Endpoints** (`/api/payway/*`, todos gateados por `admin`/`supervisor`):
  - `POST /validate` — sube xlsx, valida logins, devuelve tabla de estados.
  - `GET /estados` — catálogo estados SAC para dropdown.
  - `POST /reports/generate` (202) — arranca job async con `validated_sites_json` opcional para saltear descubrimiento.
  - `GET /jobs/{id}` — polling status/progress (owner-only via `user_id`).
  - `GET /jobs/{id}/download` — stream del XLSX consolidado.
- **Frontend** `PaywayPage.jsx` rediseñado end-to-end:
  - Tab **Credenciales**: dropzone xlsx + select ambiente + botón validar. Cards con Total/OK/Error/Sites. Tabla con Estado/Usuario/Sites/Detalle. Botón "Descargar reporte con estas credenciales →" salta al Tab 2.
  - Tab **Descargar reporte**: guard si no hay validación previa. Grid con Desde/Hasta/Estado/Generar. Estimación `sites × días` visible. Progress bar con polling cada 2s. Card verde con resumen + botón "Descargar XLSX" cuando termina. Tabla por site con errores destacados.
  - Tab **Rotar contraseñas**: visible pero disabled con badge "v2.2".
- **Deps nuevas**: `beautifulsoup4>=4.13,<5.0` en `requirements.txt`.
- **Scripts local test**:
  - `scripts/test_payway_validate.py <xlsx>` — valida el flujo de login SAC sin backend levantado.
  - `scripts/test_payway_report.py <xlsx> <from> <to>` — corre `run_report()` completo, guarda XLSX en `scripts/_out/`.

### Ventana Tauri responsive
- Arranque en 1180×720 (antes 1280×800), min 900×560 (antes 1024×600), `center: true` para pantallas chicas.
- Sidebar colapsable con toggle manual + auto-collapse cuando `window.innerWidth < 1180`. Preferencia persistida en `localStorage`. Tooltips en modo colapsado. Dropdown de usuario se abre a la derecha cuando la sidebar está cerrada.
- `PageHeader` responsive: título 3xl→2xl en <640px, acciones a línea nueva en mobile, padding container 16px mobile / 24px desktop.

### Notas técnicas
- Sin migraciones nuevas — el módulo Payway es efímero por diseño (no persiste credenciales ni XLSX).
- El job store es in-memory; con múltiples réplicas de Railway habría que migrarlo a Redis/BD. Por ahora corre 1 instancia y alcanza.
- La rotación de contraseñas (v2.2) usa las mismas credenciales del `PaywayKeys.xlsx` — el user sube el mismo archivo y el backend genera un nuevo xlsx con las contraseñas actualizadas.

---

## [2.0.0] — 2026-09-23 — Plataforma pro: rebrand total + Dashboard v2 (Owner) + multi-rol infra + módulo Payway (skeleton)

Release grande. Cambio de imagen completo (Modelo A del branding), Dashboard ejecutivo con datos reales del marketplace, fundamentos para multi-rol y skeleton del módulo Payway.

**Breaking**: JWT ahora incluye `roles: []` — todos los usuarios re-loguean una vez al abrir v2.0.

### Frontend — rebrand Modelo A
- Fuentes self-hosted **Plus Jakarta Sans** (400-800) + **IBM Plex Mono** (400-600) en `public/fonts/` — cero deps de red, se ve igual online y offline.
- Paleta nueva: cyan marca `#0AA0DC` · verde acción `#1F9E48` · lima acento `#B9D400` · tinta `#0B2230` · fondo `#F6F9FB`.
- Tokens `brand.*` en Tailwind + variables CSS en `index.css` (light/dark).
- **Sidebar rediseñada**: Dashboard suelto arriba, secciones agrupadas (Operación/Análisis/Automatización/Administración), eyebrows mono, item activo con brand-cyan + acento lima lateral, user dropdown ↑ con Configuración/Feedback (stub)/Cerrar sesión.
- **Login split-hero**: panel tinta con marca grande + mesh gradient + grid blueprint · panel derecho form limpio con labels mono.
- Logo con variantes `on-dark`/`on-light`/`auto` — arregla el "Provincia" negro en dark mode.
- **PageHeader + PageContainer** compartidos aplicados a Sellers, CRUD, Eventos, Users, Auditoría, Configuración.

### Dashboard v2 (Owner/Admin)
- Backend: nuevo módulo `app/modules/dashboard/` con `orders_client.py` (VTEX Orders API) y `service.py` con cache in-memory 5min.
- Endpoint `GET /api/dashboard/summary` gateado por admin/supervisor — devuelve GMV 30d con delta vs 30d previos, serie diaria, órdenes 24h por status, sellers activos/inactivos, top 10 sellers por GMV.
- Frontend: `DashboardOwner.jsx` con **Recharts**:
  - KPI cards con delta_pct animado (↑verde / ↓rojo) y tabular-nums.
  - **LineChart** GMV últimos 30 días con gradient cyan.
  - **PieChart** órdenes 24h por estado (verde/ámbar/rojo/gris).
  - **BarChart horizontal** top 10 sellers.
  - Polling 5min matcheando TTL backend + skeleton loader.
  - Fallback transparente a `DashboardLegacy` si el endpoint responde 404.
- `Dashboard.jsx` rutea por rol: Owner/Admin → DashboardOwner, resto → DashboardLegacy (dashboards por rol restantes en v2.0.2+).

### Multi-rol infra (HU-38)
- Backend: `ROLES_V2` con 6 roles (`owner`, `admin`, `categorias`, `catalogo`, `activacion`, `administrativo`) + `LEGACY_ROLE_MAPPING`.
- Columna `users.roles` (ARRAY String(32) nullable) + migración `b1c2d3e4f5a6` con **backfill automático** desde `role` legacy:
  - admin → [owner, admin]
  - supervisor → [admin]
  - analista/viewer → [categorias]
- JWT incluye `roles: []` además del `role` legacy — tokens viejos siguen validando durante la transición.
- `UserOut.effective_roles` computed field.
- Frontend `hasRole()` con any-overlap match — funciona con rol único legacy y con array v2.
- Guards de endpoints y multi-select en `UserFormModal` quedan para v2.0.1.

### Módulo Payway (skeleton)
- Ruta `/payway` gateada por `["admin", "supervisor", "administrativo"]` — primer módulo del rol v2 nuevo.
- Página placeholder con hero de "próximamente v2.0.1" + 3 feature cards (Programación / Rotación segura / Auditoría).
- Entrada en sidebar sección "Automatización".
- Lógica real (schema + cron + cliente API Payway + auditoría) en v2.1.

### Fix operativo
- `check_1pago_group` ahora flaggea reglas obsoletas de 1 cuota **con** level (Visa/Master con `cuotas={1}` y `cardLevel != null` habilitadas) — pide eliminarlas para cumplir el nuevo manual VTEX.

### Notas técnicas
- Al primer arranque de v2.0 los usuarios re-loguean una vez (JWT nuevo con `roles`). Fricción mínima aceptada para no arrastrar capas de compatibilidad.
- El primer GET a `/dashboard/summary` en un pod recién levantado tarda 3-6s (call real a BaproAR Orders API); siguientes requests <10ms hasta que expira cache (5min).
- Si BaproAR falla, el endpoint devuelve series vacías sin romper la UI (log-only).
- Recharts (~50KB gz) sumado como dep.
- Encode Sans queda como fallback ultimo (por si algún usuario tiene cache del v1.7.x).

---

## [1.7.14] — 2026-08-13 — CRUD async con polling + validación "1 pago" nueva + rebrand logo (HU-47, HU-48, HU-49)

Fix crítico: las operaciones write (Create/Update/Delete) contra "todos los sellers" (~658) tiraban "Error al ejecutar operación" a los 300s por el timeout del proxy de Railway. Se resolvió con patrón async + polling y paralelización agresiva.

### Backend
- **HU-47** Nueva ruta `POST /api/crud-medios/execute-async` (status 202) para operaciones C/U/D. Devuelve `operation_id` inmediatamente; el trabajo corre en background con `asyncio.create_task` + sesión de BD propia.
- **HU-47** Progreso persistido en `crud_operations.processed_units`/`total_units`/`status` (nueva migración `f7a8b9c0d1e2`). Estados: `pending → running → done | error`.
- **HU-47** `GET /operations/{id}` extendido con `status`, `processed_units`, `total_units`, `error_message`. El frontend hace polling cada 2s.
- **HU-47** Paralelización de `execute_create`, `execute_update`, `execute_delete` con `asyncio.Semaphore(16)` y `asyncio.gather`. Antes era serial por seller → cuello de botella real.
- **HU-47** `fetch_all_sellers_parallel` concurrency 8 → 20.
- **HU-48** Nueva `check_1pago_group()` — el grupo "Tarjetas en 1 pago" ahora valida contra el nuevo manual VTEX: OK requiere Visa (PS 2) 1 cuota sin cardLevel + Mastercard (PS 4) 1 cuota sin cardLevel + Visa Electron (PS 10) habilitada. Motivos claros de qué falta cuando "A corregir".

### Frontend
- **HU-47** `CrudMediosPage.jsx`: para C/U/D no-dry-run llama a `/execute-async` y hace polling hasta `status=done|error`. R y dry-runs mantienen el flujo sincrónico.
- **HU-47** `ExecutionPanel.jsx`: nueva **barra de progreso** con contador `X de Y sellers procesados` durante la operación async.
- **HU-49** Logo `logo_provincia_ops.svg` refinado: wordmark con contorno blanco fino elegante (paint-order stroke), cuadro "PO" con borde blanco 1.25px, tipografía peso 600.
- **HU-49** Sidebar y Login: recuadro contenedor con fondo celeste Bapro (`#009EE0`) fijo (indiferente al tema claro/oscuro).

### Migraciones
- `f7a8b9c0d1e2_crud_operation_async_status`: agrega columnas `status`, `total_units`, `processed_units`, `error_message` a `crud_operations` + índice sobre `status`. Server defaults preservan compatibilidad con filas existentes.

---

## [1.7.13] — 2026-08-12 — Repo público: rebrand + sanitización + updater con timeout/fallback (HU-44)

Preparación para abrir el repo. Se sacaron todas las referencias a la empresa y a personas concretas del código y de la doc pública. Además se resolvió el bug histórico del auto-updater que quedaba pegado en "Descargando…" (HU-44).

### Rebrand & sanitización
- **Módulo marketplace VTEX**: renombrado `sellers/baproar_client.py` → `sellers/marketplace_client.py`. Env vars `BAPROAR_APP_KEY/TOKEN` → `MARKETPLACE_APP_KEY/TOKEN`, y nueva `MARKETPLACE_URL` (antes hardcodeada).
- **Publisher/identifier Tauri**: `Provincia NET` → `Provincia Ops`, `com.provincianet.plataforma-ops` → `com.provinciaops.app` (⚠️ nuevo identifier — no upgrade automático desde v1.7.12; una vez que se instala v1.7.13, siguientes updates fluyen normal).
- **Logo**: sacado `logo_provincia_compras-02.svg`, agregado `logo_provincia_ops.svg` (placeholder simple tipo wordmark "PO Provincia Ops"). Actualizados `Login.jsx`, `Sidebar.jsx`, `Dashboard.jsx`.
- **Docs**: barrido en `README.md`, `ARCHITECTURE.md`, `RUNBOOK.md`, `API.md`, `MANUAL_USUARIO.md`, `RETRO.md`, `BACKLOG.md`, `CHANGELOG.md` para reemplazar "BaproAR"→"Marketplace" y "Provincia Compras/NET"→"Provincia Ops". Se removió el password default `Provincia.2026` del manual (ahora "la contraseña inicial que te dé el administrador").
- **Contraseña default de import** ahora se lee de env var `DEFAULT_INITIAL_PASSWORD` con fallback `ChangeMe.2026` (antes hardcoded `Provincia.2026`).

### Auto-updater (HU-44)
- **`useAutoUpdate.js`** reescrito:
  - `Promise.race` con timeout de 60s en `downloadAndInstall()`.
  - Barra de progreso en el toast (`Descargando v1.7.13… 34%`) usando `onEvent` (`Started`/`Progress`/`Finished`).
  - Fallback: si la descarga falla o timeout, toast con botón **"Abrir descarga"** que abre `github.com/.../releases/latest` en el browser (vía `@tauri-apps/plugin-opener`).
  - Sentry captura el fail con tag `reason: download-failed` + tamaño y bytes descargados para debug.
- Se agregó `@tauri-apps/plugin-opener` (dep JS del plugin que ya estaba en Cargo).

### Sin migración
No hay cambios de BD. El rename de env vars sí requiere actualizar Railway.

---

## [1.7.12] — 2026-08-12 — CRUD: soporte "Sin level" para reglas de 1 pago + fix chip Corporate T

Cambio operativo pedido por VTEX (nuevo manual de medios de pago): las tarjetas de **1 pago** aplican a cualquier tipo de tarjeta y por lo tanto no llevan `cardLevel`.

### Backend
- **`crud_medios/service.py`**:
  - `execute_create`: sentinel `"__no_level__"` en `accion.levels` (o levels vacío) genera una combinación por brand con `cardLevel: null`, y el nombre de la regla omite el segmento de level (ej: `PROMO_VISA_1` en vez de `PROMO_VISA_GOLD_1`).
  - `_match_rule` (filtros): `"__no_level__"` en `filtros.levels` matchea reglas con `cardLevel` vacío/ausente. Coherente con include/exclude.
  - `execute_update`: `cambios.level == "__no_level__"` limpia el `cardLevel` de la regla (envía `null` a VTEX).

### Frontend
- **`OperacionSelector.jsx`**: nuevo chip **"Sin level"** en la lista de levels.
  - En Crear: el chip está deshabilitado hasta que `cuotas === 1`. Con cualquier otro valor queda gris con tooltip.
  - `buildNamePreview` omite el segmento de level cuando el chip elegido es "Sin level".
- **`FiltrosPanel.jsx`**: chip **"Sin level"** disponible como filtro regular en Leer/Actualizar/Eliminar. Si no se selecciona, las reglas sin level ya no aparecen en resultados (antes se colaban).
- **`CrudMediosPage.jsx`**: nueva validación — `"Sin level"` solo se permite con cuotas = `1`; combinarlo con cuotas > 1 devuelve mensaje claro.
- **Chip renombrado**: `Corporate` → `Corporate T` (valor `"corporate t"`). El chip anterior no matcheaba porque el `cardLevel.name` real en VTEX es `"Corporate T"`.

### UX
- Modal "¿Qué hay de nuevo?" cargará las notas amigables de esta versión al primer login post-update.

### Sin migración
No hay cambios de schema. Las reglas existentes con `cardLevel` siguen funcionando igual.

---

## [1.7.11] — 2026-08-05 — Sprint 2 completo: audit_log, /auditoria, logs JSON, modal post-update, aviso WinRAR

Cierre del Sprint 2. Todas las HU cerradas menos el badge de "hay update" en sidebar (menor, va a futuro).

### Backend
- **HU-08** Nueva tabla `audit_log` (migración `e5f6a7b8c9d0`): id, timestamp, user_id, username, role, action, entity, entity_id, ip, request_id, payload JSONB, 5 índices.
- **HU-08** Helper `record_audit()` en `core/audit.py` — best-effort (no rompe la operación si falla), redacta campos sensibles (`password`, `app_key`, `app_token`, etc.) automáticamente.
- **HU-08** Aplicado en 15 acciones críticas: auth.login/logout, user.create/update/deactivate/reset_password, seller.create/update/deactivate/marketplace_toggle, sellers.export (con y sin creds), crud_medios.c/u/d (no-dry-run), evento.create/update/toggle_active/delete.
- **HU-09** Nuevo módulo `auditoria` con 3 endpoints (admin-only): `GET /api/auditoria` paginado con filtros (username, action, entity, entity_id, from_date, to_date), `GET /api/auditoria/actions` para autocompletado, `GET /api/auditoria/export.csv`.
- **HU-10** Nuevo `core/logging_config.py`:
  - `JsonFormatter` custom sin deps externas (~130 LOC).
  - `RequestIdMiddleware` inyecta `X-Request-ID` (uuid v4 o el que venga del cliente) por request. Expuesto en response header.
  - Context vars propagan `request_id` + `user_id` + `username` + `role` a todos los logs de la request.
  - `set_log_user()` invocado desde `get_current_user`.
  - Formato legible en `APP_ENV=development`, JSON puro en prod.
  - Silencia `sqlalchemy.engine` y `httpx` a WARNING en prod.
- `client_ip()` helper respeta `X-Forwarded-For` para IP real detrás del proxy Railway.

### Frontend
- **HU-09** Nueva página `/auditoria` (admin-only): tabla paginada 50/pág con filtros por usuario, acción (con autocompletado datalist), entidad, entity_id, rango de fechas. Fila expandible muestra payload JSON + request_id.
- **HU-09** Link "Auditoría" en sidebar (ícono ScrollText) visible solo para admin.
- **HU-09** Botón "Export CSV" con el filtro activo.
- **HU-37** Nuevo hook `useVersionAnnouncement()` — compara versión actual contra `localStorage.last_seen_version`. Si son distintas, muestra `WhatsNewModal` con las notas de `/api/updates/latest`.
- **HU-37** Nuevo componente `WhatsNewModal` — se abre una vez tras cada update. Primera instalación no dispara (persiste silenciosamente).
- **HU-41** Aviso amber en `ExportSellersModal` después de mostrar el password: "Windows Explorer no puede extraer este .zip, usá WinRAR o 7-Zip" con link a 7-Zip.

---

## [1.7.10] — 2026-08-05 — HOTFIX: auto-updater diagnosticable

**Fix crítico** para el bug histórico del auto-updater que fallaba silenciosamente sin avisar al usuario.

### Root cause encontrado
- El `useAutoUpdate` viejo tenía `try/catch` con solo `console.log`. Cualquier fallo del updater (red, firma, permisos, dialog) se silenciaba.
- No había forma de saber qué pasaba desde el lado del usuario.
- Además, `window.confirm()` puede tener comportamiento inconsistente en WebView2.

### Frontend
- **HU-40** Reescrito `useAutoUpdate.js`:
  - `Sentry.captureException(e)` con contexto (versión actual + endpoint) en el catch.
  - `Sentry.addBreadcrumb` en cada paso del check.
  - `console.info` con estado en cada paso — para debug con DevTools.
  - `toast.error()` visible al usuario si algo falla (nunca más silencioso).
  - `toast.success/info` en éxito o cuando no hay update.
  - Reemplazado `window.confirm()` por `ask()` del `@tauri-apps/plugin-dialog` — diálogo nativo, más confiable.
  - Nuevo hook `useManualUpdateCheck()` para trigger manual desde UI.
- **HU-40** Nuevo botón **"Buscar actualizaciones ahora"** en `/configuracion` (con ícono spinning). Muestra versión instalada.
- Capabilities Tauri: agregado `dialog:allow-ask` y `dialog:allow-message`.

### Infra
- `RELEASE_URL` en Railway apunta ahora a `provincia-ops-1.7.10-setup.exe` (nombre limpio, sin espacios/puntos raros).

---

## [1.7.9] — 2026-08-05 — Sprint 2 (parcial): CI, versión visible, normalización de fechas

Segunda entrega. Sprint 2 quedó particionado: se releasea lo que ya está listo. HU-08 (audit_log), HU-09 (/auditoria), HU-10 (logs JSON), HU-37 (modal post-update), HU-40 (updater diagnosticable) y HU-41 (aviso WinRAR en modal) quedan para v1.7.10.

### Backend
- **HU-42** Helper `normalize_fecha()` en `sellers/service.py`: normaliza `fecha_creacion` a `dd/mm/aaaa` (AR). Detecta formato US `m/d/aaaa` cuando el día es > 12, deja intactos los ambiguos (ambos ≤ 12) y la basura (doble `//`, letras). Aplicado en 5 puntos: `create_seller`, `update_seller`, `import_sellers_from_file`, `import_update_sellers` y `_build_sellers_xlsx` (export).
- Nuevo script one-time `backend/scripts/normalize_fecha_sellers.py` con modo `--apply` y dry-run. Reporta convertidos / ya normalizados / ambiguos / sin parsear.
- **HU-11 (fix a)** `alembic/env.py` registra ahora también `eventos.models` y `core/scheduler` — sin esto `alembic check` reportaba drift falso.
- **HU-11 (fix b)** Migración `c3d4e5f6a7b8_add_marketplace_seller_id` convertida a no-op. Duplicaba una columna que `b2c3d4e5f6a7` ya agrega; en prod había sido "aplicada" manualmente en `alembic_version`, pero desde cero lanzaba `DuplicateColumnError`.
- **HU-11 (fix c)** `Evento.created_at` con `nullable=False` para sincronizar el modelo con la migración `f1a2b3c4d5e6`.

### Frontend
- **HU-39** Badge de versión (`v1.7.9`) al pie del sidebar, debajo de "Cerrar sesión". Selectable con el mouse para pegar en reportes de soporte.
- `vite.config.js` lee la versión desde `frontend/src-tauri/tauri.conf.json` en build y la inyecta como `import.meta.env.VITE_APP_VERSION`. Source of truth única para la versión de la app.

### Infra
- **HU-11** Nuevo `.github/workflows/ci.yml`: en cada push y PR a `main` corre `alembic upgrade head`, `alembic check` y `pytest` (con Postgres 16 como service), + `npm ci` y `npm run build`. Bloquea merges con drift de modelo o tests rojos.

### Docs
- `MANUAL_USUARIO.md` sección Sellers: aviso explícito de que Windows Explorer no puede extraer el `.zip` con AES-256 (error `0x80004005`); indicar usar WinRAR o 7-Zip.

### Migración de datos post-deploy
Después de que Railway aplique v1.7.9, correr una vez contra la BD de prod:
```
cd backend && python -m scripts.normalize_fecha_sellers            # dry-run
cd backend && python -m scripts.normalize_fecha_sellers --apply    # persistir
```

---

## [1.7.8] — 2026-07-30 — Sprint 1: Estabilización crítica

Cierre del Sprint 1 (7 historias de usuario). Foco en tapar los críticos de la auditoría antes de sumar features nuevas.

### Backend
- **CORS restringido (HU-02)**: whitelist explícita de orígenes (Tauri Windows/macOS/Linux + dev Vite). `allow_credentials=False` mantenido. Header `X-Export-Password` expuesto para que axios pueda leerlo. Test de regresión en `test_cors.py`.
- **Startup sync no-fatal (HU-03)**: el sync marketplace ahora corre en background (`asyncio.create_task`), no bloquea el arranque de la app. Si Marketplace está caído, la app arranca igual y el sync falla silenciosamente. Timeout explícito `httpx.Timeout(10.0, connect=5.0)` en el cliente Marketplace.
- **APScheduler con lock DB (HU-04)**: nueva tabla `scheduler_locks` + context manager `job_lock()`. Estrategia atómica con `INSERT ... ON CONFLICT DO UPDATE ... WHERE locked_until < NOW()` de Postgres. Evita jobs duplicados si Railway escala a más de 1 réplica. TTL de 30 min protege contra crashes.
- **Export sellers con credenciales (HU-05)**: nuevo endpoint que devuelve `.zip` con AES-256 (via `pyzipper`). Password random one-shot generado en el server (`secrets.token_urlsafe(12)`), expuesto en header `X-Export-Password`. Solo admin. Log de auditoría (username + user_id + bytes) por cada export.
- **Sentry integrado (HU-06)**: nuevo módulo `core/observability.py`. `init_sentry()` gateado por env var `SENTRY_DSN`. Integraciones FastAPI/Starlette/SQLAlchemy. `set_sentry_user()` taggea cada error con el user autenticado.
- **Matriz de tests de permisos (HU-07)**: nuevo `tests/test_role_permissions.py` — 73 tests declarativos (18 endpoints × 4 roles + 1 no-auth). Regression suite completa para autorización.
- Nueva migración: `d4e5f6a7b8c9_create_scheduler_locks`.
- Nuevas dependencias: `pytest-asyncio>=1.0`, `pyzipper>=0.3.6`, `sentry-sdk[fastapi]>=2.0`.

### Frontend
- **Dashboard con rol correcto (HU-01)**: `Dashboard.jsx` usa `supervisor` (rename desde `analista_senior` en v1.7.2). Bloque `ultimo_operador` removido. Módulos Eventos y Configuración agregados al menú del dashboard. Usuarios abierto a admin + supervisor.
- **Modal de export con credenciales (HU-05)**: nuevo `ExportSellersModal.jsx` con radio "sin/con credenciales", warning + checkbox "confirmo el riesgo", password mostrado una sola vez con botón Copiar.
- **Sentry frontend (HU-06)**: nuevo `core/observability.js`. `initSentry()` gateado por `VITE_SENTRY_DSN`. `setSentryUser()` invocado en login/logout con tag de rol.
- Nueva dependencia: `@sentry/react ^10.63`.

### Infra
- Nuevos tests de regresión: `test_cors.py`, `test_lifespan.py`, `test_scheduler_lock.py`, `test_role_permissions.py`.
- Env vars nuevas en Railway: `SENTRY_DSN` (opt), `APP_VERSION` (⚠ obligatoria para updater).

### Docs
- Nuevo `ARCHITECTURE.md`: cómo funciona la app por dentro (flujos, encriptación, scheduler lock, updater), estructura de código, DB, decisiones de seguridad, testing.
- Nuevo `API.md`: referencia completa de endpoints REST con request/response, roles, códigos de error, ejemplos curl.
- Nuevo `RUNBOOK.md`: operar en producción — deploy paso a paso, rollback, migraciones, incidentes, escenarios de emergencia (pérdida de secrets críticos), checklist de release.
- Nueva metodología Scrum-lite formalizada: `DOD.md`, `SPRINTS.md`, `BACKLOG.md`, `RETRO.md`.
- Nueva carpeta `Provincia Ops - Documentación/` destinada a SharePoint (Manuales + Estado del proyecto + Retrospectivas + Técnico).

---

## [docs] — 2026-07-29 — Documentación técnica formal

### Documentación
- Nuevo `ARCHITECTURE.md`: cómo funciona la app por dentro (flujos de auth, encriptación Fernet, CRUD, marketplace sync, scheduler lock, updater Tauri), estructura de código, DB + migraciones, decisiones de seguridad, testing.
- Nuevo `API.md`: referencia completa de endpoints REST (health, auth, users, sellers, crud-medios, eventos, updates) con request/response, roles, códigos de error y ejemplos curl.
- Nuevo `RUNBOOK.md`: operar en producción — deploy paso a paso backend + `.exe`, rollback, migraciones Alembic, incidentes típicos, escenarios de emergencia (pérdida de `FERNET_KEY` / `JWT_SECRET_KEY` / `tauri-signing.key` / DB), checklist de release.
- `README.md`: nueva sección "Documentación" con tabla que enlaza a todos los `.md`.
- Nueva carpeta `Provincia Ops - Documentación/` en la raíz con la estructura destinada a SharePoint (Manuales / Estado del proyecto / Retrospectivas).

---

## [1.7.7] — 2026-07-01 — Sync de marketplace Marketplace en módulo Sellers

### Backend
- Nuevos campos en tabla `sellers`: `marketplace_activo` (bool nullable) y `marketplace_sync_at` (datetime nullable).
- Nuevo cliente `Marketplace_client.py`: llama a `GET /api/seller-register/pvt/sellers` y `PATCH /api/seller-register/pvt/sellers/{id}` usando credenciales del marketplace Marketplace.
- Credenciales Marketplace como env vars (`Marketplace_APP_KEY`, `Marketplace_APP_TOKEN`) — no se guardan en BD.
- `POST /api/sellers/sync-marketplace`: sincroniza estado activo/inactivo de todos los sellers contra Marketplace. Solo actualiza la BD si la respuesta es 200 y los datos son válidos.
- `POST /api/sellers/{id}/marketplace-toggle`: activa o desactiva un seller en Marketplace. Solo modifica la BD si Marketplace confirma con 200.
- Sync automático al iniciar la app y cada 24 hs via APScheduler.

### Frontend
- Columna "Marketplace" en la tabla de sellers: muestra el estado Marketplace (Activo/Inactivo/—). Clickeable para toggle directo desde la tabla (admin/supervisor).
- Botón "Sync Marketplace" en el header con spinner y hora de última sincronización.

---

## [1.7.6] — 2026-07-01 — Id Ecommerce en CRUD + permisos C/U/D por rol

### Backend
- `CrudRowOut` incluye ahora el campo `id_ecommerce` (tomado del seller). Propagado en todas las operaciones: R, C, U, D — dry_run, éxito y error.

### Frontend
- CRUD Medios de Pago: columna "Id Ecommerce" agregada en la tabla de resultados y en el export Excel.
- Botones C (Crear), U (Actualizar) y D (Eliminar) deshabilitados visualmente para roles sin permisos de escritura (analista, viewer). El botón R (Leer) sigue disponible para todos.
- `WRITE_ROLES` ampliado a `["admin", "supervisor"]` — supervisores pueden ejecutar operaciones de escritura.

---

## [1.7.5] — 2026-06-30 — Firma de actualizaciones automáticas

### Desktop
- Updater firmado con Ed25519: cada actualización automática es verificada criptográficamente antes de instalarse.
- Pubkey embebida en el binario. A partir de esta versión los clientes verifican la firma del instalador antes de aplicar cualquier update.
- `GET /api/updates/latest` ahora incluye el campo `signature` (leído de env var `RELEASE_SIGNATURE`).
- **Requiere re-descarga manual una única vez**. Desde v1.7.5 en adelante las actualizaciones son automáticas y verificadas.

---

## [1.7.4] — 2026-06-30 — Rate limiting + tests unitarios

### Backend
- Rate limiting en `POST /auth/login`: máximo 10 requests/minuto por IP (slowapi). Retorna HTTP 429 al superar el límite.
- Limiter extraído a `app/core/limiter.py` para evitar import circular entre `main.py` y `auth/router.py`.
- 38 tests unitarios sin dependencia de BD ni VTEX (`backend/tests/test_crud_service.py`):
  - `_normalize_to_ar`: 7 casos — sufijo Z, sin TZ, UTC midnight, offset explícito, string inválido
  - `matches_filters`: 23 casos — estado, nombre, brand, level include/exclude, cuotas exacta/contiene, fechas, connector
  - `check_cuota_group`: 8 casos — Ok, No configurado, A corregir por cuotas/firma/deshabilitada

---

## [1.7.3] — 2026-06-30 — Hardening de seguridad

### Backend
- Eliminado endpoint `POST /auth/bootstrap` que tenía credenciales admin hardcodeadas en el código fuente (repo público). Usar `seed.py` para el seed inicial.
- CORS restringido de `allow_origins=["*"]` a `tauri://localhost` y `http://localhost:5173`. Ya no acepta requests de orígenes arbitrarios.
- `vtex_client.py`: cliente `httpx.AsyncClient` ahora es compartido a nivel módulo en lugar de crear una instancia por request. Se cierra correctamente en el lifespan de la app.

### Frontend
- CSP habilitado en Tauri (antes `"csp": null`): `default-src 'self'`, scripts solo `'self'`, `connect-src` restringido al backend de Railway.
- Corregidos guards de ruta en `App.jsx` que no coincidían con los permisos del backend:
  - `/users` y `/eventos`: abiertos a `admin` + `supervisor` (antes solo `admin`)
  - `/sellers`: abierto a `admin` + `supervisor` + `analista` (antes solo `admin`)

### Deploy
- `deploy/setup-server.sh`: removido curl de verificación que tenía una contraseña en texto claro en el código fuente del repo.

---

## [1.7.2] — 2026-06-05 — Rediseño de roles: supervisor reemplaza analista_senior

### Backend
- Rol `analista_senior` renombrado a `supervisor` en el enum PostgreSQL (migración Alembic).
- Permisos reorganizados por módulo según nueva jerarquía `admin > supervisor > analista > viewer`.
- Sellers: crear/editar/desactivar ahora permitido a admin + supervisor + analista. Export/import solo admin + supervisor.
- CRUD: C/U/D real restringido a **solo admin**. Historial completo visible a admin + supervisor.
- Usuarios: listar y exportar permitido a admin + supervisor.
- Eventos: gestión completa (crear/editar/toggle/eliminar) permitida a admin + supervisor.
- Stats: `ultimo_operador` eliminado. `total_usuarios_activos` visible a admin + supervisor.

### Frontend
- Sidebar: Sellers visible a admin + supervisor + analista; Usuarios y Eventos a admin + supervisor.
- Sellers: botones de acción actualizados según rol.
- Usuarios: badges y select de rol actualizados (`supervisor` en lugar de `analista_senior`).
- CRUD: `WRITE_ROLES` ahora solo `admin`.

---

## [1.7.1] — 2026-06-05 — Export/import sellers con credenciales VTEX (solo admin)

### Backend
- `GET /sellers/export` ahora restringido a **solo admin** (antes: admin + analista_senior).
- El Excel exportado incluye columnas **App Key** y **App Token** desencriptadas.
- `POST /sellers/import-update`: si el Excel trae `App Key` / `App Token`, las encripta y actualiza en BD (tanto para sellers existentes como para sellers nuevos).

### Frontend
- Botón "Exportar Excel" en Sellers visible solo para admin.

---

## [1.7.0] — 2026-06-05 — Filtro por analista en scope selector (todo el CRUD)

### Frontend
- Nuevo modo **"Por analista"** en el selector de scope del CRUD Medios de Pago (aplica a todas las operaciones: C/R/U/D).
- Al seleccionar un analista, el scope se limita automáticamente a los sellers asignados a ese analista.
- El dropdown muestra solo analistas con sellers activos asignados, con el conteo de sellers de cada uno.
- Se muestran chips de preview con los primeros 8 sellers del analista seleccionado (y "+N más" si hay más).

---

## [1.6.5] — 2026-06-01 — Fix: restaurar export Excel completo con colores y gráfico

### Backend
- Endpoint `POST /crud-medios/export` ahora acepta `grupos_seleccionados` y `evento_resultados`.
- Hoja **DASHBOARD_VENDEDORES**: muestra solo los grupos de cuotas activados + columnas de eventos con colores (Ok=verde, A corregir=rojo, No configurado=gris).
- Hojas **RESUMEN** (gráfico de torta + KPIs), **PAGOS_CONSOLIDADO** y **ERRORES** intactas.

### Frontend
- "Exportar Excel completo" vuelve a usar el export por backend (openpyxl) en lugar del export frontend básico sin colores ni gráfico.
- Pasa `grupos_seleccionados` y resultados de eventos al backend para que el Excel refleje exactamente lo que el usuario configuró.

---

## [1.6.4] — 2026-06-01 — Fix: manejo de errores en export Excel

### Frontend
- Export Excel: agrega fallback `rows ?? []` para evitar crash cuando rows es undefined.
- Error en export ahora muestra el mensaje real en el toast en lugar de texto genérico.

---

## [1.6.3] — 2026-06-01 — Fix: restaurar botón "Exportar Excel completo"

### Frontend
- Restaurado el label "Exportar Excel completo" que había quedado como solo "Excel" en v1.6.2.
- El botón genera el mismo archivo multi-hoja: Dashboard (grupos + eventos + motivos) + Detalle.

---

## [1.6.2] — 2026-06-01 — Fix: export Excel Dashboard respeta grupos y eventos seleccionados

### Frontend
- **Un único botón Excel** reemplaza los dos anteriores (backend-export y DashboardTable-export)
- El export genera un archivo multi-hoja:
  - **Dashboard**: columnas exactas según grupos de cuotas activados + columnas de eventos seleccionados + columna Motivos
  - **Detalle**: todas las reglas procesadas con seller, brand, level, estado, resultado
- El botón queda deshabilitado mientras carga la validación de eventos para evitar exportar datos incompletos

---

## [1.6.1] — 2026-05-29 — Fix: eventos próximos visibles en CRUD Read

### Backend
- `GET /api/eventos/vigentes`: ahora devuelve eventos activos vigentes **y próximos** (`fecha_fin >= now`, sin requerir que ya hayan comenzado). Permite seleccionar un evento futuro para validar antes de que empiece.

### Frontend
- CRUD Read — panel Validación: los chips de eventos ahora muestran también eventos próximos con badge `PRÓX` (azul) para distinguirlos de los ya vigentes.
- Sección renombrada de "Eventos vigentes a validar" → "Eventos a validar"

---

## [1.6.0] — 2026-05-29 — Módulo Eventos + validación integrada en CRUD Read

### Backend
- Nuevo módulo `eventos`: CRUD completo de eventos planificados (POST/GET/PUT/PATCH/DELETE)
- Modelo BD: tabla `eventos` con nombre, fechas UTC, cuotas requeridas, scope, is_active, creado_por
- Migración Alembic: `f1a2b3c4d5e6_create_eventos`
- Endpoint `GET /api/eventos/vigentes`: devuelve eventos activos cuya ventana cubre el momento actual (accesible a cualquier usuario autenticado)

### Frontend — Módulo Eventos (solo admin)
- Reemplaza la antigua página "Validación de Eventos"
- **Tab "Administrar eventos"** (default): tabla de todos los eventos con badge VIGENTE, acciones editar / activar-desactivar / eliminar; modal de edición completo
- **Tab "Crear evento"**: formulario simple (nombre, cuotas preset, fechas ART, scope opcional) → guarda directamente en BD sin validar, redirige a Administrar

### Frontend — CRUD Medios de Pago: Read mejorado
- Nuevo panel **"Validación"** visible solo cuando operacion=Read
- **Grupos de cuotas**: chips seleccionables (1 pago / 6c / 9c / 12c / 18c / 24c) — la tabla Dashboard muestra solo las columnas activadas
- **Eventos vigentes**: chips por cada evento activo hoy; al seleccionar uno y ejecutar el Read, se valida ese evento por seller y aparece como columna adicional en el Dashboard (Ok / ✗ / —)
- Las fechas del evento se convierten correctamente de UTC a ART antes de llamar al validador

---

## [1.5.1] — 2026-05-29 — Fix light mode completo

### Frontend
- Migración completa a tokens semánticos en todos los componentes que habían quedado fuera de v1.5.0
- Badges de estado (Dashboard, Users, Sellers): dual `dark:`/light — light usa `bg-*-50 text-*-700`, dark mantiene el look neon
- CRUD OperacionSelector: botones C/R/U/D legibles en light mode, neon preservado en dark; chips de firmas/levels y aviso destructivo corregidos
- Validación de Eventos (ValidacionEventosPage, EventoConfigPanel, EventoResultsTable): migración completa de `slate-*` hardcodeados a tokens semánticos
- DashboardTable (CRUD Read): ídem, celdas de estado con variantes dual dark:/light
- `checkbox.jsx` y `tabs.jsx`: migrados a tokens (`border-input`, `bg-background`, `bg-muted`, `data-[state=checked]:bg-primary`)
- Botón "Validar evento" migrado a `bg-primary` (verde marca) en lugar de indigo hardcodeado

---

## [1.5.0] — 2026-05-29 — Brand redesign completo

### Frontend
- Tipografía: Encode Sans (fuente oficial Provincia Ops), pesos 300–700 desde `/public/fonts/`
- Colores de marca: Verde `#279D2E` como `--primary`, Cyan `#25B4BD`, Gris `#3C3C3B`
- Dark/Light mode: ThemeContext con localStorage, toggle en ConfiguracionPage
- Logo SVG oficial `logo_provincia_compras-02.svg` en sidebar y login
- Sistema de tokens semánticos completo: 22 archivos migrados de `slate-*` hardcodeados a tokens CSS
- Ruta `/configuracion`: toggle dark/light + cambio de contraseña (unificado desde sidebar)

---

## [1.4.6] — 2026-05-29 — Export Excel completo en Validación de Eventos

### CRUD / Validación de Eventos
- Nuevo: Export Excel del evento con 4 hojas: RESUMEN, VALIDACION_EVENTO, PAGOS_CONSOLIDADO, ERRORES
- PAGOS_CONSOLIDADO incluye detalle de todas las reglas procesadas por seller

---

## [1.4.5] — 2026-05-29 — Fix validación eventos

### Backend
- Corregido: cuotas superiores al máximo del evento ahora se marcan como "A corregir" (antes se ignoraban)

---

## [1.4.4] — 2026-05-28 — Fix presets de cuotas

### Backend
- Corregido: reglas con solo cuotas 1, 3 o 6 se excluyen correctamente de la validación de eventos
- Corregido: presets de cuotas corregidos (9→{9}, 12→{9,12}, 18→{9,12,18}, 24→{9,12,18,24})

---

## [1.4.0] — 2026-05-28 — Validación de Eventos + Dashboard Read enriquecido

### Nuevo módulo: Validación de Eventos
- Verifica que sellers tengan reglas _LC con cuotas altas (9+) para un evento dado
- Parámetros: nombre, fechas inicio/fin (ART), cuotas requeridas (preset)
- Estados: Ok / A corregir / No configurado, con motivos detallados
- Export Excel del resultado

### CRUD Medios de Pago — Read enriquecido
- Dashboard de grupos por seller (1 pago, 6c, 9c, 12c, 18c, 24c)
- Estados: Ok (vigente) / Ok (programado) / Ok (inactiva) / A corregir / No configurado
- Filtros por estado con chips, expansión de motivos por fila

---

## [1.3.3] — 2026-05-28 — Fix CREATE connector

### Backend
- Corregido: CREATE fallaba con 400 "Connector object can not be null"
- Fix: extraer connector de las reglas existentes del seller antes de crear nuevas

---

## [1.3.2] — 2026-05-27 — Create rediseño completo + nombres español + filtros bloqueados

### CRUD Medios de Pago
- Nuevo: Create ahora genera múltiples reglas por combinación de firma × level (N firmas × M levels por seller)
- Nuevo: Formulario Create con chips de firmas (Visa/Mastercard/Electron), chips de levels, cuotas como texto libre y preview de nombres generados
- Nuevo: Fechas de Create con hora (fecha+hora hora local AR convertida a UTC)
- Nuevo: Filtros bloqueados (pointer-events-none) con badge "Los filtros aplican solo a Leer" cuando se selecciona C/U/D
- Mejorado: Nombres de operaciones en español (Crear/Leer/Actualizar/Eliminar)
- Mejorado: Update usa chips de level (string) y cuotas como texto libre separado por comas
- Corregido: Filtro de levels ahora usa cardLevel.name (string) en lugar de valor numérico
- Corregido: Cuotas exacta ahora requiere igualdad de set (alineado con script v6)
- Corregido: Filtro de horario ahora soporta "include" (exacto) y "exclude" solamente
- Corregido: Filtro de brands ahora usa paymentSystem.id (alineado con script v6)
- Corregido: execute_update ahora descifra credenciales correctamente y construye cuerpo VTEX alineado con script v6

---

## [1.3.1] — 2026-05-26 — Rediseño filtros CRUD

### CRUD Medios de Pago
- Rediseñado: orden de operaciones ahora es Create → Read → Update → Delete
- Mejorado: operación seleccionada resaltada, las demás opacadas
- Mejorado: Brand con todos seleccionados por defecto
- Mejorado: Levels como chips seleccionables con valores reales (sin texto libre)
- Mejorado: Conector como select (Payway, Decidir, Todos)
- Mejorado: Cuotas con campo más grande y claro (acepta múltiples valores separados por coma)
- Mejorado: Horario con opciones Exacta/Incluye/Excluye
- Mejorado: Filtros posicionados debajo del selector de operación

---

## [1.3.0] — 2026-05-25 — Exportar/Importar Sellers y Usuarios

### Sellers
- Nuevo: Exportar tabla completa a Excel (sin credenciales) — disponible para admin y analista_senior
- Nuevo: Importar Excel para actualizaciones masivas (actualiza existentes, crea nuevos con credenciales vacías)
- Nuevo: Seller ID editable en formulario de edición

### Usuarios
- Nuevo: Exportar lista de usuarios a Excel (sin contraseñas)
- Nuevo: Importar usuarios desde Excel (actualiza existentes, crea nuevos con contraseña default — ver CREDENTIALS.md)

---

## [1.2.1] — 2026-05-25 — Cambio de contraseña propio + filtros CRUD + limpieza historial

### Usuarios
- Nuevo: Botón "Cambiar contraseña" en el sidebar (disponible para todos los roles)
- Nuevo: Modal con validación de contraseña actual, nueva y confirmación

### CRUD Medios de Pago
- Nuevo: Filtros por columna en tabla de resultados (Seller, Brand, Level, Estado, Resultado)
- Nuevo: Botón "Limpiar filtros" cuando hay filtros activos

### Backend
- Nuevo: Endpoint POST /api/users/me/change-password (autenticado, cualquier rol)
- Nuevo: Limpieza automática de historial al iniciar el servidor (operaciones con más de 90 días)
- Nuevo: Endpoint POST /api/crud-medios/cleanup (solo admin)

---

## [1.2.0] — 2026-05-25 — Mejoras formulario Sellers

### Sellers
- Nuevo: Campo Analista como select de usuarios activos de la plataforma
- Nuevo: Campo Fecha de creación con DatePicker y calendario
- Nuevo: Campo Integración como select con lista predefinida + opción crear nueva
- Nuevo: Campo Especificación de integración (solo para Manual/Propia) con opciones dinámicas + crear nueva
- Nuevo: Tabla integracion_specs en BD para almacenar especificaciones personalizadas

---

## [1.1.1] — 2026-05-25 — Correcciones post-release

### CRUD Medios de Pago
- Corregido: exportar Excel ahora abre diálogo nativo del sistema para elegir dónde guardar
- Corregido: tabla de resultados con scroll interno fijo (no requiere bajar al final de la página)

### Sellers
- Corregido: tabla con scroll interno fijo vertical y horizontal — funciona correctamente con 400+ sellers
- Corregido: scroll lateral accesible sin bajar hasta el final de la lista

### Usuarios
- Corregido: tabla con scroll interno fijo por consistencia
- Nuevo: Auto-update — el EXE chequea actualizaciones al abrirse y permite instalarlas sin reinstalar manualmente (requiere última reinstalación manual de este EXE)

---

## [1.1.0] — 2026-05-25 — Mejoras backlog v1

### CRUD Medios de Pago
- Corregido: Brand y Level ahora se muestran correctamente en tabla de resultados
- Corregido: Exportar ahora genera Excel (.xlsx) y descarga directamente
- Mejorado: Toggle Dry Run se oculta cuando la operación es Read

### Sellers
- Nuevo: Buscador global en tabla de sellers
- Nuevo: Filtros por columna (Estado Keys, Vendiendo, Estado, Analista)
- Nuevo: Scroll horizontal visible en tabla
- Nuevo: Campo Seller ID visible y editable en formulario
- Mejorado: Aclaración de confidencialidad en campos App Key y App Token

### Dashboard
- Nuevo: Métricas de sellers (activos, inactivos, keys vencidas) para admin y analista senior
- Nuevo: Total de operaciones del día para admin y analista senior
- Nuevo: Total de usuarios activos para admin
- Nuevo: Últimas 5 operaciones del usuario logueado
- Nuevo: Accesos rápidos a módulos según rol

### Correcciones post-release
- Exportar Excel: ahora abre diálogo nativo para elegir dónde guardar (requiere rebuild del EXE)
- Sellers: tabla con scroll interno fijo — no requiere bajar hasta el final de la lista para el scroll lateral
- Usuarios y CRUD resultados: misma mejora de tabla fija aplicada por consistencia

---

## [1.0.0] — 2026-05-25 — Release inicial

### Infraestructura
- Scaffold del proyecto: FastAPI + React + Vite + Tailwind + shadcn + Tauri 2
- PostgreSQL con SQLAlchemy async + Alembic para migraciones
- Deploy backend en Railway
- EXE instalable para Windows generado con Tauri 2
- SSH hardened en VM Ubuntu (clave ED25519, puerto 2222, fail2ban)
- Repositorio en GitHub

### Autenticación
- Login con JWT (access token 8hs + refresh token 7 días)
- Roles: admin, analista_senior, analista, viewer
- Refresh token con rotación, logout con revocación en BD
- Rutas privadas en frontend según rol

### Módulo Usuarios
- ABM de usuarios (solo admin)
- Reset de password sin requerir la anterior
- Badges de rol por color
- Protección: admin no puede desactivarse a sí mismo

### Módulo Sellers
- ABM de sellers con credenciales VTEX encriptadas con Fernet
- Importación masiva desde Excel (.xlsx)
- Botón "Probar conexión" que valida credenciales contra VTEX sin exponerlas
- Las credenciales nunca se devuelven al frontend (write-only)

### Módulo CRUD Medios de Pago
- Operaciones R/C/U/D masivas sobre reglas de pago VTEX
- Scope configurable: todos los sellers, uno específico, lista
- Filtros: brand, level (incluir/excluir), estado, nombre, conector, cuotas (exactas/contiene), fecha (exacta/rango), horario (incluir/excluir, con normalización UTC/AR automática)
- Modo Dry Run para simular sin ejecutar
- Ejecución paralela con ThreadPoolExecutor
- Tabla de resultados con búsqueda y paginación
- Historial de operaciones con auditoría completa por regla

### Dashboard
- Saludo con nombre y rol del usuario logueado
- Placeholder (mejoras pendientes en backlog)

---

## Backlog activo → ver BACKLOG.md
