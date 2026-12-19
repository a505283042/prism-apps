/* SPDX-License-Identifier: MIT */
/* Double-tap recognition adapted from Aster 0.4.28 (bddf565).
 * Keep this independent of the player and SDK so it can be tested on a host. */
#ifndef HIFI_LYRIC_TAP_H
#define HIFI_LYRIC_TAP_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool armed, candidate;
    int x, y;
    uint32_t pressed, released;
} lyric_tap_t;

static inline void lyric_tap_reset(lyric_tap_t *tap)
{
    tap->armed = tap->candidate = false;
}

static inline void lyric_tap_begin(lyric_tap_t *tap, bool eligible, uint32_t now)
{
    if (!eligible)
        lyric_tap_reset(tap);
    tap->candidate = eligible;
    tap->pressed = now;
}

static inline bool lyric_tap_end(lyric_tap_t *tap, int x, int y, uint32_t now)
{
    if (!tap->candidate || now - tap->pressed > 260u) {
        lyric_tap_reset(tap);
        return false;
    }
    tap->candidate = false;
    int dx = x - tap->x, dy = y - tap->y;
    if (tap->armed && tap->pressed - tap->released <= 350u &&
        dx >= -24 && dx <= 24 && dy >= -24 && dy <= 24) {
        lyric_tap_reset(tap);
        return true;
    }
    tap->armed = true;
    tap->x = x;
    tap->y = y;
    tap->released = now;
    return false;
}
#endif
