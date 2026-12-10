#!/usr/bin/env bash
# Prepara la base local de desarrollo aplicando las migraciones en orden
# (000_schema_base -> 003_bloqueo_dispositivo). Idempotente.
#
# Uso:
#   ./scripts/dev_db.sh           # crea la DB si no existe y migra
#   ./scripts/dev_db.sh --reset   # DROP + recreate (borra TODOS los datos)
#
# Variables opcionales (mismo nombre que .env):
#   DB_ENDPOINT DB_PORT DB_USER DB_NAME   (defaults: localhost 5432 postgres taskkey)
set -euo pipefail
cd "$(dirname "$0")/.."

HOST="${DB_ENDPOINT:-localhost}"
PORT="${DB_PORT:-5432}"
USER="${DB_USER:-postgres}"
DB="${DB_NAME:-taskkey}"

PSQL=(psql -h "$HOST" -p "$PORT" -U "$USER" -v ON_ERROR_STOP=1)

if [[ "${1:-}" == "--reset" ]]; then
  echo "Borrando base '$DB'..."
  "${PSQL[@]}" -d postgres -c "DROP DATABASE IF EXISTS $DB;"
fi

if ! "${PSQL[@]}" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$DB'" | grep -q 1; then
  echo "Creando base '$DB'..."
  "${PSQL[@]}" -d postgres -c "CREATE DATABASE $DB;"
fi

for f in migrations/*.sql; do
  echo "== $f"
  "${PSQL[@]}" -d "$DB" -f "$f" > /dev/null
done

echo "Base '$DB' lista en $HOST:$PORT"
