import json
import os
from pathlib import Path
import shutil
import subprocess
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

    def invoke(self, target, action):
        return subprocess.run(
            [sys.executable, str(SYNC), target, action], cwd=self.base,
            env=self.env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    def test_editor_push_merges_selected_values_and_keeps_other_settings(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        tracked.write_text(json.dumps({
            "editor.fontSize": 13,
            "workbench.colorTheme": "GitHub Dark High Contrast",
        }), encoding="utf-8")
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        live.write_text(
            '{\n  // preserved setting, not owned by this projection\n'
            '  "window.zoomLevel": 2,\n'
            '  "editor.fontSize": 11,\n'
            '  "custom.url": "https://example.invalid/a,}",\n'
            '}\n', encoding="utf-8",
        )

        result = self.invoke("vscode", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        merged = json.loads(live.read_text(encoding="utf-8"))
        self.assertEqual(merged["editor.fontSize"], 13)
        self.assertEqual(merged["window.zoomLevel"], 2)
        self.assertEqual(merged["custom.url"], "https://example.invalid/a,}")
        self.assertTrue(list(live.parent.glob("settings.json.bak-before-agent-config.*")))

    def test_invalid_or_unreviewed_editor_preferences_do_not_write(self):
        tracked = self.dotfiles / "vscode/code/settings.json"
        tracked.parent.mkdir(parents=True)
        live = self.home / "Library/Application Support/Code/User/settings.json"
        live.parent.mkdir(parents=True)
        original = '{"editor.fontSize": 10, "window.zoomLevel": 3}\n'
        live.write_text(original, encoding="utf-8")

        for preferences in (
            {"editor.fontSize": True},
            {"window.zoomLevel": 4},
        ):
            with self.subTest(preferences=preferences):
                tracked.write_text(json.dumps(preferences), encoding="utf-8")
                result = self.invoke("vscode", "push")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(live.read_text(encoding="utf-8"), original)
                self.assertEqual(list(live.parent.glob("settings.json.bak-before-agent-config.*")), [])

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
        self.assertEqual(list(live.parent.glob("settings.json.bak-before-agent-config.*")), [])

    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_pull_exports_only_typed_personal_preferences(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("previous: value\n", encoding="utf-8")
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        live.write_text(
            "symbolPreset: unicode\n"
            "theme:\n  dark: dark-github\n  light: light\n"
            "defaultThinkingLevel: auto\n"
            "hideThinkingBlock: true\n"
            "stt:\n  enabled: true\n  language: ''\n"
            "speech:\n  enabled: false\n"
            "unownedProviderData:\n  endpoint: https://example.invalid\n",
            encoding="utf-8",
        )

        result = self.invoke("omp", "pull")

        self.assertEqual(result.returncode, 0, result.stderr)
        exported = json.loads(subprocess.run(
            ["yq", "-o=json", ".", str(tracked)], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ).stdout)
        self.assertEqual(exported["symbolPreset"], "unicode")
        self.assertEqual(exported["theme"]["dark"], "dark-github")
        self.assertEqual(exported["stt"], {"enabled": True})
        self.assertEqual(exported["speech"], {"enabled": False})
        self.assertNotIn("unownedProviderData", exported)
        self.assertNotIn("language", exported["stt"])


    @unittest.skipUnless(shutil.which("yq"), "Mike Farah yq is installed by the dependency stage")
    def test_omp_push_merges_allowlisted_values_and_preserves_other_live_fields(self):
        tracked = self.dotfiles / "omp/.config/omp/portable.yml"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("theme:\n  dark: dark-github\nspeech:\n  enabled: false\n", encoding="utf-8")
        live = self.home / ".omp/agent/config.yml"
        live.parent.mkdir(parents=True)
        live.write_text(
            "theme:\n  dark: dark-catppuccin\n  customAccent: berry\n"
            "speech:\n  enabled: true\n  language: en\n"
            "providers:\n  local:\n    endpoint: https://example.invalid\n",
            encoding="utf-8",
        )

        result = self.invoke("omp", "push")

        self.assertEqual(result.returncode, 0, result.stderr)
        merged = json.loads(subprocess.run(
            ["yq", "-o=json", ".", str(live)], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ).stdout)
        self.assertEqual(merged["theme"]["dark"], "dark-github")
        self.assertEqual(merged["theme"]["customAccent"], "berry")
        self.assertFalse(merged["speech"]["enabled"])
        self.assertEqual(merged["speech"]["language"], "en")
        self.assertEqual(merged["providers"]["local"]["endpoint"], "https://example.invalid")
        self.assertTrue(list(live.parent.glob("config.yml.bak-before-agent-config.*")))

if __name__ == "__main__":
    unittest.main()
