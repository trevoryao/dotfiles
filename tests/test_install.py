import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "install.sh"
PACKAGES = (
    "zsh", "git", "vim", "gh", "shell", "omp", "ssh", "claude", "pi",
    "ponytail", "nvm", "rbenv", "gnupg", "iterm2",
)
LATE_SHELL = ROOT / "zsh/.zsh/personal-late.zsh"


class InstallerTests(unittest.TestCase):
    def run_link(self, fail_package="", existing_root=True, existing_git=None):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        home = base / "home"
        home.mkdir()
        if existing_root:
            (home / ".zshrc").write_text(
                'source "$HOME/.zshrc.dotfiles"\n# preserve existing root\n', encoding="utf-8"
            )
        if existing_git is not None:
            (home / ".gitconfig").write_text(existing_git, encoding="utf-8")
        tools = base / "bin"
        tools.mkdir()
        log = base / "stow.log"
        stow = tools / "stow"
        stow.write_text(
            "#!/bin/sh\n"
            "printf '%s\\n' \"$*\" >> \"$STOW_LOG\"\n"
            "for arg do last=$arg; done\n"
            "[ \"$last\" != \"$FAIL_PACKAGE\" ]\n",
            encoding="utf-8",
        )
        stow.chmod(0o755)
        blocked = tools / "git"
        blocked.write_text("#!/bin/sh\nexit 97\n", encoding="utf-8")
        blocked.chmod(0o755)
        blocked = tools / "curl"
        blocked.write_text("#!/bin/sh\nexit 97\n", encoding="utf-8")
        blocked.chmod(0o755)
        environment = os.environ.copy()
        environment.update(
            HOME=str(home),
            PATH=str(tools) + os.pathsep + environment.get("PATH", ""),
            STOW_LOG=str(log),
            FAIL_PACKAGE=fail_package,
        )
        result = subprocess.run(
            ["/bin/bash", str(INSTALL), "link"], cwd=ROOT, env=environment,
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return result, log, home

    def test_link_is_offline_and_uses_non_adopting_individual_stow_links(self):
        result, log, home = self.run_link()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            (home / ".zshrc").read_text(encoding="utf-8"),
            'source "$HOME/.zshrc.dotfiles"\n# preserve existing root\n',
        )
        calls = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual([call.split()[-1] for call in calls], list(PACKAGES))
        self.assertTrue(all("--no-folding" in call for call in calls))
        self.assertTrue(all(f"--target={home}" in call for call in calls))
        self.assertTrue(all("--adopt" not in call for call in calls))

    def test_fresh_root_bootstrap_loads_shell_fragments_in_order(self):
        result, _, home = self.run_link(existing_root=False)

        self.assertEqual(result.returncode, 0, result.stderr)
        contents = (home / ".zshrc").read_text(encoding="utf-8")
        markers = (
            "export ZSH=",
            'source "$HOME/.zshrc.dotfiles"',
            'source "$ZSH/oh-my-zsh.sh"',
            'source "$HOME/.zsh/personal-late.zsh"',
            'source "$HOME/.config/shell/work.zsh"',
        )
        positions = [contents.index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))

    def test_git_writes_remain_local_and_personal_settings_still_resolve(self):
        result, _, home = self.run_link(existing_root=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        include = home / ".config/git/personal.inc"
        include.parent.mkdir(parents=True)
        original = (ROOT / "git/.config/git/personal.inc").read_bytes()
        include.write_bytes(original)
        environment = dict(os.environ, HOME=str(home))
        config = ["git", "config", "--file", str(home / ".gitconfig")]
        self.assertEqual(subprocess.check_output(config + ["--includes", "--get", "core.editor"], env=environment, text=True).strip(), "vim")
        subprocess.run(config + ["--add", "safe.directory", "/tmp/fixture"], env=environment, check=True)
        self.assertEqual(include.read_bytes(), original)
        self.assertFalse((home / ".gitconfig").is_symlink())
        existing = "[user]\n\tname = Local Fixture\n"
        result, _, home = self.run_link(existing_git=existing)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((home / ".gitconfig").read_text(), existing)

    @unittest.skipUnless(shutil.which("zsh"), "zsh is required")
    def test_late_fragment_preserves_managed_nvm_and_loads_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            nvm = home / ".nvm" / "nvm.sh"
            nvm.parent.mkdir()
            nvm.write_text("nvm() { print fallback; }\n", encoding="utf-8")
            environment = os.environ.copy()
            environment["HOME"] = str(home)
            check = (
                'source "$1"; '
                '[[ "$PNPM_HOME" == "$HOME/Library/pnpm" ]] || exit 9; '
                '[[ "$PATH" == *"$HOME/bin"* && "$PATH" == *"$PNPM_HOME"* ]] || exit 10; '
                'nvm'
            )

            for setup, expected in (("", "fallback"), ("nvm() { print managed; }; ", "managed")):
                result = subprocess.run(
                    ["zsh", "-c", setup + check, "_", str(LATE_SHELL)],
                    env=environment, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), expected)

    def test_link_returns_failure_when_any_package_conflicts(self):
        result, _, _ = self.run_link("vim")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Stow could not link vim", result.stderr)


if __name__ == "__main__":
    unittest.main()
