# Plan de implementación — pendientes y bloqueo de dispositivo

Plan consolidado de todo lo pendiente: cierre del despliegue actual, validación
del front y la nueva funcionalidad de bloqueo nativo del dispositivo.

El bloqueo real del dispositivo no puede vivir solo en este backend: requiere un
agente en el teléfono del hijo (servicio nativo en Taskey-Front). El backend es
la fuente de verdad de la política y del saldo de minutos; el dispositivo aplica
el bloqueo y reporta consumo.

## Fase 1 — Despliegue pendiente (bloqueante, en este orden)

- [ ] **1.1** Verificar esquema real de Azure: `\d padres`, `\d children`,
  `\d tasks`, `\d task_assignments`, `\d device_policies`, `\d device_tokens`,
  `\d notificaciones` — cruzar contra `docs/ESQUEMA_DB.md`. Cualquier columna
  faltante no marcada "nueva" = bug a corregir antes de seguir.
- [ ] **1.2** Aplicar `migrations/001_recompensas_logros_avatar.sql`
- [ ] **1.3** Aplicar `migrations/002_pantallas_conectadas.sql` — revisar datos
  existentes antes: hace backfill de `earned_keys`/`earned_minutes` con valores
  actuales (no históricos) y traduce `sleep_days` Mon→Lun.
- [ ] **1.4** `git push origin main` → deploy automático a Azure
  (`.github/workflows/main.yml` corre en push a `main`). Hacerlo DESPUÉS de las
  migraciones o los endpoints nuevos responden 500.
- [ ] **1.5** Smoke test post-deploy: `/docs`, login padre, login hijo,
  `GET /actividad/mi-resumen` con token hijo.

## Fase 2 — Configuración y validación del front

- [ ] **2.1** `API_URL` en Taskey-Front → URL del App Service desplegado.
- [ ] **2.2** Pruebas en dispositivo físico: cámara/evidencia, push real
  (Expo y/o FCM), persistencia contra Azure — los tests mockean la DB, esto hay
  que verlo en vivo.
- [ ] **2.3** Verificar que `device_tokens` tenga `UNIQUE(usuario_id, token)` en
  Azure — el `INSERT ... ON CONFLICT (usuario_id, token)` depende de eso.

## Fase 3 — Decisiones para bloqueo de dispositivo (antes de codificar)

- [ ] **3.1** ¿Solo Android o también iOS? iOS exige el entitlement
  *Family Controls* de Apple (aprobación manual, puede tardar semanas).
  Recomendación: Android primero.
- [ ] **3.2** Confirmar si el front es Expo managed — el bloqueo nativo obliga
  a *development build* + módulos nativos propios. No funciona en Expo Go.
- [ ] **3.3** Modelo de autoridad: backend = fuente de verdad de política y
  saldo; el dispositivo aplica el bloqueo y reporta consumo. El horario de
  sueño se evalúa en hora local del teléfono.
- [ ] **3.4** Catálogo de apps:
  - A) agregar `package` real al `APP_CATALOG` fijo de `app/routers/policies.py`
    (rápido, cubre las 10 apps de hoy)
  - B) el dispositivo hijo reporta sus apps instaladas y el padre elige de esa
    lista real (robusto, cualquier app)
  - Recomendación: A primero, B como mejora posterior.

## Fase 4 — Backend del bloqueo (este repo)

- [ ] **4.1** `migrations/003_bloqueo_dispositivo.sql`:

  ```sql
  ALTER TABLE device_policies
      ADD COLUMN IF NOT EXISTS blocked_now BOOLEAN NOT NULL DEFAULT FALSE;

  CREATE TABLE IF NOT EXISTS screen_time_events (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      child_id UUID NOT NULL REFERENCES children(id),
      event_id TEXT NOT NULL UNIQUE,        -- idempotency key del dispositivo
      minutes INTEGER NOT NULL CHECK (minutes > 0),
      reported_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
  );

  -- Si va la opción 3.4B:
  CREATE TABLE IF NOT EXISTS installed_apps (
      child_id UUID NOT NULL REFERENCES children(id),
      package_name TEXT NOT NULL,
      app_name TEXT,
      reported_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      PRIMARY KEY (child_id, package_name)
  );
  ```

