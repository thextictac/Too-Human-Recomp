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
Press **Enter** at the title screen and **Space** to confirm in menus. The retry
launcher allows eight startup attempts by default. Each has
30 seconds to report input polls and five sustained frame-presentation
intervals. A boot that starts emitting repeated PM4 ring decode errors is
abandoned immediately and retried instead of waiting out the timeout; with the
serialized ring-state patch in `patches/` this path should not be needed
(40/40 clean first-attempt boots in testing). Set `RETRY_ATTEMPTS` or
`TOOHUMAN_BOOT_TIMEOUT` to adjust those limits. On a heavily loaded host,
`TOOHUMAN_MIN_SWAPS` lowers the swaps-per-report floor required by the boot
verifier (default 10, unchanged).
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

| Input | Action |
| --- | --- |
| WASD | Move (left stick) |
| Space | Jump or confirm (A) |
| Shift, C, or Backspace | Dodge roll, cancel, or skip (B) |
| F | Melee toward the camera view |
| I, J, K, L | Independent attack stick for targeting, juggling, and combos |
| Left mouse | Primary fire (RT) |
| Right mouse | Secondary fire (LT) |
| Move mouse | Rotate camera |
| Middle mouse or V | Recenter camera (LB) |
| R | Reload (right stick click) |
| Q | Battle Cry (X) |
| E | Deploy Spider (Y) |
| Z | Ruiner (RB) |
| T | Left stick click |
| Esc or Enter | Pause or advance from the title screen (Start). Esc is bound on new/stock profiles; Enter always pauses |
| Tab | Back / close a menu (Back). Equipment is opened from the pause ring, not Tab |
| Arrow keys | Menu navigation and camera styles (D-pad) |

The pause ring (Start) rotates with D-pad Down through
`CONTROLS → QUIT GAME → SAVE GAME → SKILLS → STATS → ADV.COMBAT → EQUIPMENT`
and opens the highlighted screen with A. The EQUIPMENT screen uses **A** Equip,
**X** Insert, **Y** Salvage, **B** Back, LB/RB for pages, and LT/RT to switch
weapon category. The telemetry hooks do not report level, XP, skill points,
equipment, or inventory, so verify those screens by screenshot; the outstanding
verification work is tracked in [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md).

