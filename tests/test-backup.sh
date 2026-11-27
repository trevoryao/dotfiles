#!/bin/bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/agent/rules" "$TMP/agent/sessions" "$TMP/backups/config" "$TMP/checkout"
printf 'theme: fixture\n' > "$TMP/agent/config.yml"
printf '{"provider":"fixture"}\n' > "$TMP/agent/.vendor-managed-providers.json"
printf 'rule: fixture\n' > "$TMP/checkout/custom-rule.md"
ln -s "$TMP/checkout/custom-rule.md" "$TMP/agent/rules/custom-rule.md"
printf 'auth fixture\n' > "$TMP/agent/auth.json"
printf 'session fixture\n' > "$TMP/agent/sessions/session.json"
printf 'old archive\n' > "$TMP/backups/config/omp-config-expired.tar.gz"
printf 'unrelated\n' > "$TMP/backups/config/keep-me.tar.gz"
touch -t 200001010000 "$TMP/backups/config/"*.tar.gz
OMP_HOME="$TMP" /bin/bash "$ROOT/omp/.omp/backup-config.sh" >/dev/null
[ ! -e "$TMP/backups/config/omp-config-expired.tar.gz" ]
[ -f "$TMP/backups/config/keep-me.tar.gz" ]
set -- "$TMP/backups/config/"omp-config-*.tar.gz
[ "$#" -eq 1 ] && [ -f "$1" ]
[ "$(stat -f '%Lp' "$1")" = 600 ]
[ "$(stat -f '%Lp' "$TMP/backups/config")" = 700 ]
[ "$(tar -xOf "$1" agent/config.yml)" = 'theme: fixture' ]
[ "$(tar -xOf "$1" agent/.vendor-managed-providers.json)" = '{"provider":"fixture"}' ]
[ "$(tar -xOf "$1" agent/rules/custom-rule.md)" = 'rule: fixture' ]
if tar -tzf "$1" | grep -Eq '(^|/)(auth|sessions?)(\.json)?(/|$)'; then
  printf '%s\n' 'auth/session data unexpectedly archived' >&2
  exit 1
fi
[ -z "$(find "$TMP/backups/config" -name '*.tmp' -print)" ]
printf '%s\n' 'backup content, permissions, and retention passed'
