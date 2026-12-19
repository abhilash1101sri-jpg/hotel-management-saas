#!/usr/bin/env bash
set -euo pipefail

if ! command -v psql >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y postgresql
fi

sudo service postgresql start

server_version="$(
    sudo -u postgres psql -At -d postgres -c 'SHOW server_version_num'
)"
if [ "$server_version" -lt 150000 ]; then
    echo "PostgreSQL 15 or newer is required; found server version $server_version." >&2
    exit 1
fi

database_name="hotel_isolation_test"
runtime_password="$(openssl rand -hex 32)"
migration_password="$(openssl rand -hex 32)"
admin_password="$(openssl rand -hex 32)"

sudo -u postgres psql -v ON_ERROR_STOP=1 -d postgres \
    -f "$(dirname "$0")/bootstrap_database_roles.sql"
sudo -u postgres psql -v ON_ERROR_STOP=1 -d postgres \
    -c "ALTER ROLE hotel_runtime PASSWORD '$runtime_password';" \
    -c "ALTER ROLE hotel_migrator PASSWORD '$migration_password';" \
    -c "ALTER ROLE postgres PASSWORD '$admin_password';"
sudo -u postgres createdb --owner=hotel_migrator "$database_name"
sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$database_name" \
    -f "$(dirname "$0")/bootstrap_database_roles.sql"

echo "##vso[task.setvariable variable=MIGRATION_DATABASE_URL;issecret=true]postgresql+asyncpg://hotel_migrator:${migration_password}@127.0.0.1:5432/${database_name}"
echo "##vso[task.setvariable variable=TEST_DATABASE_RUNTIME_URL;issecret=true]postgresql+asyncpg://hotel_runtime:${runtime_password}@127.0.0.1:5432/${database_name}"
echo "##vso[task.setvariable variable=TEST_DATABASE_ADMIN_URL;issecret=true]postgresql+asyncpg://postgres:${admin_password}@127.0.0.1:5432/${database_name}"
