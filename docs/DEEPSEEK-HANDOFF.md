# DeepSeek campaign handoff

## Resume in Chapter 2 — Ice Forest (interactive)

Start in the repository root. The latest durable snapshot is
`~/.local/share/kilo/toohuman-ch2-iceforest-arena-20261216` (1×
`resolution_scale`; Bio Engineer L9, health 1155, 32 game flags,
`checkpoint_map w02_05_Tree_Forest_pers`). It was manually saved at the end of
Session 83 at `(-204429,222140,30114.5)` inside the internal arena reached from
the upper terrace, with save SHA-256
`714a5d0489304d1fbb254785c26a164a7f15b2905adb77f09c339482cbb02eeb`.
**Cold Continue Campaign reload of this arena save has not yet been tested**;
verify the map, position and flags on the first playing sample. Also preserve
`~/.local/share/kilo/toohuman-ch2-iceforest-rung2-20261215` (save SHA-256
`53ff23457aca9b7129306bc884396447dfc62fd6768ca45908396798226641c5`), which
loaded to `playing` in `w02_05_Tree_Forest_pers` at
`(-117150.12,-24072.611,16358.916)`, health 1155, at the start of Session 83
and remains the verified fallback. The older
`~/.local/share/kilo/toohuman-ch2-iceforest-20261215` snapshot (save
`1579aebd…b2433`) cold-reloaded to `w02_00_Tree_Forest_c_pers` at
`(108973.5, 67238.0, 90.0)`, health 1072, with zero guest faults,
unregistered calls or `port-discovery` lines. The runner copies the whole
profile into a new session directory.

```bash
th_profile="$HOME/.local/share/kilo/toohuman-ch2-iceforest-arena-20261216"
th_session=$(mktemp -d /tmp/toohuman-ch2-iceforest.XXXXXX)
th_build="$PWD/port/out/grndl-fix-20261214"
TOOHUMAN_BUILD_DIR="$th_build" SDK_LIB="$th_build" \
  ./tools/playtest.py session "$th_profile" --telemetry --lock-health \
  --output "$th_session/run"
```

If the arena save does not reload cleanly, substitute
`toohuman-ch2-iceforest-rung2-20261215` for `th_profile`. On a heavily loaded
shared host, add `TOOHUMAN_MIN_SWAPS=4` and optionally
`TOOHUMAN_XVFB=/path/to/unique-Xvfb-copy` (the default remains `Xvfb`). The
build staged in `port/out/grndl-fix-20261214` includes the GRNDL-1 thunk fix.
If rebuilding `toohuman`, run `tools/install_runtime.sh` first or the link uses
the stale SDK runtime.

At the title, press **START**, wait for the main menu, then choose **Continue
Campaign** (highlighted by default) and press **A**. Verify the first playing
telemetry sample reports the expected map/health and a known position before
moving; for the arena snapshot confirm whether it resumes in the arena, at the
upper terrace, or at the zone checkpoint and record the result.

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

## Ice Forest notes (Session 83)

- Run9 started from the rung2 snapshot, cleared the landing wave (autosave
  `503a4921…74d6` at 2026-12-15 23:54:46), then progressed through the
  red-mirror plaza, bridge wave and fire arena (two copper mechs plus a
  dormant dark elf) and climbed the purple-beam pylons to the upper terrace at
  `(-133159,-35751,17796)`.
- After clearing the terrace spider/golden-warrior wave, melee at the
  hull/lift doorway `(-134312,-36167)` produced a green **A** prompt. Pressing
  **A** teleported to `(-204424.3,222368.6,30086.3)`, whose geometry/spawn
  matches `w02_arena01_pers` (secret-arena map hypothesis; unverified).
- In that internal arena, ~25 golden warriors (`0x820f5640`) were cleared and
  no hostiles remained. RT pushes at `0x6691420f` rec0
  `(-200349,224377)` and the medallions `(-201913,223395)` /
  `(-199997,222747)` did not trigger a pose/VFX/flag change; west and
  side-room blue doorways near `(-205018,222438)` / `(-204273,222137)` did
  not transition. `checkpoint_map` stayed `w02_05_Tree_Forest_pers`.
