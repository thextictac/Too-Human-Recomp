# DeepSeek campaign handoff

## Resume from the upper Well Control Room save (run 34, January 1, 2027)

Run 34 closed cleanly. Check for newer sessions before launching. Play only
when requested and use a fresh copy. The following paths are machine-local.
From the repository root, preview the saved profile without starting the game.

```bash
th_store="$HOME/.local/share/kilo/toohuman-ch2-ws-wellcontrol-upper-20270101"
th_profile="$th_store/campaign-20270101-090522-66fc50da"
th_build="$PWD/port/out/ws-lift-20270101"
python3 tools/campaign.py resume --profile "$th_profile" --build "$th_build" --base "$(mktemp -d /tmp/th-preview.XXXXXX)"
```

- **Verified save.** Step 78 recorded a manual save near
  `(12018,29228,6841)` on `w03_04_wellcontrolroom_pers`. Native `check_save`
  passed with 11,744 used bytes out of 14,336. Campaign SHA-256
  `f3231dd2e6d97fe6fe5e8acaa37d832597601a0d80d96393a856e0c8b61e79dc`.
  The actual reload position remains unknown.
- **Previous reload.** Run 34 loaded run 33's later phase-two snapshot
  `toohuman-ch2-ws-wellcontrol-phase2-20270101/campaign-20270101-085706-6db80e21`.
  Step 7 showed `playing` near `(12032,21757,-2717)` with 1,340 HP,
  health lock and `CHK_WORLD_SERPENT_1`. The earlier `_c3_` checkpoint
  below belongs to a different phase.
- **Next playtest.** Cold-load a copy of the upper save and record the spawn,
  health and flags. Recheck `GAME_F_WS_WELL_2` (step 571) and
  `GAME_F_WALK_ON_WATER_POWER_ACTIVE` (step 698). Both appeared after the
  save. Verify a new checkpoint after recovering those flags. Inspect the
  minimap before moving. The recording includes pose commands and position
  jumps, so avoid blind controller replay.
