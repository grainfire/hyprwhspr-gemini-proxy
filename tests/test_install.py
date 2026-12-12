import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / "user config"
        self.cfg = self.config / "hyprwhspr/config.json"
        self.creds = self.home / "data/hyprwhspr/credentials"
        self.binary = self.home / ".local/bin/hyprwhspr-gemini-transcribe-proxy"
        self.unit = self.config / "systemd/user/hyprwhspr-gemini-proxy.service"
        fake = self.home / "systemctl"
        fake.write_text('#!/bin/sh\necho "$@" >> "$HOME/calls"\n')
        fake.chmod(0o700)
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.config),
                        XDG_DATA_HOME=str(self.home / "data"), PATH=f"{self.home}:" + os.environ["PATH"])

    def invoke(self, *args, script="install.sh", success=True):
        proc = subprocess.run([ROOT / script, *args], env=self.env, timeout=10,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode == 0, success, proc.stderr)
        return proc.stdout

    def test_install_repeat_uninstall(self):
        self.invoke("--with-plugin", "--with-cjk")
        token = json.loads(self.creds.read_text())["custom"]
        self.assertEqual(self.creds.stat().st_mode & 0o777, 0o600)
        self.assertIn(str(self.config), self.unit.read_text())
        self.assertEqual(json.loads(self.cfg.read_text())["rest_api_provider"], "custom")
        self.assertNotIn(token, self.invoke())
        self.assertEqual(json.loads(self.creds.read_text())["custom"], token)
        self.assertTrue(self.binary.exists())
        self.assertIn("--user restart hyprwhspr-gemini-proxy.service", (self.home / "calls").read_text())
        font = self.cfg.with_name("gemini-fonts.conf")
        font.write_text("user change")
        self.invoke(script="uninstall.sh")
        self.assertEqual(font.read_text(), "user change")
        self.assertTrue(self.cfg.exists() and self.creds.exists())
        self.assertFalse(self.binary.exists() or self.unit.exists())
        self.assertFalse((self.config / "omarchy/plugins/grainfire.hyprwhspr/Widget.qml").exists())

    def test_migrate(self):
        self.cfg.parent.mkdir(parents=True)
        old = {"language": "zh", "rest_body": {"custom_vocabulary": ["Foo"]},
               "rest_fallback_endpoint_urls": ["https://other.invalid"]}
        self.cfg.write_text(json.dumps(old))
        self.creds.parent.mkdir(parents=True)
        self.creds.write_text('{"google":"dummy"}')
        self.invoke()
        self.assertEqual(json.loads(self.cfg.read_text()), old)
        self.assertFalse(self.cfg.with_name("gemini-fonts.conf").exists())
        self.invoke("--batch", "--merge-config")
        merged = json.loads(self.cfg.read_text())
        self.assertEqual(merged["language"], "zh")
        self.assertEqual(merged["transcription_backend"], "rest-api")
        self.assertNotIn("rest_fallback_endpoint_urls", merged)
        self.assertEqual(merged["rest_body"]["custom_vocabulary"], ["Foo"])
        self.assertEqual(json.loads(self.creds.read_text())["google"], "dummy")
        backup, = self.cfg.parent.glob("config.json.bak.*")
        self.assertEqual(json.loads(backup.read_text()), old)

    def test_custom_conflict(self):
        self.creds.parent.mkdir(parents=True)
        self.creds.write_text('{"custom":"another-provider"}')
        self.invoke("--force-config", success=False)
        self.assertFalse(self.cfg.exists() or self.binary.exists())
        self.assertEqual(json.loads(self.creds.read_text())["custom"], "another-provider")
