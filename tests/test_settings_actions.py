import tempfile
import unittest
from pathlib import Path
from unittest import mock

from akki.cli import handle
from akki.config import Config
from akki.registry import ToolRegistry
from akki.settings_actions import apply_settings_request


class SettingsActionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.config = Config.default()
        self.config_file = Path(self.temp.name) / "config.json"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def apply(self, text: str):
        return apply_settings_request(
            text, self.config, config_file=self.config_file
        )

    def test_volume_changes_persist(self) -> None:
        result = self.apply("hey akki, set your voice volume to 70")
        self.assertIsNotNone(result)
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.volume, 70)
        self.assertEqual(result.data["setting"], "voice.volume")
        self.assertTrue(self.config_file.exists())

    def test_relative_volume_is_clamped(self) -> None:
        self.config.voice.volume = 98
        result = self.apply("speak louder")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.volume, 100)

    def test_invalid_volume_is_rejected(self) -> None:
        result = self.apply("set your volume to 150")
        self.assertIsNotNone(result)
        self.assertFalse(result.ok)
        self.assertEqual(self.config.voice.volume, 100)

    def test_hinglish_volume(self) -> None:
        result = self.apply("awaz 60 karo")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.volume, 60)

    def test_speed_changes(self) -> None:
        result = self.apply("speak faster")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.rate, 2)
        result = self.apply("set voice speed to -2")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.rate, -2)

    def test_pitch_changes(self) -> None:
        result = self.apply("lower your pitch by 10")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.tts_pitch, -10)
        result = self.apply("set pitch to -12")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.tts_pitch, -12)

    def test_spoken_replies_toggle(self) -> None:
        result = self.apply("turn off voice replies")
        self.assertTrue(result.ok)
        self.assertFalse(self.config.voice.auto_speak)
        result = self.apply("turn on voice")
        self.assertTrue(result.ok)
        self.assertTrue(self.config.voice.auto_speak)

    def test_engine_and_indian_voice(self) -> None:
        result = self.apply("use edge voice")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.tts_engine, "edge")
        result = self.apply("change your voice to Hindi")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.tts_engine, "edge")
        self.assertEqual(
            self.config.voice.hindi_edge_voice, "hi-IN-MadhurNeural"
        )
        self.assertTrue(self.config.voice.auto_speak)

    def test_female_and_batman_voices(self) -> None:
        result = self.apply("use a female voice")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.edge_voice, "en-IN-NeerjaNeural")
        result = self.apply("use the Batman voice")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.tts_engine, "piper")
        self.assertEqual(self.config.voice.piper_voice, "en_US-ryan-high")
        self.assertEqual(self.config.voice.tts_pitch, -12)

    def test_unknown_voice_is_rejected(self) -> None:
        result = self.apply("change your voice to a robot")
        self.assertIsNotNone(result)
        self.assertFalse(result.ok)

    def test_stt_language_and_model(self) -> None:
        result = self.apply("understand Hindi")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.stt_language, "hi")
        result = self.apply("switch to automatic detection")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.stt_language, "auto")
        result = self.apply("use base model for listening")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.stt_model, "base")

    def test_hinglish_stt(self) -> None:
        result = self.apply("hindi samjho")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.stt_language, "hi")

    def test_wake_word_and_toggle(self) -> None:
        result = self.apply("set the wake word to hey jarvis")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.wake_word, "hey jarvis")
        self.assertTrue(result.data["restart_required"])
        result = self.apply("turn off wake word")
        self.assertTrue(result.ok)
        self.assertFalse(self.config.voice.wake_enabled)

    def test_hotkey_change_and_validation(self) -> None:
        result = self.apply("change the hotkey to alt+space")
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.hotkey, "alt+space")
        self.assertTrue(result.data["restart_required"])
        result = self.apply("change hotkey to space")
        self.assertIsNotNone(result)
        self.assertFalse(result.ok)
        self.assertEqual(self.config.voice.hotkey, "alt+space")

    def test_bubble_toggle(self) -> None:
        result = self.apply("hide the listening bubble")
        self.assertTrue(result.ok)
        self.assertFalse(self.config.desktop.bubble_enabled)
        result = self.apply("turn on bubble")
        self.assertTrue(result.ok)
        self.assertTrue(self.config.desktop.bubble_enabled)

    def test_reset_voice(self) -> None:
        self.config.voice.auto_speak = True
        self.config.voice.rate = 5
        self.config.voice.tts_engine = "edge"
        result = self.apply("reset your voice settings")
        self.assertTrue(result.ok)
        self.assertFalse(self.config.voice.auto_speak)
        self.assertEqual(self.config.voice.rate, 1)
        self.assertEqual(self.config.voice.tts_engine, "piper")

    def test_non_setting_requests_are_ignored(self) -> None:
        self.assertIsNone(self.apply("increase system volume"))
        self.assertIsNone(self.apply("open settings"))
        self.assertIsNone(self.apply("what's the weather"))

    def test_handle_applies_setting_with_custom_config_file(self) -> None:
        result = handle(
            "set your volume to 65",
            self.config,
            ToolRegistry(),
            config_file=self.config_file,
        )
        self.assertTrue(result.ok)
        self.assertEqual(self.config.voice.volume, 65)
        self.assertTrue(self.config_file.exists())

    def test_handle_reports_save_errors(self) -> None:
        with mock.patch(
            "akki.settings_actions.save_config",
            side_effect=OSError("disk full"),
        ):
            result = handle(
                "set your volume to 65",
                self.config,
                ToolRegistry(),
                config_file=self.config_file,
            )
        self.assertFalse(result.ok)
        self.assertIn("disk full", result.message)


if __name__ == "__main__":
    unittest.main()
