#!/bin/sh
set -eu

create_database() {
  database="$1"
  exists=$(psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$database'")
  if [ "$exists" != "1" ]; then
    echo "Creating database: $database"
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-EOSQL
      CREATE DATABASE "$database";
EOSQL
  fi
}

create_database "${ATLASOPS_DATABASE:-atlasops}"
create_database "${PARCELFLOW_DATABASE:-parcelflow}"
