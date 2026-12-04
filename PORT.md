# Too Human native Linux port

The ReXGlue build reaches Manage Characters, accepts a character name, and
creates a local save when you confirm a class. A subsequent launch can find
that character and start the opening cinematic. The launcher retries failed
starts and keeps the process that passes its startup check. The opening
campaign has been verified through player movement and the pause menu in
the first chamber. Continue Campaign can reload the chamber from its autosave.

## Run the local build

For automated or headless work, use the isolated runner. It puts the game on an
Xvfb display and routes only the game's SDL audio to ALSA's `null` device, so
the desktop display and the system's default audio sink are untouched:

```bash
./run_game_virtual.sh          # Xvfb :99, audio to ALSA null
```

`TOOHUMAN_VDISPLAY` selects the virtual display (default `:99`). Both launchers
keep the SDK's default guest vblank timing. On hardware with a second graphics
queue, Vulkan puts window presentation on that queue and keeps guest rendering
on the first queue. Do not set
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

The guest plays the original Microsoft Game Studios logo soundtrack by
default. To compare playback, run `./run_game_reliable.sh --host-logo-audio 0`.
That option decodes the track with FFmpeg or GStreamer, caches it under
`port/userdata/cache/logo-audio`, and substitutes it during the logo.

## Keyboard and mouse

| Input | Xbox 360 action |
| --- | --- |
| Space | A, jump or confirm |
| C | B, dodge or skip |
| X and Y | X and Y, battle cry and spider |
| Arrow keys | D-pad |
| W, A, S, D | Left stick, movement |
| V | Left stick click |
| I, J, K, L (or hold right mouse + mouse) | Right stick, melee and ranged direction |
| R or middle mouse | Right stick click, reload |
| Left mouse or O | Right trigger, primary ranged fire |
| U | Left trigger, secondary fire |
| Q and E | Left and right bumpers, equipment and menus |
| Return | Start, pause |
| Tab | Back, skip cinematic |

