# Too Human Recomp agent guide

Use campaign progress to find and reproduce game bugs. Preserve the original
profile and distinguish observed gameplay, verified save data and inferred
routes. Read the [current DeepSeek handoff](docs/DEEPSEEK-HANDOFF.md) before
resuming. The top section has the latest verified checkpoint, local build,
known blockers and next observations. Older entries describe past runs.

## Campaign tooling update · December 27, 2026

Run `python3 tools/campaign.py --help` from the repository root. Set
`BASE` to the session directory **containing** `run/`, `stdin` and `out.log`,
or pass `--base DIR`. Each command prints JSON. Check the exit code,
`outcome`, warnings and diagnostics. A successful inspection can describe a
failed run. The [campaign guide](docs/CAMPAIGN-TOOLS.md) has complete command
sequences and the [manual quickstart](docs/PLAYTEST-QUICKSTART.md) explains
the runner and FIFO.

| Command | When to use it |
| --- | --- |
| `watch` | Inspect stale telemetry, idle time, repeated inputs, unchanged enemy HP and exit status. `--watch 60` returns on a warning, exit or timeout. It never kills the game. |
| `diagnose` | Group guest errors by signature and caller. Inspect the nearest action, player state and time uncertainty. Older runs use frame timestamps. Check the manifest and generated symbol separately from live behavior. |
| `atlas` | Map recorded tracks, flags, encounters and stationary intervals. Add another session with `--merge DIR/run`. Use `--start N --end M --plan FILE` to extract up to 100 waypoints within one continuous segment. |
| `minimap` | Render a PNG with player facing, recent trail, enemies, HP, height differences and destructible cells. Use `--output FILE`, optional `--atlas FILE`, `--objective X Y` or historical `--step N`. Requires Pillow. |
| `advance PLAN` | Preview a route, then follow short legs with bounded steering recovery. Atlas routes check the starting map, proximity and height, plus the final floor. `--combat` adds encounter checks. Inspect any stall, changed flag, map or pawn before retrying. |
| `combat` | Inspect nearby targets. Execution tracks the same actor, checks damage and vertical separation and requires two fresh empty samples to report a local clear. Confirm the objective separately. |
| `replay` | Compile a controller recipe with idle time removed during gameplay and checks for map and flag transitions. Preserve loading delays and explicit waits. The optional `--legacy-delay-cap` can shorten intentional delays. Review jumps and missing pose commands before running a recipe. |
| `checkpoint --store DIR` | Publish a separate verified snapshot using campaign hashes and native `check_save`. Add `--watch 600` to capture future stable changed writes. Neither mode initiates an in-game save. |

## Session workflow

1. For offline work use recorded files. Launch only when gameplay is requested.
   Check for an existing session first. For a fresh session set `th_profile`
   and `th_build` from the handoff, verify those local paths and use a new
   empty `BASE` outside the source profile. Builds and private snapshots
   are machine-local. See [PORT.md](PORT.md) for build and staging details.
2. `resume --profile "$th_profile"` validates the save. Alternatively,
   `resume --latest "$store"` finds the newest snapshot that still verifies.
   Add `--execute --wait-ready` to launch an isolated copy on Xvfb with
   telemetry, milestone screenshots and a persistent FIFO. Health lock is
   opt-in with `--lock-health`. The runner skips inherited logs and old
   telemetry when copying a profile. Wait for `ready` before menu input.
3. Only `resume`, `advance`, `combat` and `close` take `--execute`. They
   preview by default. Use one controller client at a time. The campaign
   command locks autonomous movement and combat against one another.
   Read-only monitoring can run alongside them.
4. Inspect `python3 tools/playtest_autopilot.py --base "$BASE" shot --fresh`
   before menu actions or a retry. Plain `shot` can return an older milestone.
   Check `state` and `nearby` for fresh playing telemetry before moving.
   Use `goto` for one leg or `track VT --rounds 20` to stop on an HP drop.
   Steering reuses recent calibration across adjacent legs and recalibrates
   on drift. Camera recenter uses LB. Development turns and teleports are
   recorded separately in `run/poses.jsonl` and omitted from controller
   replay. `run/steps.jsonl` now includes `recorded_at` and `idle_seconds`.
5. Use the autopilot `save` action in game. Inspect `saved_files`,
   `save_verification` and the current dialog. A stable write alone is
   weaker evidence than a native check. Avoid confirming SAVE & QUIT by
   accident. Preserve a verified snapshot before `close --execute`, which
   ends the runner without saving. Wait for `run/summary.json`. Only a
   cold reload of another copy establishes the actual spawn and progress.

### World Serpent tooling notes · January 1, 2027

- Use `nearby` to read health, damage events and actor pointers together.
  `track VT --ptr PTR` pins a target in a crowd. Check the JSON result even
  on exit zero. Only `hp_dropped` confirms damage. Recheck `probable_kill`
  and wait for stable footing after `yaw_unsettled`.
- `combat --execute --ruiner` tries RB once at close range. Two weak melee
  bursts trigger aimed RT fire. Verify the gate or reinforcement trigger
  independently of a local clear.
- `follow` and `advance` allow bounded intermediate crossings. Final arrival
  stays strict. On a rotating floor, inspect the trail before retrying.
- `checkpoint` can infer the build from the session launcher log. Specify
  `--build DIR` to override it. Runner shutdown and host Goal status are
  separate. See [stopping at a checkpoint](docs/CAMPAIGN-TOOLS.md#stopping-at-a-checkpoint).

## Earlier Ice Forest evidence and validation

- The stair snapshot reloaded near `(-156550,-152650,34212)` with 1,321 HP.
  Run 28's upper platform position postdates its last save. The atlas
  detected breaks at steps 706, 2053 and 2235. Inspect both sides of each
  break before planning a walking route.
- Run 23's unregistered call to `0x824D6DD0` with LR `0x824E91D4` occurred
  near step 9069. The update registers the five-instruction function and
  expands the destructible-cell scan. Run 30 confirmed live cells, defeated Hod
  and finished Ice Forest without unregistered calls. See the handoff for
  the current World Serpent save and remaining reload checks.
- Offline measurements on the development machine reduced the stair
  profile copy from 356 MB to 2.1 MB with identical campaign and user
  profile hashes. A simulated three-leg walk took 7 inputs instead of 15.
  A two-second legacy cap removed 5,421 seconds of delays from run 28's
  recipe. Live speed and route completion still need measurement.
- Run `python3 -m pytest -q` offline. Set `TOOHUMAN_BUILD_DIR` to a staged
  build containing `check_guest` and `check_save` to include native tests.
  Set `TOOHUMAN_GAME_DATA_ROOT` if the extracted files are outside
  `extracted/`. Also run `ruff check tools/campaign*.py tools/test_campaign*.py`
  and `git diff --check`. Keep local profiles, run artifacts, binaries,
  game data and generated code out of tooling commits.

## Keeping project status current

After verifying a milestone, update the [README](README.md), [handoff](docs/DEEPSEEK-HANDOFF.md),
[issues](docs/KNOWN-ISSUES.md) and [development log](DEVLOG.md) together.
Refresh [`.recomp.json`](.recomp.json) for the
[Too Human listing](https://recomp.fyi/game/too-human-xbox-360). The board
reads the default branch. Validate the file against its
[JSON schema](https://recomp.fyi/schema/v1.json) before publishing.
Keep `original.sha1` tied to `extracted/default.xex`. Put save digests in
the handoff to avoid the board identifying a save as the required game file.
Use the [status definitions](https://recomp.fyi/spec) when changing
`in-progress`.
