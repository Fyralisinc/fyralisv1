#!/usr/bin/env bash
set -euo pipefail

site_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
repo_dir="$(cd "$site_dir/../.." && pwd)"
local_dir="$site_dir/.local"
pg_data="$local_dir/postgres"
pg_port="${FYRALIS_REPORT_DB_PORT:-55448}"
pg_bin="/usr/lib/postgresql/17/bin"
db_name="fyralis_er_report"
api_pid=""
started_postgres="false"

mkdir -p "$local_dir"
if [[ ! -f "$pg_data/PG_VERSION" ]]; then
  "$pg_bin/initdb" --auth=trust --no-locale --encoding=UTF8 -D "$pg_data" >/dev/null
fi
if ! "$pg_bin/pg_ctl" -D "$pg_data" status >/dev/null 2>&1; then
  "$pg_bin/pg_ctl" -D "$pg_data" -l "$local_dir/postgres.log" \
    -o "-h 127.0.0.1 -k $local_dir -p $pg_port" -w start >/dev/null
  started_postgres="true"
fi
if ! "$pg_bin/psql" -h 127.0.0.1 -p "$pg_port" -d postgres -Atqc \
  "SELECT 1 FROM pg_database WHERE datname = '$db_name'" | grep -q 1; then
  "$pg_bin/createdb" -h 127.0.0.1 -p "$pg_port" "$db_name"
fi

cleanup() {
  if [[ -n "$api_pid" ]]; then
    kill "$api_pid" >/dev/null 2>&1 || true
    wait "$api_pid" >/dev/null 2>&1 || true
  fi
  if [[ "$started_postgres" == "true" ]]; then
    "$pg_bin/pg_ctl" -D "$pg_data" -w stop >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

(
  cd "$repo_dir"
  export FYRALIS_REPORT_DATABASE_URL="postgresql://127.0.0.1:$pg_port/$db_name"
  uv run python -m scripts.serve_er_report_api
) &
api_pid="$!"

cd "$site_dir"
npx vinext dev
