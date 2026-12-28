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

Compare the current map, XYZ and screenshot with the proposed route.
The preview only validates the plan. Execution of an atlas plan requires a
start within 600 horizontal units and 300 vertical units. It checks the
final floor as well. A hand-written plan takes this form.

```json
{"version":1,"checkpoint_map":"w02_11_Tree_Forest_pers","waypoints":[[-156533,-152670],[-156669,-152567]]}
```

Use `advance` for movement or `combat` for a separate encounter. Add
`--combat` to `advance` for automatic combat between movement batches.
Combat can use development yaw control. It requires two fresh samples with
no hostiles within range to report a local clear. Check gates and objective
flags separately.

```bash
python3 tools/campaign.py advance "$review/first-leg.json" --max-batches 4 --execute
th_ap shot --fresh
```

If an enemy is in range, inspect `th_ap nearby` before using
`python3 tools/campaign.py combat --rounds 6 --execute`. On a stall,
height mismatch, map change or flag change, inspect the latest state and
frame before choosing the next leg. A plan can set an optional `flag`
starting with `GAME_F_` or `CHK_` to require that progress marker.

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
