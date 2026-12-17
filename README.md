# Provincia Ops

Herramienta interna de Provincia Ops para gestión masiva de reglas de pago VTEX.
Reemplaza el script Python de consola `crud_medios_de_pago_v6.py` con una interfaz desktop Windows.

---

## Stack

| Capa | Tecnología |
|---|---|
| **Desktop** | Tauri 2 (Rust) — app Windows instalable |
| **Frontend** | React 19 + Vite 8, React Router 7, Tailwind CSS 3, shadcn/ui, TanStack Table |
| **Backend** | FastAPI + async SQLAlchemy 2, Alembic, Uvicorn |
| **Base de datos** | PostgreSQL |
| **Deploy backend** | Railway |
| **Auth** | JWT (access 8hs + refresh 7 días con rotación), roles por claim |
| **Encriptación** | Fernet (credenciales VTEX) |
| **Tipografía** | Encode Sans (fuente oficial Provincia Ops) |

---

## Módulos

| Módulo | Acceso | Descripción |
|---|---|---|
| **Dashboard** | todos | Métricas por rol, últimas operaciones, accesos rápidos |
| **Sellers** | todos (ABM: admin/supervisor) | Gestión de sellers y credenciales VTEX encriptadas. Columna Marketplace: muestra estado Marketplace (Activo/Inactivo) y permite toggle directo. Sync automático al startup y cada 24 hs; botón de sync manual (admin/supervisor) |
| **CRUD Medios de Pago** | todos (C/U/D real: admin; simulación: admin, supervisor) | Operaciones R/C/U/D masivas sobre reglas de pago VTEX. Scope selector con modos: todos, por analista, seller específico, lista. Resultados incluyen `id_ecommerce` del seller. Read incluye validación por grupos de cuotas (1 pago y 6 cuotas) y eventos vigentes/próximos. Export Excel completo: RESUMEN (gráfico de torta), DASHBOARD_VENDEDORES (colores, grupos, eventos seleccionados, motivos generales y motivos de eventos), PAGOS_CONSOLIDADO, ERRORES. Creación de Visa Electron con formulario simplificado (sin levels ni cuotas) |
| **Payway** | admin, supervisor, analista | Validación de credenciales SAC + descarga masiva de reportes de transacciones como ZIP (Consolidado + IDSITES + un XLSX por seller). Jobs async con polling y barra de progreso. Estado persiste en localStorage al navegar entre módulos. Tab "Rotar contraseñas" pendiente (v2.2) |
| **Eventos** | admin, supervisor | Crear y administrar eventos planificados (Hot Sale, Cyber Monday, etc.). Muestra eventos vigentes y próximos. La validación por seller se ejecuta desde CRUD Read |
| **Usuarios** | admin, supervisor | ABM de usuarios y roles |
| **Configuración** | todos | Toggle dark/light mode, cambio de contraseña |

### Roles

`admin` > `supervisor` > `analista` > `viewer`

---

## Estructura del proyecto

```
plataforma-ops/
├── backend/               # FastAPI
│   ├── app/
│   │   ├── core/          # auth, config, db, seguridad
│   │   └── modules/       # auth, crud_medios, eventos, sellers, updates, users
│   ├── alembic/           # migraciones de BD
│   ├── requirements.txt
│   └── .env.example
├── frontend/              # React + Tauri
│   ├── src/
│   │   ├── core/          # api client, auth, layout, theme
│   │   ├── modules/       # crud_medios, eventos, sellers, users, validacion_eventos
│   │   └── pages/         # Dashboard, Login, ConfiguracionPage
│   ├── src-tauri/         # capa Rust / config Tauri
│   ├── public/fonts/      # Encode Sans TTF
│   └── tailwind.config.js
├── BACKLOG.md
├── CHANGELOG.md
└── README.md
```

---

## Variables de entorno

### Backend (`backend/.env`)

```env
APP_ENV=production
APP_SECRET_KEY=...
DATABASE_URL=postgresql+asyncpg://user:pass@host/db
JWT_SECRET_KEY=...
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=480
FERNET_KEY=...          # generado con Fernet.generate_key()
VTEX_ACCOUNT=...
THREADS_READ=10         # paralelismo para operaciones Read
THREADS_WRITE=5         # paralelismo para Create/Update/Delete
Marketplace_APP_KEY=...     # credenciales marketplace Marketplace (VTEX)
Marketplace_APP_TOKEN=...
SENTRY_DSN=             # opcional — sin valor, Sentry no se inicializa
APP_VERSION=1.7.9       # usado por /api/updates/latest para anunciar la versión al updater Tauri
RELEASE_URL=...         # URL del instalador .exe para auto-update
RELEASE_DATE=...
RELEASE_NOTES=...
```

