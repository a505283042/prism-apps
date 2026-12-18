# ChromaImpact / 極彩夜行·重击 — S31 compatibility integration

**Status:** development only; no simulator or S31 hardware acceptance yet. This
folder is a compatibility layer, not a second copy of the game. It deliberately
does not contain upstream game source, art, music, fonts or installable binaries.

Upstream: [hello-myj/aster-apps, ChromaImpact 1.4.1](https://github.com/hello-myj/aster-apps/tree/063d30949923ed8b066aa93ecc14d4bd4381e18f/ChromaImpact).
Pinned commit: 063d30949923ed8b066aa93ecc14d4bd4381e18f.

## Design

- ABI 4.5.0, riscv AOT, fakepod-s31, 460x460 physical screen.
- Keep the original 480x480 RGB565 virtual canvas, with SCALE_FIT for S31;
  the host handles nearest-neighbor display conversion and inverse touch mapping.
  Reject a surface that did not grant this mode or has invalid dimensions/pitch.
- Keep upstream memory/stack/heap limits and the 30 FPS request. No GE or firmware
  modification yet. AOT build/verify checks the actual import contract.
- Keep audio effects and original audio gain/pitch API. Fix the final two sound-bank
  bytes being truncated by the integer-divided allocation.
- Build only program and icon into AST (hard 4 MiB cap). Stage the original 40
  runtime files with exact paths under resources/res, plus license notices.
  The SD-backed /assets/res paths remain unchanged.
- The resource stage and AST are built together and only promoted after validation;
  failed builds leave the previous successful output intact.
- Same APP ID and upstream baseline version for first development build. Increment
  numeric version when republishing changed content to a local Store catalog.

## Local preparation / build (Python 3.11+)

Have your own authorized checkout of upstream aster-apps at the pinned commit,
with its runtime resources available. The script refuses a different HEAD,
tracked modifications, missing files and unsafe paths. It does not fetch,
change, or publish upstream source or assets. On Windows, a separate checkout
next to prism-apps is recommended; no existing checkout is reset by the script.

From the root of prism-apps:

~~~powershell
py -3.13 ChromaImpact/tools/build.py --upstream D:/ESP32/aster-apps --prepare-only
py -3.13 ChromaImpact/tools/build.py --upstream D:/ESP32/aster-apps --sdk D:/ESP32/prism-sdk
~~~

For Linux/WSL, replace py -3.13 with python3 and use the actual Linux paths.
The SDK must include the WASI and RISC-V AOT toolchain already used for your
other projects (ASTER_WASI_SDK and ASTER_WAMRC if needed). SDK resolution follows
the existing explicit path / ASTER_SDK / sibling prism-sdk convention.

For a portable simulator build add --no-aot. It is not an installable S31 AOT
package. Use --version 1.4.2 (or another increasing numeric version) for
a changed subsequent release.

Outputs:

~~~text
ChromaImpact/dist/s31/aster.chromaimpact.ast
ChromaImpact/dist/s31/resources/res/...
ChromaImpact/dist/s31/resources/licenses/...
ChromaImpact/dist/s31/port-report.json
ChromaImpact/build/prepared-s31/source/...
~~~

The simulator output uses dist/sim and build/prepared-sim. The local build/
and dist/ trees are ignored by Git. If preparation alone succeeds, the
generated files/report are in build/prepared-s31 (or build/prepared-sim).

## Install on S31 (trusted LAN only, after asset authorization)

Do not install only AST with the ordinary serial deploy command; the program
would lack its mandatory external resources. Use the existing AppStore
bundle transaction, and an isolated local catalog so existing releases are
not affected. From prism-apps:

~~~powershell
py -3.13 -m StoreServer --data ChromaImpact/build/local-store publish-project ChromaImpact --target riscv
py -3.13 -m StoreServer --data ChromaImpact/build/local-store serve --host 0.0.0.0 --port 9080
~~~

Configure the local AppStore source to the computer's reachable LAN address
and port 9080, then install the app. Return to the launcher before installation.
No need to reflash firmware merely to prepare a package. Firmware must support
the declared surface flag and ABI 4.5 audio capabilities.

## First acceptance

1. Source/manifest preparation, SDK build and verification: confirm the report
   shows ABI 4.5, S31 board, AOT bytes > 0, embedded_asset_bytes = 0.
2. Simulator: run the portable variant with matching resources, first on the
   S31 profile (460x460), then optionally 480x480; verify layout, inverse touch
   mapping and hit targets.
3. S31: use AppStore to install both the package and resource tree. Verify title,
   sample battle, two-finger input, BGM plus effect overlap and save/reload.
4. Capture serial "impact ..." timing and UI memory before and after repeated
   app launch/exit (including pause/resume/desktop) and a sustained battle.
   Aim for the requested 30 FPS, zero submit failures and no continued heap loss;
   do not claim these results before measurement.
5. Check audio handles across song changes and app exit; check all move types,
   scene transitions and save CRC recovery before marking the board verified.

Tests of this adapter only:

~~~powershell
py -3.13 -m unittest discover -s ChromaImpact/tests -v
~~~

## License / distribution

The upstream repository's code license is GPL-3.0-or-later; graphics and music
have separate rights and attribution. Retain the upstream license, corresponding
source, original notices and the included font/effect notices. Local staging
does not establish new distribution rights. Do not commit the generated source
or assets to this repository or publish them to a public Store until the relevant
license/rights conditions have been confirmed. The adapter is GPL-3.0-or-later.

## Initial source-level validation (2026-12-18)

- Adapter tests: 7 passed, synthetic resources and AST policy fixtures.
- GCC freestanding syntax check: passed on all 50 pinned upstream C/header files
  against Prism SDK commit 114b425e0e14c70ca4ae13cba27ca3157dc86d7e, with the
  exact device adaptation applied. This is a native syntax-only check, not WASM/AOT.
- WASM/AOT packaging, AppStore distribution, simulator and hardware performance:
  pending. The remote development environment does not have WASI/wamrc and the
  local DevSpace connection was unavailable.
