import json
import os
import plistlib
import shutil
import subprocess
from pathlib import Path
import stat
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SYNC = ROOT / "shell/bin/agent-config"


class PreferenceSyncTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.dotfiles = self.base / "dotfiles"
        self.env = os.environ.copy()
        self.env.update(HOME=str(self.home), DOTFILES_DIR=str(self.dotfiles))

    def invoke(self, target, action, extra_env=None):
        environment = self.env.copy()
        if extra_env:
            environment.update(extra_env)
        return subprocess.run(
            [sys.executable, str(SYNC), target, action], cwd=self.base,
            env=environment, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def backups(self, filename):
        directory = self.home / ".cache/agent-config"
        return list(directory.glob(f"{filename}.bak-before-agent-config.*")) if directory.exists() else []

    def install_fake_omp(self, fail_key=None, concurrent_edit=False):
        yq = shutil.which("yq")
        self.assertIsNotNone(yq)
        binary_dir = self.base / "bin"
        binary_dir.mkdir(exist_ok=True)
        executable = binary_dir / "omp"
        executable.write_text("""#!/usr/bin/env python3
import json
import os
import subprocess
import sys
from pathlib import Path

if sys.argv[1:2] != ["config"] or len(sys.argv) not in (4, 5):
    sys.exit(2)
action, key = sys.argv[2:4]
config = Path(os.environ["PI_CODING_AGENT_DIR"]) / "config.yml"
if action == "set" and len(sys.argv) == 5:
    if key == os.environ.get("AGENT_CONFIG_TEST_FAIL_KEY"):
        if os.environ.get("AGENT_CONFIG_TEST_CONCURRENT_EDIT"):
            subprocess.run(
                [os.environ["AGENT_CONFIG_TEST_YQ"], "-i", ".externalEdit = true", str(config)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            subprocess.run(
                [os.environ["AGENT_CONFIG_TEST_YQ"], "-i", ".theme.dark = " + json.dumps("concurrent-choice"), str(config)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        sys.exit(1)
    raw = sys.argv[4]
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        value = raw
    expression = "." + key + " = " + json.dumps(value, ensure_ascii=False)
elif action == "reset" and len(sys.argv) == 4:
    expression = "del(." + key + ")"
else:
    sys.exit(2)
result = subprocess.run(
    [os.environ["AGENT_CONFIG_TEST_YQ"], "-i", expression, str(config)],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
sys.exit(result.returncode)
""", encoding="utf-8")
        executable.chmod(0o755)
        self.env["AGENT_CONFIG_TEST_YQ"] = yq
        if fail_key:
            self.env["AGENT_CONFIG_TEST_FAIL_KEY"] = fail_key
        if concurrent_edit:
            self.env["AGENT_CONFIG_TEST_CONCURRENT_EDIT"] = "true"
        self.env["PATH"] = str(binary_dir) + os.pathsep + self.env["PATH"]

    def install_fake_iterm2(self, domain, running=False, fail_import=False):
        binary_dir = self.base / "iterm-bin"
        binary_dir.mkdir(exist_ok=True)
        defaults = binary_dir / "defaults"
        defaults.write_text("""#!/usr/bin/env python3
import os
import plistlib
import sys
from pathlib import Path

arguments = sys.argv[1:]
log = Path(os.environ["AGENT_CONFIG_TEST_ITERM_COMMAND_LOG"])
with log.open("a", encoding="utf-8") as output:
    output.write(" ".join(arguments) + "\\n")
domain = Path(os.environ["AGENT_CONFIG_TEST_ITERM_DOMAIN"])
if arguments == ["export", "com.googlecode.iterm2", "-"]:
    sys.stdout.buffer.write(domain.read_bytes())
elif arguments == ["import", "com.googlecode.iterm2", "-"]:
    payload = sys.stdin.buffer.read()
    if type(plistlib.loads(payload)) is not dict:
        sys.exit(1)
    if os.environ.get("AGENT_CONFIG_TEST_ITERM_IMPORT_FAIL") == "1":
        sys.exit(1)
    domain.write_bytes(payload)
else:
    sys.exit(2)
""", encoding="utf-8")
        defaults.chmod(0o755)
        pgrep = binary_dir / "pgrep"
        pgrep.write_text("""#!/usr/bin/env python3
import os
import sys

if sys.argv[1:] != ["-x", "iTerm2"]:
    sys.exit(2)
sys.exit(0 if os.environ.get("AGENT_CONFIG_TEST_ITERM_RUNNING") == "1" else 1)
""", encoding="utf-8")
        pgrep.chmod(0o755)
        self.env.update({
            "AGENT_CONFIG_TEST_ITERM_DOMAIN": str(domain),
            "AGENT_CONFIG_TEST_ITERM_COMMAND_LOG": str(self.base / "iterm-commands"),
            "AGENT_CONFIG_TEST_ITERM_IMPORT_FAIL": "1" if fail_import else "0",
            "PATH": str(binary_dir) + os.pathsep + self.env["PATH"],
        })


    def install_yq_race(self, target, contents, trigger):
        real_yq = shutil.which("yq")
        self.assertIsNotNone(real_yq)
        binary_dir = self.base / "race-bin"
        binary_dir.mkdir(exist_ok=True)
        counter = self.base / "yq-count"
        wrapper = binary_dir / "yq"
        wrapper.write_text("""#!/usr/bin/env python3
import os
import subprocess
import sys
from pathlib import Path

arguments = sys.argv[1:]
payload = sys.stdin.buffer.read()
result = subprocess.run(
    [os.environ["AGENT_CONFIG_REAL_YQ"], *arguments],
    input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
)
if arguments[:2] == ["-o=json", "."]:
    counter = Path(os.environ["AGENT_CONFIG_RACE_COUNT"])
    count = int(counter.read_text()) + 1 if counter.exists() else 1
    counter.write_text(str(count))
    if count == int(os.environ["AGENT_CONFIG_RACE_TRIGGER"]):
        Path(os.environ["AGENT_CONFIG_RACE_TARGET"]).write_text(
            os.environ["AGENT_CONFIG_RACE_CONTENT"], encoding="utf-8",
        )
sys.stdout.buffer.write(result.stdout)
sys.stderr.buffer.write(result.stderr)
sys.exit(result.returncode)
""", encoding="utf-8")
        wrapper.chmod(0o755)
        self.env.update({
            "AGENT_CONFIG_REAL_YQ": real_yq,
            "AGENT_CONFIG_RACE_TARGET": str(target),
            "AGENT_CONFIG_RACE_CONTENT": contents,
            "AGENT_CONFIG_RACE_TRIGGER": str(trigger),
            "AGENT_CONFIG_RACE_COUNT": str(counter),
            "PATH": str(binary_dir) + os.pathsep + self.env["PATH"],
        })

    def startup_env(self, script, **variables):
        directory = self.base / "python-startup"
        directory.mkdir(exist_ok=True)
        (directory / "sitecustomize.py").write_text(script, encoding="utf-8")
        environment = {"PYTHONPATH": str(directory)}
        environment.update({key: str(value) for key, value in variables.items()})
        return environment

    def renamex_interceptor(self, target, action, contents="", rollback_contents=""):
        script = """import ctypes
import errno
import os
from pathlib import Path

real_cdll = ctypes.CDLL
target = Path(os.environ["AGENT_CONFIG_RENAMEX_TARGET"]).resolve()
action = os.environ["AGENT_CONFIG_RENAMEX_ACTION"]
contents = os.environ["AGENT_CONFIG_RENAMEX_CONTENT"]
rollback_contents = os.environ["AGENT_CONFIG_RENAMEX_ROLLBACK_CONTENT"]
calls = 0

class LibraryProxy:
    def __init__(self, library):
        self.library = library

    def __getattr__(self, name):
        if name not in ("renamex_np", "renameat2"):
            return getattr(self.library, name)
        function = getattr(self.library, name)
        if name == "renamex_np":
            destination_index = 1
            function.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        else:
            destination_index = 3
            function.argtypes = (
                ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                ctypes.c_char_p, ctypes.c_uint,
            )
        function.restype = ctypes.c_int
        def intercepted(*arguments):
            global calls
            if Path(os.fsdecode(arguments[destination_index])).resolve() == target:
                if action == "race" and calls == 0:
                    target.write_text(contents, encoding="utf-8")
                elif action == "race" and calls == 1 and rollback_contents:
                    target.write_text(rollback_contents, encoding="utf-8")
                elif action == "fail":
                    ctypes.set_errno(errno.EIO)
                    return -1
                calls += 1
            return function(*arguments)
        intercepted.argtypes = None
        intercepted.restype = ctypes.c_int
        return intercepted

ctypes.CDLL = lambda *args, **kwargs: LibraryProxy(real_cdll(*args, **kwargs))
"""
        return self.startup_env(script, AGENT_CONFIG_RENAMEX_TARGET=target,
                                AGENT_CONFIG_RENAMEX_ACTION=action,
                                AGENT_CONFIG_RENAMEX_CONTENT=contents,
                                AGENT_CONFIG_RENAMEX_ROLLBACK_CONTENT=rollback_contents)


    def test_editor_push_merges_selected_values_and_keeps_other_settings(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        tracked.write_text(json.dumps({
            "editor.fontSize": 13,
            "workbench.colorTheme": "GitHub Dark High Contrast",
            "files.autoSave": "afterDelay",
            "files.trimTrailingWhitespace": True,
            "editor.wordWrap": "bounded",
            "[python]": {"editor.defaultFormatter": "ms-python.black-formatter"},
        }), encoding="utf-8")
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        live.write_text(
            '{\n  // preserved setting, not owned by this projection\n'
            '  "window.zoomLevel": 2,\n'
            '  "editor.fontSize": 11,\n'
            '  "files.autoSave": "off",\n'
            '  "[python]": {"editor.defaultFormatter": "ms-python.black-formatter", '
            '"python.analysis.typeCheckingMode": "basic"},\n'
            '  "custom.url": "https://example.invalid/a,}",\n'
            '}\n', encoding="utf-8",
        )
        original = live.read_bytes()

        result = self.invoke("vscode", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stat.S_IMODE(live.stat().st_mode), 0o600)
        merged = json.loads(live.read_text(encoding="utf-8"))
        self.assertEqual(merged["editor.fontSize"], 13)
        self.assertEqual(merged["files.autoSave"], "afterDelay")
        self.assertTrue(merged["files.trimTrailingWhitespace"])
        self.assertEqual(merged["editor.wordWrap"], "bounded")
        self.assertEqual(merged["[python]"]["editor.defaultFormatter"], "ms-python.black-formatter")
        self.assertEqual(merged["[python]"]["python.analysis.typeCheckingMode"], "basic")
        self.assertEqual(merged["window.zoomLevel"], 2)
        self.assertEqual(merged["custom.url"], "https://example.invalid/a,}")
        backups = self.backups("settings.json")
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertEqual(stat.S_IMODE(backups[0].stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(backups[0].parent.stat().st_mode), 0o700)
        self.assertEqual(list(live.parent.glob("settings.json.bak-before-agent-config.*")), [])


    def test_editor_pull_captures_generic_preferences_and_omits_private_keys(self):
        cases = (
            ("vscode", "Code", {
                "C_Cpp.default.cppStandard": "c++17",
                "C_Cpp.default.includePath": ["${workspaceFolder}/include"],
                "C_Cpp.vcFormat.space.pointerReferenceAlignment": "right",
                "[yaml]": {"editor.quickSuggestions": {"comments": False, "other": True, "strings": True}},
                "files.associations": {"*.c": "c", "*.testdoc": "privateLanguage"},
                "files.exclude": {"**/*.o": True},
                "cSpell.allowCompoundWords": True,
                "cSpell.language": "en-GB",
                "chat.disableAIFeatures": True,
                "github.copilot.enable": {"*": True, "python": False},
                "git.autofetch": True,
                "cSpell.userWords": ["privateWord"],
                "metals.javaHome": "/private/java/home",
                "http.proxy": "https://proxy.example.invalid",
                "redhat.telemetry.enabled": True,
                "security.workspace.trust.untrustedFiles": "open",
                "claudeCode.environmentVariables": [{"name": "FAKE_TEST_VALUE", "value": "placeholder"}],
                "terminal.external.osxExec": "/private/app/path",
            }, {
                "C_Cpp.default.cppStandard": "c++17",
                "C_Cpp.vcFormat.space.pointerReferenceAlignment": "right",
                "[yaml]": {"editor.quickSuggestions": {"comments": False, "other": True, "strings": True}},
                "files.associations": {"*.c": "c"},
                "files.exclude": {"**/*.o": True},
                "redhat.telemetry.enabled": True,
                "cSpell.allowCompoundWords": True,
                "cSpell.language": "en-GB",
                "chat.disableAIFeatures": True,
                "github.copilot.enable": {"*": True, "python": False},
                "git.autofetch": True,
                "security.workspace.trust.untrustedFiles": "open",
            }),
            ("cursor", "Cursor", {
                "[go]": {"editor.codeActionsOnSave": {"source.organizeImports": "explicit"}},
                "cursor.composer.shouldChimeAfterChatFinishes": True,
                "cursorpyright.nodeMaxOldSpaceSize": 8192,
                "github.branchProtection": False,
                "git.detectWorktrees": False,
                "github.copilot.enable": {"*": False, "go": True},
                "security.promptForLocalFileProtocolHandling": False,
                "git.openRepositoryInParentFolders": "always",
                "python.createEnvironment.trigger": "off",
                "files.associations": {"*.c": "c", "*.testdoc": "privateLanguage"},
                "cSpell.userWords": ["privateWord"],
                "metals.javaHome": "/private/java/home",
                "githubPullRequests.pullBranch": "current",
                "claudeCode.environmentVariables": [{"name": "FAKE_TEST_VALUE", "value": "placeholder"}],
            }, {
                "[go]": {"editor.codeActionsOnSave": {"source.organizeImports": "explicit"}},
                "cursor.composer.shouldChimeAfterChatFinishes": True,
                "cursorpyright.nodeMaxOldSpaceSize": 8192,
                "github.branchProtection": False,
                "git.detectWorktrees": False,
                "python.createEnvironment.trigger": "off",
                "github.copilot.enable": {"*": False, "go": True},
                "security.promptForLocalFileProtocolHandling": False,
                "files.associations": {"*.c": "c"},
            }),
        )
        for target, app, live_values, expected in cases:
            with self.subTest(target=target):
                source_app = "code" if target == "vscode" else "cursor"
                tracked = self.dotfiles / "vscode" / source_app / "settings.json"
                tracked.parent.mkdir(parents=True)
                live = self.home / "Library/Application Support" / app / "User/settings.json"
                live.parent.mkdir(parents=True)
                live.write_text(json.dumps(live_values), encoding="utf-8")

                result = self.invoke(target, "pull")

                self.assertEqual(result.returncode, 0, result.stderr)
                projection = json.loads(tracked.read_text(encoding="utf-8"))
                for key, value in expected.items():
                    self.assertEqual(projection[key], value)
                for private_key in (
                    "C_Cpp.default.includePath", "cSpell.userWords", "metals.javaHome", "http.proxy",
                    "terminal.external.osxExec", "claudeCode.environmentVariables",
                    "githubPullRequests.pullBranch", "git.openRepositoryInParentFolders",
                ):
                    self.assertNotIn(private_key, projection)
                self.assertNotIn("*.testdoc", projection.get("files.associations", {}))

    def test_invalid_or_unreviewed_editor_preferences_do_not_write(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        original = '{"editor.fontSize": 10, "window.zoomLevel": 3}\n'
        live.write_text(original, encoding="utf-8")

        for preferences in (
            {"editor.fontSize": True},
            {"unreviewed.preference": 4},
        ):
            with self.subTest(preferences=preferences):
                tracked.write_text(json.dumps(preferences), encoding="utf-8")
                result = self.invoke("vscode", "push")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(live.read_text(encoding="utf-8"), original)
                self.assertEqual(self.backups("settings.json"), [])

    def test_invalid_jsonc_comments_cannot_join_tokens_and_write_settings(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        tracked.write_text('{"editor.fontSize": 14}\n', encoding="utf-8")
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        original = '{"window.zoomLevel": 1/* comment */2}\n'
        live.write_text(original, encoding="utf-8")

        result = self.invoke("vscode", "push")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(live.read_text(encoding="utf-8"), original)
        self.assertEqual(self.backups("settings.json"), [])

    def test_editor_push_rejects_concurrent_edit_between_read_and_commit(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        tracked.write_text('{"editor.fontSize": 13}\n', encoding="utf-8")
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        original = '{"editor.fontSize": 11, "window.zoomLevel": 2}\n'
        concurrent = '{"editor.fontSize": 11, "window.zoomLevel": 3}\n'
        late_concurrent = '{"editor.fontSize": 11, "window.zoomLevel": 4}\n'

        for late in ("", late_concurrent):
            with self.subTest(rollback_race=bool(late)):
                live.write_text(original, encoding="utf-8")
                result = self.invoke(
                    "vscode", "push", self.renamex_interceptor(live, "race", concurrent, late),
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(live.read_text(encoding="utf-8"), concurrent)
                backups = self.backups("settings.json")
                if late:
                    self.assertIn(late.encode("utf-8"), [backup.read_bytes() for backup in backups])
                else:
                    self.assertEqual(backups, [])

    def test_failed_editor_commit_retains_private_recovery_snapshot(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        tracked.write_text('{"editor.fontSize": 13}\n', encoding="utf-8")
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        original = b'{"editor.fontSize": 11}\n'
        live.write_bytes(original)

        result = self.invoke("vscode", "push", self.renamex_interceptor(live, "fail"))

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(live.read_bytes(), original)
        backups = self.backups("settings.json")
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertEqual(stat.S_IMODE(backups[0].stat().st_mode), 0o600)

    def test_editor_push_preserves_external_live_symlink(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        tracked.write_text('{"editor.fontSize": 13}\n', encoding="utf-8")
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        target = self.base / "external/settings.json"
        target.parent.mkdir()
        target.write_text('{"editor.fontSize": 11, "window.zoomLevel": 2}\n', encoding="utf-8")
        live.symlink_to(target)

        result = self.invoke("vscode", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(live.is_symlink())
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["editor.fontSize"], 13)

    def test_editor_push_refuses_live_symlink_into_portable_repository(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        original = '{"editor.fontSize": 13}\n'
        tracked.write_text(original, encoding="utf-8")
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        live.symlink_to(tracked)

        result = self.invoke("vscode", "push")

        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(live.is_symlink())
        self.assertEqual(tracked.read_text(encoding="utf-8"), original)
        self.assertEqual(self.backups("settings.json"), [])

    def test_backups_are_refused_under_any_git_worktree_ancestor(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        tracked.write_text('{"editor.fontSize": 13}\n', encoding="utf-8")
        worktree = self.base / "nested-worktree"
        worktree.mkdir()
        (worktree / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
        home = worktree / "home"
        home.mkdir()
        live = home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        original = '{"editor.fontSize": 11}\n'
        live.write_text(original, encoding="utf-8")

        result = self.invoke("vscode", "push", {"HOME": str(home)})

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(live.read_text(encoding="utf-8"), original)
        self.assertFalse((home / ".cache/agent-config").exists())


    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_push_preserves_addressable_external_config_symlink(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("theme:\n  dark: dark-github\n", encoding="utf-8")
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        target = self.base / "external/config.yml"
        target.parent.mkdir()
        original = "theme:\n  dark: dark-catppuccin\n"
        target.write_text(original, encoding="utf-8")
        live.symlink_to(target)
        self.install_fake_omp()

        result = self.invoke("omp", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(live.is_symlink())
        merged = json.loads(subprocess.run(
            [shutil.which("yq"), "-o=json", ".", str(target)], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ).stdout)
        self.assertEqual(merged["theme"]["dark"], "dark-github")
        self.assertIn(original.encode("utf-8"), [backup.read_bytes() for backup in self.backups("config.yml")])

    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_push_refuses_unaddressable_external_config_symlink(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("theme:\n  dark: dark-github\n", encoding="utf-8")
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        target = self.base / "external/preferences.yml"
        target.parent.mkdir()
        original = "theme:\n  dark: dark-catppuccin\n"
        target.write_text(original, encoding="utf-8")
        live.symlink_to(target)
        self.install_fake_omp()

        result = self.invoke("omp", "push")

        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(live.is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), original)
        self.assertEqual(self.backups("config.yml"), [])

    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_partial_failure_rolls_back_only_unchanged_owned_keys(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text(
            "theme:\n  dark: dark-github\n  light: light\nhideThinkingBlock: true\n"
            "speech:\n  enabled: false\n",
            encoding="utf-8",
        )
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        original = (
            "theme:\n  dark: dark-catppuccin\n  light: light-catppuccin\n"
            "  customAccent: berry\nspeech:\n  enabled: true\n"
        )
        live.write_text(original, encoding="utf-8")
        self.install_fake_omp(fail_key="speech.enabled", concurrent_edit=True)

        result = self.invoke("omp", "push")

        self.assertNotEqual(result.returncode, 0)
        merged = json.loads(subprocess.run(
            [shutil.which("yq"), "-o=json", ".", str(live)], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ).stdout)
        self.assertEqual(merged["theme"]["dark"], "concurrent-choice")
        self.assertEqual(merged["theme"]["light"], "light-catppuccin")
        self.assertNotIn("hideThinkingBlock", merged)
        self.assertEqual(merged["theme"]["customAccent"], "berry")
        self.assertTrue(merged["speech"]["enabled"])
        self.assertTrue(merged["externalEdit"])
        self.assertEqual(stat.S_IMODE(live.stat().st_mode), 0o600)
        backups = self.backups("config.yml")
        self.assertTrue(any(backup.read_text(encoding="utf-8") == original for backup in backups))
        self.assertTrue(all(stat.S_IMODE(backup.stat().st_mode) == 0o600 for backup in backups))

    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_pull_rejects_concurrent_portable_edit_at_commit(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("previous: value\n", encoding="utf-8")
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        live.write_text("theme:\n  dark: dark-github\n", encoding="utf-8")
        concurrent = "concurrent: true\n"

        result = self.invoke("omp", "pull", self.renamex_interceptor(tracked, "race", concurrent))

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(tracked.read_text(encoding="utf-8"), concurrent)
        self.assertEqual(self.backups("portable.yml"), [])

    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_push_rejects_concurrent_change_to_tracked_key(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("theme:\n  dark: dark-github\n", encoding="utf-8")
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        live.write_text("theme:\n  dark: dark-catppuccin\n", encoding="utf-8")
        concurrent = "theme:\n  dark: concurrent-choice\n"
        self.install_fake_omp()
        self.install_yq_race(live, concurrent, trigger=2)

        result = self.invoke("omp", "push")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(live.read_text(encoding="utf-8"), concurrent)
        self.assertEqual(self.backups("config.yml"), [])


    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_push_rejects_concurrent_portable_source_edit(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("theme:\n  dark: dark-github\n", encoding="utf-8")
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        original_live = "theme:\n  dark: dark-catppuccin\n"
        live.write_text(original_live, encoding="utf-8")
        concurrent = "theme:\n  dark: dark-github\nspeech:\n  enabled: false\n"
        self.install_fake_omp()
        self.install_yq_race(tracked, concurrent, trigger=1)

        result = self.invoke("omp", "push")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(tracked.read_text(encoding="utf-8"), concurrent)
        self.assertEqual(live.read_text(encoding="utf-8"), original_live)
        self.assertEqual(self.backups("config.yml"), [])

    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_push_preserves_unrelated_live_edit_before_per_key_save(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("theme:\n  dark: dark-github\n", encoding="utf-8")
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        original = "theme:\n  dark: dark-catppuccin\nproviders:\n  local:\n    endpoint: original\n"
        live.write_text(original, encoding="utf-8")
        concurrent = original + "externalEdit: preserved\n"
        self.install_fake_omp()
        self.install_yq_race(live, concurrent, trigger=2)

        result = self.invoke("omp", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stat.S_IMODE(live.stat().st_mode), 0o600)
        merged = json.loads(subprocess.run(
            [shutil.which("yq"), "-o=json", ".", str(live)], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ).stdout)
        self.assertEqual(merged["theme"]["dark"], "dark-github")
        self.assertEqual(merged["providers"]["local"]["endpoint"], "original")
        self.assertEqual(merged["externalEdit"], "preserved")
        backups = self.backups("config.yml")
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), concurrent.encode("utf-8"))


    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_pull_exports_only_typed_personal_preferences(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("previous: value\n", encoding="utf-8")
        previous = tracked.read_bytes()
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        live.write_text(
            "symbolPreset: unicode\n"
            "theme:\n  dark: dark-github\n  light: light\n"
            "defaultThinkingLevel: auto\n"
            "hideThinkingBlock: true\n"
            "memory:\n  backend: mnemopi\n"
            "mnemopi:\n  scoping: per-project-tagged\n  enhancedRecall: true\n  polyphonicRecall: true\n"
            "magicKeywords:\n  enabled: true\n"
            "display:\n  showTurnTime: false\n"
            "spelling:\n  autocomplete: off\n"
            "edit:\n  autoRepair:\n    enabled: true\n  blackbox:\n    enabled: true\n"
            "lsp:\n  formatOnWrite: true\n"
            "worktree:\n  base: ~/grafts\n"
            "commands:\n  enableClaudeUser: false\n  enableClaudeProject: false\n"
            "startup:\n  setupWizard: false\n  checkUpdate: false\n"
            "browser:\n  headless: true\n"
            "advisor:\n  enabled: true\n"
            "error:\n  notify: 'on'\n"
            "terminal:\n  showProgress: true\n"
            "skills:\n  enableClaudeUser: true\n  enableCodexUser: true\n"
            "stt:\n  enabled: true\n  language: ''\n"
            "speech:\n  enabled: false\n"
            "python:\n  interpreter: /opt/homebrew/bin/python3\n"
            "setupVersion: 9\nconsent: true\n"
            "unownedProviderData:\n  endpoint: https://example.invalid\n",
            encoding="utf-8",
        )

        result = self.invoke("omp", "pull")

        self.assertEqual(result.returncode, 0, result.stderr)
        backups = self.backups("portable.yml")
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), previous)
        self.assertEqual(stat.S_IMODE(backups[0].stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(backups[0].parent.stat().st_mode), 0o700)
        self.assertEqual(list(tracked.parent.glob("portable.yml.bak-before-agent-config.*")), [])
        exported = json.loads(subprocess.run(
            ["yq", "-o=json", ".", str(tracked)], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ).stdout)
        self.assertEqual(exported["symbolPreset"], "unicode")
        self.assertEqual(exported["theme"]["dark"], "dark-github")
        self.assertEqual(exported["memory"], {"backend": "mnemopi"})
        self.assertEqual(exported["mnemopi"], {
            "scoping": "per-project-tagged", "enhancedRecall": True, "polyphonicRecall": True,
        })
        self.assertEqual(exported["magicKeywords"], {"enabled": True})
        self.assertEqual(exported["display"], {"showTurnTime": False})
        self.assertEqual(exported["spelling"], {"autocomplete": "off"})
        self.assertEqual(exported["worktree"], {"base": "~/grafts"})
        self.assertEqual(exported["stt"], {"enabled": True, "language": ""})
        self.assertEqual(exported["speech"], {"enabled": False})
        self.assertEqual(exported["python"], {"interpreter": "/opt/homebrew/bin/python3"})
        self.assertNotIn("setupVersion", exported)
        self.assertNotIn("consent", exported)
        self.assertNotIn("unownedProviderData", exported)


    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_push_merges_allowlisted_values_and_preserves_other_live_fields(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text(
            "theme:\n  dark: dark-github\n"
            "speech:\n  enabled: false\n"
            "statusLine:\n  leftSegments:\n    - pi\n    - model\n",
            encoding="utf-8",
        )
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        live.write_text(
            "theme:\n  dark: dark-catppuccin\n  customAccent: berry\n"
            "speech:\n  enabled: true\n  language: en\n"
            "statusLine:\n  leftSegments:\n    - path\n"
            "providers:\n  local:\n    endpoint: https://example.invalid\n",
            encoding="utf-8",
        )
        original = live.read_bytes()

        self.install_fake_omp()
        result = self.invoke("omp", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(live.is_file())
        self.assertEqual(stat.S_IMODE(live.stat().st_mode), 0o600)
        merged = json.loads(subprocess.run(
            ["yq", "-o=json", ".", str(live)], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ).stdout)
        self.assertEqual(merged["theme"]["dark"], "dark-github")
        self.assertEqual(merged["theme"]["customAccent"], "berry")
        self.assertFalse(merged["speech"]["enabled"])
        self.assertEqual(merged["speech"]["language"], "en")
        self.assertEqual(merged["providers"]["local"]["endpoint"], "https://example.invalid")
        self.assertEqual(merged["statusLine"]["leftSegments"], ["pi", "model"])
        backups = self.backups("config.yml")
        self.assertTrue(backups)
        self.assertIn(original, [backup.read_bytes() for backup in backups])
        self.assertTrue(all(stat.S_IMODE(backup.stat().st_mode) == 0o600 for backup in backups))
        self.assertTrue(all(backup.parent == self.home / ".cache/agent-config" for backup in backups))
        self.assertEqual(list(live.parent.glob("config.yml.bak-before-agent-config.*")), [])

    def test_keybinding_push_preserves_unowned_entries(self):
        tracked = self.dotfiles / "vscode/code/keybindings.json"
        tracked.parent.mkdir(parents=True)
        tracked.write_text(json.dumps([
            {"key": "shift+cmd+r", "command": "-rerunSearchEditorSearch", "when": "inSearchEditor"},
            {"key": "f5", "command": "-workbench.action.debug.start", "when": "debuggersAvailable && debugState == 'inactive'"},
        ]), encoding="utf-8")
        live = self.home / "Library/Application Support/Code/User/keybindings.json"
        live.parent.mkdir(parents=True)
        unrelated = {"key": "cmd+shift+k", "command": "workbench.action.files.save", "when": "textInputFocus"}
        original = json.dumps([
            {"key": "shift+cmd+r", "command": "-rerunSearchEditorSearch", "when": "inSearchEditor"},
            unrelated,
        ])
        live.write_text(original, encoding="utf-8")

        result = self.invoke("vscode-keybindings", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        merged = json.loads(live.read_text(encoding="utf-8"))
        self.assertIn(unrelated, merged)
        self.assertIn({
            "key": "f5", "command": "-workbench.action.debug.start",
            "when": "debuggersAvailable && debugState == 'inactive'",
        }, merged)
        self.assertIn(original.encode("utf-8"), [backup.read_bytes() for backup in self.backups("keybindings.json")])

    def test_iterm_plist_projection_preserves_profile_identity_and_uses_native_defaults(self):
        tracked = self.dotfiles / "iterm2/.config/iterm2/portable.plist"
        tracked.parent.mkdir(parents=True)
        live = self.home / "Library/Preferences/com.googlecode.iterm2.plist"
        live.parent.mkdir(parents=True)
        domain = self.base / "native-iterm-domain.plist"
        default_profile = {
            "Guid": "default-guid", "Name": "Default", "Normal Font": "Menlo-Regular 13",
            "Non Ascii Font": "Monaco 12", "Use Bold Font": True, "Use Italic Font": True,
            "Use Non-ASCII Font": False, "Columns": 120, "Rows": 40,
            "Unlimited Scrollback": False, "Scrollback Lines": 100000,
            "Scrollback in Alternate Screen": False, "Ambiguous Double Width": False,
            "Transparency": 0.0, "Option Key Sends": 0,
            "Background Color": {
                "Color Space": "sRGB", "Red Component": 1.0, "Green Component": 1.0,
                "Blue Component": 1.0, "Alpha Component": 1.0,
            },
            "Foreground Color": {
                "Color Space": "P3", "Red Component": 0.0, "Green Component": 0.0,
                "Blue Component": 0.0, "Alpha Component": 1.0,
            },
            "Command": "loginShell", "Unowned Profile Setting": "preserve",
        }
        other_profile = {"Guid": "other-guid", "Name": "Alternate", "Normal Font": "Other 12"}
        original_document = {
            "Default Bookmark Guid": "default-guid", "New Bookmarks": [default_profile, other_profile],
            "SUEnableAutomaticChecks": True, "HideMenuBarInFullscreen": True,
            "ShowFullScreenTabBar": True, "UnownedRuntime": {"setting": "preserve"},
        }
        domain.write_bytes(plistlib.dumps(original_document, fmt=plistlib.FMT_BINARY))
        live.write_bytes(plistlib.dumps({"diskOnly": "stale"}, fmt=plistlib.FMT_BINARY))
        self.install_fake_iterm2(domain)
        stale_live = live.read_bytes()

        result = self.invoke("iterm2", "pull")

        self.assertEqual(result.returncode, 0, result.stderr)
        portable = plistlib.loads(tracked.read_bytes())
        self.assertEqual(portable["profile"]["Normal Font"], "Menlo-Regular 13")
        self.assertNotIn("Guid", portable["profile"])
        self.assertNotIn("Name", portable["profile"])
        portable["profile"]["Normal Font"] = "Menlo-Regular 14"
        portable["global"]["HideMenuBarInFullscreen"] = False
        tracked.write_bytes(plistlib.dumps(portable, fmt=plistlib.FMT_XML))
        original_domain = domain.read_bytes()

        result = self.invoke("iterm2", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        merged = plistlib.loads(domain.read_bytes())
        self.assertEqual(merged["Default Bookmark Guid"], "default-guid")
        self.assertFalse(merged["HideMenuBarInFullscreen"])
        self.assertEqual(merged["UnownedRuntime"], original_document["UnownedRuntime"])
        self.assertEqual(merged["New Bookmarks"][0]["Guid"], "default-guid")
        self.assertEqual(merged["New Bookmarks"][0]["Name"], "Default")
        self.assertEqual(merged["New Bookmarks"][0]["Normal Font"], "Menlo-Regular 14")
        self.assertEqual(merged["New Bookmarks"][0]["Command"], "loginShell")
        self.assertEqual(merged["New Bookmarks"][0]["Unowned Profile Setting"], "preserve")
        self.assertEqual(merged["New Bookmarks"][1], other_profile)
        self.assertEqual(live.read_bytes(), stale_live)
        commands = (self.base / "iterm-commands").read_text(encoding="utf-8").splitlines()
        self.assertIn("import com.googlecode.iterm2 -", commands)
        self.assertIn(original_domain, [backup.read_bytes() for backup in self.backups("com.googlecode.iterm2.plist")])

    def test_iterm_push_refuses_while_app_is_running(self):
        domain = self.base / "native-iterm-domain.plist"
        domain.write_bytes(plistlib.dumps({}, fmt=plistlib.FMT_BINARY))
        self.install_fake_iterm2(domain, running=True)

        result = self.invoke("iterm2", "push")

        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.base / "iterm-commands").exists())

    def test_iterm_import_failure_keeps_recovery_snapshot(self):
        tracked = self.dotfiles / "iterm2/.config/iterm2/portable.plist"
        tracked.parent.mkdir(parents=True)
        tracked.write_bytes(plistlib.dumps({"profile": {"Normal Font": "Menlo-Regular 14"}}))
        live = self.home / "Library/Preferences/com.googlecode.iterm2.plist"
        live.parent.mkdir(parents=True)
        domain = self.base / "native-iterm-domain.plist"
        original_document = {
            "Default Bookmark Guid": "default-guid",
            "New Bookmarks": [{"Guid": "default-guid", "Name": "Default", "Normal Font": "Menlo-Regular 13"}],
        }
        original = plistlib.dumps(original_document, fmt=plistlib.FMT_BINARY)
        domain.write_bytes(original)
        live.write_bytes(original)
        self.install_fake_iterm2(domain, fail_import=True)

        result = self.invoke("iterm2", "push")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(domain.read_bytes(), original)
        self.assertIn(original, [backup.read_bytes() for backup in self.backups("com.googlecode.iterm2.plist")])

if __name__ == "__main__":
    unittest.main()
