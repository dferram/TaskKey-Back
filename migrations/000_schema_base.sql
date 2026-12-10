-- Esquema base de TaskKey: el estado del esquema ANTES de las migraciones
-- 001/002/003. Correr primero en una base vacia y despues aplicar las
-- migraciones en orden — reproduce exactamente el camino que sigue Azure.
--
-- Inferido de cada SELECT/INSERT/UPDATE del codigo (ver docs/ESQUEMA_DB.md);
-- ningun nombre fue adivinado.

CREATE EXTENSION IF NOT EXISTS pgcrypto;  -- gen_random_uuid() en PG < 13

BEGIN;

CREATE TABLE IF NOT EXISTS padres (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nombre TEXT NOT NULL,
    apellido TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS children (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parent_id UUID NOT NULL REFERENCES padres(id),
    nombre TEXT NOT NULL,
    apellido TEXT,
    genero TEXT,
    fecha_nacimiento DATE,
    codigo_auth_hash TEXT,
    code_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parent_id UUID NOT NULL REFERENCES padres(id),
    title TEXT NOT NULL,
    description TEXT,
    due_date DATE,
    due_time TIME,
    reward_keys INTEGER DEFAULT 0,
    duration_hours INTEGER DEFAULT 0,
    duration_minutes INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS task_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES tasks(id),
    child_id UUID NOT NULL REFERENCES children(id),
    status TEXT NOT NULL DEFAULT 'assigned',
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS device_policies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    child_id UUID NOT NULL UNIQUE REFERENCES children(id),
    available_screen_time_minutes INTEGER NOT NULL DEFAULT 0,
    sleep_start_time TIME NOT NULL DEFAULT '21:30:00',
    sleep_end_time TIME NOT NULL DEFAULT '07:30:00',
    sleep_days TEXT NOT NULL DEFAULT 'Lun,Mar,Mie,Jue,Vie,Sab,Dom',
    restricted_apps JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS device_tokens (
    usuario_id UUID NOT NULL,
    token TEXT NOT NULL,
    plataforma TEXT NOT NULL,
    fecha_registro TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (usuario_id, token)
);

CREATE TABLE IF NOT EXISTS notificaciones (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id UUID NOT NULL,
    tipo TEXT NOT NULL,
    titulo TEXT NOT NULL,
    mensaje TEXT NOT NULL,
    data_extra JSONB,
    leida BOOLEAN NOT NULL DEFAULT FALSE,
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;