### Frontend (`frontend/.env.production`)

```env
VITE_API_BASE_URL=<BASE-URL-BACKEND>/api
VITE_SENTRY_DSN=            # opcional — sin valor, Sentry no se inicializa
```

> Nota: `VITE_APP_VERSION` ya NO se declara acá. Desde v1.7.9 se lee automáticamente desde `frontend/src-tauri/tauri.conf.json` en `vite.config.js` y se inyecta como `import.meta.env.VITE_APP_VERSION`. Al bumpear la versión en `tauri.conf.json`, el sidebar y el updater quedan sincronizados sin tocar el `.env`.

---

## Desarrollo local

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # completar variables

# Migraciones
alembic upgrade head

# Seed inicial (crea usuario admin)
python seed.py

# Servidor
uvicorn app.main:app --reload --port 8000
```

### Frontend (modo dev, sin Tauri)

```bash
cd frontend
npm install
cp .env.example .env.development  # apuntar a localhost:8000
npm run dev
# abre http://localhost:5173
```

### Frontend con Tauri (ventana desktop)

```bash
cd frontend
npm run tauri dev
```

> Requiere tener el backend corriendo localmente o apuntar a prod en `.env.development`.

---

## Build del instalador Windows

```bash
cd frontend
npm run tauri build
```

Genera dos bundles en `frontend/src-tauri/target/release/bundle/`:
- `nsis/Provincia-Ops_2.2.1_x64-setup.exe` — instalador NSIS (recomendado)
- `msi/Provincia-Ops_2.2.1_x64_en-US.msi` — instalador MSI

**Instalación silenciosa:**

```powershell
Start-Process "Provincia-Ops_2.2.1_x64-setup.exe" -ArgumentList "/S" -Wait
```

**Tiempo de build:** ~2 minutos (compila Rust en release).

---

## Migraciones de BD

```bash
# Crear migración nueva
alembic revision --autogenerate -m "descripción"

# Aplicar
alembic upgrade head

# Rollback
alembic downgrade -1
```

---

## Deploy backend (Railway)

El backend se deploya automáticamente desde `main` vía Railway.
Procfile: `web: uvicorn app.main:app --host 0.0.0.0 --port $PORT`

URL producción: `<BASE-URL-BACKEND>/api`

---

## Auto-update

La app desktop consulta `GET /api/updates/latest` al arrancar.
Si hay versión nueva disponible, ofrece instalarla sin salir de la app (Tauri Updater plugin).

Para publicar una nueva versión:
1. Buildear el instalador
2. Subir el `.exe` a un servidor accesible
3. Actualizar `APP_VERSION`, `RELEASE_URL`, `RELEASE_DATE`, `RELEASE_NOTES` en las env vars de Railway

---

## Referencia VTEX

API de reglas de pago:
```
GET/POST/PUT/DELETE https://{seller_id}.vtexcommercestable.com.br/api/payments/pvt/rules
```
Autenticación: headers `X-VTEX-API-AppKey` y `X-VTEX-API-AppToken`.

Lógica original de referencia: `frontend/.claude/crud_medios_de_pago_v6.py`

---

## Convenciones de código

- **Tokens de color**: siempre usar `bg-card`, `bg-muted`, `text-foreground`, `text-muted-foreground`, `border-border`, `bg-primary` — nunca hardcodear `slate-*` ni hex
- **Excepción**: colores de estado semánticos (`emerald`, `red`, `blue`, `amber`, `violet`) se usan directamente en badges y alertas, con variantes `dark:` para light/dark mode
- **Dark mode**: default. Toggle en `/configuracion`. Implementado con `ThemeContext` + clase `.dark` en `<html>`

---

## Documentación

| Archivo | Para qué |
|---|---|
| [ARCHITECTURE.md](./ARCHITECTURE.md) | Cómo funciona la app por dentro: flujos, decisiones técnicas, DB, seguridad |
| [API.md](./API.md) | Referencia de endpoints REST: request/response, roles, ejemplos curl |
| [RUNBOOK.md](./RUNBOOK.md) | Operar en producción: deploy, rollback, incidentes, emergencias |
| [MANUAL_USUARIO.md](./MANUAL_USUARIO.md) | Manual para usuario final (no técnico) |
| [DOD.md](./DOD.md) | Definition of Done por feature |
| [SPRINTS.md](./SPRINTS.md) | Sprint activo y planificados |
| [BACKLOG.md](./BACKLOG.md) | Historias de usuario pendientes |
| [RETRO.md](./RETRO.md) | Lecciones aprendidas |
| [CHANGELOG.md](./CHANGELOG.md) | Historial versión por versión |
