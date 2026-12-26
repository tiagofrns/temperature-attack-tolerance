#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -f -- "$work/mtd-proxy"; rmdir "$work"' EXIT
export CGO_ENABLED=0 GOMAXPROCS=2
go build -trimpath -buildvcs=false -ldflags="-s -w" -o "$work/mtd-proxy" .
docker build --network none -f Dockerfile -t ssle-mtd-proxy:local "$work"
