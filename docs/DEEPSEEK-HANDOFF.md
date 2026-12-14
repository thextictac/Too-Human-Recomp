# DeepSeek campaign handoff

## Resume in Chapter 2 — Aesir Airport (interactive)

Start in the repository root. Use the durable snapshot
`~/.local/share/kilo/toohuman-ch2-skilled-20261214` (1× `resolution_scale`;
Bio Engineer L9 with `Strong Long Staff of Ensnaring` equipped, `Idunn's Touch`
8/8, `Warrior of the Battle-Oar` 4/10, `Warrior of Tyr's Way` 3/10, 6 skill
points left). It saves in `w00_05_AesirAirport_pers` and cold-reloads in place
at `(-1296.986, 27310.652, -88545.336)`; save SHA-256
`f1c758e39163aafb2243b61fb45551a2ac07e778c75ffb57d32f20dbec62ed09`.
The runner copies the whole profile into a new session directory.

```bash
th_profile="$HOME/.local/share/kilo/toohuman-ch2-skilled-20261214"
th_session=$(mktemp -d /tmp/toohuman-ch2-aesir.XXXXXX)
th_build="$PWD/port/out/grndl-fix-20261214"
TOOHUMAN_BUILD_DIR="$th_build" SDK_LIB="$th_build" \
  ./tools/playtest.py session "$th_profile" --telemetry --lock-health \
  --output "$th_session/run"
```

On a heavily loaded shared host, add `TOOHUMAN_MIN_SWAPS=4` and optionally
`TOOHUMAN_XVFB=/path/to/unique-Xvfb-copy` (the default remains `Xvfb`). The
build staged in `port/out/grndl-fix-20261214` includes the GRNDL-1 thunk fix.
If rebuilding `toohuman`, run `tools/install_runtime.sh` first or the link uses
the stale SDK runtime.

Select **Continue Campaign** if the session opens on the title. Verify the
first playing telemetry sample reports `w00_05_AesirAirport_pers` and the
position above before moving.

Send one JSON command per line. Use `{"observe":true}` to get a fresh
screenshot before making a decision. With the FIFO autopilot, keep `run/`,
`stdin`, and `out.log` under a common `--base` directory. Use `shot --fresh`
for a new capture and `state` for live telemetry. Keep one input writer active.
Use the recorded route as a reference and save short segments with explicit
checks as you verify them.

**Harness timeout caveat (Session 81).** On the loaded host the game ran at
~2.5–10 fps. `tools/playtest.py` input steps default to a
`max(20, polls/15)` second timeout, so 54–70-poll autopilot bursts exceeded
20 s and the runner aborted and closed the game gracefully (not a crash).
Before long navigation, add explicit step timeouts to `Session.move`/scripts
and cap input bursts at ≤12–20 polls. `go_to` also overshoots on ramps.

## Aesir navigation notes (Session 81)

- Spawn is on the upper walkway at `z≈-88545`; the glowing circular landing
  pad is at `z≈-88600`. The raised parapet/rim (`z≈-88570…-88521`, e.g.
  `(-2050,26800)`) is decorative and dead-ends.
- The narrow strip with green glass panels / “001” kiosk at `z≈-88545` is
  separated from the patterned floor by a wall at `x≈-2940` for
  `y≈27370–27690`.
- The lower plaza is at `z≈-88677.7` around `(-1300, 26440)`; continue south
  to the terrace at `(-1315, 25733, -88678)` and steps south (`z≈-88727`,
  around `(-1298, 25123)`).
- The **wide ramp on that lower terrace is the intended route up into the
  central hall** (not yet walked as of Session 81). Key views:
  `/tmp/kilo/campaign7/run/frame-1503.png` and `frame-1524.png`; wiki map
  `/tmp/kilo/aesir_map.jpg`.
- Movement is camera-relative. `face` sets pawn yaw but not the camera;
  `ly+` walks forward once the camera is behind the pawn. Use short capped
  steps, basis-solved probes, or raw forward bursts; `go_to` thrashes/overshoots
  on ramps.

## Next checks

1. **Aesir hub and Ice Forest.** Walk the lower-terrace ramp into the central
   hall. Follow the walkthrough (Aesir ~lines 365–440): meet the cybernetics
   lab head, choose an alignment, explore the lab/computers/obelisk, use the
   directory orb, visit the Feasting Hall and Heimdall's Office, then board the
   ship for Ice Forest. Verify the alignment choice and map/travel, then
   manually save in interactive Ice Forest, cold-reload that copied profile,
   and confirm it resumes in playable Ice Forest with the expected checkpoint
   map (AN-7). Record the save hash, reload location, and timed log events.
2. **Fix the harness timeout** in `tools/playtest_autopilot.py`: explicit
   per-step `timeout` and capped input bursts before long navigation.
3. **Remaining RPG checks:** RPG-2 equipment damage delta, RPG-4/5 STATS and
   ADV.COMBAT screens, RPG-6 loot/insert/salvage, RPG-8 armor/rune/ability
   slots. Equipment change and skill allocation persistence are already
   verified (Session 81).
4. Watch for `port-discovery` unregistered calls and `guest_faults` on every
   new screen/zone; register any new thunk addresses and update
   [KNOWN-ISSUES](KNOWN-ISSUES.md).
5. Do not regress the GRNDL-1 fix, Chapter 2 save/reload, or the verified
   pause-ring/equipment/skills flows.

If a puzzle or encounter stalls, capture the screen and check the position,
enemy state, and flags before retrying. Use the smallest failing segment to
compare builds. Keep the goal's no-teleport-for-navigation rule: use teleports
only as development diagnostics, not to advance the campaign.

## References for debugging

- [Development log](../DEVLOG.md) Sessions 78–81: facing/well dispatch,
  GRNDL-1 thunk fix and boss kill, Chapter 2 RPG checks, Aesir map and timeout
  root cause.
- [Known issues](KNOWN-ISSUES.md) — AN-8 GRNDL-1 fixed; AN-7 Ice Forest save
  still to verify; guest dispatch watch list and §6 timeout diagnostic.
- [Archived walkthrough](reference/too-human-walkthrough-retro-game.md) —
  Aesir around lines 365–440; Hall of Heroes around lines 312–361.
- Evidence screenshots: `/tmp/kilo/campaign7/run/frame-1503.png`,
  `frame-1524.png`, `frame-0833/0837/0951/1117/1324.png`; GRNDL fight in
  `/tmp/kilo/campaign6/run/`; timeout log
  `/tmp/kilo/campaign9/run/logs/launch-3cl0sn3n/toohuman.log`.
- Snapshots: `toohuman-ch2-skilled-20261214` (current),
  `toohuman-ch2-aesir-20261214` (pre-equipment arrival),
  `toohuman-w01_11-grndl-20261214` (fight start),
  `toohuman-w01_11-grndl-fight-20261214` (engaged boss).
