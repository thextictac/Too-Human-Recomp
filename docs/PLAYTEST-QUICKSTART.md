# Playtest quickstart (interactive DeepSeek session)

For one-command startup, monitoring, maps and route planning, use the
[campaign tools](CAMPAIGN-TOOLS.md). Choose one startup method per session.
The manual steps below use a separate FIFO keeper.

## Check the starting point offline

The [handoff](DEEPSEEK-HANDOFF.md) uses a local World Serpent snapshot.
On another machine, use a [bundled checkpoint](../checkpoints/README.md)
and your own build with `check_save`. For example, from the repository root
after building the [native checks](../PORT.md#offline-checks) run

```bash
th_profile=07-frozen-plaza
th_build="$PWD/port/out/build/linux-amd64-release"
python3 tools/campaign.py resume --build "$th_build" --profile "$th_profile" --base "$(mktemp -d /tmp/toohuman-preview.XXXXXX)"
```

This validates the profile without starting Xvfb or the game. Set the
desired profile and build again before a live session.

## Start a copied session manually

Set `th_profile` and `th_build` from the [campaign handoff](DEEPSEEK-HANDOFF.md).
Run the blocks in the same Bash shell from the repository root. The runner
copies the profile into a new directory and uses Xvfb. Health lock is enabled
for this assisted run.

```bash
: "${th_profile:?set th_profile from the handoff}"
: "${th_build:?set th_build from the handoff}"

export TOOHUMAN_BUILD_DIR="$th_build"
export SDK_LIB="$th_build"

# New directory every session: contains run/, stdin, out.log and the copied profile.
BASE=$(mktemp -d /tmp/toohuman-session.XXXXXX) || exit 1
export BASE
printf 'Session %s\n' "$BASE"
th_fifo="$BASE/stdin"
mkfifo "$th_fifo" || exit 1
touch "$BASE/out.log"

# FIFO keeper: hold the write end open for the whole session. Without it the
# session reads EOF as soon as a one-shot client exits and shuts down.
( exec sleep infinity >"$th_fifo" ) &
th_keeper=$!

python3 tools/playtest.py session "$th_profile" \
  --output "$BASE/run" \
  --screenshots milestones --telemetry --lock-health \
  <"$th_fifo" >"$BASE/out.log" 2>&1 &
th_pid=$!

# Wait for the session's "ready" event before sending input.
until grep -q '"status": *"ready"' "$BASE/out.log"; do
  if ! kill -0 "$th_pid" 2>/dev/null; then
    kill "$th_keeper" 2>/dev/null || true
    tail "$BASE/out.log"
    exit 1
  fi
  sleep 1
done

# Client wrapper: always pass the same --base (run/, stdin, out.log).
th_ap() { python3 tools/playtest_autopilot.py --base "$BASE" "$@"; }
```

## Continue and navigate

Use one client at a time. Keep the keeper running so short-lived clients
can disconnect without closing the session. Inspect each new frame before
sending the next menu input. At the title screen use `th_ap tap start`.
When Continue Campaign is highlighted use `th_ap tap a`.

```bash
th_ap shot --fresh
th_ap state
th_ap nearby
```

Use positions only when status is `playing` and `sample_age_seconds` is
below one second. Milestone mode keeps every step and telemetry record.
Plain `shot` returns the most recent saved frame, which can be old.

For a short leg, set `x` and `y` to a nearby waypoint on the same floor.

```bash
th_ap goto "${x:?set waypoint x}" "${y:?set waypoint y}" --tol 100 --cycles 6 --max-polls 12
th_ap shot --fresh
```

If movement stops, check for a wall, lift, combat or a change in floor
height. Use the [tracking example](DEEPSEEK-HANDOFF.md) at the upper arena.

## Save and verify

```bash
th_ap save
th_ap shot --fresh
```

Check `saved_files` and `save_verification`. The staged build includes
`check_save`, so the runner verifies each changed campaign file before
reporting success. With other builds, `stable_write_only` means the runner
could only verify a stable file write. For an independent read-only check
of the campaign slots, run

```bash
"$th_build/check_save" "${TOOHUMAN_GAME_DATA_ROOT:-extracted}" \
  "$BASE"/run/profile/*/4D5307DE/00000001/TH1_SaveGame*/savegame.txt
```

A valid old save can still pass this check. Confirm a new write before
closing. If a dialog remains, inspect it. B cancels SAVE & QUIT.

## Back up and close after saving

After confirming a fresh campaign write, publish a checked snapshot.

```bash
store="$HOME/.local/share/kilo/toohuman-campaign-checkpoints"
python3 tools/campaign.py checkpoint --store "$store"
```

Check for `snapshot_created`. The following shutdown commands apply only
to the manual keeper started above. Sessions launched with `campaign.py
resume` use `python3 tools/campaign.py close --execute` instead.

```bash
kill "$th_keeper" 2>/dev/null || true
wait "$th_pid"
cat "$BASE/run/summary.json"
```

Closing the keeper lets the runner read EOF, stop its launcher and Xvfb,
and write the summary. If needed, SIGTERM to the runner also requests
cleanup. Preserve the verified `$BASE/run/profile` in a new snapshot
directory before removing temporary files. A cold reload of another copy
is the test for where Continue will actually spawn.