Line up the camera and press **F** to melee. Release **F** to resume movement
and mouse look. **I/J/K/L** give you independent attack directions for moves
that use both sticks. The camera and melee share the game's attack axis, so
keyboard attacks take priority while held. The [original game manual](https://manuals.plus/m/234cec307f42970d5528f8159c4b7aa6a2a599344de294d79953a9d636c512f1.pdf#page=7)
describes the directional combat moves.

On a fresh profile, choose **Start Campaign** and wait for save-device
selection to finish. When the menu becomes interactive, confirm **Start
Campaign** again, then select a **New Character** slot. Type the name into
the keyboard dialog and confirm it. Press **Enter** to open the detailed
class chooser, use the arrow keys to browse, then press **Space** to confirm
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
options. `tools/launch.py` seeds missing defaults and upgrades profiles using
the original stock bindings. Profiles with customized bindings keep their
layout. Only boot-critical workarounds stay on the command line
(`--vulkan_async_skip_incomplete_frames`, `--async_shader_compilation`, paths,
GPU plugin), so an old or hand-edited config cannot reintroduce the first
ambush stall.

- `present_fps_limit` (default 0 = uncapped) caps guest presentation rate in
  frames per second. It is applied before each guest refresh, so an uncapped
  guest cannot build up latency behind the cap.
- `resolution_scale` (default 2) sets the internal render scale; it takes
  effect at the next launch because the swapchain is sized once.
- Rebind controller actions and `mnk_melee_key` under
  `Input/Keybinds/Controller`. `mnk_always_look` enables mouse look without a
  held button. `mnk_shift_as_action` lets plain keys like WASD
  stay active while you hold Shift. Turn it off if you use Shift as a modifier
  to select a different binding on the same key.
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
works for both the virtual-pad and live keyboard/mouse paths. Changes in boot
or loading timing can shift actions relative to gameplay.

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
  sources. Configure again to include the generated sources and build
  `toohuman`. The manifest applies the [event adapter and CRT handling](patches/generated-code-patches.md)
  on every regeneration.
- The local launcher picks up `/home/nick/toolchains/glib-schemas` for GTK
  dialogs. This schema copy supplies the `antialiasing` key that the system
  moved out of `org.gnome.settings-daemon.plugins.xsettings`.

See [DEVLOG.md](DEVLOG.md) for debugging history and remaining guest driver,
rendering, and character-flow issues.

## Offline checks

After codegen and reconfiguration, run these from the repository root.
The optional `check_save` target requires OpenSSL development files
(`libssl-dev` on Ubuntu) at configure time.

```bash
build="$PWD/port/out/build/linux-amd64-release"
cmake --build "$build" --target check_guest check_save
TOOHUMAN_BUILD_DIR="$build" python3 tools/test_offline.py -v
```

`check_guest` exercises generated functions using synthetic memory and callbacks.
`check_save` uses ReXGlue tool mode to read the USA retail digest resource.
It opens saves read-only. To verify individual files, pass the extraction
directory followed by one or more paths to `savegame.txt`. Exit status 0
means every digest matched, 1 means at least one file failed and 2 indicates
a setup or usage error. A digest match covers only the declared used region.

```bash
"$build/check_save" extracted checkpoints/*/*/4D5307DE/00000001/*/savegame.txt
python3 tools/playtest.py report /path/to/toohuman.log
```

The report scans one existing log. Both the report and playtest summaries
include the first and latest diagnostic lines with line numbers. A run
interrupted during a command also records `pending_step` separately from
the completed route. These checks do not start the game or Xvfb.

## Known issues

- **Checkpoint writes vary by transition.** Several Hall of Heroes rooms
  autosave; interactive Chapter 2 Aesir Airport saves
  `w00_05_AesirAirport_pers` (Session 81), and a manual Ice Forest save wrote
  `w02_00_Tree_Forest_c_pers` and cold-reloaded into playable Ice Forest
  (Session 82; AN-7 resolved, snapshot
  `~/.local/share/kilo/toohuman-ch2-iceforest-20261215`). Session 83 progressed
  through `w02_05_Tree_Forest_pers` to the upper terrace and an internal arena,
  writing a manual save SHA-256
  `714a5d0489304d1fbb254785c26a164a7f15b2905adb77f09c339482cbb02eeb`
  (snapshot `~/.local/share/kilo/toohuman-ch2-iceforest-arena-20261216`;
  cold reload resumed at the `w02_05` landing start). Sessions 84–86 fixed
  AN-9/AN-10 Ice Forest thunks in
  `port/out/iceforest-thunks-20261219`, cleared the lower Ice Forest arena and
  red gates, entered the story Cyberspace well, and manually saved in
  Cyberspace with SHA-256
  `50c9ec4460946bda41cebad5047bfdd357880cba8c7bef21d3e971b6b6905925`
  (snapshot `~/.local/share/kilo/toohuman-ch2-iceforest-cyberspace-20261219`;
  cold reloaded in run15 to the `w02_05` checkpoint at
  `(-139040,-33322,17770)` and dropped the live well flag until re-entry,
  confirming AN-6). Sessions 87–90 solved the Cyberspace tree push
  (`face_toward` + **LB** recenter + **RT**), exited back to `w02_05`, and
  cleared the first `w02_07_Tree_Forest_pers` boss arena, the southern arena
  (Waster of Skulls and Rending Fire), the next launchpad group, and the first
  final-gauntlet wave (`GAME_F_IF_VALKYRIE_PRT2_DONE`). New snapshots:
  `toohuman-ch2-iceforest-w0207-20261220` (autosave
  `33847c51…af91`), `toohuman-ch2-iceforest-w0207-south-20261220` (autosave
  `171594c2…7aaa`), and `toohuman-ch2-iceforest-w0207-gauntlet-20261220`
  (manual save `329e2324…39a2`; cold reload not yet tested). Run15 logged zero
  guest faults and two unregistered calls (`0x823E5140` AN-11 recurrence and
  new `0x823E6968` AN-12). `tools/playtest_autopilot.py` now targets active
  exploding goblins (`0x82196c70`) instead of ignoring them. Earlier Chapter 2
  cinematics left the prior checkpoint on disk; use the pause ring's SAVE GAME
  after gaining control in a new area and confirm by reloading. The harness
  `save` action can miss the English confirmation dialog in Ice Forest (the
  dialog was visible; pressing `A` manually wrote the save).
- **Some guest calls surface as `port-discovery` log entries.** The December 10
  campaign run recorded four; see [Known issues](docs/KNOWN-ISSUES.md#4-guest-dispatch-watch-list)
  for their locations and validation status.
- **Synchronous graphics pipeline creation can still hang** at the first
  ambush shader set on some drivers. The launcher avoids it with
  `--async_shader_compilation=true` and
  `--vulkan_async_skip_incomplete_frames=true`, which stay on the command line
  so a stale config cannot reintroduce the stall.
- **Wayland screen capture is limited.** Under a Wayland session `scrot` sees
  only the Xwayland root window, so captures can be black even while the game
  presents normally; use a Wayland-aware capture tool there.
- **Windows and other platforms** are untested.

## Unattended playtests

The [campaign tools guide](docs/CAMPAIGN-TOOLS.md) covers one-command
startup, verified snapshots, maps, movement, combat and offline replay
analysis. Run `python3 tools/campaign.py --help` to list the commands.

Build the patched SDK and stage it with
[`tools/install_runtime.sh`](tools/install_runtime.sh) before using
[tools/playtest.py](tools/playtest.py).
It uses Xvfb and scrot with game-only null audio. Each run gets a fresh copy of
a campaign checkpoint and a directory for logs, screenshots, the resulting
profile, and a replayable JSON route. `TOOHUMAN_XVFB` overrides the Xvfb
executable name (default `Xvfb`) for shared desktops where another process
cleans up `Xvfb` by name.

Pass a checkpoint name or a saved profile directory to start a session.

```bash
./tools/playtest.py session 01-hall-of-heroes-checkpoint --output /tmp/hall-test
```

Read the screenshot path from the ready response, then send one JSON step per
line. By default each step returns a new screenshot and the active game log.

```jsonl
{"polls": 20, "buttons": ["start"]}
{"polls": 90, "ly": 24576}
{"wait": 2}
{"observe": true}
```

Input durations are guest controller polls. The runtime releases the pad
before acknowledging each action. Sticks take signed 16-bit values, triggers
take 0–255, and the runner's `BUTTONS` table lists the button names. Input
steps default to a `max(20, polls/15)` second timeout; on a slow or loaded host
keep bursts short so a long `polls=70` step does not time out and close the
session (see `docs/KNOWN-ISSUES.md` §6). End the session with EOF. After saving
in-game, you can use the completed run's `profile/` directory as the next
session's starting point.

Run the recorded route from a fresh copy of its starting profile.

```bash
./tools/playtest.py run /tmp/hall-test/route.json --output /tmp/hall-rerun
```

The [Hall of Heroes smoke route](recordings/hall-of-heroes-smoke.json) covers
the title menu, save-device selection, and a short movement and attack sequence.
Its menu and spawn delays are calibrated to the current local Linux build.

The route includes idle time between interactive commands. Add an
`{"expect_log": "literal text", "timeout": 30}` step to wait for specific
evidence in the active game log. A completed input sequence confirms that the
pad actions ran. Use screenshots or a log assertion to verify the gameplay
result. Run the same route with a different `TOOHUMAN_BUILD_DIR` or `SDK_LIB`
to compare builds. Each run's `summary.json` reports completed checks, guest
faults, and presentation measurements in swaps per two seconds.
`unregistered_calls` counts skipped guest calls by address in the active log.
`steps.jsonl` ties each observation to its step and any input acknowledgment.

Use `--screenshots milestones --telemetry` for longer sessions. The runner
records every action and telemetry sample. It captures screenshots at startup,
labeled steps, explicit observations, assertions, saves, reported action or
navigation failures, and changes in status, checkpoint map, or flags. Visual
goals still capture every step. Send `{"observe":true}` or use the FIFO
autopilot client's `shot --fresh` command to inspect the current screen.

### World facing in development sessions

With telemetry enabled, `player-state.json` reports actual pawn `yaw_deg`
from +X toward +Y. West is 180°. For a session with a FIFO at
`$BASE/stdin`, use the autopilot from the repository root.

```sh
python3 tools/playtest_autopilot.py --base "$BASE" state
python3 tools/playtest_autopilot.py --base "$BASE" face 5650 6250
```

`face X Y` turns toward a world point without probing either stick.
`tp X Y Z --yaw DEGREES` also requests a turn. Both require two fresh
headings within one degree and fail if the turn is interrupted or times
out. Check the reported position separately for collision or drift.
The original three-coordinate teleport still works. Teleports and turns
use a development file outside the recorded controller route. Replays
need to repeat those commands separately.

### Built-in playtest actions

Send a named action as one JSON line in a live session or one step in a replay.

```jsonl
{"action":"save"}
{"action":"recenter_camera"}
```

Use `save` during active campaign gameplay or from the pause ring. It checks
the English pause menu and Save Game confirmation using Pillow, then waits for
a campaign save file in the run's copied `profile/` to be rewritten. The
result includes `saved_files`, `save_verification` and one screenshot.
A build with `check_save` validates the changed campaign files. Other builds
report `stable_write_only`. Use that profile to start a
later run from the game's saved checkpoint. If an interactive save fails,
the runner reports `action_failed` with the current screenshot and keeps the
session open.

`recenter_camera` taps LB for six polls and returns the resulting view.
Older recipes that intended to use LT should request `{"lt":255,"polls":6}` explicitly.

### Faster interactive play

Use the [FIFO quickstart](docs/PLAYTEST-QUICKSTART.md) for long sessions.
`goto` calibrates the camera-relative axes, reuses them while movement
tracks the target and shortens the final burst using measured speed.
A stalled leg gets two recovery attempts. `--max-polls` also caps probes and
recovery. Inspect `shot --fresh` before retrying a failed leg.

`nearby` reports actor IDs, horizontal distance, bearing, height difference,
HP and destructibles from a single sample. Check its age when reading a
closed session. `track VT --rounds 20` follows the nearest live hostile
of that type within 3,500 horizontal units, using development turns, LB
and RT. It stops on the first HP decrease or loss of the target. One call
is limited to 120 rounds and 60 polls per burst. The turns are outside
the recorded route. `goto`, `follow`, `clear`, `track` and `save` return
nonzero when they cannot confirm the requested result.

### Navigate with telemetry and breadcrumbs

Start an interactive session with `--telemetry` or `--lock-health`. A replay
containing navigation actions enables telemetry automatically.

```jsonl
{"action":"mark","name":"bridge entrance"}
{"action":"move","direction":"forward","distance":500}
{"action":"return_to","name":"bridge entrance"}
{"action":"advance_until","direction":"forward","flag":"GAME_F_CONAN_MOMENT","distance":2000,"timeout":12}
```

`move` uses camera-relative directions and measures displacement in world
units. It stops when the requested distance is reached, two bursts make
almost no progress, or its time budget expires. `advance_until` also stops
when the named flag is set and reports whether it reached the flag or hit a
movement limit. Each action returns one screenshot.

Mark known junctions and use `move` or `advance_until` between them to build up
the breadcrumb path. `return_to` steers back through measured waypoints and
reports success within 90 world units. The path is session-local and branch
marks are removed when backtracking past them. Checkpoint changes or moving
away from the path with raw inputs require a new path. Names and coordinates
are recorded in `breadcrumbs.json`. During replay, an unsuccessful
`return_to` or `advance_until` fails the run after recording the result.

### Verify a route one landmark at a time

Pass `--goal` to either playtest mode to stop at a visual landmark. This mode
requires Python Pillow. The goal file names the target and lists screenshots
from a known route, including other landmarks the player might revisit. Resolve
screenshot paths relative to the goal file.

```json
{
  "target": "next chamber",
  "landmarks": {
    "next chamber": ["views/chamber.png", "views/chamber-near.png"],
    "starting terrace": ["views/terrace.png"],
    "side door": ["views/side-door.png"]
  },
  "max_steps": 40,
  "timeout": 300,
  "max_visits": 3
}
```

```bash
./tools/playtest.py session /path/to/checkpoint --goal /path/to/goal.json
```

The runner compares the scenery after each command. Supply distinct views at
the camera angles the route uses. An unknown view leaves the last recognized
landmark in place. A return counts as another visit when a different landmark
was recognized in between. `max_visits` includes the first visit. If the camera
keeps showing unknown views, the command and wall-clock limits still apply.
The clock starts after boot and includes time spent waiting for agent input.

Read `summary.json` for the goal outcome, landmark visit counts, and the last
screenshot. The runner exits successfully when it sees the target. A return to
a landmark too many times, an exhausted budget, or the end of a route before
the target produces a failed run with a specific outcome. `route.json` records
the goal path so replay applies the same checks. Keep the goal file and its
reference images available for future runs.

### Explore from the end of a verified route

Use `--continue-with` to replay a route to its verified target and then send
live commands to the same game instance. The continuation file can name
another target or set `"target": null` for an area you are exploring for the
first time. List known landmarks such as the starting room and the way back.
Set the continuation's own time, step, and revisit limits.

```bash
./tools/playtest.py run /path/to/route.json --continue-with /path/to/explore.json
```

Wait for the `handoff` response, then inspect its screenshot. Pick one visible
exit, label the attempt, and move far enough to see what happens. Short inputs
make it easier to distinguish walking, a camera turn, a blocked path, and a
room transition.

```jsonl
{"label":"approach the opening by the railing","polls":90,"ly":24576}
{"label":"check whether the opening leads down","observe":true}
```

Use `steps.jsonl` to review which exits were tried and what each input did.
It records the action and label alongside the screenshot and last recognized
landmark. Look for evidence of progression such as crossing an exit, a new
encounter, or a changed objective. If a door stays closed, check its nearby
interactions and encounter state before trying the door again. Record blocked
exits and use the next untried path. Ask for review when the available views
leave the route ambiguous.

EOF ends exploration and produces `exploration_ended` when the continuation
has no target. `continuation.json` contains the approach and the new inputs.
Keep the original verified `route.json` as the starting point. To make a newly
found segment reusable, add a target reference or a game-log assertion, then
verify the route again from a fresh copy. If the game can save there, record a
new checkpoint and confirm where it resumes before using it for another leg.

### Read native player state and lock health during exploration

Build the Too Human executable with the playtest hooks, then use `--telemetry`
with either playtest mode. Each observation includes native position, distance
since the previous observation, current and maximum health, and the saved map
package. `checkpoint_flags` and `game_flags` report named flags from the
character's native progress state, such as a checkpoint reached or an
encounter cleared. Each observation also lists flags set or cleared since the
previous fresh sample. The checkpoint map describes the saved location. Use
position and confirmed landmarks for individual rooms within that map. If a
movement command produces almost no displacement, try a different direction
and check the next position before extending the move.

The actor sample scans up to 256 live slots and reports up to 64 plausible
pawns. Use `actors[].ptr` to distinguish nearby actors of the same type within
a sample. Addresses can be reused after despawn. `damage_884` and `damage_c64`
are raw 32-bit words at the two known player damage offsets. The second is
null if the readable region ends early. Their meaning on other actor types
still needs confirmation.

Use `--lock-health` on a copied profile to enable both telemetry and the local
player's native god-mode damage switches. The hook resolves the active pawn
every time, including after a reload. Read `health_lock_active` to confirm
protection after the character spawns. `damage_events` counts calls into the
local pawn's damage handler during the run. The lock has been verified against
enemy attacks in the Conan bridge encounter. Scripted deaths remain untested.

```bash
./tools/playtest.py run /path/to/route.json --continue-with /path/to/explore.json --lock-health
```

Use an `expect_flag` step to wait for native evidence of an objective or
checkpoint. This example waits for the game's room-four goblin clear flag.

```jsonl
{"expect_flag":"GAME_F_W01_RM04_GOBLINS_CLEARED","timeout":30}
{"expect_checkpoint_map":"w01_10_SarcophagusEndRoom_pers","timeout":30}
```

`expect_checkpoint_map` waits for a fresh, playing sample with the named
checkpoint map. Confirm same-map events such as entering a Cyberspace well by
combining flags with position and visuals. An expectation also passes if its
condition is already true when the step begins.

`player-state.json` is updated about five times per second. `steps.jsonl`
keeps the snapshot associated with each screenshot and action. Position and
flag values come from the USA retail executable used by this build. The hook
checks the image and local actor types before using their fields.

Bounded input uses `TOOHUMAN_INPUT_FILE` and `TOOHUMAN_INPUT_ACK`. The command
file holds a decimal command number and poll count followed by the seven hex
pad fields. The acknowledgment holds the command number, the first held poll,
and the first neutral poll.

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
