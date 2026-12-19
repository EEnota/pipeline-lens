#!/usr/bin/env bash
set -euo pipefail
npm audit --audit-level=high --json > evidence/npm-audit.json
python -m pip_audit -r requirements.txt -f json -o evidence/python-audit.json
docker run --rm -v "$PWD:/repo:ro" zricethezav/gitleaks:v8.24.3 git --redact --no-banner /repo
