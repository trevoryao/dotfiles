#!/usr/bin/env python3
"""Reject secrets and private configuration before public publication."""

import argparse
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

MIN_VERSION = (8, 24, 3)
URL = re.compile(r"\b(?:https?|wss?|ssh|git)://[^\s<>\"'`]+", re.IGNORECASE)
INTERNAL_HOST = re.compile(
    r"\b(?:host(?:name)?|endpoint|server|proxy|gateway)\s*[:=]\s*[\"']?"
    r"(?:[a-z0-9][a-z0-9-]*\.)+(?:internal|corp|lan|local|intranet)\b",
    re.IGNORECASE,
)
PRIVATE_HOST_SUFFIXES = (".internal", ".corp", ".lan", ".local", ".localhost", ".intranet")
PUBLISHED_PATHS = {
    "claude/.claude/claude.md",
    "claude/.claude/cleanup.sh",
    "gnupg/.gnupg/common.conf",
    "gnupg/.gnupg/gpg-agent.conf",
    "iterm2/.config/iterm2/portable.plist",
    "nvm/.nvm/alias/default",
    "pi/.pi/agent/prompts/sophie.md",
    "ponytail/.config/ponytail/config.json",
    "rbenv/.rbenv/version",
    "omp/.config/omp/portable.yml",
    "omp/.omp/backup-config.sh",
    "omp/.omp/agent/rules.md",
    "omp/.omp/plugins/package.json",
    "omp/.omp/plugins/bun.lock",
    "omp/.omp/agent/extensions/iterm-fork.ts",
    "omp/.omp/agent/extensions/background-awake.ts",
    "omp/.omp/agent/rules/explicit-commit-approval-gate.md",
    "omp/.omp/agent/rules/no-ticket-hunting.md",
    "omp/.omp/agent/rules/no-ui-workarounds-without-authorization.md",
    "omp/.omp/agent/rules/omit-missing-ticket-references.md",
    "omp/.omp/agent/rules/no-unrequested-ticket-hunting.md",
    "omp/.omp/agent/rules/honor-explicit-pr-metadata-waivers.md",
    "omp/.omp/agent/rules/plain-pr-requests-use-cpcp.md",
    "omp/.omp/agent/rules/stop-on-aws-auth-denial.md",
    "omp/.omp/agent/rules/no-incidental-architecture-doc-updates.md",
    "ssh/.ssh/personal.conf",
    "vscode/code/settings.json",
    "vscode/code/keybindings.json",
    "vscode/cursor/settings.json",
    "vscode/cursor/keybindings.json",
    "zsh/.oh-my-zsh/custom/themes/trevoryao.zsh-theme",
}
PRIVATE_PARTS = {
    ".agents", ".aws", ".cache", ".claude", ".codex", ".cursor", ".gnupg",
    ".local", ".omp", ".oh-my-zsh", ".opencode", ".pi", ".ssh", "agents",
    "auth", "backup", "backups", "cache", "credentials", "history", "local",
    "logs", "memories", "private", "prompts", "secrets", "session", "sessions",
    "skills", "state", "work", "work-only",
}
PRIVATE_NAMES = {
    ".databrickscfg", ".envrc", ".gitconfig.local", ".netrc", ".npmrc", ".pypirc",
    ".zshrc", ".zshenv", ".zshrc.local", "agents.md", "auth.json", "authorized_keys",
    "claude.md", "credentials", "credentials.json", "hosts.yml", "hosts.yaml",
    "id_dsa", "id_ecdsa", "id_ed25519", "id_rsa", "known_hosts", "known_hosts.old",
    "mcp.json", "model-catalog.json", "nvim-local.lua", "publication-policy.json",
    "rules.md", "settings.json", "settings.local.json",
}
PRIVATE_SUFFIXES = (".cer", ".crt", ".der", ".key", ".pem", ".p12", ".pfx", ".ppk")


