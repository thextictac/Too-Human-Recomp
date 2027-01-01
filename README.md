# Too Human Recomp

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Platform](https://img.shields.io/badge/platform-Linux-blue)
![Recompilation](https://img.shields.io/badge/recompilation-ReXGlue-informational)

An unofficial native Linux port of **Too Human** (2008) for Xbox 360.
[ReXGlue](https://github.com/rexglue/rexglue-sdk) translates the original
PowerPC executable into native code for x86-64. The runtime provides Xbox
services, Vulkan rendering and SDL audio.

**Source build required.** You need your own extracted USA retail disc.
The project is still in development. A start-to-finish playthrough remains
unverified.

[Build](#building-from-source) · [Controls](#playing-and-configuration) ·
[Known issues](docs/KNOWN-ISSUES.md) · [Playtest tools](docs/CAMPAIGN-TOOLS.md) ·
[Development log](DEVLOG.md)

## Current status

**January 1, 2027 · World Serpent.** Assisted testing cleared Ice Forest
and reached the Well Control Room. Run 34 reloaded a phase-two save there,
then recorded the second well and Walk on Water flags. Both appeared after
the latest verified manual save. A cold reload of that save is still pending.

| Area | Verified on the Linux development machine |
| --- | --- |
| Startup | Intro video, audio, title screen, character creation and Continue Campaign |
| Hall of Heroes | Movement, combat, wells, GRNDL-1 defeat and transition into Chapter 2 |
| Ice Forest | Tree push, roof collapse, hidden arena, C3 arena, forest well and golden Lift gate through `w02_11`, all elevated Hod damage phases, final ground fight, post-boss cutscene and transition to `w00_03_AesirC3Shrine_pers` |
| World Serpent | Aesir C3 shrine through Aesir Junction/bridge and Airport approach to `w03_02_c3_entrancewell_pers`; well journey and Cyberspace Push; walkway collapse, `w03_03_c3_turbinebarracks_pers`, upper chamber, lower reinforcement squads and transition to `w03_04_c3_wellcontrolroom_pers` |
| Saves and menus | Manual saves and several autosaves reload. The verified post-boss autosave cold-reloaded into the Aesir shrine with `GAME_F_ICE_FOREST_DONE`; run 34 loaded `w03_04_wellcontrolroom_pers` with `CHK_WORLD_SERPENT_1`. The upper-room save passes native `check_save`. A weapon change and a skill allocation survived a cold restart. A save/reload softlock remains at the Turbine lower checkpoint mid-encounter (see known issues). Some menu script errors remain. |
| Controls and graphics | Keyboard, mouse, controller input and the F4 settings overlay. The development machine has reached 60+ fps at 2× internal resolution in tested scenes. |
| Other platforms | Untested |

Some development runs used health lock and direct facing controls.
Position jumps in recorded routes still need review. Continue Campaign
restores a game checkpoint, which can be earlier than the last observed
position. See the [campaign handoff](docs/DEEPSEEK-HANDOFF.md) for evidence
and the [verification backlog](docs/KNOWN-ISSUES.md) for open gameplay,
rendering, menu and performance checks.

## Project goals

Preserve the original game logic and make it run reliably on modern hardware.
Campaign testing exercises rendering, audio, physics, input, saves and RPG
systems. Short, repeatable tests help isolate guest calls, crashes, stalls and
frame pacing regressions.

## Building from source

### Requirements

- Linux x86-64 with a Vulkan-capable GPU, X11 or Xwayland, and Python 3.11+
- An Xbox 360 disc extraction utility such as `extract-xiso`
- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) at `bd833a2a` (0.10.1)
  with the [runtime patch](patches/rexglue-runtime-patches.patch)
- Clang with C++23 support, CMake 3.25+ and Ninja. The preset looks for
  `clang-20` and `clang++-20`. The development build used LLVM 23 with shims.
- Optional tooling uses OpenSSL development files for `check_save`, Xvfb and
  scrot for isolated sessions, Pillow for image checks and maps, and pytest
  for the offline suite.

### Prepare the game and SDK

```bash
git clone https://github.com/thextictac/Too-Human-Recomp.git
cd Too-Human-Recomp
```

Extract the full game into `extracted/` at the repository root. Linux paths
are case-sensitive. Rename `Default.xex` to `default.xex` if necessary.
The USA executable used for development is 20,135,936 bytes. Verify that
file from the repository root with the following command.

```bash
echo '70c7dbbcde3f63c73c98dcce84d323e89b89df86  extracted/default.xex' | sha1sum --check
```

Follow [SDK setup](PORT.md#build-layout) to patch and install ReXGlue.
Point `sdk` below at that installation. A clean build on a second machine
still needs verification.

### Generate and compile

```bash
sdk=/absolute/path/to/rexglue/install
(
  cd port || exit 1
  cmake --preset linux-amd64-release -DCMAKE_PREFIX_PATH="$sdk" &&
  cmake --build --preset linux-amd64-release --target toohuman_codegen &&
  cmake --preset linux-amd64-release -DCMAKE_PREFIX_PATH="$sdk" &&
  cmake --build --preset linux-amd64-release --target toohuman
)
```

The second configure picks up the generated translation units. The
[manifest](port/toohuman_manifest.toml) supplies the event adapter, script
recovery and additional guest functions. Review the
[code generation notes](patches/generated-code-patches.md) before rebuilding
and run the [offline checks](PORT.md#offline-checks) before gameplay tests.

## Playing and configuration

Start from the repository root. Choose one launcher.

```bash
./run_game_reliable.sh       # retry failed boots, then play until closed
./tools/launch.py            # single attempt with profile audio settings
./tools/launch.py --mute 0   # single attempt with sound muted
```

On a new profile, press **Enter** at the title and **Space** to confirm.
Choose Start Campaign again after device selection and create a character.
Press **F4** to edit bindings, render scale or frame cap. **Save to config**
writes `toohuman.toml` in the active user data directory.

| Default input | Action |
| --- | --- |
| WASD · Space · Shift | Move · jump or confirm · dodge or cancel |
| Mouse · F · I/J/K/L | Look · melee toward camera · directional attacks |
| Left / right mouse · R | Primary / secondary fire · reload |
| Middle mouse or V | Recenter camera |
| Esc or Enter · arrows · Space | Open pause ring · select Equipment or another page · confirm |
| Tab | Back |

See [all bindings](PORT.md#keyboard-and-mouse) and
[configuration](PORT.md#settings-and-customization). Existing customized
profiles can differ from these defaults.

## Project documentation

- [Port guide](PORT.md) covers build paths, launch flags, troubleshooting and tests.
- [Campaign tools](docs/CAMPAIGN-TOOLS.md) covers maps, route planning, combat,
  replay, monitoring, diagnostics and verified snapshots.
- [Manual playtest setup](docs/PLAYTEST-QUICKSTART.md) explains the FIFO runner.
  [AGENTS.md](AGENTS.md) summarizes the workflow for automated playtests.
- [Checkpoints](checkpoints/README.md) and [recordings](recordings/README.md)
  index the bundled Chapter 1 fixtures. Later development saves are local.
- [Known issues](docs/KNOWN-ISSUES.md), [handoff](docs/DEEPSEEK-HANDOFF.md)
  and [development log](DEVLOG.md) track open questions, next steps and evidence.
- [Project metadata](.recomp.json) supplies the project entry on
  [recomp.board](https://recomp.fyi/game/too-human-xbox-360).

## Contributions

The project is not accepting outside contributions or pull requests at this time.

## Legal and distribution

This independent fan project is unaffiliated with Silicon Knights, Microsoft
and the original rights holders. Too Human and its associated intellectual
property belong to their respective owners. The repository excludes the
original game, its assets and generated game code. Supply your own copy.

## Credits

- [thextictac](https://github.com/thextictac) maintains the project.
- [ReXGlue](https://github.com/rexglue/rexglue-sdk) provides the static recompilation SDK and runtime.
- Silicon Knights developed the original game.
