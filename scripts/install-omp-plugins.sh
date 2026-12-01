#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PLUGIN_DIR="$HOME/.omp/plugins"
MANIFEST="$ROOT/omp/.omp/plugins/package.json"

if [[ ! -d "$PLUGIN_DIR" || ! -f "$PLUGIN_DIR/package.json" ]]; then
  echo "Missing $PLUGIN_DIR/package.json; link the omp Stow package first." >&2
  exit 1
fi
if ! cmp -s "$MANIFEST" "$PLUGIN_DIR/package.json"; then
  echo "Refusing to install: $PLUGIN_DIR/package.json differs from the tracked manifest." >&2
  exit 1
fi
for plugin in pi-caffeinated omp-iterm-fork; do
  if [[ ! -d "$ROOT/plugins/$plugin" ]]; then
    echo "Missing plugin source: $ROOT/plugins/$plugin" >&2
    exit 1
  fi
done
command -v bun >/dev/null 2>&1 || { echo 'bun is required.' >&2; exit 1; }
command -v omp >/dev/null 2>&1 || { echo 'omp is required.' >&2; exit 1; }

(
  cd -- "$PLUGIN_DIR"
  bun install --ignore-scripts --frozen-lockfile
)
omp plugin link --scope user "$ROOT/plugins/pi-caffeinated"
omp plugin link --scope user "$ROOT/plugins/omp-iterm-fork"
