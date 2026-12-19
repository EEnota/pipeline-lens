#!/usr/bin/env bash
# Run only against an isolated test project. The stack is kept for release verification.
set -euo pipefail
export LENS_PORT=${LENS_PORT:-18187}
export LENS_URL=http://127.0.0.1:$LENS_PORT
export COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME:-lens_ci}
docker compose config --quiet
docker compose up --wait --build
python tests/browser.py
python tests/accessibility.py
python tests/concurrency.py
python tests/recovery.py
docker compose ps
