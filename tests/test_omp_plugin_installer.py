import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts/install-omp-plugins.sh"
MANIFEST = ROOT / "omp/.omp/plugins/package.json"


class OmpPluginInstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.home = base / "home"
        self.plugin_dir = self.home / ".omp/plugins"
        self.plugin_dir.mkdir(parents=True)
        (self.home / "dotfiles").symlink_to(ROOT, target_is_directory=True)
        self.live_manifest = self.plugin_dir / "package.json"
        shutil.copyfile(MANIFEST, self.live_manifest)
        self.calls = base / "calls.log"
        bin_dir = base / "bin"
        bin_dir.mkdir()
        for command in ("bun", "omp"):
            executable = bin_dir / command
            executable.write_text(
                "#!/bin/sh\nprintf '%s|%s|%s\\n' \"$0\" \"$PWD\" \"$*\" >> \"$CALL_LOG\"\n",
                encoding="utf-8",
            )
            executable.chmod(0o755)
        self.env = os.environ.copy()
        self.env.update(
            HOME=str(self.home),
            PATH=f"{bin_dir}{os.pathsep}{self.env['PATH']}",
            CALL_LOG=str(self.calls),
        )

    def run_installer(self):
        return subprocess.run(
            [str(INSTALLER)], env=self.env, text=True, capture_output=True
        )

    def test_installs_manifest_dependencies_and_links_both_local_plugins(self):
        result = self.run_installer()

        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(calls), 3)
        self.assertIn(f"|{self.plugin_dir}|install --ignore-scripts --frozen-lockfile", calls[0])
        self.assertTrue(calls[1].endswith(f"|plugin link --scope user {ROOT}/plugins/pi-caffeinated"))
        self.assertTrue(calls[2].endswith(f"|plugin link --scope user {ROOT}/plugins/omp-iterm-fork"))

    def test_refuses_a_modified_live_manifest_before_installing(self):
        original = self.live_manifest.read_bytes()
        self.live_manifest.write_text('{"dependencies":{}}\n', encoding="utf-8")

        result = self.run_installer()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("differs from the tracked manifest", result.stderr)
        self.assertFalse(self.calls.exists())
        self.assertNotEqual(self.live_manifest.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
