"""Source-level guards for the high-rate playback path."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "src/main.c").read_text(encoding="utf-8")
MANIFEST = (ROOT / "app.toml").read_text(encoding="utf-8")


class HighRatePlayback(unittest.TestCase):
    def test_alpha12_manifest(self):
        self.assertIn('version = "0.5.0-alpha.12"', MANIFEST)

    def test_high_rate_reduces_control_frame_rate(self):
        self.assertIn("player.rate >= 88200u", SRC)
        self.assertIn("aster_app_set_framerate(target)", SRC)
        self.assertIn("? 24u : 30u", SRC)
        self.assertIn("page != PAPER && page != LYRICS", SRC)

    def test_media_io_is_quiet_while_streaming(self):
        scan = SRC[SRC.index("static void scan_tick"):SRC.index("static void lyrics_close")]
        self.assertIn("if(!media_in_use())", scan)
        self.assertEqual(scan.count("if(!media_in_use())"), 2)
        frame = SRC[SRC.index("ASTER_APP_EXPORT void aster_app_event"):
                    SRC.index("ASTER_APP_EXPORT void aster_app_pause")]
        self.assertIn("if (!media_in_use())\n            hifi_groups_tick(false);", frame)
        self.assertIn("if ((!streaming_audio() || !high_rate_audio()) && cover_tick(DESIGN)", frame)

    def test_poll_interval_and_ui_profile_are_bounded(self):
        poll = SRC[SRC.index("static void poll(uint32_t now)"):
                   SRC.index("ASTER_APP_EXPORT int aster_app_init")]
        self.assertIn("high_rate_audio() ? 200u : 150u", poll)
        event = SRC[SRC.index("ASTER_EVENT_FRAME"):
                    SRC.index("ASTER_EVENT_TOUCH")]
        self.assertIn("update_ui_performance();", event)


if __name__ == "__main__":
    unittest.main()
