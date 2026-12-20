# Too Human Recomp

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Platform](https://img.shields.io/badge/platform-Linux-blue)
![Recompilation](https://img.shields.io/badge/recompilation-ReXGlue-informational)

An unofficial static recompilation project for **Too Human** (2008), originally released for the Xbox 360 by Silicon Knights.

The goal is to bring Too Human to modern PCs as a native application, starting with Linux x86-64. The project uses [ReXGlue](https://github.com/rexglue/rexglue-sdk) to translate the original PowerPC executable into native host code, with a compatibility runtime and Vulkan graphics backend.

## Project goals

This is a **static recompilation** of the original game, not an emulator and not a gameplay rewrite: the original PowerPC game logic runs as guest code, and the project's job is to make that code execute correctly, fast, and stably on modern hardware.

- **Primary goal: playability and correctness.** Reaching the end of the game is a means to surface bugs, not the objective by itself. Progress is measured by how much of the game runs **without crashing, stalling, or misbehaving**, and how many issues are found and fixed — *not* by how quickly the campaign can be rushed.
- **Bug fixing across the whole experience.** Rendering, physics, audio, input, menu/RPG systems (equipment, skills, stats, inventory), save/load, and the guest functions that still surface as unimplemented (`port-discovery`).
- **Optimization.** Frame pacing, shader/pipeline stalls, memory and thread behaviour, and steady presentation rate — verified with the runtime's `swaps_per_2s` diagnostics and `summary.json`, not guessed.
- **Tooling is in scope.** Building out the playtest harness, telemetry, navigation/autopilot, screenshot and save-diff tooling, and diagnostics is encouraged: repeatable verification is how bugs and regressions get caught. See [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md) for the tracked backlog of systems to verify and fixes to make.

## Current status

**In development. The current campaign run defeated GRNDL-1, completed the
Chapter 2 Aesir Hub and Docking Bay route, and reached interactive Ice Forest.
Ice Forest saves cold-reload into playable `w02_00_Tree_Forest_c_pers` and
`w02_05_Tree_Forest_pers` with zero guest faults. The latest run fixed the
Ice Forest arena/goblin thunk calls, cleared the lower arena and red gates,
solved the story-Cyberspace tree push, exited back to `w02_05`, and cleared the
first `w02_07_Tree_Forest_pers` boss arena, the southern arena (Waster of
Skulls and Rending Fire), the next launchpad group, and the first
final-gauntlet wave (`GAME_F_IF_VALKYRIE_PRT2_DONE`). Its latest manual save
is `~/.local/share/kilo/toohuman-ch2-iceforest-w0207-gauntlet-20261220`
(cold reload not yet tested); the latest autosave is
`toohuman-ch2-iceforest-w0207-south-20261220`.**

| Component | Status |
| --- | --- |
| Static recompilation and code generation | Working |
| Native Linux executable | Builds and launches |
| Audio playback | Working (SDL host output, mute flag for automation) |
| Intro / attract video | Working |
| Start screen | Working |
| Character creation | Creates and reloads a local save |
| Campaign | Hall of Heroes playable through GRNDL-1; Chapter 2 Aesir Airport and Hub completed; Ice Forest interactive with saves/cold reload verified (`w02_00`/`w02_05`); progressed through Cyberspace push and `w02_07` boss/southern arenas to the final-gauntlet first wave. Pause ring, equipment and skill allocation persistence verified. |
| Character rendering | Working, including story cinematic close-ups |
| Environment rendering | Working through the tested Chapter 1 zones |
| Performance | 60+ fps at 2x internal resolution on the development machine |
| In-game settings | F4 overlay: keybinds, resolution scale, frame cap, save to config |
| Windows and other platforms | Untested |

The Linux build plays the intro, opens the main menu, creates persistent
characters, and resumes manual saves and autosaves through Hall of Heroes and
into Chapter 2. After GRNDL-1, the Chapter 2 Aesir Airport, Hub and Docking Bay
route leads to the dropship departure cutscene and interactive Ice Forest
(`w02_00_Tree_Forest_c_pers`). A manual Ice Forest save (SHA-256
`1579aebdfebde86be5fffddde202c00ef3e4fd630e464c80244e969fc34b2433`) cold-reloaded
into playable Ice Forest with zero faults; durable snapshot
`~/.local/share/kilo/toohuman-ch2-iceforest-20261215`. The current Ice Forest
run is at `~/.local/share/kilo/toohuman-ch2-iceforest-w0207-gauntlet-20261220`
(save SHA-256 `329e2324be22c2190548c5097b06e4aba7c17d9840c289abdb4d82f852dd39a2`),
with fallback autosaves `toohuman-ch2-iceforest-w0207-south-20261220` and
`toohuman-ch2-iceforest-w0207-20261220`. See
[PORT.md](PORT.md) for known gaps and
[docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md) for the verification backlog.

## Building from source

This is a developer-oriented build, not an end-user installation guide.

### Requirements

- Linux x86-64 with a Vulkan-capable GPU and drivers
- A legally obtained copy of the original Xbox 360 game (USA retail disc is the current development target)
- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk), pinned at `bd833a2a` (0.10.1) with the [runtime patch](patches/rexglue-runtime-patches.patch)
- Clang/LLVM with C++23 support, CMake 3.25 or newer (with preset version 6 support), and Ninja
- An Xbox 360 disc extraction utility, such as `extract-xiso`

Clone the repository and extract your own game disc into the `extracted/` directory at the repository root. The entrypoint must be named `extracted/default.xex` (lowercase on Linux).

With the SDK installed and discoverable by CMake, the expected build workflow is:

```bash
git clone https://github.com/thextictac/Too-Human-Recomp.git
cd Too-Human-Recomp/port

cmake --preset linux-amd64-release -DCMAKE_PREFIX_PATH=/path/to/rexglue/install
cmake --build --preset linux-amd64-release --target toohuman_codegen
# Configure again to include the newly generated translation units.
cmake --preset linux-amd64-release -DCMAKE_PREFIX_PATH=/path/to/rexglue/install
cmake --build --preset linux-amd64-release --target toohuman
```

The manifest installs the event switch adapter and enables guest setjmp/longjmp recovery during generation. See [offline checks](PORT.md#offline-checks) for the optional regression tests and read-only save verifier.

Replace the SDK path with your installation location. The Linux preset expects `clang-20` and `clang++-20`; the original development build used LLVM 23 with compiler-name shims. Experimental SDK patches and local adjustments may be necessary to reproduce the current runtime behavior.

These commands describe the intended workflow; a clean build on another machine has not yet been verified. See [PORT.md](PORT.md) and [DEVLOG.md](DEVLOG.md) for toolchain details, runtime options and troubleshooting. The existing `run_game.sh` is a development helper with machine-specific paths and needs adjustment before use elsewhere.

## Playing and configuration

Launch the build through the development helper:

```bash
./tools/launch.py            # normal play, audio on
./tools/launch.py 0          # run until the window is closed
./tools/launch.py --mute 0   # silent, for scripted or virtual-display runs
```

Settings are stored per profile in `<user_data_root>/toohuman.toml` and can be
edited in-game: press **F4** while playing to open the settings overlay, change
keybinds, resolution scale, the frame-rate cap or any other cvar, then choose
**Save to config**. While the overlay is open the game releases mouse and
keyboard control to it; closing it returns control to the game.

Move with **WASD**, jump with **Space**, and dodge with **Shift**. Move the
mouse to look around and press **F** to melee in that direction. **Left/right
mouse** fire primary/secondary. **Middle mouse** recenters, **R** reloads,
**Esc** pauses (Enter also pauses), and open **Equipment** from the pause ring; **Tab** is Back/close.
See the full binding list in [PORT.md](PORT.md#keyboard-and-mouse).

Input can be recorded and replayed for regression testing with
`TOOHUMAN_INPUT_RECORD=<path>` and `TOOHUMAN_INPUT_REPLAY=<path>`; see
[PORT.md](PORT.md) for the format. Ready-made campaign checkpoints and input
recordings are kept in [checkpoints/](checkpoints/) and
[recordings/](recordings/), each with an index; restore a checkpoint with
`./tools/restore_checkpoint.sh <name>`.

## Project documentation

- [PORT.md](PORT.md) — port architecture, build notes, configuration and runtime instructions.
- [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md) — tracked playability/bug-fix backlog: RPG-system verification, anomalies, guest-function watch list and test recipes.
- [DEVLOG.md](DEVLOG.md) — chronological development history, findings and unresolved bugs.
- [FEASIBILITY.md](FEASIBILITY.md) — initial technical feasibility analysis.
- [Recompilation manifest](port/toohuman_manifest.toml) — ReXGlue configuration and manually identified guest functions.
- [Project metadata](.recomp.json) — recompilation directory listing metadata.

## Contributions

The project is not accepting outside contributions or pull requests at this time.

## Legal and distribution

This is an independent fan-made preservation and compatibility project. It is not affiliated with or endorsed by Silicon Knights, Microsoft or the original rights holders.

The repository does not provide the original game or its assets. Users must supply their own copy; generated recompilation output is excluded from version control. Too Human and its associated intellectual property remain the property of their respective rights holders.

## Credits

- **[thextictac](https://github.com/thextictac)** — project maintainer.
- **[ReXGlue](https://github.com/rexglue/rexglue-sdk)** — static recompilation SDK and runtime.
- **Silicon Knights** — original game development.
