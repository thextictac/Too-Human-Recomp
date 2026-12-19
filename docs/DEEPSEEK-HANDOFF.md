# DeepSeek campaign handoff

## Resume in Chapter 2 — Ice Forest (interactive)

Start in the repository root. The latest durable snapshot is
`~/.local/share/kilo/toohuman-ch2-iceforest-cyberspace-20261219` (Bio Engineer,
health 1174, `checkpoint_map w02_05_Tree_Forest_pers`). It was manually saved
near the end of Session 86 inside Cyberspace at
`(6690.5588,3187.9873,-8.4724)`, with save SHA-256
`50c9ec4460946bda41cebad5047bfdd357880cba8c7bef21d3e971b6b6905925`.
Flags include `GAME_F_IF_WELL_1` and `GAME_F_PUSH_POWER_ACTIVE`; the
Cyberspace tree-push/bridge completion flag is **not** set yet.
**Cold Continue reload of this Cyberspace save has not been tested.** Per AN-6,
a save made in Cyberspace may resume at the well-room entrance and drop a live
third-well flag, so re-enter the well after reload if needed.

Verified fallbacks:
- `~/.local/share/kilo/toohuman-ch2-iceforest-bridge-20261219` (save
  `3f662590…da85`): cold-reloaded in run13 to `playing` at
  `(-139040.11,-33322.453,17769.826)` in `w02_05_Tree_Forest_pers`, health
  1174; platform/canyon waves respawned and the fixed build cleared them.
- `~/.local/share/kilo/toohuman-ch2-iceforest-lower-20261219` (save
  `bf94f007…9d0b`, after the first lower-arena leader/gate progress; reload
  untested).
- `~/.local/share/kilo/toohuman-ch2-iceforest-well-20261217` (save
  `0b7628e7…6150`): reloaded to `(-134110,-36332,17779)` on the upper terrace.
- `~/.local/share/kilo/toohuman-ch2-iceforest-arena-20261216` (save
  `714a5d04…02eeb`): cold-reloaded to the `w02_05` landing start at
  `(-117150,-24073,16359)`, health 1155.
- `~/.local/share/kilo/toohuman-ch2-iceforest-20261215` (save
  `1579aebd…b2433`): verified reload to `w02_00_Tree_Forest_c_pers` at
  `(108973.5,67238.0,90.0)`, health 1072, zero faults/calls. The runner copies
  the whole profile into a new session directory.

```bash
th_profile="$HOME/.local/share/kilo/toohuman-ch2-iceforest-cyberspace-20261219"
th_session=$(mktemp -d /tmp/toohuman-ch2-iceforest.XXXXXX)
th_build="$PWD/port/out/iceforest-thunks-20261219"
TOOHUMAN_BUILD_DIR="$th_build" SDK_LIB="$th_build" \
  ./tools/playtest.py session "$th_profile" --telemetry --lock-health \
  --output "$th_session/run"
```

Use the `iceforest-thunks-20261219` build: it adds the AN-9/AN-10 Ice Forest
thunk registrations on top of `grndl-fix-20261214` (offline tests 10/10).
If the Cyberspace save does not reload cleanly, substitute the verified
`toohuman-ch2-iceforest-bridge-20261219` fallback. On a heavily loaded shared
host, add `TOOHUMAN_MIN_SWAPS=4` and optionally
`TOOHUMAN_XVFB=/path/to/unique-Xvfb-copy` (the default remains `Xvfb`). If
rebuilding `toohuman`, run `tools/install_runtime.sh` first or the link uses
the stale SDK runtime.

At the title, press **START**, wait for the main menu, then choose **Continue
Campaign** (highlighted by default) and press **A**. Verify the first playing
telemetry sample reports the expected map/health and a known position before
moving; for the Cyberspace save record whether it resumes in Cyberspace or at
the well platform.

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

## Ice Forest notes (Sessions 84–86)

- **Arena/terrace:** reloading the arena save spawns at the `w02_05` landing
  start, not inside `w02_arena01`. Attacking the ornate hull wall near
  `(-134267,-36301)` opens the hidden-well chamber shutter; the hidden
  `C3Well` at `(-134651,-36665)` stays sealed behind it once
  `GAME_F_IF_ARENA_5_DONE` is set. That chamber checkpoint activates when
  walking to `(-134486,-36567)`.
- **Platform/bridge route:** the circular disc at `(-142493,-34952)` is the
  destination of the well-source teleport, not a forward launchpad.
  Wave/autosave at `(-143314,-35578)`; checkpoint at `(-139040,-33322)`.
  From the south trail follow the long canyon descent to the lower floor
  (waves spawn along the descent; kill them before moving on).
- **Lower arena gates:** first red forcefield near `(-132207,-37949)` locks
  until all local enemies die. Kill the two `0x821060c8` Assault Pawns and the
  `0x82105460` Darkelf Leader (HP 3826). The Leader is vulnerable only during
  its slam animation (`damage_884` flips to 1; the `0x825051F8`/slot `+0x818`
  thunk fix matters here). After killing it the gate opens. Second red gate
  near `(-140806,-34674)` opens after clearing 6 Ice goblins (`0x82197658`)
  and 6 Exploding goblins (`0x82196c70`). **Autopilot `hostiles()` ignores
  `0x82196c70` via `IGNORE_VTS`**; target them explicitly with custom actor
  filtering. Ice goblins can freeze the player; use gun bursts, reload (`rs`),
  roll/dodge (`b`), jump (`a`), and Ruiner (`rb`) rather than point-blank
  melee. Gate 2 opens after the goblin wave dies.
- **Lower route:** ring waypoints `(-141687,-34182)` → `(-142092,-34322)` →
  lower source pad `(-143710,-34345,16080)`; stepping onto the pad teleports
  to the well platform around `(-145960,-33346,17470)`.
