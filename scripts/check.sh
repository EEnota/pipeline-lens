#!/usr/bin/env bash
# Run in a dedicated database with a random password and an automatically assigned loopback port.
set -euo pipefail
pass=$(python -c 'import secrets;print(secrets.token_hex(20))')
db=$(docker run --rm -d -p 127.0.0.1::5432 -e POSTGRES_PASSWORD="$pass" postgres:17-alpine)
trap 'docker stop "$db" >/dev/null' EXIT
port=$(docker port "$db" 5432/tcp | cut -d: -f2)
for i in {1..45}; do
 if docker exec "$db" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
 sleep 1
done
export TEST_PG_DSN="postgresql://postgres:$pass@127.0.0.1:$port/postgres"
unset DATABASE_URL LENS_MODEL_URL
python -m examples.cases
python -m pytest -q --disable-warnings --cov=lens --cov-report=term-missing --cov-fail-under=97 | tee evidence/tests.txt
