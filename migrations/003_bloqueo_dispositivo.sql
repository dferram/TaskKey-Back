-- Migracion: bloqueo de dispositivo (Fase 4 de docs/PLAN_BLOQUEO.md)
--
-- Igual que las anteriores: no hay herramienta de migraciones, correr a mano
-- contra Azure Database for PostgreSQL DESPUES de 001 y 002 y ANTES de
-- desplegar el codigo que usa estas columnas/tablas (endpoints
-- /actividad/mi-politica, /actividad/consumo y /policies/{id}/bloqueo).
--
-- Es seguro correrlo varias veces (usa IF NOT EXISTS).
--
-- Se tomo la decision 3.4A del plan: los paquetes reales de Android viven en
-- APP_CATALOG (app/routers/policies.py), por lo que NO se crea la tabla
-- installed_apps (esa era para la opcion 3.4B).

BEGIN;

-- 1) Boton "bloquear ya" del padre: bloqueo inmediato del dispositivo del hijo
ALTER TABLE device_policies
    ADD COLUMN IF NOT EXISTS blocked_now BOOLEAN NOT NULL DEFAULT FALSE;

-- 2) Consumo de minutos reportado por el agente del dispositivo.
--    event_id es la llave de idempotencia: un reintento del mismo lote no
--    debe debitar dos veces.
CREATE TABLE IF NOT EXISTS screen_time_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    child_id UUID NOT NULL REFERENCES children(id),
    event_id TEXT NOT NULL UNIQUE,
    minutes INTEGER NOT NULL CHECK (minutes > 0),
    reported_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;
