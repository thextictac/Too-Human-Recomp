# Campaign tools for DeepSeek

Run from the repository root. Each command prints JSON. Use `--base DIR` or
export `BASE` once for the directory containing `run/`, `stdin` and `out.log`.
Only `resume`, `advance`, `combat` and `close` can start, drive or stop the
game. They preview unless given `--execute`. The other commands inspect
files or create artifacts.

## Choose the right directory

| Input | What it contains |
| --- | --- |
| `--base DIR` | Session root with `run/` and, for interactive sessions, `stdin` and `out.log` |
| `atlas --merge DIR/run` | Extra recording directory with `steps.jsonl` |
| `resume --profile PROFILE` | A [bundled checkpoint name](../checkpoints/README.md) or a profile directory containing a campaign slot |
| `checkpoint --store STORE` and `resume --latest STORE` | Parent of the published snapshots, outside the active profile |

For a machine without the local Ice Forest recordings, start with the
[offline profile check](PLAYTEST-QUICKSTART.md#check-the-starting-point-offline).
The [recordings guide](../recordings/README.md) explains raw input traces
and JSON recipes.

## Review a previous run offline

This example uses the local Ice Forest recordings while they remain in
`/tmp/kilo`. Supply another session directory if they have moved. Keep the
new output directory for the next session.

```bash
review=$(mktemp -d /tmp/toohuman-review.XXXXXX) || exit 1
python3 tools/campaign.py --base /tmp/kilo/ch2-run28 watch
python3 tools/campaign.py --base /tmp/kilo/ch2-run23 diagnose
python3 tools/campaign.py --base /tmp/kilo/ch2-run28 atlas \
  --merge /tmp/kilo/ch2-run23/run --output "$review/atlas.json" \
  --start 10 --end 110 --plan "$review/first-leg.json"
python3 tools/campaign.py --base /tmp/kilo/ch2-run23 minimap \
  --atlas "$review/atlas.json" --step 5368 --radius 2400 --output "$review/arena.png"
python3 tools/campaign.py --base /tmp/kilo/ch2-run28 advance "$review/first-leg.json"
python3 tools/campaign.py --base /tmp/kilo/ch2-run28 replay --output "$review/replay.json"
```

- **watch** reports recent repeated inputs, unchanged enemy HP, stale
  telemetry or long pauses. An exited run uses its summary time to estimate
  the idle period. Check `summary_status` separately from the tool's `ok`.
- **diagnose** links guest errors to the nearest recorded step, using
  screenshot modification times for older sessions. Check the reported time
  difference and uncertainty. A manifest or generated symbol match alone
  cannot verify the running binary. Run 23's call to `0x824D6DD0` falls
  near step 9069. Run 28 exited with a failed summary and no such call.
- **atlas** retains separate tracks, flags, encounters and stationary
  intervals. It refreshes the primary run on subsequent calls with the same
  output path. Merge each extra run only once. Export short, contiguous
  ranges using inclusive step numbers. A stationary interval can be combat.
  Run 28 has breaks at 706, 2053 and 2235. Inspect both ends before
  continuing. Recorded positions alone cannot prove a walkable path.
- **minimap** draws facing, nearby enemies, their height relative to the
  player, destructible cells and paths. Omit `--step` for current telemetry.
  Add `--objective X Y` to mark a known location. Rendering requires Pillow.
- **replay** writes a controller recipe for `python3 tools/playtest.py run
  RECIPE --screenshots milestones --telemetry` when launching is appropriate.
  It removes recorded decision time during gameplay, keeps explicit waits
  and loading delays, and inserts map and newly observed flag checks.
  Older recordings preserve delays by default. `--legacy-delay-cap 2` can
  shorten intentional waits. Check warnings before using a recipe. Development
  turns and teleports are outside the controller stream. A slice made with
  `--start-step` and `--end-step` still loads the original checkpoint.
  The example exports a candidate leg for review. No live replay is implied.

## Start one isolated session when asked to play

Use the profile and build from the [handoff](DEEPSEEK-HANDOFF.md). Keep the
following variables in the same Bash shell. The example enables assisted
health lock. Omit `--lock-health` when testing ordinary damage or death.

```bash
export TOOHUMAN_BUILD_DIR="${th_build:?set th_build from the handoff}"
export SDK_LIB="$TOOHUMAN_BUILD_DIR"
BASE=$(mktemp -d /tmp/toohuman-session.XXXXXX) || exit 1
export BASE
store="$HOME/.local/share/kilo/toohuman-campaign-checkpoints"
th_ap() { python3 tools/playtest_autopilot.py --base "$BASE" "$@"; }
python3 tools/campaign.py resume --profile "${th_profile:?set th_profile from the handoff}" \
  --lock-health --execute --wait-ready
```

The launcher checks campaign slots with `check_save`, starts the runner on
Xvfb with a copied profile and keeps its FIFO open between calls. It skips
old logs and archived telemetry. Use the returned screenshot and wait for
`outcome=ready`. On a timeout inspect `$BASE/out.log` before another launch.
Only send `th_ap tap start` on the title screen and `th_ap tap a` when
Continue Campaign is highlighted. Inspect `th_ap shot --fresh` between inputs.

## Drive a short leg

Use one controller client at a time. A read-only watcher can run alongside
it. It returns on a warning, session exit or timeout and never kills the game.

```bash
python3 tools/campaign.py watch --watch 60 &
th_ap state
python3 tools/campaign.py combat
python3 tools/campaign.py minimap --output "$BASE/start.png" --radius 3000
```

`th_ap nearby [--radius N]` is read-only. It returns one sample with player
`health`, `max_health` and `damage_events`, and for each hostile or cell its
`ptr`, `vt`, `hp`, `max` (when reported), `range_xy`, `dz`, `yaw` and any
reported damage fields (`damage_884`, `damage_c64`, `mask`). A zero damage
field does not prove immunity. Compare `hp` across fresh samples.

Compare the current map, XYZ and screenshot with the proposed route.
The preview only validates the plan. Execution of an atlas plan requires a
start within 600 horizontal units and 300 vertical units. It checks the
final floor as well. Prefer one or two nearby waypoints on the same floor,
then inspect `state` and a fresh frame before extending. Plans store XY.
`--tolerance` (default 120), `--max-batches`, `--cycles-per-batch` and
`--max-polls` bound each leg. A hand-written plan takes this form.

```json
{"version":1,"checkpoint_map":"w02_11_Tree_Forest_pers","waypoints":[[-156533,-152670],[-156669,-152567]]}
```

For manual routes, `th_ap follow X1 Y1 X2 Y2` accepts a short overshoot
when the drive crosses the intermediate waypoint within `--via-tol`.
The last point and standalone `goto` require arrival within `--tol`.
`advance` uses the same crossing check with its own `--tolerance`. Look
for `crossed` in the per-waypoint result. A fresh position must remain
within that tolerance of the crossing endpoint after combat. The last
waypoint still requires arrival within the requested radius.
If the trail doubles back, inspect the minimap before retrying.

Use `advance` for movement or `combat` for a separate encounter. Add
`--combat` to `advance` for automatic combat between movement batches.
Combat keeps the same target while it remains in range and within the
height limit. After two consecutive melee bursts dealing at most 2 HP
each, it tries aimed RT fire even at point-blank range. It can use
development yaw control and checks aim again after recentering.
`combat --execute --ruiner` spends one round tapping RB at the first
close target. A local clear requires two fresh samples with no hostiles
in range. Check gates and objective flags separately.

```bash
python3 tools/campaign.py advance "$review/first-leg.json" --max-batches 4 --execute
th_ap shot --fresh
```

If an enemy is in range, inspect `th_ap nearby` before using
`python3 tools/campaign.py combat --rounds 6 --execute`. Use `nearby` for
pointers and health before `track VT`, which follows one hostile, reaims
and fires until HP drops. Add `--ptr PTR` from `nearby` when several actors
share `VT`. For example, `th_ap track 0x82196288 --ptr 0x42548c00` selects
one actor from run 31b. Read both values from the current session.

Check the JSON `outcome` even on exit code zero. Only `hp_dropped`
confirms damage. `probable_kill` means the actor was absent from two
advancing samples immediately after fire. `yaw_unsettled` means one
recenter and retry failed. Both return zero so a caller can inspect
`nearby` and decide whether to continue. Other outcomes return nonzero.

On a stall, height mismatch, map change or flag change, inspect the latest
state and frame before choosing the next leg. A plan can set an optional
`flag` starting with `GAME_F_` or `CHK_` to require that progress marker.

## Stopping at a checkpoint

The runner controls gameplay only. A session summary of `complete` means
the runner finished cleanly. The campaign objective may still be open.
After the save, snapshot and shutdown steps below, record the snapshot
path, build, last verified map, unresolved trigger and next check in the
handoff. Use the host's Goal pause control when available and requested.
If the host only supports complete or blocked, leave unfinished work open.

## Preserve progress and finish

```bash
th_ap save
th_ap shot --fresh
```

Check for a new write in `saved_files` and verify `save_verification` as
described in the [quickstart](PLAYTEST-QUICKSTART.md#save-and-verify).
Then preserve a verified copy.

```bash
python3 tools/campaign.py checkpoint --store "$store"
```

For both snapshot and watch mode, `--build DIR` takes precedence. Otherwise
the tool looks for a local build under `port/out` using `run/launcher.log`,
then falls back to `TOOHUMAN_BUILD_DIR` or the launcher default. The JSON
result includes the selected build. If the checker is missing, pass
`--build port/out/ws-lift-20270101` if that directory contains an
executable `check_save`. Set `TOOHUMAN_GAME_DATA_ROOT` for external game data.

To monitor future changed writes, run `checkpoint --store "$store" --watch
600` in another shell with the same environment. It checks stable save
bytes before publishing new snapshots. Neither mode initiates a game save.
A successful check can still be an older checkpoint.

After a confirmed save and backup, request shutdown and check the summary.

```bash
python3 tools/campaign.py close --execute
python3 tools/campaign.py watch
```

Closing does not save. Wait for `$BASE/run/summary.json` before treating
cleanup as complete. For the next session choose a fresh `BASE` and use
`resume --latest "$store"` to preview the newest snapshot that still passes
hash and native validation. Only a cold reload of a copy confirms the
actual spawn and persisted progress.