- **Cyberspace (`w02_c3`):** press **A** at the blue well basin
  `(-145976,-32457,17727)`; skip the long intro cutscene with **B**. Cyberspace
  has no hostiles. Spawn/clearing around `(9018,5300)`; blue well/exit basin
  `(9068,5022,96)`; ground item obelisk `(6336,3124,-64)`; push tree base
  `(7200,4432,179)`; rune push pad around `(6704,3296,-3.4)`. The first
  `C3Well` actor at `(9052,5051,1682)` is a non-loot high marker, not a climb;
  the central tree at `(8960,4992,59)` is not climbable. Trail from spawn
  winds south/southwest around the tree; waypoints used:
  `(8500,5000)→(8530,4800)→(8520,4370)→(8560,4240)→(8490,4010)→(8590,3940)→
  (8590,3830)→(8330,3640)→(7960,3530)→(7520,3530)→(7150,3415)→(6704,3296)`.
  Ground z rises/dips along the trail; `go_to` needs ~100–150 tolerance.
- **Tree push unresolved:** holding **RT** on the rune pad produces push
  stance and a brief tree zoom/crack VFX, but the giant tree does not fall and
  no push-gate flag is set. Camera/pawn facing matters; the tree was to the
  right of the camera in most attempts. Try aligning the **camera** (not just
  pawn yaw via `face_toward`) toward the tree before holding RT, or pushing
  from the southwest side near the tree base. Item pillar at the ground may
  also need **A** interaction; it is on a dark pedestal left of the rune pad.
- **Manual save:** in-game pause ring **SAVE GAME → A** wrote hash
  `50c9ec4460946bda41cebad5047bfdd357880cba8c7bef21d3e971b6b6905925`
  at `(6690.5588,3187.9873,-8.4724)`, snapshot
  `toohuman-ch2-iceforest-cyberspace-20261219`. Game processes stopped cleanly.
- **Runtime fix:** `port/out/iceforest-thunks-20261219` includes AN-9/AN-10
  manifest thunks; run13 had zero guest faults and zero AN-9/AN-10 hits. Two
  new calls (`0x823E5140`, `0x823E3CD0`) appeared at Cyberspace transition
  (AN-11) with no fault; disassemble/register if they recur.

## Next checks

1. **Resume and finish Cyberspace.** Test cold reload from
   `toohuman-ch2-iceforest-cyberspace-20261219` using the
   `port/out/iceforest-thunks-20261219` build. If reload lands at the well
   room/entrance, re-enter the well; then interact with the ground item pillar
   around `(6336,3124,-64)` (A), align the camera toward the push tree at
   `(7200,4432,179)`, hold RT to knock it down (expect bridge extension and a
   push-gate flag), and exit via the blue well basin at `(9068,5022,96)`.
2. **Continue Ice Forest after the bridge.** Return to `w02_05`, cross the
   extended bridge toward the next section/story goal; watch for save/checkpoint
   issues and new `port-discovery` calls.
3. **Watch AN-11.** Disassemble/register `0x823E5140` (vptr `0x820E9380`) and
   `0x823E3CD0` (vptr `0x820E9478`) if they recur or affect Cyberspace exit;
   AN-9/AN-10 are fixed in the new build.
4. **Remaining RPG checks:** RPG-2 equipment damage delta, RPG-4/5 STATS and
   ADV.COMBAT screens, RPG-6 loot/insert/salvage, RPG-8 armor/rune/ability
   slots. Equipment change and skill allocation persistence are already
   verified (Session 81).
5. Do not regress the GRNDL-1 fix, Chapter 2 save/reload, or the verified
   pause-ring/equipment/skills flows.

If a puzzle or encounter stalls, capture the screen and check the position,
enemy state, and flags before retrying. Use the smallest failing segment to
compare builds. Keep the goal's no-teleport-for-navigation rule: use teleports
only as development diagnostics, not to advance the campaign.

## References for debugging

- [Development log](../DEVLOG.md) Sessions 78–86: facing/well dispatch,
  GRNDL-1 thunk fix and boss kill, Chapter 2 RPG checks, Aesir map and timeout
  root cause, Aesir→Docking Bay→Ice Forest route, Ice Forest save/reload,
  Session 83 arena progress, Sessions 84–86 lower arena/red gates, AN-9/AN-10
  thunk fix and Cyberspace well entry.
- [Known issues](KNOWN-ISSUES.md) — AN-8 GRNDL-1 fixed; AN-7 Ice Forest save
  resolved; AN-9/AN-10 fixed in `iceforest-thunks-20261219`; AN-11 two
  Cyberspace-entry unregistered calls; guest dispatch watch list and §6 timeout
  diagnostic.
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
- Snapshots: `toohuman-ch2-iceforest-cyberspace-20261219` (current; cold
  reload not yet tested), `toohuman-ch2-iceforest-lower-20261219`,
  `toohuman-ch2-iceforest-bridge-20261219` (verified run13 reload),
  `toohuman-ch2-iceforest-well-20261217`,
  `toohuman-ch2-iceforest-arena-20261216`,
  `toohuman-ch2-iceforest-rung2-20261215`, `toohuman-ch2-iceforest-deep-20261215`,
  `toohuman-ch2-iceforest-20261215`,
  `toohuman-ch2-lobby-20261215`, `toohuman-ch2-cyberlab-20261215`,
  `toohuman-ch2-skilled-20261214`,
  `toohuman-ch2-aesir-20261214` (pre-equipment arrival),
  `toohuman-w01_11-grndl-20261214` (fight start),
  `toohuman-w01_11-grndl-fight-20261214` (engaged boss).
