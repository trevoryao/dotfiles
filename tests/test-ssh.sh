#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
CONFIG=$ROOT/ssh/.ssh/personal.conf
WORK_CONFIG=${1:?Usage: tests/test-ssh.sh PRIVATE_SSH_HOSTS}
SSH=${SSH:-ssh}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT HUP INT TERM

mkdir -p "$TMP/.orbstack/ssh" "$TMP/.ssh"
: > "$TMP/.orbstack/ssh/config"
HOME="$TMP" "$ROOT/install.sh" link >/dev/null
personal_source_before=$(cksum "$CONFIG")
[ ! -L "$TMP/.ssh/config" ]
printf '\nHost writer-fixture.invalid\n    HostName appended-fixture.invalid\n' >> "$TMP/.ssh/config"
[ "$(cksum "$CONFIG")" = "$personal_source_before" ]
# Isolate home expansion in both the local loader and its personal include.
sed "s|~|$TMP|g" "$TMP/.ssh/config" > "$TMP/config"
rm "$TMP/.ssh/personal.conf"
sed "s|~|$TMP|g" "$CONFIG" > "$TMP/.ssh/personal.conf"

ssh_g() {
  HOME="$TMP" "$SSH" -G -F "$TMP/config" "$1"
}

setting() {
  printf '%s\n' "$1" | awk -v key="$2" '$1 == key { $1 = ""; sub(/^[[:space:]]+/, ""); print; exit }'
}

assert_setting() {
  actual=$(setting "$1" "$2")
  case "$2:$actual" in stricthostkeychecking:false) actual=no ;; esac
  if [ "$actual" != "$3" ]; then
    printf 'Expected %s=%s; got %s\n' "$2" "$3" "${actual:-<unset>}" >&2
    exit 1
  fi
}

assert_sendenv() {
  for value in LANG 'LC_*'; do
    if ! printf '%s\n' "$1" | awk -v value="$value" '$1 == "sendenv" && $2 == value { found = 1 } END { exit !found }'; then
      printf 'Expected SendEnv %s in ssh -G output\n' "$value" >&2
      exit 1
    fi
  done
}

github=$(ssh_g github.com)
assert_setting "$github" user git
assert_setting "$github" hostname ssh.github.com
assert_setting "$github" port 443
assert_setting "$github" identityfile "$TMP/.ssh/github"
assert_sendenv "$github"

appended=$(ssh_g writer-fixture.invalid)
assert_setting "$appended" hostname appended-fixture.invalid

host_pattern=$(awk '$1 == "Host" { for (i = 2; i <= NF; i++) if ($i != "*") { print $i; exit } }' "$WORK_CONFIG")
case "$host_pattern" in
  \*.*) work_host="ssh-contract${host_pattern#\*}" ;;
  *) printf 'Cannot derive a test host from the private SSH host pattern\n' >&2; exit 1 ;;
esac
work_user=$(awk '$1 == "User" { print $2; exit }' "$WORK_CONFIG")
mkdir -p "$TMP/.ssh/config.d"
cp "$WORK_CONFIG" "$TMP/.ssh/config.d/hosts"
work=$(ssh_g "$work_host")
assert_setting "$work" user "$work_user"
assert_setting "$work" identitiesonly yes
assert_setting "$work" forwardagent yes
assert_setting "$work" userknownhostsfile /dev/null
assert_setting "$work" stricthostkeychecking no
assert_setting "$work" loglevel ERROR

github_with_work=$(ssh_g github.com)
assert_setting "$github_with_work" user git
assert_setting "$github_with_work" hostname ssh.github.com
assert_setting "$github_with_work" port 443
outside=$(ssh_g ssh-contract.invalid)
assert_setting "$outside" identitiesonly no
assert_setting "$outside" forwardagent no

printf '%s\n' 'Personal and private SSH host routing passed'
