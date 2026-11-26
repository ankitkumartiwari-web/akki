import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from akki import startup


class StartupTests(unittest.TestCase):
    def test_install_writes_hidden_headless_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            with mock.patch.dict(os.environ, {"APPDATA": temp}), mock.patch(
                "akki.startup.startup_supported", return_value=True
            ):
                script = startup.install_startup()
                text = script.read_text(encoding="utf-8")

        self.assertEqual(script.name, "AKKI.vbs")
        self.assertIn("akki.cli", text)
        self.assertIn("--headless", text)
        self.assertIn("--tray", text)
        self.assertIn("shell.Run", text)
        self.assertIn(", 0, False", text)
        self.assertIn(str(Path(startup.__file__).resolve().parent.parent), text)

    def test_startup_install_and_remove_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            with mock.patch.dict(os.environ, {"APPDATA": temp}), mock.patch(
                "akki.startup.startup_supported", return_value=True
            ):
                self.assertFalse(startup.startup_installed())
                script = startup.install_startup()
                self.assertTrue(script.is_file())
                self.assertTrue(startup.startup_installed())
                self.assertTrue(startup.uninstall_startup())
                self.assertFalse(startup.startup_installed())
                self.assertFalse(startup.uninstall_startup())

    def test_install_requires_windows(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            with mock.patch.dict(os.environ, {"APPDATA": temp}), mock.patch(
                "akki.startup.startup_supported", return_value=False
            ):
                with self.assertRaises(startup.StartupError):
                    startup.install_startup()

    def test_install_requires_appdata(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch(
            "akki.startup.startup_supported", return_value=True
        ):
            with self.assertRaises(startup.StartupError):
                startup.install_startup()
