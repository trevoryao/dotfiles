#!/bin/bash
set -euo pipefail
umask 077

OMP_HOME="${OMP_HOME:-$HOME/.omp}"
BACKUP_DIR="$OMP_HOME/backups/config"
STAMP=$(/bin/date '+%Y-%m-%dT%H-%M-%S%z')
ARCHIVE="$BACKUP_DIR/omp-config-$STAMP-$$.tar.gz"
TEMP_ARCHIVE="$ARCHIVE.tmp"

if [[ ! -d "$OMP_HOME/agent" ]]; then
  printf 'OMP config directory not found: %s/agent\n' "$OMP_HOME" >&2
  exit 1
fi

/bin/mkdir -p "$BACKUP_DIR"
/bin/chmod 700 "$BACKUP_DIR"
trap 'if [[ -e "$TEMP_ARCHIVE" ]]; then /bin/rm -f "$TEMP_ARCHIVE"; fi' EXIT

candidates=(
  agent/config.yml
  agent/models.yml
  agent/models.yml.bak-before-opus55
  agent/mcp.json
  agent/keybindings.yml
  agent/extensions
  agent/rules
  agent/agents
  agent/skills
  agent/commands
  agent/prompts
  profiles
)
selected=()
for item in "${candidates[@]}"; do
  if [[ -e "$OMP_HOME/$item" ]]; then
    selected+=("$item")
  fi
done
for metadata in "$OMP_HOME"/agent/.*managed*provider*.json "$OMP_HOME"/agent/*managed*provider*.json; do
  if [[ -e "$metadata" ]]; then
    selected+=("${metadata#"$OMP_HOME"/}")
  fi
done

if [[ ${#selected[@]} -eq 0 ]]; then
  printf 'No OMP configuration files found under %s\n' "$OMP_HOME" >&2
  exit 1
fi

/usr/bin/tar -chzf "$TEMP_ARCHIVE" -C "$OMP_HOME" "${selected[@]}"
/bin/chmod 600 "$TEMP_ARCHIVE"
/bin/mv "$TEMP_ARCHIVE" "$ARCHIVE"
printf 'OMP config backup created: %s\n' "$ARCHIVE"
cutoff=$(/bin/date -v-14d '+%s')
for old_archive in "$BACKUP_DIR"/omp-config-*.tar.gz; do
  [[ -f "$old_archive" && ! -L "$old_archive" ]] || continue
  modified=$(/usr/bin/stat -f '%m' "$old_archive")
  if (( modified < cutoff )); then
    /bin/rm -f "$old_archive"
    printf 'Removed expired OMP backup: %s\n' "$old_archive"
  fi
done
