"""Run the production stamp rasterizer against a synthetic glyph on a host.

This isolates rounding from the SDK, fonts, and display backend. The full
paper_test.c is still needed for real fonts and whole-scene presentation.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("cc"), "C compiler unavailable")
class PaperClipTest(unittest.TestCase):
    def test_dirty_tiles_match_full_glyph(self):
        src = (ROOT / "src/paper.c").read_text(encoding="utf-8")

        def function(start):
            i = src.index(start)
            depth = 0
            for j in range(src.index("{", i), len(src)):
                depth += (src[j] == "{") - (src[j] == "}")
                if depth == 0:
                    return src[i:j + 1]
            self.fail("Unterminated C function: " + start)

        helpers = "\n".join(function(name) for name in (
            "static int min(", "static int max(", "static float sine(",
            "static float cosine(", "static uint16_t mix(",
            "static unsigned sample_alpha(", "static void stamp("))
        code = r"""
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <assert.h>
enum { FP = 1024, PAPER_FONT_CELL = 80, PAPER_FONT_EM = 76, SIDE = 96 };
typedef struct {
    uint16_t *pixels;
    int extent, stride, x0, y0, x1, y1;
} canvas_t;
typedef struct {
    const uint8_t *alpha;
    uint8_t left, right;
} paper_mask_t;
typedef struct {
    uint16_t pending, ink, contour;
    unsigned coverage, progress;
    bool vertical, outline;
} brush_t;
static bool word_layout;
static int paper_font_cell(void) { return PAPER_FONT_CELL; }
""" + helpers + r"""
static uint16_t full[SIDE * SIDE], tiled[SIDE * SIDE];
static uint8_t alpha[PAPER_FONT_CELL * PAPER_FONT_CELL];

int main(void)
{
    for (unsigned y = 0; y < PAPER_FONT_CELL; ++y)
        for (unsigned x = 0; x < PAPER_FONT_CELL; ++x)
            alpha[y * PAPER_FONT_CELL + x] = (uint8_t)((x * 17u + y * 29u) % 256u);
    paper_mask_t mask = {alpha, 4, 76};
    brush_t brush = {0x03e0, 0xffff, 0x001f, 29, 113, false, true};
    const float positions[] = {10.32f, 48.21f, 85.7f};
    const float angles[] = {-0.31f, -0.09f, 0.13f, 0.41f};
    for (unsigned p = 0; p < 3; ++p)
        for (unsigned a = 0; a < 4; ++a)
            for (unsigned layout = 0; layout < 2; ++layout) {
                word_layout = layout != 0;
                brush.vertical = layout != 0;
                memset(full, 0x42, sizeof(full));
                memset(tiled, 0x42, sizeof(tiled));
                canvas_t canvas = { full, SIDE, SIDE, 0, 0, SIDE, SIDE };
                stamp(&canvas, mask, positions[p], 47.63f, 58.7f, angles[a], &brush);
                for (int x = 0; x < SIDE; x += 7) {
                    canvas_t clip = { tiled, SIDE, SIDE, x, 0, min(x + 7, SIDE), SIDE };
                    stamp(&clip, mask, positions[p], 47.63f, 58.7f, angles[a], &brush);
                }
                assert(!memcmp(full, tiled, sizeof(full)));
            }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            cfile = Path(tmp) / "clip.c"
            exe = Path(tmp) / "clip"
            cfile.write_text(code)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-sign-compare",
                            str(cfile), "-o", str(exe)],
                           check=True, capture_output=True, text=True)
            subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