Mouse movement feeds the game's right stick only while **right mouse is held**,
matching the game's hold-LT free-look camera. Releasing right mouse taps LT,
which re-centers the camera behind Baldur. Add SDK flags after the duration to
override bindings or sensitivity, for example
`./run_game_reliable.sh 0 --mnk_mouse=false`.
The controller actions follow the [original game manual](https://manuals.plus/m/234cec307f42970d5528f8159c4b7aa6a2a599344de294d79953a9d636c512f1.pdf#page=7).

On a fresh profile, choose **Start Campaign** and wait for save-device
selection to finish. When the menu becomes interactive, confirm **Start
Campaign** again, then select a **New Character** slot. Type the name into
the keyboard dialog and confirm it. Press **Enter** to open the detailed
class chooser, use the arrow keys to browse, then press **Enter** to confirm
the class. The game writes the character save and begins loading the campaign.
When Baldur is standing in the snowy doorway, hold **W** to walk into the
chamber. The camera follows him and the HUD appears after he crosses the
entrance.

The launcher uses `--clear_memory_page_state=false` and
`--gpu_allow_invalid_fetch_constants=true` for the title's rendering path.
Explicit game flags after the duration override these defaults.

## Settings and customization

Open **F4** while the game is running to reach the settings overlay. It stacks
every registered cvar by category and supports text search, editable values,
keybind rebinding, and a **Save to config** button. While it is open the game
releases the pointer and stops reading gameplay input, so the mouse and
keyboard belong to the overlay; closing it restores play. Achievement toasts
never take input.

Settings persist in `<user_data_root>/toohuman.toml` (user data, not the build
directory), so different profiles can hold different bindings and rendering
options. `tools/launch.py` seeds missing defaults into that file and otherwise
leaves it alone: anything edited in the overlay survives the next launch. Only
boot-critical workarounds stay on the command line
(`--vulkan_async_skip_incomplete_frames`, `--async_shader_compilation`, paths,
GPU plugin), so an old or hand-edited config cannot reintroduce the first
ambush stall.

- `present_fps_limit` (default 0 = uncapped) caps guest presentation rate in
  frames per second. It is applied before each guest refresh, so an uncapped
  guest cannot build up latency behind the cap.
- `resolution_scale` (default 2) sets the internal render scale; it takes
  effect at the next launch because the swapchain is sized once.
- Keybinds are the `keybind_*` cvars in `Input/Keybinds/Controller`; the
  important ones default to `a=Space`, `b=C`, `x=X`, `y=Y`,
  `left_trigger=U`, `right_trigger=LMB,O`, `left_shoulder=Q`,
  `right_shoulder=E`, `lstick=WASD`, `rstick=I/J/K/L`, `dpad=arrows`,
  `back=Tab`, `start=Return`.
- **Save to config writes only user-chosen values.** Values that came from
  the command line (log file, data roots, GPU plugin) are launch setup, not
  preferences, and are deliberately not persisted.

Use `tools/launch.py --mute` for scripted or virtual-display runs: the guest
still renders to Xvfb but audio would otherwise play through the host's real
output device.

Add `--log_noisy=true` after the duration to record the kernel import and
GPU write-pointer traces during debugging.

For scripted input, set `TOOHUMAN_INPUT_FILE` to a file containing seven hex
values `buttons lx ly rx ry lt rt`; omitted trailing values read as zero. For
example, `1000 0 0 0 0 0 0` presses A. Replace the file atomically when
changing state during a run. The pad is exposed as user 0 only, which the
title needs to show save-device selection and Continue Campaign.
`TOOHUMAN_AUTO_ADVANCE=1` sends three A presses after boot verification when no
file is supplied. Normal launches use live input.

To record a session, set `TOOHUMAN_INPUT_RECORD=<path>`; every polled pad state
is written as `buttons lx ly rx ry lt rt` in hex, one line per poll. Replay it
with `TOOHUMAN_INPUT_REPLAY=<path>`, which feeds those states back in the same
order and falls back to `TOOHUMAN_INPUT_FILE` when the recording ends. This
works for both the virtual-pad and live keyboard/mouse paths and is deterministic
for a fixed boot timing.

Resolution is set by `resolution_scale` in the user config (default 2: the
720p guest image is drawn at 2560x1440 and downsampled). Higher values up to 8
are allowed by the SDK but cost more GPU time; 2× was verified in the hall,
menus, and combat at roughly 100–115 guest swaps per second. Passing
`--resolution_scale=N` after the duration still overrides it for a single run.

## Build layout

- The launcher prefers `port/out/build/linux-amd64-release/toohuman` in
  this checkout. The original extraction on this machine is under
  `/home/nick/Desktop/Coding/Roms/Too Human/extracted`.
- The Linux build stages the runtime and Xenos plugin beside the executable.
  On other layouts, set `TOOHUMAN_BUILD_DIR`, `TOOHUMAN_GAME_DATA_ROOT`,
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
  This checkout's build uses an isolated SDK install under
  `port/out/sdk-linux-amd64`.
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

## Known issues

- **Saves are manual.** The pause ring's SAVE GAME writes the checkpoint. The
  chapter transition does not autosave, so after finishing Chapter 1 the
  on-disk save still points at the last manual checkpoint.
- **A few guest functions are unimplemented.** They surface as
  `port-discovery` log lines when an unusual code path reaches them. The
  campaign run so far has hit none; when one appears, register it in
  `port/toohuman_manifest.toml` with a byte-exact end address and rerun
  `tools/install_runtime.sh` after rebuilding.
- **Synchronous graphics pipeline creation can still hang** at the first
  ambush shader set on some drivers. The launcher avoids it with
  `--async_shader_compilation=true` and
  `--vulkan_async_skip_incomplete_frames=true`, which stay on the command line
  so a stale config cannot reintroduce the stall.
- **Wayland screen capture is limited.** Under a Wayland session `scrot` sees
  only the Xwayland root window, so captures can be black even while the game
  presents normally; use a Wayland-aware capture tool there.
- **Windows and other platforms** are untested.

## Test fixtures

[checkpoints/](checkpoints/) holds eight manual campaign saves spanning the
Hall of Heroes through the deep serpent vault, each a complete user-data root.
`tools/restore_checkpoint.sh <name> [destination]` restores one; it replaces the
destination only when that already looks like a Too Human profile, and the
default destination is the launcher's `port/userdata`.

[recordings/](recordings/) holds deterministic input recordings for boot, menu
and campaign regression runs. Replay with
`TOOHUMAN_INPUT_REPLAY=recordings/<file> ./tools/launch.py --mute 0`, using the
same user data root the recording was captured against.

Both hold only save/input state, never original game content.