- Offline package scans (`/tmp/kilo/re_w0205`, `/tmp/kilo/re_w02c3`,
  `/tmp/kilo/re_w0104`, `/tmp/kilo/re_w0109`, `/tmp/kilo/re_w0112`) found
  `w02_arena01/02` matching our internal coordinates with `0x6691420f`
  records, six `0xc647956e` portals in `w02_arena01_DC01`, 723 `0x63df772e`
  trigger volumes, and no `0x247af574`; `w02_c3_*` instead has lush
  forest/cyberspace art plus seven `0x247af574` records in `w02_c3_C00` and
  `0x6691420f` pads in several `w02_c3_*` areas. Re-verify the upper-terrace
  well/door route on the next run rather than repeating the arena doorway
  attempts; do not use teleport to advance navigation.
- The pause-ring Save Game action again returned "could not verify the Save
  Game confirmation" while the English confirmation dialog was open; pressing
  **A** confirmed it and wrote save hash `714a5d04…02eeb`. Run9 had zero guest
  faults and 7 unregistered `port-discovery` calls (AN-9 recurrence plus new
  AN-10 addresses). Processes were stopped after snapshotting; cold reload of
  the arena save is untested.

## Next checks

1. **Verify cold reload and continue Ice Forest.** First test the new arena
   snapshot `toohuman-ch2-iceforest-arena-20261216` (see resume section), then
   continue through the Ice Forest campaign; re-verify the upper-terrace
   well/door route instead of the internal-arena doorways. Look for new
   `port-discovery` unregistered calls, guest faults, or save/checkpoint issues
   and record them in [KNOWN-ISSUES](KNOWN-ISSUES.md).
2. **Watch AN-9 and AN-10.** AN-9 `0x82EBE340` recurred once in Session 83 at
   the first landing autosave; AN-10 lists six new addresses from run9
   (`0x82529290/A0/B0`, `0x8235C2D0/E0`, `0x826527C0`). Gameplay and reloads
   were unaffected, but disassemble/register them if they recur or have visible
   effects.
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

- [Development log](../DEVLOG.md) Sessions 78–83: facing/well dispatch,
  GRNDL-1 thunk fix and boss kill, Chapter 2 RPG checks, Aesir map and timeout
  root cause, Aesir→Docking Bay→Ice Forest route, Ice Forest save/reload, and
  Session 83 upper-terrace/internal-arena progress and save.
- [Known issues](KNOWN-ISSUES.md) — AN-8 GRNDL-1 fixed; AN-7 Ice Forest save
  resolved; AN-9 unregistered call recurred in Session 83; AN-10 new Ice Forest
  unregistered calls; guest dispatch watch list and §6 timeout diagnostic.
- [Archived walkthrough](reference/too-human-walkthrough-retro-game.md) —
  Aesir around lines 365–440; Ice Forest follows; Hall of Heroes around
  lines 312–361.
- Evidence screenshots: `/tmp/kilo/ch2-run5/run/frame-13343.png`–`frame-13418.png`
  (Ice Forest transition, save dialog and gameplay); `/tmp/kilo/ch2-run6/run/frame-0016.png`
  (cold-reload gameplay); `/tmp/kilo/ch2-run9/run/frame-10358.png`–`frame-10360.png`
  (confirmation dialog and save confirmation); older Aesir evidence in
  `/tmp/kilo/campaign7/run/` and GRNDL fight in `/tmp/kilo/campaign6/run/`.
- Evidence logs: `/tmp/kilo/ch2-run5/run/logs/launch-7n08jukq/toohuman.log`
  (departure cinematic, one AN-9 unregistered call),
  `/tmp/kilo/ch2-run6/run/logs/launch-932eg_zh/toohuman.log` (cold reload, zero
  faults/unregistered calls), and
  `/tmp/kilo/ch2-run9/run/logs/launch-235jz_qz/toohuman.log` (Session 83,
  zero guest faults, 7 unregistered calls). Final run9 state JSON:
  `/tmp/kilo/ch2-run9/player-state-at-close.json`.
- Snapshots: `toohuman-ch2-iceforest-arena-20261216` (current, cold reload not
  yet verified), `toohuman-ch2-iceforest-rung2-20261215` (verified Session 83
  start in `w02_05_Tree_Forest_pers`), `toohuman-ch2-iceforest-deep-20261215`,
  `toohuman-ch2-iceforest-20261215` (verified `w02_00` reload),
  `toohuman-ch2-lobby-20261215`, `toohuman-ch2-cyberlab-20261215`,
  `toohuman-ch2-skilled-20261214`,
  `toohuman-ch2-aesir-20261214` (pre-equipment arrival),
  `toohuman-w01_11-grndl-20261214` (fight start),
  `toohuman-w01_11-grndl-fight-20261214` (engaged boss).
