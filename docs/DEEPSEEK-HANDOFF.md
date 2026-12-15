# DeepSeek campaign handoff

## Resume in Chapter 2 — Ice Forest (interactive)

Start in the repository root. Use the durable snapshot
`~/.local/share/kilo/toohuman-ch2-iceforest-20261215` (1× `resolution_scale`;
Bio Engineer L9, health 1072). It was manually saved in interactive Ice Forest
with save SHA-256
`1579aebdfebde86be5fffddde202c00ef3e4fd630e464c80244e969fc34b2433`.
Cold Continue Campaign reloads to `playing` in `w02_00_Tree_Forest_c_pers` at
`(108973.5, 67238.0, 90.0)` with enemies, HUD and movement working; the reload
log had zero guest faults, unregistered calls or `port-discovery` lines. The
runner copies the whole profile into a new session directory.

```bash
th_profile="$HOME/.local/share/kilo/toohuman-ch2-iceforest-20261215"
th_session=$(mktemp -d /tmp/toohuman-ch2-iceforest.XXXXXX)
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

At the title, press **START**, wait for the main menu, then choose **Continue
Campaign** (highlighted by default) and press **A**. Verify the first playing
telemetry sample reports `w02_00_Tree_Forest_c_pers`, health 1072 and a
position near `(108973.5, 67238.0, 90.0)` before moving.

Prior snapshots: `toohuman-ch2-skilled-20261214` (Aesir Airport,
`w00_05_AesirAirport_pers`, save `f1c758e3…ed09`),
`toohuman-ch2-cyberlab-20261215`, and `toohuman-ch2-lobby-20261215`.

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

## Aesir navigation notes (Sessions 81–82)

- Hub → Docking Bay 1: from Aesir Hub main hall go **north** to the
  Aesir-logo elevator alcove at `(-1804, 22248, -88880)`, cross the curved
  bridge/ramp north to the Airport lower plaza at
  `(-1266, 26448, -88677.7)` and approach the dropship. The checkpoint map can
  still read `w00_10_AesirJunctionRoom_pers` while physically in the Airport
  until the departure cutscene finishes and sets `w02_00_Tree_Forest_c_pers`.
- The east-side metallic corridor from Hub (`x≈82..1300,
  y≈15717..14880`) descends to a deep obelisk chamber; ride the lift back up
  from its far end. The Hub directory map overlay is the reliable guide.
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

1. **Advance Ice Forest.** Resume from `toohuman-ch2-iceforest-20261215` and
   continue through the Ice Forest campaign; look for new `port-discovery`
   unregistered calls, guest faults, or save/checkpoint issues and record them
   in [KNOWN-ISSUES](KNOWN-ISSUES.md).
2. **Watch AN-9.** The Session 82 departure cinematic into Ice Forest logged
   one `port-discovery` unregistered call (`0x82EBE340`, LR `0x82EBBF70`);
   gameplay and the cold reload were unaffected (zero in the reload log).
   Disassemble/register it if it recurs or affects a later cutscene.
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

- [Development log](../DEVLOG.md) Sessions 78–82: facing/well dispatch,
  GRNDL-1 thunk fix and boss kill, Chapter 2 RPG checks, Aesir map and timeout
  root cause, Aesir→Docking Bay→Ice Forest route and Ice Forest save/reload.
- [Known issues](KNOWN-ISSUES.md) — AN-8 GRNDL-1 fixed; AN-7 Ice Forest save
  resolved; AN-9 new single unregistered call during the departure cinematic;
  guest dispatch watch list and §6 timeout diagnostic.
- [Archived walkthrough](reference/too-human-walkthrough-retro-game.md) —
  Aesir around lines 365–440; Ice Forest follows; Hall of Heroes around
  lines 312–361.
- Evidence screenshots: `/tmp/kilo/ch2-run5/run/frame-13343.png`–`frame-13418.png`
  (Ice Forest transition, save dialog and gameplay); `/tmp/kilo/ch2-run6/run/frame-0016.png`
  (cold-reload gameplay); older Aesir evidence in `/tmp/kilo/campaign7/run/`
  and GRNDL fight in `/tmp/kilo/campaign6/run/`.
- Evidence logs: `/tmp/kilo/ch2-run5/run/logs/launch-7n08jukq/toohuman.log`
  (departure cinematic, one AN-9 unregistered call),
  `/tmp/kilo/ch2-run6/run/logs/launch-932eg_zh/toohuman.log` (cold reload, zero
  faults/unregistered calls).
- Snapshots: `toohuman-ch2-iceforest-20261215` (current),
  `toohuman-ch2-lobby-20261215`, `toohuman-ch2-cyberlab-20261215`,
  `toohuman-ch2-skilled-20261214`,
  `toohuman-ch2-aesir-20261214` (pre-equipment arrival),
  `toohuman-w01_11-grndl-20261214` (fight start),
  `toohuman-w01_11-grndl-fight-20261214` (engaged boss).
