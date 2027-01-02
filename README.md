<h1 align="center">TaskKey — Backend</h1>

<p align="center">
  <strong>API REST para la plataforma de control parental TaskKey</strong><br/>
  Autenticación, gestión de tareas, recompensas y perfiles de padres e hijos.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/FastAPI-0.100+-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/PostgreSQL-Azure-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/Auth-JWT%20%7C%20bcrypt-orange" alt="Auth" />
  <a href="https://github.com/gallardoo8/Taskey-master"><img src="https://img.shields.io/badge/Frontend-Expo%20%7C%20React%20Native-61DAFB?logo=react" alt="Frontend" /></a>
  <img src="https://img.shields.io/badge/Estado-🚧%20En%20Construcción-yellow" alt="WIP" />
</p>

> **Proyecto en construcción** — Este backend se encuentra en desarrollo activo. Algunas funcionalidades pueden estar incompletas o sujetas a cambios.

---

## Descripción

API REST construida con **FastAPI** que sirve como backend de la aplicación móvil [Taskey](https://github.com/gallardoo8/Taskey-master). Gestiona la autenticación de padres e hijos, la creación y asignación de tareas, recompensas y perfiles familiares.

La base de datos es **PostgreSQL**, hospedada en **Azure Database for PostgreSQL**.

---

## Arquitectura

El proyecto sigue una arquitectura por capas:

```
Request (HTTP)
  └─► Router          ← define endpoints y valida entrada
        └─► Service       ← lógica de negocio
              └─► Database    ← conexión directa a PostgreSQL (psycopg2)
```

### Estructura del proyecto

```
TaskKey-Back1/
├── app/
│   ├── main.py             # Punto de entrada FastAPI, CORS, routers
│   ├── config.py           # Configuración con pydantic-settings (.env)
│   ├── database.py         # Conexión a PostgreSQL (psycopg2)
│   ├── routers/            # Endpoints agrupados por dominio
│   │   └── auth_padres.py  #   └─ Registro, login, perfil del padre
│   ├── schemas/            # Esquemas Pydantic (request/response)
│   │   └── padres.py       #   └─ PadresRegister, PadresLogin, TokenResponse
│   ├── services/           # Lógica de negocio (push, políticas de dispositivo)
│   ├── models/             # Vacío a propósito: se usa SQL crudo con psycopg2
│   │                       #   (el esquema vive en docs/ESQUEMA_DB.md y migrations/)
│   └── utils/
│       ├── security.py     # Hash, verificación de contraseña, JWT
│       └── dependencies.py # Dependencias de autenticación (OAuth2)
├── requirements.txt        # Dependencias de Python
├── .env                    # Variables de entorno (no versionado)
└── .gitignore
```

---

## Endpoints

### Autenticación de Padres (`/auth_padres`)

| Método | Ruta | Descripción | Auth |
|---|---|---|---|
| `POST` | `/auth_padres/register` | Registrar un nuevo padre | No |
| `POST` | `/auth_padres/login` | Iniciar sesión | No |
| `GET` | `/auth_padres/me` | Obtener perfil del padre con sus hijos | Padre |
| `PUT` | `/auth_padres/me` | Actualizar nombre/apellido del padre | Padre |

### Autenticación de Hijos (`/auth_hijos`)

| Método | Ruta | Descripción | Auth |
|---|---|---|---|
| `POST` | `/auth_hijos/login` | Vincular el dispositivo del hijo con su código | No |
| `GET` | `/auth_hijos/me` | Obtener perfil del hijo autenticado | Hijo |

### Hijos (`/hijos`)

| Método | Ruta | Descripción | Auth |
|---|---|---|---|
| `POST` | `/hijos/` | Crear un hijo (genera código de vinculación) | Padre |
| `GET` | `/hijos/` | Listar los hijos del padre | Padre |
| `GET` | `/hijos/{hijo_id}` | Obtener el detalle de un hijo | Padre |
| `PUT` | `/hijos/{hijo_id}` | Actualizar los datos de un hijo | Padre |
| `DELETE` | `/hijos/{hijo_id}` | Eliminar un hijo | Padre |
| `POST` | `/hijos/{hijo_id}/codigo` | Generar un nuevo código de vinculación | Padre |

### Tareas (`/tareas`)

| Método | Ruta | Descripción | Auth |
|---|---|---|---|
| `POST` | `/tareas/` | Crear una tarea | Padre |
| `GET` | `/tareas/` | Listar las tareas del padre con sus asignaciones | Padre |
| `GET` | `/tareas/mis-tareas` | Listar las tareas asignadas al hijo | Hijo |
| `GET` | `/tareas/mi-progreso` | Progreso y racha del hijo | Hijo |
| `GET` | `/tareas/{task_id}` | Obtener una tarea con sus asignaciones | Padre |
| `PUT` | `/tareas/{task_id}` | Actualizar una tarea | Padre |
| `DELETE` | `/tareas/{task_id}` | Eliminar una tarea y sus asignaciones | Padre |
| `POST` | `/tareas/{task_id}/asignar` | Asignar una tarea a un hijo | Padre |
| `DELETE` | `/tareas/asignaciones/{assignment_id}` | Desasignar una tarea de un hijo | Padre |
| `PUT` | `/tareas/asignaciones/{assignment_id}/estado` | Cambiar el estado de una asignación (verificar) | Padre |
| `PUT` | `/tareas/asignaciones/{assignment_id}/estado/child` | El hijo marca su tarea en progreso/completada | Hijo |

### Políticas del dispositivo (`/policies`)

| Método | Ruta | Descripción | Auth |
|---|---|---|---|
| `GET` | `/policies/catalogo/apps` | Catálogo de apps bloqueables | Padre |
| `GET` | `/policies/{child_id}` | Obtener la política del dispositivo de un hijo | Padre |
| `PUT` | `/policies/{child_id}` | Actualizar la política (horario, apps, minutos) | Padre |
| `PUT` | `/policies/{child_id}/bloqueo` | Activar/desactivar el bloqueo inmediato | Padre |

### Notificaciones (`/api/notificaciones`)

| Método | Ruta | Descripción | Auth |
|---|---|---|---|
| `POST` | `/api/notificaciones/token` | Registrar el token push del dispositivo | Padre/Hijo |
| `GET` | `/api/notificaciones` | Historial de notificaciones del usuario | Padre/Hijo |
| `PUT` | `/api/notificaciones/leidas` | Marcar notificaciones como leídas | Padre/Hijo |
| `POST` | `/api/notificaciones/test` | Enviar una notificación de prueba | Padre |

### Actividad del hijo (`/actividad`)

| Método | Ruta | Descripción | Auth |
|---|---|---|---|
| `GET` | `/actividad/mi-resumen` | Perfil, política y progreso del hijo | Hijo |
| `GET` | `/actividad/mis-recompensas` | Llaves, minutos e historial de recompensas | Hijo |
| `GET` | `/actividad/mis-logros` | Logros calculados a partir del progreso | Hijo |
| `GET` | `/actividad/mi-progreso-mensual` | Cumplimiento de los últimos tres meses | Hijo |
| `GET` | `/actividad/avatares` | Catálogo de avatares disponibles | Hijo |
| `PUT` | `/actividad/mi-avatar` | Elegir el avatar del hijo | Hijo |
| `GET` | `/actividad/mi-politica` | Política y estado de bloqueo para el agente | Hijo |
| `POST` | `/actividad/consumo` | Débito de minutos reportado por el dispositivo | Hijo |

> Documentación interactiva disponible en `/docs` (Swagger UI) o `/redoc` cuando el servidor está corriendo.

---

## Tecnologías

| Categoría | Tecnología |
|---|---|
| **Framework** | [FastAPI](https://fastapi.tiangolo.com/) |
| **Lenguaje** | Python 3.11+ |
| **Base de datos** | [PostgreSQL](https://www.postgresql.org/) (Azure) |
| **Driver DB** | [psycopg2](https://www.psycopg.org/) |
| **Autenticación** | JWT ([python-jose](https://python-jose.readthedocs.io/)) + [bcrypt](https://passlib.readthedocs.io/) |
| **Validación** | [Pydantic](https://docs.pydantic.dev/) v2 |
| **Configuración** | [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) + dotenv |
| **Servidor** | [Uvicorn](https://www.uvicorn.org/) |

---

## Requisitos Previos

- [Python](https://www.python.org/downloads/) 3.11+
- [Git](https://git-scm.com/)
- Acceso a una instancia de PostgreSQL (local o Azure)

---

## Instalación y Configuración

```bash
# 1. Clonar el repositorio
git clone https://github.com/RogueBaker01/TaskKey-Back1
cd TaskKey-Back1

# 2. Crear entorno virtual
python -m venv venv

# 3. Activar entorno virtual
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 4. Instalar dependencias
pip install -r requirements.txt

# 5. Configurar variables de entorno (ver sección siguiente)
cp .env.example .env

# 6. Iniciar el servidor
uvicorn app.main:app --reload
```

El servidor estará disponible en `http://localhost:8000`.

---

## Desarrollo local (backend + Postgres real)

Para pruebas locales con datos reales (sin tocar Azure):

```bash
# 1. Postgres local — Docker o una instancia nativa en :5432
docker compose up -d        # levanta postgres:16 en localhost:5432

# 2. Variables de entorno (apunta a la DB local)
cp .env.example .env

# 3. Crear la base y aplicar migraciones en orden (000 -> 003)
./scripts/dev_db.sh         # --reset para borrar y recrear desde cero

# 4. Dependencias y servidor
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload

# 5. Tests (mockean la DB; no necesitan Postgres)
pytest tests/
```

`migrations/000_schema_base.sql` crea el esquema desde cero en una base vacía;
las migraciones 001-003 reproducen los cambios posteriores igual que en Azure.

---

## Variables de Entorno

Crea un archivo `.env` en la raíz del proyecto (ver `.env.example`):

```env
# Conexión a PostgreSQL
DB_ENDPOINT=tu-servidor.postgres.database.azure.com
DB_NAME=taskkey
DB_USER=tu_usuario
DB_PASSWORD=tu_contraseña
DB_PORT=5432

# JWT
SECRET_KEY=tu_clave_secreta_aqui
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# Push nativas vía Azure Notification Hubs (vacío = deshabilitado en local)
AZURE_NH_CONNECTION_STRING=
AZURE_NH_NAME=
```

---

## Repositorios Relacionados

| Repositorio | Descripción | Stack |
|---|---|---|
| **[Taskey-master](https://github.com/gallardoo8/Taskey-master)** | App móvil (frontend) | Expo · React Native · TypeScript |
| **[TaskKey-Back1](https://github.com/RogueBaker01/TaskKey-Back1)** | API REST (este repo) | FastAPI · PostgreSQL · Azure |

---

## Equipo

| Nombre | Rol |
|---|---|
| Gabriela Pacheco Sanchez | Project Manager |
| Constanza Lanuza Gallardo | Frontend Developer |
| Bernardo David Nolasco Vargas | Backend Developer |
| Diego Fernando Ramírez García | Backend Developer |
| Guadalupe Álvarez Bazaldúa | Designer |
| Mariana Araujo Flores | Designer |
| Angélica Cenobio Arreola | Frontend Developer |

---

## Licencia

Este proyecto es privado y de uso exclusivo del equipo de desarrollo de Taskey.