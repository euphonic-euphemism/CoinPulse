#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT_DIR/pyproject.toml" | head -n 1)"
NAME="CoinPulse"
OUT_DIR="$ROOT_DIR/dist"
TARBALL="$OUT_DIR/${NAME}-${VERSION}.tar.gz"

mkdir -p "$OUT_DIR"

tar -czf "$TARBALL" \
  --transform="s,^\.,${NAME}-${VERSION}," \
  --exclude='./dist' \
  --exclude='./build' \
  --exclude='./.git' \
  --exclude='./packaging' \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  --exclude='*.egg-info' \
  -C "$ROOT_DIR" \
  .

echo "Created source tarball: $TARBALL"