- [ ] **4.2** `GET /actividad/mi-politica` (token hijo, `get_current_child`):
  política completa + estado `{blocked_now, sin_minutos, apps_bloqueadas[]}`.
  Hoy `/policies/{child_id}` solo acepta token de padre.
- [ ] **4.3** `POST /actividad/consumo` (token hijo): body `{event_id, minutes}`
  → débito atómico `SELECT ... FOR UPDATE` +
  `UPDATE ... SET available_screen_time_minutes = GREATEST(0, available_screen_time_minutes - %s)`;
  `event_id` duplicado = no-op (idempotencia ante reintentos); responde el saldo
  real del servidor.
- [ ] **4.4** `PUT /policies/{child_id}/bloqueo` (token padre): `blocked_now`
  on/off — botón "bloquear ya" del padre.
- [ ] **4.5** Push data-only `policy_changed` al hijo al hacer `PUT /policies/...`
  o `/bloqueo`: el dispositivo hijo debe registrar su token FCM con
  `plataforma='android'` (Expo push no despierta apps en background de forma
  confiable; el canal nativo ya existe en `app/services/notifications.py`).
- [ ] **4.6** Rate limiting (`@limiter.limit`) en los endpoints nuevos — un
  agente con loop roto no debe tumbar la API.
- [ ] **4.7** Tests estilo `tests/` actual (DB mockeada): consumo atómico con
  piso en 0, idempotencia por `event_id`, auth hijo-vs-padre, `blocked_now`.

## Fase 5 — Agente en el dispositivo (repo Taskey-Front)

- [ ] **5.1** Foreground service + `UsageStatsManager`/`AccessibilityService`
  para detectar qué app está en primer plano.
- [ ] **5.2** Overlay/pantalla de bloqueo cuando la app está restringida o el
  estado general es bloqueado.
- [ ] **5.3** Contador local de minutos: consume saldo cacheado,
  `POST /actividad/consumo` cada ~5 min con `event_id` UUID por lote; si el
  servidor responde saldo 0 → bloqueo inmediato.
- [ ] **5.4** Receiver FCM `policy_changed` → re-fetch de `mi-politica`.
- [ ] **5.5** Offline: aplica la última política cacheada (no abrir todo si no
  hay red).
- [ ] **5.6** Anti-tampering básico: persistencia del accessibility service /
  Device Admin.

## Fase 6 — Integración y cierre

- [ ] **6.1** E2E: restringir app → bloqueo; saldo 0 → bloqueo; ventana de sueño
  → bloqueo; `blocked_now` → bloqueo inmediato.
- [ ] **6.2** Edge cases: cambio de hora del teléfono, reinstalación de la app,
  rotación del token FCM.
- [ ] **6.3** Actualizar `docs/ESQUEMA_DB.md` + `docs/PANTALLAS_CONECTADAS.md`.
- [ ] **6.4** Deploy: migración 003 → push a `main` → `API_URL` del front →
  prueba en dispositivo físico.

## Riesgos conocidos

- iOS es cuello de botella: el entitlement *Family Controls* requiere aprobación
  de Apple.
- Android puede matar el servicio en background: manejar
  `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` y rearmado del servicio.
- Ningún bloqueo sobrevive Safe Mode / factory reset: es disuasión razonable,
  no invulnerable.
- Hoy `available_screen_time_minutes` se acredita al verificar tareas pero nunca
  se debita — la Fase 4.3 introduce el consumo real.
- `restricted_apps` hoy guarda ids `'1'-'10'` del catálogo fijo, no paquetes
  reales (`com.google.android.youtube`) — la decisión 3.4 define cómo se mapean.
