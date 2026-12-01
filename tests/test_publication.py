import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts/publication-check.py"


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


class PublicationGuardTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.home = self.base / "home"
        self.home.mkdir()
        self.policy = self.base / "publication-policy.json"
        self.policy.write_text("[]\n", encoding="utf-8")
        git(self.repo, "init", "--quiet")
        git(self.repo, "config", "user.name", "Test User")
        git(self.repo, "config", "user.email", "test@example.invalid")
        self.env = os.environ.copy()
        self.env.update(HOME=str(self.home), PUBLICATION_POLICY_FILE=str(self.policy))
        self.env.pop("PUBLICATION_PATTERNS_JSON", None)

    def invoke(self, scope="staged", only="disclosures", repo=None, env=None):
        return subprocess.run(
            [sys.executable, str(CHECK), scope, "--only", only],
            cwd=repo or self.repo, env=env or self.env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def stage(self, path, content="fixture\n", repo=None):
        repo = repo or self.repo
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        git(repo, "add", "--", path)

    def test_local_policy_is_required_and_validated(self):
        env = self.env.copy()
        env.pop("PUBLICATION_POLICY_FILE")
        env["HOME"] = str(self.base / "without-policy")
        Path(env["HOME"]).mkdir()
        missing = self.invoke(env=env)
        self.assertNotEqual(missing.returncode, 0)
        self.assertNotIn(str(self.home), missing.stderr)

        self.policy.write_text("[\"(\"]\n", encoding="utf-8")
        invalid = self.invoke()
        self.assertNotEqual(invalid.returncode, 0)
        self.assertNotIn("(", invalid.stderr)

    def test_policy_match_is_rejected_without_echoing_the_match(self):
        marker = "review-only-marker-431"
        self.policy.write_text(json.dumps(["review-only-marker-[0-9]+"]), encoding="utf-8")
        self.stage("notes.txt", marker)

        result = self.invoke()

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(marker, result.stdout + result.stderr)

    def test_private_network_url_is_rejected_without_echoing_it(self):
        marker = "10.2.3.4"
        self.stage("config.yml", f"server: https://{marker}/api\n")

        result = self.invoke()

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(marker, result.stdout + result.stderr)

    def test_localhost_url_is_rejected_without_echoing_it(self):
        self.stage("config.yml", "server: http://" + "localhost/api\n")

        result = self.invoke()

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("localhost", result.stdout + result.stderr)

    def test_private_state_and_work_paths_are_denied_at_the_staged_boundary(self):
        for number, path in enumerate((
            "omp/.omp/sessions/session.json",
            "omp/.omp/agent/rules/work-secrets.md",
            "omp/.omp/agent/extensions/private-extension.ts",
            "ssh/.ssh/id_ed25519",
            "ssh/.ssh/config",
            "claude/.claude/settings.json",
            "gnupg/.gnupg/private-keys-v1.d/key",
            "pi/.pi/agent/sessions/session.json",
            "work/profile.zsh",
            "vscode/private-settings.json",
            "settings.local.json",
            ".config/dotfiles/publication-policy.json",
            "local.zsh",
            "config/hosts.yml",
        )):
            with self.subTest(path=path):
                repo = self.base / f"repo-{number}"
                repo.mkdir()
                git(repo, "init", "--quiet")
                self.stage(path, "fixture: local only\n", repo)
                result = self.invoke(repo=repo)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(path, result.stdout + result.stderr)

    def test_exact_portable_projection_path_is_allowed(self):
        for path in (
            "omp/.config/omp/portable.yml",
            "omp/.omp/backup-config.sh",
            "omp/.omp/agent/extensions/iterm-fork.ts",
            "omp/.omp/agent/extensions/background-awake.ts",
            "omp/.omp/agent/rules/no-incidental-architecture-doc-updates.md",
            "ssh/.ssh/personal.conf",
            "omp/.omp/agent/RULES.md",
            "claude/.claude/CLAUDE.md",
            "claude/.claude/cleanup.sh",
            "gnupg/.gnupg/common.conf",
            "gnupg/.gnupg/gpg-agent.conf",
            "iterm2/.config/iterm2/portable.plist",
            "nvm/.nvm/alias/default",
            "rbenv/.rbenv/version",
            "pi/.pi/agent/prompts/sophie.md",
            "ponytail/.config/ponytail/config.json",
            "vscode/code/keybindings.json",
            "vscode/cursor/keybindings.json",
            "omp/.omp/plugins/package.json",
            "omp/.omp/plugins/bun.lock",
        ):
            self.stage(path, "fixture: portable\n")

        result = self.invoke()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Disclosure check passed", result.stdout)

    def test_removed_work_path_is_still_denied_from_reachable_history(self):
        self.stage("work/draft.txt", "notes\n")
        git(self.repo, "commit", "--quiet", "-m", "fixture")
        (self.repo / "work/draft.txt").unlink()
        git(self.repo, "add", "-u")
        git(self.repo, "commit", "--quiet", "-m", "remove fixture")

        result = self.invoke(scope="history")

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("draft.txt", result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("gitleaks"), "Gitleaks is installed by the dependency stage")
    def test_gitleaks_scans_staged_index_and_withholds_diagnostics(self):
        marker = "AK" + "IA" + "Q7R4T6Y3U5I2OZXC"
        self.stage("candidate.txt", marker)

        result = self.invoke(only="secrets")

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(marker, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("gitleaks"), "Gitleaks is installed by the dependency stage")
    def test_gitleaks_scans_reachable_history_after_file_removal(self):
        marker = "AK" + "IA" + "Q7R4T6Y3U5I2OZXC"
        self.stage("candidate.txt", marker)
        git(self.repo, "commit", "--quiet", "-m", "fixture")
        (self.repo / "candidate.txt").unlink()
        git(self.repo, "add", "-u")
        git(self.repo, "commit", "--quiet", "-m", "remove fixture")

        result = self.invoke(scope="history", only="secrets")

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(marker, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
