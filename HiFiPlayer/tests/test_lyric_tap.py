"""Host tests for the production double-tap recognizer (no device SDK)."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LyricTapTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "C compiler unavailable")
    def test_real_recognizer(self):
        harness = r"""
#include <assert.h>
#include "lyric_tap.h"

static bool tap(lyric_tap_t *g, bool eligible, int x, int y, uint32_t at)
{
    lyric_tap_begin(g, eligible, at);
    return lyric_tap_end(g, x, y, at + 45);
}

int main(void)
{
    lyric_tap_t g = {0};
    assert(!tap(&g, true, 200, 180, 10));
    assert(tap(&g, true, 224, 156, 400)); /* 345 ms and exact distance boundary */
    assert(!g.armed && !g.candidate);
    assert(!tap(&g, true, 200, 180, 900));
    assert(!tap(&g, true, 200, 180, 1296)); /* too far apart by 1 ms */
    assert(tap(&g, true, 200, 180, 1350));
    assert(!tap(&g, true, 200, 180, 1500));
    assert(!tap(&g, true, 225, 180, 1600)); /* separated by 25 pixels */
    assert(tap(&g, true, 225, 180, 1700));
    assert(!tap(&g, true, 200, 180, 1900));
    assert(!tap(&g, false, 200, 180, 2000)); /* header, seek or another page */
    assert(!tap(&g, true, 200, 180, 2100));
    lyric_tap_begin(&g, true, 2200);
    lyric_tap_reset(&g); /* drag, multitouch, page/mode change, or pause */
    assert(!lyric_tap_end(&g, 200, 180, 2245));
    assert(!tap(&g, true, 200, 180, 2300));
    lyric_tap_begin(&g, true, 2400);
    assert(!lyric_tap_end(&g, 200, 180, 2661)); /* long press */
    assert(!tap(&g, true, 200, 180, 2700));
    lyric_tap_reset(&g);
    assert(!tap(&g, true, 200, 180, UINT32_MAX - 60u));
    assert(tap(&g, true, 200, 180, 42u)); /* unsigned clock wrap */
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            cfile = Path(tmp) / "tap.c"
            exe = Path(tmp) / "tap"
            cfile.write_text(harness)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", str(ROOT / "src"), str(cfile), "-o", str(exe)],
                           check=True, capture_output=True, text=True)
            subprocess.run([str(exe)], check=True)

    def test_integration_and_demo_asset(self):
        src = (ROOT / "src/main.c").read_text(encoding="utf-8")
        paper = (ROOT / "src/paper.c").read_text(encoding="utf-8")
        self.assertIn("(page == LYRICS || page == PAPER)", src)
        self.assertIn("finger.control == NONE && finger.page_swipe", src)
        self.assertIn("!motion_leaving && !motion_transition && !secondary_touches", src)
        self.assertIn("toggle_motion(now, sample.sequence);", src)
        self.assertIn("toggle_motion(aster_time_now_ms(), at);", src)
        self.assertIn("lyric_tap_reset(&lyric_tap)", src)
        self.assertIn("secondary_touches &= ~(1u << slot)", src)
        self.assertIn("int glyph_x = max(0, (int)x - half);", paper)
        self.assertIn("int dx = glyph_x * FP - mid_x", paper)
        self.assertIn("+ skipped * du", paper)
        self.assertIn("- skipped * dv", paper)
        self.assertIn('"audio/demo.lrc"', (ROOT / "app.toml").read_text())
        self.assertIn("[00:09.00]", (ROOT / "audio/demo.lrc").read_text(encoding="utf-8"))
        self.assertIn("return DEMO;", src)


if __name__ == "__main__":
    unittest.main()
