#!/usr/bin/env bash
# Usage: bash scripts/deploy.sh /path/to/lens-v1.1.0-arm64.tar.gz
set -euo pipefail
pkg=${1:?image archive required}
dir=$(dirname "$pkg")
file=$(basename "$pkg")
[[ $file =~ ^lens-(v[0-9]+\.[0-9]+\.[0-9]+)-(amd64|arm64)\.tar\.gz$ ]]
version=${BASH_REMATCH[1]}
arch=${BASH_REMATCH[2]}
test "$(docker version --format '{{.Server.Arch}}')" = "$arch"
(cd "$dir" && shasum -a 256 -c "$file.sha256")
docker load -i "$pkg"
export LENS_IMAGE=pipeline-lens:$version
docker image inspect "$LENS_IMAGE" >/dev/null
docker compose up --wait --no-build
docker compose ps
