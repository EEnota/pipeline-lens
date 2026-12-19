#!/usr/bin/env bash
# Package the exact image used by the running test stack and smoke-test its export.
set -euo pipefail
version=${1:?version required}
[[ $version =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
dest=${2:-dist}
mkdir -p "$dest"
container=$(docker compose ps -q app)
image=$(docker inspect -f '{{.Image}}' "$container")
target="pipeline-lens:$version"
if docker image inspect "$target" >/dev/null 2>&1; then
  test "$(docker image inspect -f '{{.Id}}' "$target")" = "$image" || { echo "Version already bound to another build" >&2; exit 1; }
fi
docker tag "$image" "$target"
arch=$(docker image inspect -f '{{.Architecture}}' "$target")
pkg="lens-$version-$arch.tar.gz"
docker save "$target" | gzip -1 > "$dest/$pkg"
(cd "$dest" && shasum -a 256 "$pkg" > "$pkg.sha256" && shasum -a 256 -c "$pkg.sha256")
docker load -i "$dest/$pkg"
test "$(docker image inspect -f '{{.Id}}' "$target")" = "$image"
id=$(docker run -d --rm -p 127.0.0.1::8000 "$target")
trap 'docker stop "$id" >/dev/null' EXIT
addr=$(docker port "$id" 8000/tcp)
curl --retry 20 --retry-all-errors --max-time 3 --retry-delay 1 -fsS "http://$addr/api/health" >/dev/null
curl -fsS -X POST "http://$addr/api/demo" | python -c 'import json,sys; d=json.load(sys.stdin); assert d["count"]==22 and d["totals"]["lost"]==6 and d["totals"]["dup"]==4'
echo "Verified $target ($arch) $image"