- **Offline review.** Run `python3 tools/campaign.py --base /tmp/kilo/ch2-run34 diagnose`
  while the recording is available. See the [campaign guide](CAMPAIGN-TOOLS.md)
  and [test priorities](KNOWN-ISSUES.md#10-priority-order).

## Earlier Well Control Room checkpoint (run 33, January 1)

The first pass used `port/out/iceforest-20261227`.

- The verified manual-save snapshot is
  `$HOME/.local/share/kilo/toohuman-ch2-worldserpent-wellcontrol-20270101/campaign-20270101-062041-b5abf70b`.
  Its campaign save SHA-256 is
  `b84b1efa1b6dea36bb8071ea33d66eb73e3a25f9b782e9c7a27a21349aa92a29`
  (14,336 bytes, 11,520 used; native `check_save` reports
  `OK (campaign, 11520 used bytes)`). Cold reload of this snapshot has not
  been tested.
- Checkpoint: `w03_04_c3_wellcontrolroom_pers`, position
  `(12021.1, 21023.6, -2712.8)`, health `1340/1340`, 42 game flags.
  `checkpoint_flags` includes `CHK_WORLD_SERPENT_1` in addition to Hall of
  Heroes 1–3 and Ice Forest 1–4. Map flags include `GAME_F_WS_WELL_1`;
  `GAME_F_GOING_TO_W03` was set earlier in the Aesir C3 shrine, and Push is
  active.
- Route completed: Aesir C3 shrine tree north indentation triggered
  `GAME_F_GOING_TO_W03`; east exit corridor to `w00_02_AesirLobby_pers`, lift
  to Aesir Junction Room, north through the junction and Aesir-logo elevator
  alcove, across the bridge, Airport approach cutscene, and World Serpent
  arrival at `w03_02_c3_entrancewell_pers`. Well at `(-3792,-3456,-720)` led
  to Cyberspace; Push was solved at rune pad `(20760,9616)` facing boulder
  `(21021,10100)` with LB recenter then RT held for 90 polls. Returned through
  the bright passage, followed Thor north through the walkway collapse
  (landing near `(-3952,1708)`), crossed `entrancewell`, and transitioned
  around `x~8500` to `w03_03_c3_turbinebarracks_pers`. Crossed the spinning
  floor, cleared the upper y13k chamber (10 × `0x820f5640` +
  2 × `0x82103798`), descended the long path, and deliberately entered the
  lower reinforcement trigger `(10891,16176)` before clearing all three
  spawned squads (17 × `0x820f5640` + 2 × `0x82103798`; three distant
  `0x820f8150`/`0x820f96d0` left behind). The west gate opened, and the
  checkpoint corridor north through the open final door transitioned to the
  Well Control Room.
- **Do not save/reload at the Turbine lower checkpoint mid-encounter.** Saving
  and closing there after clearing only the visible lower wave, then reloading
  later (observed December 28), spawned at `(11434,16109)` in
  `w03_03_c3_turbinebarracks_pers`. The lower wave reset, but clearing it did
  not open the west gate near `x~11065`; the trigger centered `(10891,16176)`
  was unreachable behind that gate, later reinforcement squads and the exit
  monitor stayed inactive, the final exit door stayed closed, and hostiles
  telemetry showed zero after clears. The working workaround on January 1 was
  to reload the earlier verified Ice Forest snapshot and replay Aesir and the
  World Serpent, entering the `(10891,16176)` trigger before clearing the lower
  wave. This is a game/sequence-state bug not yet root-caused in recomp code.
- **Tooling note.** Autopilot `save` reported `action_failed` when `check_save`
  timed out after 15 seconds, although the save file had been written; running
  `check_save` manually returned `OK`. The timeout needs a bump or retry.
- Observation, identity unconfirmed: orange spider actor `0x82196c70`
  (HP `492/592`) follows the player, shows an A prompt and takes no tracked
  damage; left alive.

### Review run 33 offline

```bash
python3 tools/campaign.py --base /tmp/kilo/ch2-run33 watch
python3 tools/campaign.py --base /tmp/kilo/ch2-run33 diagnose
```

## Previous checkpoint: cleared Ice Forest snapshot (run 30, December 28)

**Last review, December 28, 2026.** Run 30 completed Ice Forest and the game
transitioned to `w00_03_AesirC3Shrine_pers`. Run 31b verified this reload.

```bash
th_store="$HOME/.local/share/kilo/toohuman-ch2-iceforest-clear-20261228"
th_profile="$th_store/campaign-20261228-082045-11acd242"
th_build="$PWD/port/out/iceforest-20261227"
```

- The verified post-boss snapshot is
  `$HOME/.local/share/kilo/toohuman-ch2-iceforest-clear-20261228/campaign-20261228-082045-11acd242`.
  Its campaign save SHA-256 is
  `75225f11d57e4090508c306f1e51f6e7a2c790b407e44e70f08646fa84a9fc67`
  (14,336 bytes, 11,448 used; native `check_save` reports `OK`). The save was
  written by the game during the post-boss cutscene on December 28 at 08:17:30
  local.
- Cold-reload verified: `resume --latest "$th_store" --build "$th_build"
  --lock-health --execute --wait-ready` resumed at
  `w00_03_AesirC3Shrine_pers`, position `(-19728,-10976,92.7)`, 1,340 HP,
  status `playing`, with `GAME_F_ICE_FOREST_DONE` in `game_flags`. The reload
  copy was `/tmp/kilo/ch2-run31b`. Screenshot `run/frame-0008.png` shows the
  shrine gameplay area.
- Cold boot reached title only after `TOOHUMAN_BOOT_TIMEOUT=90`: the default
  30-second check timed out while Vulkan pipelines were still compiling. From
  the title, `tap start` opens the menu and `tap a` selects **Continue
  Campaign**; wait for status `playing` after the loading screen.
- Run 30 used the December 27 build and started from the run 26 stair snapshot
  (`37591535…00614`, 10,888 used bytes). It cleared all four elevated Hod
  damage phases, the lower barrier emitters, final escorts and the ground Hod
  fight, then survived the post-boss cutscene into the shrine. `run30` closed
  with `summary.json` status `complete`, `guest_faults: 0` and
  `unregistered_calls: {}`.
- Final fight mechanics that mattered: clear nearby/elevated escorts before
  Hod, then chase Hod dynamically and fire sustained close-range bursts.
  After each burst window Hod relocated. A working loop was `go_to` to under
  220 units, `face_toward`, then repeated `fire(polls=30)`; close hits dealt
  roughly 141–423 HP per burst, with misses after yaw changes fixed by
  re-facing. Melee hits landed slowly (94 HP observed). `campaign.py combat
  --execute` landed one hit but stopped with `approach_blocked` at its stop
  distance. Full evidence is in `/tmp/kilo/ch2-run30` and the dated run 30
  entries in [KNOWN-ISSUES](KNOWN-ISSUES.md).

### Review the completed run offline

```bash
python3 tools/campaign.py --base /tmp/kilo/ch2-run30 watch
python3 tools/campaign.py --base /tmp/kilo/ch2-run30 diagnose
```

The earlier stair-save note (`toohuman-ch2-w12-stair-save-20261226`,
`37591535…00614`, 10,888 used bytes) is superseded by the clear snapshot,
which is in turn superseded by the World Serpent snapshot above.
Run 23's floor positions and the four early drop steps remain in its
`steps.jsonl` and in the December 27 [DEVLOG](../DEVLOG.md) entries.

## Archive

Everything below records prior sessions. The older commands, paths and
coordinates describe their original runs. Use the World Serpent snapshot above
for current work. The session 92 roof puzzle was solved by targeting horizontal
drums. The run 20 gate save subsequently reloaded in runs 21–23.

## Historical notes from the gate-open save (sessions 93–94)

At the end of run 20 the latest snapshot was
`~/.local/share/kilo/toohuman-ch2-w0211-gate-open-20261225` (Bio Engineer,
health 1303, checkpoint map `w02_11_Tree_Forest_pers`, all six checkpoint
flags `CHK_HALL_OF_HEROS_1..3` + `CHK_ICE_FOREST_1..3`, 39 game flags). Its
savegame (`B13EBABEBABEBABE/4D5307DE/00000001/TH1_SaveGame0/savegame.txt`,
mtime 17:31:31 local) has SHA-256
`3fcf6dbc64232dedc50ff25ed3e4ef08e7a0ad8de05f533cc4ba90ab296a49f9`;
`check_save` reports **`OK (campaign, 10528 used bytes)`**. The snapshot also
holds `out.log` (68 MB), `logs/` and `player-state-at-close.json`. Runs 21–23 subsequently
reloaded at `(-173082,-154361,34209)` with 38 flags. The Cyberspace entry
flag `GAME_F_IF_WELL_3` was absent at spawn.

**That earlier session was closed at the user's request.** Game pid `4013687`
was killed with SIGTERM after the save was written; the playtest runner and
FIFO keeper exited. Use the latest snapshot at the top of this file.

### Run 20 campaign position
- Run19/20 cleared `w02_09` and `w02_10a` (including the C3 arena), entered
  `w02_11_Tree_Forest_pers`, and reached the forest well via the D03 nav route
  after clearing the grunts.
- Outdoor well prompt is at `(-163096.88,-151637.19,34270.48)` (well actor
  `a3f7fe34` at `(-163264,-151616,34416)`); pressing A enters
  `w02_c3_section11_art_D00` at `PlayerStart (13846,7428.027,-18.657)`.
- **The Cyberspace Lift gate is open and persists across exit/re-entry.**
  On the Lift pad `(11332,6937,-140)` (hit volume centre): stand still, face the
  golden door/tree `(11052,7284)`, tap **LB** to recenter, hold **LT** for
  ~12 polls until the white flash; the white flash and gate opening were
  captured in `/tmp/kilo/ch2-run20/run/frame-19831.png`–`19834.png`. Pressing
  A on the pad only jumps; LT aimed at the door does nothing.
- Beyond the open gate, the trail to `(10877,7294,-53.1)` is blocked by rocks
  around `(10864,7283,-52)`–`(10886,7301,-54)`. `go_to` oscillates and jump /
  strafe cannot climb the gap; no `SK_CharacterBlockingVolume` was found at the
  stall point, only static rock meshes (`3c4a2ead`, `1511420e`, `6d5a072b`,
  `bce58f9a`, `62a1b366`, `a38aa733`).
- **Outdoor bridge is still blocked.** After exiting Cyberspace and walking
  D03 north to `(-162560,-145468,34252)`, the player stalls before the bridge
  and the giant obelisk remains visible ahead. Bridge `InterpActor 05e79970`
  (`(-162582,-144830,34364)`) and obelisk `(-162525,-144061,34302)` appear not
  to have changed, despite the open Cyberspace gate. Cause unresolved.

### Key `w02_11`/Cyberspace facts
- Door `InterpActor 5833fcaa` at `(11052,7284,-160)`; opened by
  `SeqAct_Interp 17cb588b` (sequence `b8091324`, camera `0bc5d027`/camera actor
  `b3f2c9f5`, remote `40277a77`). The sequence also references remote
  `01ed8e60`; outdoor listener `D00:3bfc20f6` → `SeqAct_Interp 912e7728` on
  bridge `05e79970` → destroys obelisk `cb4e7115` and toggles volume
  `41f4b3f1`.
- Lift pad: hidden `ATH1HiddenVolume 1819f8e1` at `(11332,6937,-140)` (visual
  `StaticMeshActor e97d668c`); EnterVolume `376c4ee0` runs `ModifyProperty
  0x20000` and `TH1SeqAct_GameFlags 9e08ee43` pin2 flag `0x89`
  (`GAME_F_LIFT_POWER_ACTIVE`). EnterVolume `468bccf4` sets bool `cad574f4`.
  GameFlags pin2 currently reads as the normal set/grant input (unverified at
  runtime); many power-pad EnterVolumes connect to pin2/`0x88`–`0x8a`.
- Flipped flag: only `GAME_F_IF_WELL_3` was added in run20 (38→39). LIFT and
  PUSH were already active before entering Cyberspace.
- Game flag ids from strings/registry order + live flags:
  `0x68/0x69/0x6a = GAME_F_IF_WELL_1/2/3`; `0x88 = PUSH_POWER_ACTIVE`,
  `0x89 = LIFT_POWER_ACTIVE`, `0x8a = SUMMON_FIRE_POWER_ACTIVE`,
  `0x8b = WALK_ON_WATER_POWER_ACTIVE`; `0x96 = IF_WELL_4`,
  `0x9d = IF_NIDHOGG02_EXTINGUISH`, `0x9e = IF_NIDHOGG01_EXTINGUISH`,
  `0xa0 = IF_LIFTGATE01_RAISED`, `0xa3 = IF_PUSHGATE01_USED`.
- Telemetry `cells` is still `[]` with build `iceforest-thunks-20261224b`.
  Static cause: `port/src/playtest_state.cpp:288-295` rejects categories with
  `num > 256` (live category 5 had `num=2118`) and stops at category 10
  before category 11 (`num=2`). No fix applied.
- Harness `s.save()` returned a false-negative `Save Game did not produce a
  verified campaign save write`, but the save did write at 17:31:31 and
  `check_save` confirms it. Always verify `savegame.txt` stat/hash plus
  `check_save`, not just the harness message.
- Research/tools: `/tmp/kilo/ch2-run20/` (frames 19831+, final `out.log`,
  `run/player-state.json`, `run/logs`); `/tmp/kilo/w0211_research/` (`w11.py`,
  `trace_w11.py`, `events_all.txt`, `events_pers.txt`, `nav11.py`,
  `c3/c3parse.py`, `trace_c3.py`, `events_pers_s11.txt`).

### Historical run 20 command
```bash
th_profile="$HOME/.local/share/kilo/toohuman-ch2-w0211-gate-open-20261225"
th_session=$(mktemp -d /tmp/toohuman-ch2-w0211.XXXXXX)
th_build="$PWD/port/out/iceforest-thunks-20261224b"
TOOHUMAN_BUILD_DIR="$th_build" SDK_LIB="$th_build"   ./tools/playtest.py session "$th_profile" --telemetry --lock-health \
  --output "$th_session/run"
```
Use build `iceforest-thunks-20261224b` (`toohuman`, `check_save`, etc. in
`port/out/`). It adds the manager-based `cells` scan on top of
`iceforest-thunks-20261223` (AN-11/12/14 thunks) and
`20261219` (AN-9/10). If rebuilding, pass
`-DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"` explicitly with the llvm-shim
compilers; otherwise the binary is unoptimized (~254 MB).

### Recent snapshots (profile dirs under `~/.local/share/kilo/`; savegame SHA-256)
- `toohuman-ch2-w0211-gate-open-20261225` — `3fcf6dbc…6a49f9`; final valid
  `w02_11` campaign save written in Cyberspace at 17:31:31, 39 flags, health
  1303, `CHK_ICE_FOREST_3`. Reloaded in runs 21–23.
- `toohuman-ch2-w0211-enter-20261225` — `c2bd78f4…8f238d`; `w02_11` entry
  save at 15:09, 38 flags (no `IF_WELL_3`); cold reload untested.
- `toohuman-ch2-w0210a-c3done-20261225` — `aef533b2…3820d`; `w02_10a` after
  C3 arena, position `(-192725.02,-150910.17,32709.16)`, 38 flags incl.
  LIFT/PUSH and `CHK_ICE_FOREST_3`; cold reload untested.
- `toohuman-ch2-w0209-run19-20261224` — `0d3a6e09…a27521`; end-of-run19 save
  at `w02_09`, 36 flags.
- Older verified snapshots (`w02_07`/`w02_08`/`w02_05` etc.) remain in the
  historical notes below and in `~/.local/share/kilo/`.

## Historical resume notes — `w02_07` (pre-w02_09; Sessions 83–92)

At the time, the latest durable snapshot was
`~/.local/share/kilo/toohuman-ch2-iceforest-4cell-final-20261223` (Bio
Engineer, LVL 15, health 1228, `Stout Support Rifle of Explosion` Dmg 16
equipped, `checkpoint_map w02_07_Tree_Forest_pers`). Last position before the
final save was `(-187465.47,-61423.39,28099.23)` in the upper four-cell arena
(z≈28101). Save written by the pause ring **QUIT GAME → SAVE & QUIT → YES**
at 13:41:49 local, SHA-256
`c28e43bcaf566fdca6c2a2131db5c7bf4128bcdbe31cc4f675182b0ab4c4cece` (the
preceding pause-ring SAVE GAME SHA-256 was `cc052e1c…f7fb75`, and the 07:05
save `~/.local/share/kilo/toohuman-ch2-iceforest-4cell-20261223` was
`10a70006…de003`). **Cold reload of this final manual save is untested.**
Expect Continue to spawn at the `w02_07` map checkpoint
`(-168690,-60048,23663)` (flags/gear kept), not at the saved arena position:
cold-reloading the previous `toohuman-ch2-iceforest-w0207-gauntlet-20261220`
manual save did exactly that. The checkpoint flags remain
`CHK_HALL_OF_HEROS_1..3` + `CHK_ICE_FOREST_1`; the upper arena had no new
checkpoint, so resuming there after a cold start means replaying the southern
wave and the east-arm lift `(-178728,-58202)`. The game is closed for now
(no `toohuman`/`playtest`/`Xvfb` processes running) and the log is at
`/tmp/kilo/ch2-run16/run/logs/launch-z7e352qn/toohuman.log`.

Verified / useful snapshots:
- `~/.local/share/kilo/toohuman-ch2-iceforest-4cell-final-20261223`
  (current; SAVE & QUIT `c28e43bc…cece`, untested cold reload, upper arena)
- `~/.local/share/kilo/toohuman-ch2-iceforest-4cell-20261223` (manual
  SAVE GAME `10a70006…de003` on the upper arena)
- `~/.local/share/kilo/toohuman-ch2-iceforest-w0207-gauntlet-20261220`
  (manual save `329e2324…39a2`; cold-reloaded in run16 to the `w02_07`
  checkpoint, flags retained)
- `~/.local/share/kilo/toohuman-ch2-iceforest-w0207-south-20261220`
  (autosave `171594c2d7c4eccf7f62ae353e5cad310cff25e9157b5e99edf07c22a7487aaa`):
  autosaved on landing at `(-176981,-57786,22350)` before the first
  final-gauntlet wave; cold reload untested.
- `~/.local/share/kilo/toohuman-ch2-iceforest-w0207-20261220`
  (autosave `33847c51eb8f138adc31c477a340d9680f7626f1f91c7fe211bfd7364413af91`):
  entry to `w02_07_Tree_Forest_pers` after the `w02_05` elevator; cold reload
  untested.
- `~/.local/share/kilo/toohuman-ch2-iceforest-cyberspace-20261219`
  (save `50c9ec44…05925`): cold-reloaded in run15 to the `w02_05` checkpoint
  at `(-139040.11,-33322.45,17769.83)`, health 1174; the live
  `GAME_F_IF_WELL_1` flag was absent until re-entering the well (AN-6, still
  confirmed). The Cyberspace tree push is now solved (see notes).
- `~/.local/share/kilo/toohuman-ch2-iceforest-bridge-20261219` (save
  `3f662590…da85`): verified reload to `w02_05` checkpoint
  `(-139040.11,-33322.453,17769.826)`, health 1174; platform/canyon waves
  respawned and the fixed build cleared them.
- `~/.local/share/kilo/toohuman-ch2-iceforest-lower-20261219` (save
  `bf94f007…9d0b`, after first lower-arena leader/gate progress; reload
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

Run15 (`/tmp/kilo/ch2-run15`) was stopped cleanly and its processes were
verified gone at the end of Session 90, after the manual save at the
lower-corridor ramp around `(-182415,-61274,22397)` and snapshotting as
`w0207-gauntlet-20261220`. Its logs, FIFO history and output remain in
`/tmp/kilo/ch2-run15` for reference; start a fresh session from the snapshot.

```bash
th_profile="$HOME/.local/share/kilo/toohuman-ch2-iceforest-4cell-final-20261223"
th_session=$(mktemp -d /tmp/toohuman-ch2-iceforest.XXXXXX)
th_build="$PWD/port/out/iceforest-thunks-20261223"
TOOHUMAN_BUILD_DIR="$th_build" SDK_LIB="$th_build" \
  ./tools/playtest.py session "$th_profile" --telemetry --lock-health \
  --output "$th_session/run"
```

Use the `iceforest-thunks-20261223` build (Session 91 offline): it adds the
AN-11/AN-12/AN-14 receiver-adjustor thunks (`0x823E5140`, `0x823E6968`,
`0x823E6970`, `0x823E4828`, `0x826C1DC8`) on top of
`iceforest-thunks-20261219` (AN-9/AN-10). Staged `toohuman` SHA-256
`16ae89223bbf0beb2c8afc017b17eccaf94aeb4480dc188b29c0025da5550a0b`; offline
tests 10/10. Keep the old `iceforest-thunks-20261219` for fallback. If you
ever reconfigure/rebuild, **explicitly pass
`-DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"` and the llvm-shim compilers** —
an empty release-flags cache produces a 254 MB unoptimized binary (`.ltext`
137 MB) instead of the correct ~141 MB one.
`tools/playtest_autopilot.py` now leaves `IGNORE_VTS` empty so active exploding
goblins (`0x82196c70`) are targeted normally; this fix is committed with the
Session 87–90 docs. If the manual `w0207-gauntlet` save does not reload
cleanly, substitute the `w0207-south` autosave (replays the first gauntlet
wave) or the `w0207` entry autosave. On a heavily loaded shared host, add
`TOOHUMAN_MIN_SWAPS=4` and optionally `TOOHUMAN_XVFB=/path/to/unique-Xvfb-copy`
(the default remains `Xvfb`). If rebuilding `toohuman`, run
`tools/install_runtime.sh` first or the link uses the stale SDK runtime.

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
- **Tree push SOLVED (run15).** On the rune pad at
  `(6459.98,3199.29,-1.58)`, call `face_toward(6016.4,2880.4)` (the
  cyan-cracked tree), then tap **LB** to recenter the camera behind the pawn,
  then hold **RT**. The push stance/zoom/white flash plays, the giant tree
  topples to a broken stump, and the Forest bridge extension completes. The
  item pillar at `(6336,3124,-64)` was looted (`Striking` rune). Note
  `GAME_F_PRE_CONAN_BRIDGE` is a Chapter 1 leftover flag, not the Ice Forest
  bridge-completion flag; no new flag name changed on the push.
- **Manual save:** in-game pause ring **SAVE GAME → A** wrote hash
  `50c9ec4460946bda41cebad5047bfdd357880cba8c7bef21d3e971b6b6905925`
  at `(6690.5588,3187.9873,-8.4724)`, snapshot
  `toohuman-ch2-iceforest-cyberspace-20261219`. Game processes stopped cleanly.
- **Runtime fix:** `port/out/iceforest-thunks-20261219` includes AN-9/AN-10
  manifest thunks; run13 had zero guest faults and zero AN-9/AN-10 hits. Two
  new calls (`0x823E5140`, `0x823E3CD0`) appeared at Cyberspace transition
  (AN-11) with no fault; disassemble/register if they recur.

## Ice Forest / w02_07 notes (Sessions 87–90)

- **After Cyberspace exit (`w02_05`):** the blue basin exits back to the well
  platform. The next launchpad (`(-145027,-32413)` record point) goes to the
  arrival pad at `(-142493,-34951,17671)`. Follow the deck/curved bridge into a
  circular arena (6 `0x82103798` goblins), then into the large inner room
  (fight `0x821060c8` / `0x8219dad8` there). The purple-cross elevator trigger
  around `(-150338,-44398,17908)` lifts to `w02_07_Tree_Forest_pers`.
- **w02_07 first boss arena:** enter at `(-150941,-44026,22370)`, health 1192.
  Clear 6 small grunts, then **The Cruel Death from the Dark** (`0x82105460`,
  HP 4004; normal melee combos) and **Spine Breaker** (`0x8211c230`, HP 3640).
  Melee only registers reliably after **LB** recenter + facing; Spine Breaker
  stops losing HP under melee near HP ~522, then point-blank gun sweeps
  (`RT` + `ry`/`rx`, occasional `rs`) finish it. Entry autosave is
  `w0207-20261220`.
- **Next launchpad:** hub walkway nodes lead to launchpad `(-153997,-53796)`
  (record z is ~100 below the walking surface); it teleports to the southern
  arena at `(-154209,-59372,22319)`. Clear 13 hostiles including **Waster of
  Skulls** (`0x8211c230`, HP 3337), **Rending Fire** (`0x8211b1d8`, HP 3640),
  and `0x82103798` / `0x821060c8` grunts. Afterward, the next launchpad is near
  `(-159087,-62214)` → landing `(-167723,-59860,23685)`; clear two `0x82104180`
  (HP 1178/1080) and take launchpad `(-170911,-59156)` → `(-175555,-58320)` /
  `(-176981,-57785,22349)`. That landing autosaves
  (`w0207-south-20261220`, `171594c2…7aaa`).
- **Final-gauntlet first wave:** from `w0207-south` clear 8 hostiles
  (another `0x8211b1d8` HP 3337 plus `0x821060c8` / `0x82103798`), setting
  `GAME_F_IF_VALKYRIE_PRT2_DONE`. Follow hall nodes from `(-178906,-59286)`
  through `(-180712,-61991)` to `(-180598,-62527)` → `(-180835,-63065)` →
  `(-181118,-63603)`, then descend to the lower corridor around
  `(-182k,-62k)` and west to `(-182400,-61320,22533)`. No more enemies spawned.
  The manual save `w0207-gauntlet-20261220` (`329e2324…39a2`) sits near
  `(-182415,-61274,22397)` on a dark ramp/ledge under the red-lit structure.
  Next: find the item obelisk / end-of-path elevator to the next level (watch
  for `0x823E6968`, AN-12).
- **Autopilot `IGNORE_VTS` fix:** `0x82196c70` is an active exploding goblin,
  not a dead finisher; `IGNORE_VTS` is now `set()` and exploding goblins are
  targetable by `hostiles()`.
- **Run15 diagnostics:** zero guest faults; AN-11 `0x823E5140` recurred once
  at 03:06:10; new unregistered call `0x823E6968` once at 04:48:28
  (`guest_lr=0x824E912C`, `r3_vptr=0x82147EB8`), tracked as AN-12.

## Historical checks for the four-cell arena

1. **Resume the four-cell arena (`4cell-final-20261223`).** The unresolved
   progression step is destroying 4 of the 8 ring energy cells (`0x62e25602` =
   `SK_ChunkTH1DestructableObj` / `ATH1DestructableObj`, health 500). Offline
   RE after close (see DEVLOG Session 91 "Offline research") confirmed the
   damage path and 4-cell script are intact: the real hitbox is a **256-unit
   cube (±128) at the record position (e.g. rec3 `e0c119cd` at
   `(-188294.5,-63077.4,28376)`, z 28248–28504)**, a canister/pillar around
   the rim holding up the roof; not the big buttress. Destruction calls death
   `0x8240d998` → per-cell `USeqEvent_Used` → per-cell interp → master
   increment threshold 4 → plate crash. All 8: rec0 `(-185429,-50515,28392)`,
   rec1 `(-189962,-53385,28368)`, rec2 `(-191135.5,-58578.4,28376)`, rec3
   `(-188294.5,-63077.4)`, rec4 `(-183096.5,-64265.4)`, rec5
   `(-178587.5,-61429.4)`, rec6 `(-177368.5,-56221.4)`, rec7
   `(-180230.5,-51684.4)`. The earlier ~77 cannon/rifle bursts (incl. `RT+ry`
   and `ry` sweeps) most likely simply **missed the elevated cube**.
   **2nd-pass findings:** `TargetModifierDestructable=10000.0` is an
   **aim-assist target-score modifier** (auto-aim strongly avoids cells; it
   does NOT scale damage). Projectile slugs only damage the cell via a
   `TRG_System` contact of the part proxy (`part+0x60`, box ±128); ring-cell
   gates pass (`+0x3c0=3`, part `+0x60/+0x64=0`, `+0x774=0x3ff`). Gun range is
   script-driven (~1000 base; Assault ×2.37, Heavy ×2.84), so 3.7k/6.7k shots
   can't reach; 500 HP takes several Dmg 16/19 hits. **Success flag/trigger
   decoded (3rd pass):** master `SeqCond_Increment 1a2eca3d` wires only the
   `==` output (`60eb9319`) with threshold 4, so it fires exactly once on the
   4th cell completion; `TH1SeqAct_GameFlags c99f99f9` sets
   **`GAME_F_TROLL_BAY_ROOF_COLLAPSED`** (enum 227) — watch `game_flags` for
   it after 4 cells; normal teleport goes to `(-185261.1,-56353.6,28170.9)`.
   Attack-mask gate at `0x8240d3f4`: `(actor+0x774) & (source+0x40)`; ring
   cells `0x3ff`, player slug runtime `+0x40` not in XEX defaults — if
   visible impacts still do no damage, inspect that runtime mask.
   Next test: stand **~400–800 units** from a cell, **hold LB + right stick to
   free-look the camera upward until the reticle is visibly on the canister**,
   confirm impacts, then fire several short RT bursts (`tools/
   playtest_autopilot.py`: `free_look(rx, ry, polls)` and LB `recenter()` are
   ready). If impacts land but health does not drop, inspect projectile/attack
   `TRG_Object +0x40 & 0x3ff` attack mask and TRG contact. Upper-arena waves
   spawn at center and chase; the leftover `0x821060c8` at ~3.7 km steals
   auto-aim (beyond bullet range) — kill it when closer or face away. After 4
   cells break: plate crashes, enemies stop, touch the center item obelisk,
   then take the large red gate to the next section.
2. **Continue Ice Forest to the end.** After the four-cell arena, follow the
   walkthrough: item obelisk at center → large red gate → green attacker
   groups/bridge → next launchpad/waves → next map. Save and snapshot at each
   autosave/manual save, and record the next map.
3. **AN-11/AN-12/AN-14 thunks decoded offline; build staged.**
   All are exact 8-byte `addi r3,r3,imm; b target` receiver adjustors in
   codegen gaps with targets already generated: `0x823E5140` (-0x34 →
   `0x8233AD88`), `0x823E6968` (+0x80 → `0x824D67B8`), `0x823E6970` (+0x80 →
   `0x824D67E8`), `0x823E4828` (+0x94 → `0x82638000`), `0x826C1DC8` (-8 →
   `0x826BDC08`). Ranges (end addr+8) are already added to
   `port/toohuman_manifest.toml`. **Offline codegen/rebuild is done:**
   staged `port/out/iceforest-thunks-20261223` (toohuman SHA
   `16ae8922…0a0b`), symbols present, offline tests 10/10. Verify zero
   recurrences during the next live run. AN-9/AN-10 remain fixed in
   `iceforest-thunks-20261219`; fall back to it only if the new stage fails.
4. **Remaining RPG checks:** RPG-2 equipment damage delta, RPG-4/5 STATS and
   ADV.COMBAT screens, RPG-6 loot/insert/salvage (Inventory Full toast is
   appearing in run15), RPG-8 armor/rune/ability slots. Equipment change and
   skill allocation persistence were verified in Session 81.
5. Do not regress the GRNDL-1 fix, Chapter 2 save/reload, the verified
   pause-ring/equipment/skills flows, or the new exploding-goblin targeting.

If a puzzle or encounter stalls, capture the screen and check the position,
enemy state, and flags before retrying. Use the smallest failing segment to
compare builds. Keep the goal's no-teleport-for-navigation rule: use teleports
only as development diagnostics, not to advance the campaign.

## References for debugging

- [Development log](../DEVLOG.md) Sessions 78–90: facing/well dispatch,
  GRNDL-1 thunk fix and boss kill, Chapter 2 RPG checks, Aesir map and timeout
  root cause, Aesir→Docking Bay→Ice Forest route, Ice Forest save/reload,
  Session 83 arena progress, Sessions 84–86 lower arena/red gates, AN-9/AN-10
  thunk fix and Cyberspace well entry; Sessions 87–90 Cyberspace tree push,
  `w02_07` boss/southern arenas, launchpads, final-gauntlet first wave and the
  autopilot exploding-goblin target fix.
- [Known issues](KNOWN-ISSUES.md) — AN-8 GRNDL-1 fixed; AN-7 Ice Forest save
  resolved; AN-9/AN-10 fixed in `iceforest-thunks-20261219`; AN-11 Cyberspace
  calls (`0x823E5140` recurred), AN-12 `0x823E6968`, AN-14 `0x823E6970`/
  `0x823E4828`/`0x826C1DC8` registers staged in `iceforest-thunks-20261223`
  (live verify pending); AN-13
  exploding-goblin autopilot ignore fixed; guest dispatch watch list and §6
  timeout diagnostic.
- [Archived walkthrough](reference/too-human-walkthrough-retro-game.md) —
  Aesir around lines 365–440; Ice Forest follows; Hall of Heroes around
  lines 312–361.
- Evidence screenshots: run15 `/tmp/kilo/ch2-run15/run/frame-4390.png`–`frame-4395.png`
  (Cyberspace tree fall), `frame-5486.png` (w02_07 entry), `frame-6542.png`
  (boss arena cleared), `frame-8994.png` (southern arena cleared), and
  `frame-10136.png` (manual-save state); earlier `/tmp/kilo/ch2-run5/run/frame-13343.png`–`frame-13418.png`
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
- Snapshots: `toohuman-ch2-iceforest-w0207-gauntlet-20261220` (manual
  `329e2324…39a2`, cold reload verified in session 91),
  `toohuman-ch2-iceforest-w0207-south-20261220` (autosave `171594c2…7aaa`),
  `toohuman-ch2-iceforest-w0207-20261220` (autosave `33847c51…af91`),
  `toohuman-ch2-iceforest-cyberspace-20261219` (reload verified to w02_05
  checkpoint), `toohuman-ch2-iceforest-lower-20261219`,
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

## Session 92 archived handoff (2026-12-24)

**Former session (closed)** — run18 `/tmp/kilo/ch2-run18/run`, FIFO
`/tmp/kilo/ch2-run18/stdin`, log `/tmp/kilo/ch2-run18/out.log`; build
`port/out/iceforest-thunks-20261224` (old cells scan). Player at w02_09
circular arena center `(-218998,-125635,z31269)` (approx; last roll/data
after failed save), map `w02_09_Tree_Forest_pers`, LVL 17, HP 1266/1266,
health lock on, hostiles 0. Center platform has risen and revealed the
horizontal double-drum energy cell; **cell not yet destroyed**. First landing
wave is cleared.

**Completed route:** w02_07 four-cell roof collapse + center obelisk + large
red gate (southwest rim) → bridge → `w02_08_Tree_Forest_pers` → w02_08 main
path waves + launchpad → upper platform item obelisk → sealed door
`(-214254,-80169,z29170)` → `w02_arena01` hidden multi-floor arena (floor1 →
east lift → upper floor → west lift → floor3 → ring route → launchpad → top
reward room; `GAME_F_IF_ARENA_8_DONE` set) → auto-exit exterior at
`(-213615,-80064,z29170)` → second w02_08 item obelisk `(-217545,-86816)` →
bridge/ice tunnel gauntlet → gap jump → `w02_09_Tree_Forest_pers` with
`CHK_ICE_FOREST_2`.

**Snapshots (under `~/.local/share/kilo/`):**
- `toohuman-ch2-w0209-start-20261224`: autosave SHA `66d16df1…f4b9` at
  w02_09 landing; safest fresh-process resume baseline for next session.
- `toohuman-ch2-w0208-arena8done-20261224`: save SHA `229756e8…e59d`, with
  `GAME_F_IF_ARENA_8_DONE`.
- `toohuman-ch2-w0208-bossdone-20261224`: `cdd91a15…1fc06`.
- `toohuman-ch2-iceforest-afterbridge-20261224`: `b2fd4e6d…13c0c`.
- `toohuman-ch2-iceforest-4cell-done-20261224`: `d4f00914…91d4` (before
  center obelisk / arena exit; `GAME_F_TROLL_BAY_ROOF_COLLAPSED`).
- Earlier baseline `toohuman-ch2-iceforest-4cell-final-20261223`.

**Session 92 follow-up at the time**
1. In w02_09 circular arena, destroy the revealed central energy cell
   (`RT+ry=32000` hold from a clear line; cell is horizontal double-drum at
   ~`(-21899x,-1256xx,z~3127x)`). Watch for incoming waves; Ruiner/melee
   cleared earlier waves quickly. Destroying it slightly lowers the large
   pillar across the area; then follow guide: more waves, next launchpad/new
   platforms, destroy cells there to lower pillar fully, bridge gauntlet,
   Cyberspace well/push/lift sequence. w02_09 cells (0x62e25602) are at
   `(-225014.8,-141555.5,31195)`, `(-215904.1,-149932.5,31195)`,
   `(-215729.1,-147846.5,31195)`, `(-207628.6,-156486.9,29835)`,
   `(-207374.6,-135662,31191)`, `(-210137.6,-138685,31191)`,
   `(-203082,-135789.5,28171)`, `(-204837.9,-156697,29835)`,
   `(-211079.5,-141129,28171)`, `(-204865.4,-140748.5,31167)`,
   `(-209770.4,-159779.5,29811)`, `(-225710.4,-144774.5,31143)`.
   Launchpads in w02_09 D01 are listed in `/tmp/kilo/aw0209/` package scans.
2. After w02_09, continue Ice Forest to its end (walkthrough around lines
   625–753 then Hod sequence), saving/snapshotting at each autosave.
3. Validate `iceforest-thunks-20261224b` cells telemetry in a fresh process
   when convenient; run18 build's `cells` is empty.
4. Do not press A on the SAVE & QUIT dialog left by failed `s.save()`; B
   cancels. `s.save()` at w02_09 center failed once with "could not find Save
   Game on pause ring". Right-stick alone is melee; `LT+RS` triggers
   Slaughtering Fist; use `LB+RS` for free-look camera.
5. Evidence/screenshots live in `/tmp/kilo/ch2-run18/`; key frames:
   `frame-19209.png` (arena center cell raised), `frame-19214.png` (current
   arena view), `w0208_circle_center.png`, `w0209_centercell_b1.png`.
   Extracted w02_09 packages are in `/tmp/kilo/aw0209/`; hidden arena01
   packages in `/tmp/kilo/aw02arena01/`.

## Historical sessions 93–94 handoff (2026-12-25)

These notes followed the closure of run 18.
Run 20 loaded the run 19 `w02_09` snapshot and ended in Cyberspace at
`(10884.20,7300.51,-53.99)` with the golden Lift gate open and a valid
`w02_11` pause-ring save written at 17:31:31. The game was then stopped at the
user's request. The December 27 section at the top supersedes these instructions.

**Original run 20 follow-up list (historical)**
1. Cold-reload the new `toohuman-ch2-w0211-gate-open-20261225` snapshot in a
   fresh process to verify where Continue Campaign spawns (`w02_11` checkpoint
   expected), whether 39 flags / health 1303 / `CHK_ICE_FOREST_3` survive, and
   whether `GAME_F_IF_WELL_3` is dropped (it is a Cyberspace entry flag; AN-6
   behaviour). The save was written in Cyberspace, so treat the spawn point as
   untested until then.
2. Decide the correct `w02_11` tree/bridge progression. The open Cyberspace
   gate does **not** yet appear to open the outdoor bridge: D03 north stops at
   `(-162560,-145468,34252)` with bridge `InterpActor 05e79970
   (-162582,-144830,34364)` still blocking and giant obelisk
   `(-162525,-144061,34302)` visible. Re-check the outdoor bridge before
   assuming the gate solved it.
3. Find how to pass the rock choke beyond the open gate:
   `(10877,7294,-53.1)` is reachable; `(10864,7283,-52)`–`(10886,7301,-54)`
   blocks forward movement. No local `SK_CharacterBlockingVolume`; static rock
   meshes `3c4a2ead`, `1511420e`, `6d5a072b`, `bce58f9a`, `62a1b366`,
   `a38aa733` are the local colliders. Try an alternate approach/side route or
   locate the intended tree interaction (the event graph may require a
   completed door interp/cutscene or a second trigger beyond the gate before
   remote `01ed8e60` / `SeqAct_Interp 912e7728` fires).
4. When convenient, fix `CellsJson` in `port/src/playtest_state.cpp:288-295`:
   `scan` rejects `num > 256` (category 5 had `num=2118`) and the category
   loop ends at 10 before category 11 (`num=2`). Verify `cells` becomes
   non-empty on a fresh run.
5. Trust save writes by file evidence, not `s.save()` alone: run20's
   `s.save()` returned `Save Game did not produce a verified campaign save
   write` though `savegame.txt` changed and `check_save` reported
   `OK (campaign, 10528 used bytes)`. Check stat/hash before/after plus
   `check_save`; capture the screen before pressing A if a dialog remains.

**Inputs / coordinates**
- Outdoor forest well prompt: `(-163096.88,-151637.19,34270.48)`; well actor
  `a3f7fe34 (-163264,-151616,34416)`; A → Cyberspace spawn
  `(13846,7428.027,-18.657)`.
- Lift pad hit volume `ATH1HiddenVolume 1819f8e1 (11332,6937,-140)`; stand on
  pad, face gate `(11052,7284)`, LB recenter, hold LT ~12 polls. Gate
  `InterpActor 5833fcaa`, sequence `17cb588b`; camera `0bc5d027`/actor
  `b3f2c9f5`; remote `40277a77`/`01ed8e60`.
- Gate sequence chain: `SeqCond_CompareBool 1f0e1a94` tests bool
  `cad574f4`; true branch runs `SeqAct_Interp 17cb588b`, camera `0bc5d027`,
  remote `40277a77` and sequence `b8091324`. Pad EnterVolume `376c4ee0` runs
  `ModifyProperty 0x20000` + `TH1SeqAct_GameFlags 9e08ee43` pin2 flag `0x89`
  (`GAME_F_LIFT_POWER_ACTIVE`); EnterVolume `468bccf4` sets bool
  `cad574f4=false` with `ModifyProperty 0x10000`. Children of `9e08ee43`
  include SetBool `278f9d7d` (`cad574f4=true`), Destroy `02db6202`, camera and
  sound. Pin2 semantics are still inferred, not runtime-probed.
- Outdoor bridge chain: listener `D00:3bfc20f6` remote `01ed8e60` →
  `SeqAct_Interp 912e7728` on bridge `05e79970`, destroys obelisk `cb4e7115`,
  toggles interaction volume `41f4b3f1`, plays sounds.
- **Flag ids:** `0x68 IF_WELL_1`, `0x69 IF_WELL_2`, `0x6a IF_WELL_3`,
  `0x88 PUSH_POWER_ACTIVE`, `0x89 LIFT_POWER_ACTIVE`,
  `0x8a SUMMON_FIRE_POWER_ACTIVE`, `0x8b WALK_ON_WATER_POWER_ACTIVE`,
  `0x96 IF_WELL_4`, `0x9d IF_NIDHOGG02_EXTINGUISH`,
  `0x9e IF_NIDHOGG01_EXTINGUISH`, `0xa0 IF_LIFTGATE01_RAISED`,
  `0xa3 IF_PUSHGATE01_USED`. Run20 added only `GAME_F_IF_WELL_3` (38→39).
- Server-side timing evidence: first `w02_11` telemetry is out.log line 18333
  (38 flags, no `IF_WELL_3`); first `IF_WELL_3` is line 18853 at Cyberspace
  entry.
