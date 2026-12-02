# Too Human native Linux port

The ReXGlue build reaches Manage Characters, accepts a character name, and
draws the 3D class-selection room. Class browsing worked with the rendering
settings below. Confirmation still stalled before campaign play or save
creation. The renderer can also stall during startup. The launcher retries
failed starts and keeps the process that passes its startup check.

## Run the local build

For automated or headless work, use the isolated runner. It puts the game on an
Xvfb display and routes only the game's SDL audio to ALSA's `null` device, so
the desktop display and the system's default audio sink are untouched:

```bash
./run_game_virtual.sh          # Xvfb :99, audio to ALSA null
```

`TOOHUMAN_VDISPLAY` selects the virtual display (default `:99`). The wrapper
passes `--vsync=false` because FIFO presentation only adds latency on Xvfb;
pass an explicit `--vsync=true` after the duration to override it. Do not set
`SDL_AUDIODRIVER=dummy`: the guest audio worker needs a timed device and stalls
boot when SDL does not drive callbacks.

To play on the desktop with normal audio, run `./run_game_reliable.sh` instead.

The launcher uses Python 3.11 or newer and X11/Xwayland. It keeps the game
open until you close it.
Press **Enter** to advance through the intro and title screens or confirm a menu
item. The retry launcher allows eight startup attempts by default. Each has
30 seconds to report input polls and five sustained frame-presentation
intervals. A boot that starts emitting repeated PM4 ring decode errors is
abandoned immediately and retried instead of waiting out the timeout; with the
serialized ring-state patch in `patches/` this path should not be needed
(40/40 clean first-attempt boots in testing). Set `RETRY_ATTEMPTS` or
`TOOHUMAN_BOOT_TIMEOUT` to adjust those limits.
`./run_game.sh` runs a single attempt. An optional duration, such as
`./run_game_reliable.sh 600`, starts counting after the boot check passes.

An attempt writes its own `logs/launch-*/toohuman.log` next to the built binary.
The launcher prints the log path, game PID, and loaded runtime library paths and
fingerprints. The patched Linux runtime uses an anonymous memory descriptor for
guest shared memory, so a failed attempt releases it when the process exits.

The launcher plays the original Microsoft Game Studios soundtrack through a
host decoder because the guest's WMA Pro output is distorted. FFmpeg or
GStreamer with the ASF and libav plugins decodes the track on first launch.
The result is cached under `port/userdata/cache/logo-audio` and the game loads
the 48 kHz 5.1 samples during the logo. Later clips and the menu return to
the guest audio path. The guest can render the logo video more slowly than
real time, so the soundtrack can finish before the picture. Use
`--original-logo-audio` before the duration to reproduce the guest distortion.

## Keyboard and mouse

| Input | Xbox 360 action |
| --- | --- |
| Enter or Space | A, confirm or jump |
| Escape or Backspace | B, back or roll |
| Arrow keys | D-pad |
| W, A, S, D | Left stick, movement |
| Mouse movement or I, J, K, L | Right stick, directional melee and ranged aim |
| Left mouse or O | Right trigger, primary fire |
| Right mouse or U | Left trigger, secondary fire |
| Q and E | Left and right bumpers, camera and Ruiner |
| R or middle mouse, F | Right and left stick clicks |
| X and Y | X and Y, battle cry and spider |
| P and Tab | Start and Back, pause and equipment |

Mouse movement maps to the game's right stick. Hold **Q** and move the mouse
for the game's free-look camera. Add SDK flags after the duration to override
bindings or sensitivity, for example `./run_game_reliable.sh 0 --mnk_mouse=false`.
The controller actions follow the [original game manual](https://manuals.plus/m/234cec307f42970d5528f8159c4b7aa6a2a599344de294d79953a9d636c512f1.pdf#page=7).

To reproduce the class-browsing test, launch with these rendering settings.

```bash
./run_game_reliable.sh 0 --clear_memory_page_state=false \
  --gpu_allow_invalid_fetch_constants=true --occlusion_query_enable=true
```

For scripted input, set `TOOHUMAN_INPUT_FILE` to a file containing five hex
values `buttons lx ly rx ry` and optionally two trigger bytes `lt rt`. For
example, `1000 0 0 0 0` presses A. Replace the file atomically when changing
state during a run. `TOOHUMAN_AUTO_ADVANCE=1` sends three A presses after boot
verification when no file is supplied. Normal launches use live input.

## Build layout

- The live native build and extracted disc on this machine are under
  `/home/nick/Desktop/Coding/Roms/Too Human/`. The binary is
  `port/out/build/linux-amd64-release/toohuman`.
- The launcher prefers the current checkout if it contains a build. On other
  layouts, set `TOOHUMAN_BUILD_DIR`, `TOOHUMAN_GAME_DATA_ROOT`,
  `TOOHUMAN_USER_DATA_ROOT`, and `SDK_LIB` as needed. Use a separate user data
  root for test characters and saves.
- The local SDK is under `/home/nick/toolchains/rexglue-sdk`, pinned at
  `bd833a2a` and patched with
  [rexglue-runtime-patches.patch](patches/rexglue-runtime-patches.patch).
  On a fresh SDK checkout at that commit, apply the patch from the SDK root with
  `git apply /path/to/Too-Human-Recomp/patches/rexglue-runtime-patches.patch`.
- The SDK install is in `out/install/linux-amd64`. Build it with
  `cmake --preset linux-amd64` followed by
  `cmake --build out/build/linux-amd64 --config Release --target install`.
- The local build uses LLVM 23.1.2 under `/home/nick/toolchains`. Its
  `llvm-shim` directory supplies the compiler names expected by the preset.
  Run the port's `toohuman_codegen` target before compiling fresh generated
  sources. Apply the
  [generated-code edits](patches/generated-code-patches.md) before building
  the `toohuman` target. Codegen rewrites the generated code when its inputs
  change.
- The local launcher picks up `/home/nick/toolchains/glib-schemas` for GTK
  dialogs. This schema copy supplies the `antialiasing` key that the system
  moved out of `org.gnome.settings-daemon.plugins.xsettings`.

See [DEVLOG.md](DEVLOG.md) for debugging history and remaining guest driver,
rendering, and character-flow issues.
