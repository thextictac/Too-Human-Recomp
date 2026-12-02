# Too Human — developer guide

This guide covers the experimental native Linux build. For current project status see [README.md](README.md); for investigation history see [DEVLOG.md](DEVLOG.md).

## Requirements

- Linux x86-64, a Vulkan-capable GPU and drivers.
- A user-provided USA retail Xbox 360 disc and a disc extraction utility such as `extract-xiso`.
- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk), pinned to `bd833a2a` (0.10.0 development toolchain).
- Clang/LLVM with C++23 support, CMake 3.25 or newer with preset version 6 support, and Ninja.
- Python 3.11+, X11/Xwayland for launching; Xvfb and `xdpyinfo` for headless testing.
- FFmpeg or GStreamer with ASF/libav plugins for the startup soundtrack workaround.

## Build

Clone this repository and extract your own disc into `extracted/` at the repository root. On Linux, rename the entrypoint to `extracted/default.xex` if necessary.

```bash
git clone https://github.com/thextictac/Too-Human-Recomp.git
git clone https://github.com/rexglue/rexglue-sdk.git
cd rexglue-sdk
git checkout bd833a2a
git apply ../Too-Human-Recomp/patches/rexglue-runtime-patches.patch
cmake --preset linux-amd64
cmake --build out/build/linux-amd64 --config Release --target install
```

From the port directory, configure and generate the game code:

```bash
cd ../Too-Human-Recomp/port
cmake --preset linux-amd64-release -DCMAKE_PREFIX_PATH=/path/to/rexglue-sdk/out/install/linux-amd64
cmake --build --preset linux-amd64-release --target toohuman_codegen
```

Apply the [generated-code edits](patches/generated-code-patches.md) before compiling. Codegen rewrites generated files when its inputs change; reapply the edits when necessary.

```bash
cmake --preset linux-amd64-release -DCMAKE_PREFIX_PATH=/path/to/rexglue-sdk/out/install/linux-amd64
cmake --build --preset linux-amd64-release --target toohuman
```

Replace the SDK path with the absolute path to the installation. The port preset expects `clang-20` and `clang++-20`; the development build uses LLVM 23.1.2 with compiler-name shims. Adjust the compiler paths or provide equivalent shims if needed. These commands describe the existing development workflow; a clean independent build is not yet verified.

## Run

From the repository root:

```bash
./run_game_reliable.sh         # Desktop, retry unsuccessful boots
./run_game_virtual.sh          # Isolated Xvfb display and null audio
./run_game.sh                  # Single attempt
./run_game_reliable.sh 600     # Stop after 600 seconds of verified runtime
```

The retry launcher retains the successful process and writes a separate `logs/launch-*/toohuman.log` beside the built binary for each attempt. It checks input polling and five sustained presentation intervals; repeated PM4 decode failures during startup trigger an early retry. The patched runtime serializes command-processor ring updates (40/40 cold boots passed in the recorded test).

| Environment variable | Purpose |
| --- | --- |
| `TOOHUMAN_BUILD_DIR` | Directory containing the native binary |
| `TOOHUMAN_GAME_DATA_ROOT` | Extracted disc directory |
| `TOOHUMAN_USER_DATA_ROOT` | Separate profile/save directory |
| `SDK_LIB` | Patched SDK library directory |
| `RETRY_ATTEMPTS` | Retry count (default 8) |
| `TOOHUMAN_BOOT_TIMEOUT` | Startup timeout in seconds (default 30) |
| `TOOHUMAN_VDISPLAY` | Virtual display (default :99) |
| `TOOHUMAN_VSCREEN` | Virtual screen geometry (default 1920x1080x24) |

The launcher prefers a built local checkout and otherwise has development-machine fallbacks. Set the paths explicitly on another system. The binary is normally at `port/out/build/linux-amd64-release/toohuman`.

The virtual runner uses ALSA's `null` PCM only for the game process. Do not use `SDL_AUDIODRIVER=dummy`: boot stalls without timed audio callbacks. Virtual runs default to `--vsync=false`; pass `--vsync=true` after the duration to override it.

The startup logo soundtrack is decoded from the user's original WMV into cached 48 kHz 5.1 PCM, then mixed by the runtime. Later audio uses the guest path. The soundtrack can finish before the slower guest video. Pass `--original-logo-audio` before the duration to reproduce the original guest audio distortion.

## Controls

| Input | Xbox 360 action |
| --- | --- |
| Enter or Space | A, confirm or jump |
| Escape or Backspace | B, back or roll |
| Arrow keys | D-pad |
| W, A, S, D | Left stick, movement |
| Mouse or I, J, K, L | Right stick, directional melee and ranged aim |
| Left mouse or O | Right trigger, primary fire |
| Right mouse or U | Left trigger, secondary fire |
| Q and E | Left and right bumpers, camera and Ruiner |
| R or middle mouse, F | Right and left stick clicks |
| X and Y | X and Y, battle cry and spider |
| P and Tab | Start and Back, pause and equipment |

Hold Q and move the mouse for free look. SDK flags can follow the duration (use 0 for an unlimited run), e.g. `./run_game_reliable.sh 0 --mnk_mouse=false`.

## Debugging

The following rendering settings were used in gameplay-scene tests; they are experimental, not a general rendering fix:

```bash
./run_game_reliable.sh 0 --clear_memory_page_state=false \
  --gpu_allow_invalid_fetch_constants=true --occlusion_query_enable=true
```

For scripted controller input, set `TOOHUMAN_INPUT_FILE` to a file with five hexadecimal values (`buttons lx ly rx ry`) and optionally two trigger bytes (`lt rt`). For example, `1000 0 0 0 0` presses A. Replace the file atomically to change input. `TOOHUMAN_AUTO_ADVANCE=1` sends three A presses after boot verification if no file is supplied.

`TOOHUMAN_KEYSTROKE=1` enables the experimental keystroke path. It no longer prevented boot in the recorded post-fix tests, but headless XAM text entry and new-character/save creation are still unresolved.

The development machine uses a local GTK schema compatibility directory for dialogs; on systems with a missing `antialiasing` key in `org.gnome.settings-daemon.plugins.xsettings`, review that environment-specific workaround in the development log.

## Known issues

- Gameplay character materials and environment rendering remain incorrect, despite verified texture fetches.
- Frame time increases from roughly 33 ms to 98 ms in sustained gameplay. Null-audio pacing delays the slowdown; the remaining guest ring-submit loop is under investigation.
- Title and menu navigation work, but new character creation, save/profile handling and headless text input are not reliable.
- Normal campaign progression, full gameplay audio and portability are unverified.

See [DEVLOG.md](DEVLOG.md) for measurements, reverted experiments and the latest debugging findings.
