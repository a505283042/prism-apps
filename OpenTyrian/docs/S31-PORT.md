# OpenTyrian — FAKE POD NANO PRO S31 port

Status: **host build and focused tests pass; launch and menu rendering observed on S31; full device acceptance pending**.

## Target

- Board: `fakepod-s31` (FAKE POD NANO PRO S31)
- Runtime ABI: 4.5.0 (minimum 4.5)
- CPU / package target: RISC-V / `riscv`
- Display: 460×460 RGB565
- Game framebuffer: original 320×200 indexed image; presented in a 460×287 viewport at y=40. The 0.17% aspect rounding is confined to the final display scaling; the game framebuffer and simulation are unchanged.
- App memory remains at the existing 4 MiB initial / 5 MiB maximum until measured heap and stack data justify a change. S31 advertises an 8 MiB maximum linear-memory ceiling; this is not a reason to reserve all 8 MiB.

## S31 UI adapter

The S31 layout lives in `common/s31_gamepad.h`; it does not modify the existing P4 layout in `common/p4_gamepad.h`. `port/video.c`, `port/sdl.c` and `port/localization.c` use the S31 geometry together so drawing, Chinese glyph placement and touch hit-testing share one coordinate system.

The game viewport remains separate from the top bar and bottom control deck. Touch controls are scaled and repositioned for 460×460. The P4 adapter remains on the previous work branch.

## Audio memory

Music remains file-backed through `aster_audio_start_file`. Sound effects now use `aster_audio_effect_load(path, path_len)` on demand, with the existing four-entry least-recently-used handle cache. Firmware owns the loaded effect copies and unloads an evicted handle. This removes the previous APP-side preload of all WAV data and no longer requires `audio-effects-memory`; `audio-effects` and the existing `fs` permission remain required.

The source assets are stored on the app data volume; the 33 MiB resource tree is not intended to be copied into the APP linear memory.

## Build and acceptance sequence

1. Run the existing OpenTyrian preparation and audio-generation scripts.
2. Run host tests, including the S31 touch and Chinese glyph viewport tests.
3. Build the RISC-V WASM module, apply the existing Asyncify lowering, then generate and verify RISC-V AOT.
4. Verify the package manifest declares `fakepod-s31`, ABI 4.5 and AOT target 2.
5. Install on the S31 and verify launch, menus, touch, music, effects, save data, pause/resume and memory logs.

## 2026-12-04 checkpoint

- Baseline branch head: `3e6d29276cdd4ce335357a669cbe8fae8d7db0f5`. This checkpoint adds the viewport-aligned Chinese glyph fix, its regression test, and the S31 Store variant metadata.
- Ubuntu host validation: 10 focused OpenTyrian control, localization, glyph, and workspace-path tests passed. The Prism SDK RISC-V AOT build and `verify_ast.py` passed with ABI 4.5, board `fakepod-s31`, and AOT target 2. The corrected AST SHA-256 is `706230A982986B7C0F9E7CEA3C219AADFE0EA3D8EDD0F5BDBAFE74BBDBFACAD2`.
- The first device launch showed the original Tyrian data missing after a package-only serial install. The 193 prepared resource files were copied to the active `.v0/assets` directory for testing, with matching SHA-256 hashes. The game then launched.
- The Chinese title-menu labels initially had a shadow/duplicate image because native glyph placement still used the old 480×300 scale while the S31 viewport is 460×287. The local fix uses the actual viewport mapping and adds a regression that checks removal of the enlarged low-resolution glyph pixels. The corrected AST was installed from the SD card, and the same 193 resources were copied into the new active `.v1/assets` directory with matching hashes. The user reported that the menu text now looks correct.
- The Store downloaded all 194 package/resource files from a local test server, but its bundled install failed; the exact device error code was not retained. Two serial package transfers timed out with `ERR -110`. Installing the corrected AST from `/SD:/aster/install/aster.opentyrian.ast` through the device shell succeeded. Manual asset copying is a test setup, not proof that the Store bundle installer works.
- Music, effects, saves, pause/resume, and sustained memory behavior have not yet been checked on the S31. Do not claim full device acceptance or publish this variant until these checks and the Store bundle installation are resolved.
