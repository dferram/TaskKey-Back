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
- [ ] **1.3b** Aplicar `migrations/003_bloqueo_dispositivo.sql` — solo agrega
  columna y tabla nuevas, sin backfill; segura de correr directo.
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

- [x] **3.1** Android primero (recomendación del plan aplicada). iOS exige el
  entitlement *Family Controls* de Apple (aprobación manual, puede tardar
  semanas) — queda como mejora posterior.
- [x] **3.2** Confirmado: el front es Expo managed (sin `android/` ni `ios/`;
  `app.config.js` + plugins en `app.json`). El bloqueo nativo obliga a
  *development build* + módulos nativos propios. No funciona en Expo Go.
- [x] **3.3** Modelo de autoridad implementado así: backend = fuente de verdad
  de política y saldo; el dispositivo aplicará el bloqueo y reportará consumo.
  `/actividad/mi-politica` entrega el horario de sueño crudo para evaluarlo en
  hora local del teléfono.
- [x] **3.4** Opción A implementada: `APP_CATALOG` en `app/routers/policies.py`
  ya incluye el `package` real de Android por app, y `mi-politica` devuelve
  `apps_bloqueadas` con esos paquetes. La opción B (apps instaladas reportadas
  por el dispositivo + tabla `installed_apps`) queda como mejora posterior.

## Fase 4 — Backend del bloqueo (este repo) — **hecho**

- [x] **4.1** `migrations/003_bloqueo_dispositivo.sql` creada (`blocked_now` +
  `screen_time_events`; sin `installed_apps` porque se aplicó 3.4A). Pendiente
  de correr contra Azure junto con las demás en la Fase 1.
- [x] **4.2** `GET /actividad/mi-politica` (token hijo): política completa +
  `blocked_now`, `sin_minutos` y `apps_bloqueadas[]` con paquetes reales.
- [x] **4.3** `POST /actividad/consumo` (token hijo): `{event_id, minutes}` →
  `INSERT ... ON CONFLICT (event_id) DO NOTHING` + lock `FOR UPDATE` sobre la
  fila del hijo + `GREATEST(0, ...)`; duplicado = no-op que responde el saldo
  real (`{saldo_minutos, sin_minutos, duplicado}`).
- [x] **4.4** `PUT /policies/{child_id}/bloqueo` (token padre): `blocked_now`
  on/off. Ya consumido por el botón "Bloquear ya" del perfil del hijo en
  Taskey-Front.
- [x] **4.5** Push data-only `policy_changed` vía `enviar_push_data()` en
  `app/services/notifications.py`, enviada tras `PUT /policies/{id}` y
  `PUT /policies/{id}/bloqueo` (después del commit). Pendiente en el
  dispositivo: registrar token FCM con `plataforma='android'` (Fase 5).
- [x] **4.6** Rate limiting en los endpoints nuevos: `mi-politica` y `consumo`
  `20/minute`, `bloqueo` `10/minute`.
- [x] **4.7** `tests/test_bloqueo.py`: consumo atómico con piso en 0,
  idempotencia por `event_id`, auth hijo-vs-padre, `blocked_now`.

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
- [x] **6.3** `docs/ESQUEMA_DB.md` + `docs/PANTALLAS_CONECTADAS.md` actualizados
  con `blocked_now`, `screen_time_events` y los contratos nuevos.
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
