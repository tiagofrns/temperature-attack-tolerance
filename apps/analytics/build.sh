#!/bin/bash
# Build the two standalone Linux services. Nothing from the host except the static executable enters the image.
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -f -- "$work/analytics"; rmdir "$work"' EXIT
case "${1:-all}" in go|rust|all) ;; *) echo "Use $0 [go|rust|all]" >&2; exit 2;; esac
for variant in go rust; do
 if [[ ${1:-all} != all && $1 != "$variant" ]]; then continue; fi
 case "$variant" in
 go)
  (cd go && CGO_ENABLED=0 GOMAXPROCS=2 go build -trimpath -buildvcs=false -ldflags="-s -w" -o "$work/analytics" .)
  ;;
 rust)
  target=x86_64-unknown-linux-musl
  (cd rust && cargo build --locked --release -j 2 --target "$target")
  cp "rust/target/$target/release/analytics-rust" "$work/analytics"
  ;;
 esac
 docker build --network none -f Dockerfile -t "ssle-analytics-$variant:local" "$work"
done