def git(*arguments):
    try:
        result = subprocess.run(
            ["git", *arguments], check=True, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise ValueError("could not inspect repository data") from None
    return result.stdout


def load_policy(root):
    configured = os.environ.get("PUBLICATION_POLICY_FILE")
    candidate = (Path(configured).expanduser() if configured is not None
                 else Path.home() / ".config/dotfiles/publication-policy.json")
    if not candidate.is_absolute():
        raise ValueError("publication policy path must be absolute")
    policy = candidate.resolve(strict=True)
    if policy == root or policy.is_relative_to(root) or not policy.is_file():
        raise ValueError("publication policy must be a file outside the repository")
    values = json.loads(policy.read_text(encoding="utf-8"))
    if type(values) is not list or any(type(value) is not str or not value for value in values):
        raise ValueError("publication policy must be a JSON array of nonempty regular expressions")
    return [re.compile(value) for value in values]


def staged_blobs():
    changed = set(git("diff", "--cached", "--name-only", "--diff-filter=ACMRT", "-z").split(b"\0"))
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        metadata, raw_path = row.split(b"\t", 1)
        mode, object_id, stage = metadata.split()
        if stage != b"0":
            raise ValueError("resolve index conflicts before publication")
        if raw_path not in changed:
            continue
        if mode == b"160000":
            raise ValueError("submodules need separate publication review")
        yield os.fsdecode(raw_path), object_id.decode("ascii")


def history_blobs():
    trees = set(git("log", "--all", "--format=%T").splitlines())
    if not trees:
        raise ValueError("no reachable history is available to inspect")
    for tree in trees:
        for row in git("ls-tree", "-rz", "--full-tree", tree.decode("ascii")).split(b"\0"):
            if not row:
                continue
            metadata, raw_path = row.split(b"\t", 1)
            _, kind, object_id = metadata.split()
            if kind == b"commit":
                raise ValueError("history contains an unreviewed submodule")
            if kind == b"blob":
                yield os.fsdecode(raw_path), object_id.decode("ascii")


def private_path(name):
    path = PurePosixPath(name.lower())
    parts = path.parts
    if path.as_posix() in PUBLISHED_PATHS:
        return False
    if not parts or path.is_absolute() or ".." in parts:
        return True
    if parts[0] in {"vscode", "cursor"}:
        return True
    if any(part in PRIVATE_PARTS or part.startswith(("work-", "work_")) for part in parts):
        return True
    if (path.name in PRIVATE_NAMES or path.name == ".env"
            or path.name.startswith((".env.", "local.")) or path.name.endswith(".local")):
        return True
    if path.name.endswith((".private", ".secret", ".token", ".sqlite", ".sqlite3", ".db", ".jsonl")):
        return True
    if path.suffix in PRIVATE_SUFFIXES:
        return True
    return any(part == ".config" and parts[index + 1] in {
        "agents", "claude", "codex", "dotfiles", "omp", "opencode", "pi", "shell",
    } for index, part in enumerate(parts[:-1]))


def private_endpoint(text):
    if INTERNAL_HOST.search(text):
        return True
    for found in URL.finditer(text):
        try:
            host = (urlsplit(found.group()).hostname or "").lower().rstrip(".")
        except ValueError:
            continue
        if host == "localhost" or host.endswith(PRIVATE_HOST_SUFFIXES):
            return True
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            continue
        if address.is_private or address.is_loopback or address.is_link_local or address.is_unspecified:
            return True
    return False


def check_disclosures(entries, patterns):
    visited = set()
    for name, object_id in entries:
        if private_path(name):
            raise ValueError("private configuration or state path")
        if object_id in visited:
            continue
        visited.add(object_id)
        contents = git("cat-file", "blob", object_id).decode("utf-8", errors="replace")
        if private_endpoint(contents) or any(pattern.search(contents) for pattern in patterns):
            raise ValueError("disclosure policy match")
    print("Disclosure check passed.")


def check_gitleaks_version(binary):
    try:
        result = subprocess.run([binary, "version"], check=True, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True)
    except (OSError, subprocess.CalledProcessError):
        raise ValueError("could not read Gitleaks version") from None
    found = re.search(r"(?<![0-9])(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?", result.stdout)
    if not found:
        raise ValueError("unrecognized Gitleaks version")
    version = tuple(map(int, found.group(1, 2, 3)))
    if version < MIN_VERSION or (version == MIN_VERSION and found.group(4)):
        raise ValueError("Gitleaks 8.24.3 or newer is required")


def scan_secrets(scope, entries, root):
    binary = shutil.which("gitleaks")
    if not binary:
        raise ValueError("Gitleaks is required for publication checks")
    check_gitleaks_version(binary)
    with tempfile.TemporaryDirectory(prefix="public-check-") as directory:
        temporary = Path(directory)
        config = temporary / "rules.toml"
        ignore = temporary / "ignore"
        config.write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
        ignore.touch()
        if scope == "staged":
            snapshot = temporary / "index"
            snapshot.mkdir()
            for name, object_id in entries:
                relative = PurePosixPath(name)
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("invalid index path")
                destination = snapshot.joinpath(*relative.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(git("cat-file", "blob", object_id))
            command = ["dir", str(snapshot)]
        else:
            command = ["git", str(root), "--log-opts=--all --full-history -m"]
        result = subprocess.run(
            [binary, *command, "--config", str(config), "--no-banner", "--redact=100",
             "--ignore-gitleaks-allow", "--gitleaks-ignore-path", str(ignore)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if result.returncode:
            raise ValueError("Gitleaks blocked publication or failed; content withheld")
    print(f"Gitleaks passed ({scope}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=("staged", "history"))
    parser.add_argument("--only", choices=("secrets", "disclosures"))
    options = parser.parse_args()
    root = Path(os.fsdecode(git("rev-parse", "--show-toplevel")).strip()).resolve()
    os.chdir(root)
    patterns = load_policy(root)
    staged = list(staged_blobs()) if options.scope == "staged" else None
    if options.only != "secrets":
        check_disclosures(staged if staged is not None else history_blobs(), patterns)
    if options.only != "disclosures":
        scan_secrets(options.scope, staged, root)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, re.error, subprocess.SubprocessError, TypeError):
        print("Publication check failed; review the policy and candidate privately.", file=sys.stderr)
        sys.exit(1)
