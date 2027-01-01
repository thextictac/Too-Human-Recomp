# Known issues & verification backlog

**January 1, 2027 · World Serpent.** Run 34 loaded the phase-two Well
Control Room checkpoint and recorded the second well and Walk on Water
flags after the upper-room save. See the [handoff](DEEPSEEK-HANDOFF.md)
and [priorities](#10-priority-order). Avoid saving and reloading during
the lower Turbine Barracks encounter (AN-19).
The dated entries below the checklist preserve earlier observations and
build-specific instructions.

Status: `NEW` · `VERIFY` (needs an in-game test) · `CONFIRMED` (reproduced) ·
`FIXED` (offline change made) · `RESOLVED` (not a bug / worked around) ·
`BLOCKED` (needs info).

This is a ReXGlue recomp: the original PowerPC game logic runs as guest code.
Most "game bugs" are therefore either (a) **unimplemented guest functions**
(seen as `port-discovery` log lines or stalls), (b) **input mapping**, or
(c) **guest logic / emulation behaviour** (memory, threads, semaphores). Only
(a)/(b) are usually fixable in the port; (c) needs RE evidence.

---

## 1. Verified working (do not regress)

- Boot → title → **Continue Campaign** from an autosave/manual save.
- Pause ring opens (Start), renders, rotates with D-pad Down; contents
  `CONTROLS → QUIT GAME → SAVE GAME → SKILLS → STATS → ADV.COMBAT → EQUIPMENT`.
- **Manual save** via pause ring (SAVE GAME → confirm) writes `TH1_SaveGame0`;
  reload across cold starts reproduces the checkpoint (`PORT.md` "Unattended
  playtests", `tools/playtest_actions.py`).
- **Chapter 2 Aesir Airport** (`w00_05_AesirAirport_pers`) reached interactively
  after GRNDL-1. The pause ring opens there; EQUIPMENT change (`Strong Long
  Staff of Ensnaring`) and Bio Engineer skill allocation persisted across
  manual save and cold reload (Session 81; snapshot
  `~/.local/share/kilo/toohuman-ch2-skilled-20261214`).
- **Chapter 2 Ice Forest** (`w02_00_Tree_Forest_c_pers`) reached interactively
  from Aesir Hub → Docking Bay ramp → dropship departure cutscene. A manual
  save (SHA-256 `1579aebdfebde86be5fffddde202c00ef3e4fd630e464c80244e969fc34b2433`)
  cold-reloaded via Continue Campaign to `playing` at `(108973.5, 67238.0, 90.0)`,
  health `1072/1072`, with enemies/HUD and movement; the cold-reload log had
  zero guest faults, unregistered calls or `port-discovery` lines (Session 82;
  snapshot `~/.local/share/kilo/toohuman-ch2-iceforest-20261215`; evidence
  `/tmp/kilo/ch2-run5/run/frame-13416.png`, `frame-13418.png`,
  `/tmp/kilo/ch2-run6/run/frame-0016.png`).
- Movement, camera, melee (right-stick), gun (`rt`), dodge; zone transitions.
- **Ice Forest Cyberspace and `w02_07` bosses cleared (Sessions 87–90).**
  Run15 cold-reloaded `toohuman-ch2-iceforest-cyberspace-20261219` back to the
  `w02_05` checkpoint (confirming AN-6), replayed to Cyberspace, pushed the
  cyan tree down with `face_toward` + **LB** recenter + **RT**, and exited to
  `w02_05`. Proceeded through the `w02_05` launchpad and inner room elevator
  into `w02_07_Tree_Forest_pers`, clearing both first-arena bosses (Death from
  the Dark `0x82105460`, Spine Breaker `0x8211c230`), the 13-enemy southern
  arena (Waster of Skulls `0x8211c230`, Rending Fire `0x8211b1d8`), the small
  `0x82104180` group, and the first final-gauntlet wave (setting
  `GAME_F_IF_VALKYRIE_PRT2_DONE`). Manual save paused at
  `w0207-gauntlet-20261220`; run15 logged zero guest faults.
- **EQUIPMENT → WEAPONS screen renders**: character model, weapon-category tabs
  (LT…RT), tutorial popup, and legend `Y Preview · A Equip · X Insert ·
  Y Salvage · B Back · RS Zoom · LB Next Page · RB Auto-Salvage`. Evidence:
  `/tmp/kilo/run3_north1.png`, `/tmp/kilo/run3_equip1.png` (1280×720 harness
  captures, Dec 3). This predates the DEVLOG and was not recorded there.
- **w02_07 cold reload + upper arena + weapon swap (Session 91).**
  `toohuman-ch2-iceforest-w0207-gauntlet-20261220` cold-reloaded with the
  iceforest build to the map checkpoint `(-168690,-60048,23663)` (flags kept,
  including `GAME_F_IF_VALKYRIE_PRT2_DONE`), re-cleared the southern wave, and
  walked back to the east-arm lift `(-178728,-58202)`, which rose to the
  four-cell arena `(-178667,-58857,28105)`. Equipping weapons in pause ring →
  EQUIPMENT worked live (Dmg 1 rifle → Dmg 7 rifle → Dmg 19 cannon → Dmg 16
  `Stout Support Rifle of Explosion`, LVL 15). **Ruiner (RB)** with a
  non-zero combo ring did ~1.9-2.0k AoE to multiple enemies (frames `9707`);
  **Finisher** (LS+RS same direction held) dropped a stalled `0x8211b1d8`
  665→435. Manual save wrote SHA-256 `10a70006…de003`; snapshot
  `~/.local/share/kilo/toohuman-ch2-iceforest-4cell-20261223`.

- **Later Ice Forest.** Session 92 triggered `GAME_F_TROLL_BAY_ROOF_COLLAPSED`
  and cleared the hidden arena. Runs 19–20 progressed through `w02_09`,
  `w02_10a` and C3 into `w02_11`. The forest well and golden Lift gate
  worked. Runs 27 and 28 reloaded the run 26 stair save at 1,321 HP.
- **Ice Forest completed (run 30, December 27–28).** From the stair snapshot,
  run 30 completed all four elevated Hod damage phases, cleared the
  barrier-gate emitters and final escorts, defeated Hod, and survived the
  post-boss cutscene into
  `w00_03_AesirC3Shrine_pers` with `GAME_F_ICE_FOREST_DONE`. The game wrote a
  campaign autosave (`75225f11d57e4090508c306f1e51f6e7a2c790b407e44e70f08646fa84a9fc67`,
  `OK (campaign, 11448 used bytes)`), snapshotted as
  `~/.local/share/kilo/toohuman-ch2-iceforest-clear-20261228/campaign-20261228-082045-11acd242`.
  A cold Continue Campaign reload returned to the shrine at
  `(-19728, -10976, 92.7)` with 1,340 HP and the completion flag. Run 30 closed
  with zero guest faults and no unregistered calls.
- **World Serpent Well Control Room checkpoint 1 (run 33, January 1).**
  Continued from the cleared Ice Forest snapshot through Aesir, the Airport
  approach and World Serpent arrival, Cyberspace Push, the walkway collapse,
  Turbine Barracks and the lower reinforcement fight to
  `w03_04_c3_wellcontrolroom_pers` at `(12021.1, 21023.6, -2712.8)`, health
  `1340/1340`, 42 flags. `checkpoint_flags` adds `CHK_WORLD_SERPENT_1` to
  Hall of Heroes 1–3 and Ice Forest 1–4; `GAME_F_WS_WELL_1` and Push are
  present. Manual Save Game passed native `check_save` (`OK (campaign, 11520
  used bytes)`), SHA-256
  `b84b1efa1b6dea36bb8071ea33d66eb73e3a25f9b782e9c7a27a21349aa92a29`, 14,336
  bytes; snapshot
  `~/.local/share/kilo/toohuman-ch2-worldserpent-wellcontrol-20270101/campaign-20270101-062041-b5abf70b`.
  Cold reload remains untested. See AN-19 for the lower-checkpoint softlock.

## 2. RPG and progression verification

[Native telemetry](../port/src/playtest_state.cpp) includes position,
yaw, health, actors, destructibles, damage events, flags and checkpoint map.
Use screenshots and save comparisons for level, XP, skill points, equipment
and inventory.

| ID | Item | Why it matters | How to verify | Status |
|----|------|----------------|---------------|--------|
| RPG-1 | Weapon/item list populates | Session 77 confirmed a populated WEAPONS list at Level 7 | See the recorded item names below | `RESOLVED` |
| RPG-2 | Equipment damage | Equip and persistence verified with two damage-5 items. Session 91 equipped Dmg 1→7→19→16 weapons live (model and stat panes updated), but a controlled damage-per-shot comparison on the same enemy was not captured (guns did 75/burst on `0x8211c230` at 860 with Dmg 1; cells unresolved). | Compare health deltas on the same enemy using items with different damage ratings. | `VERIFY` |
| RPG-3 | SKILLS crash on open | Script recovery allowed two opens, point allocation and cold reload on December 12. List navigation errors still appear in diagnostic mode. | See campaign1 below. | `RESOLVED` |
| RPG-4 | STATS screen renders and tracks level | Growth feedback | pause ring → STATS (4×Down); compare values across levels | `VERIFY` |
| RPG-5 | ADV.COMBAT screen renders | Combo/ability UI | pause ring → ADV.COMBAT (5×Down) | `VERIFY` |
| RPG-6 | Loot pickup + X Insert + Y Salvage + auto-salvage | Inventory lifecycle | Kill enemy with drop, pick up with A, open EQUIPMENT, confirm count/IDs change; try X insert and Y salvage. Session 91: drops visible on arena floor but inventory at 10/10 raised **Inventory Full** toasts, so pickup was blocked. | `VERIFY` |
| RPG-7 | Persistence after save/reload | The equipped Ceremonial Falchion and one point in Idunn’s Touch survived a cold Continue. | See campaign1 below. | `RESOLVED` |
| RPG-8 | Armor / rune / charm / ability slots | Left-column equipment categories; class build system | Navigate each left-column category; equip in each | `VERIFY` |

## 3. Known gameplay anomalies

| ID | Item | Evidence / hypothesis | Confidence | Status |
|----|------|-----------------------|------------|--------|
| AN-1 | ~11 goblins frozen at one transform (`w01_07`, `(-13373.7,-21039.0,-32.8)`, hp 202, 690 samples, no faults) | Spawner emits a wave at one transform while AI/encounter tick never activates; not a missed-function symptom here (no `port-discovery`, no fault). Spawn-node tables exist but none match. | med | `VERIFY` |
| AN-2 | Blue mech `0x82197658` "point-blank gun immunity" | Likely a legitimate finisher/downed state (`+0x884` can-take-damage gate); `Config/TH1Combat.ini` has troll `__BulletProof` variants but none for this actor. Gun works on copper mechs at range. | med (intended) / low (recomp bug) | `VERIFY` |
| AN-3 | Grinding Beast "weakened phase invulnerable" | **Not a bug** — it is damageable; sustained `ry` flicks + `rt` killed it (362→152→dead). | high | `RESOLVED` |
| AN-4 | Cyberspace well trigger finicky | Walk onto the pad while tapping A; area must be enemy-clear. | high | `RESOLVED` |
| AN-5 | `w01_07`→`w01_08` lift needs standing at the lip | Stand on the lip so the lift carries the player into the next map. | high | `RESOLVED` |
| AN-6 | Save in Cyberspace | December 12 manual save resumed at the well-room entrance. The live third-well flag was absent after Continue. | Re-enter the well after reload. | med | `CONFIRMED` |
| AN-7 | Chapter 2 checkpoint write | Earlier cinematics left a `w01_03_Garage_Tram_pers` save on disk; several later Hall of Heroes room transitions autosaved. Interactive Aesir Airport wrote `w00_05_AesirAirport_pers` (Session 81), and a manual save in interactive Ice Forest wrote `w02_00_Tree_Forest_c_pers` (SHA-256 `1579aebd…b2433`). Cold Continue Campaign reload spawned `playing` at `(108973.5, 67238.0, 90.0)`, health 1072, with Ice Forest enemies/HUD and movement; zero faults/unregistered calls in the reload log (Session 82; snapshot `~/.local/share/kilo/toohuman-ch2-iceforest-20261215`). | high | `RESOLVED` |
| AN-8 | **GRNDL-1 boss inert + invulnerable (FIXED)** (`w01_11_HOHBossFight`, first reach 2026-12-14) | Was: approaching the brass construct started the encounter but it never attacked (`damage_events` 0), took no damage, and its body wedged the player (`(-15219,50680,-5195)`); arena load logged 2 `port-discovery` unregistered calls, `0x823E3CD8` and `0x823E1B18`. Root cause: both were unregistered 12-byte virtual-base adjustor thunks (`lwz r11,-4(r3); subf r3,r11,r3; b …`) in gaps between existing thunks; their tail targets `sub_824D5B40` and `sub_824D5BB0` already existed. Fix: added only the two exact 12-byte entries to `port/toohuman_manifest.toml` (`end = 0x823E3CE4` and `0x823E1B24`), regenerated codegen, and rebuilt in `port/out/grndl-fix-20261214` after `tools/install_runtime.sh` (runtime sha `19a7e966…`). Verified: zero `port-discovery`/`port-equip` lines and zero guest faults; GRNDL-1 attacks (`damage_events` 26→8544) and was killed (HP 23314/23934→0); kill set `GAME_F_GRENDEL_KILLED`, `GAME_F_LEAVING_W01`, `GAME_F_HALL_OF_HEROES_DONE`, `GAME_F_W00_AIRPORT_DROPSHIP_ARRIVING`, checkpoint `CHK_HALL_OF_HEROS_3`; autosave reload resumes in the Chapter 2 Aesir arrival cinematic with zero faults. Evidence: `/tmp/kilo/campaign6/run/frame-0104.png`, `frame-0524.png`, `logs/launch-3hm5m5hk/toohuman.log`; snapshot `~/.local/share/kilo/toohuman-ch2-aesir-20261214`. | high | `RESOLVED` |
| AN-9 | Single unregistered call during dropship departure → Ice Forest (FIXED) | Session 82/83 logs recorded one `0x82EBE340` call in the Ice Forest transition. Disassembly showed an 8-byte r3-adjustor thunk (`addi r3,r3,0x3c; b 0x82EB63B0`) into existing `sub_82EB63B0`; added exact manifest range `0x82EBE340..0x82EBE348`, regenerated codegen, and built `port/out/iceforest-thunks-20261219`. Verified no recurrence in run13 (zero guest faults/unregistered calls for this address). | high | `RESOLVED` |
| AN-10 | Six unregistered Ice Forest `w02_05` calls + arena/goblin damage-gate effects (FIXED) | Run9–run12 saw `0x82529290/A0/B0`, `0x8235C2D0/E0`, `0x826527C0`, `0x8266BB18`, and `0x825051F8` during Ice Forest waves/gates; they left Darkelf Leader/golden damage gates (`+0x884`) stuck. All were instruction-exact dispatch stubs/wrappers/accessors (see DEVLOG Sessions 84–86). Added exact manifest ranges for `0x8235C2D0`, `0x8235C2E0`, `0x825051F8`, `0x82529290/A0/B0`, `0x826527C0`, `0x8266BB18`; regenerated/built `port/out/iceforest-thunks-20261219` (`toohuman` SHA-256 `693ea651…4c238`), offline tests 10/10. Run13 cleared canyon waves, killed the Darkelf Leader via its slam vulnerability, opened both red gates and entered Cyberspace with zero guest faults and zero AN-9/AN-10 hits. | high | `RESOLVED` |
| AN-11 | Two unregistered calls during Cyberspace entry/transition | Run13 (`/tmp/kilo/ch2-run13/run/logs/launch-ozj1ufp9/toohuman.log`, 2026-12-19 11:04:52) logged one each of `0x823E5140` (guest_lr `0x82911454`, vptr `0x820E9380`) and `0x823E3CD0` (guest_lr `0x825D26E0`, vptr `0x820E9478`) at Ice Forest well/Cyberspace cutscene entry. Zero guest faults followed; gameplay and manual save worked. Recurred once in run15 at 03:06:10 (`/tmp/kilo/ch2-run15/run/logs/launch-s_74zurf/toohuman.log`) with zero faults. The manifest registers `0x823E5140`. Watch for `0x823E3CD0` at the well and capture its caller if it recurs. | med | `VERIFY` |
| AN-12 | One unregistered Ice Forest `w02_07` call (`0x823E6968`) | Run15 (`/tmp/kilo/ch2-run15/run/logs/launch-s_74zurf/toohuman.log`, line 125909, 2026-12-20 04:48:28) logged one `0x823E6968` call (`guest_lr=0x824E912C`, `guest_sp=0x702AF390`, `r3=0x44650CE0`, `r4=0x832B926C`, `r5=0x1`, `r3_vptr=0x82147EB8`, `vptr_slot_49c=0x829C81D8`) during `w02_07` progression. Zero guest faults followed and the arena cleared. The manifest now registers this address. Verify the same event on the current build. | low/med | `VERIFY` |
| AN-13 | Autopilot ignored active exploding goblins (`0x82196c70`) | `playtest_autopilot.IGNORE_VTS` listed `0x82196c70` as an inert finisher prop, but it is `ATH1GoblinMeleePawn__Exploding`, an active damageable Ice Forest arena enemy; waves containing it could not be cleared by `hostiles()`. Fixed in `tools/playtest_autopilot.py` by setting `IGNORE_VTS = set()`; confirmed exploding goblins active in run13 and the fixed file is committed with Sessions 87–90. | high | `FIXED` |
| AN-14 | Ice Forest upper-arena unregistered calls in run16 | **Disassembled offline (Session 91 research):** all are exact 8-byte `addi r3,r3,imm; b target` receiver-adjustor thunks in codegen gaps with already-generated tail targets. `0x823E5140` `3863ffcc 4bf55c44` (-0x34 → `0x8233AD88`); `0x823E6968` `38630080 480efe4c` (+0x80 → `0x824D67B8`, sets owner+0xba4=2 if owner+0x39c==2); `0x823E6970` `38630080 480efe74` (+0x80 → `0x824D67E8`, sets owner+0xba4=1); `0x823E4828` `38630094 482537d4` (+0x94 → `0x82638000`, indexed event/registry bookkeeping); `0x826C1DC8` `3863fff8 4bffbe3c` (-8 → `0x826BDC08`, observed r4 equals singleton `0x832B9B4C` so effectively no-op there). Minimal ranges staged in `port/toohuman_manifest.toml` (ends addr+8). **Codegen + staged build completed offline (Session 91):** `toohuman_codegen` wrote 14 files (465 unchanged), `toohuman`/`check_guest`/`check_save` rebuilt with explicit `-DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"` (empty cache release flags gave an unoptimized 254 MB binary), binary contains all five thunk symbols, offline tests 10/10; staged `port/out/iceforest-thunks-20261223` (`toohuman` SHA `16ae89223bbf0beb2c8afc017b17eccaf94aeb4480dc188b29c0025da5550a0b`). Runs 18–20 reported no unregistered calls. Exact callback coverage remains unconfirmed. Evidence log `/tmp/kilo/ch2-run16/run/logs/launch-z7e352qn/toohuman.log`: zero guest faults, calls at 05:20:39 (AN-11), 05:22:24–25 (AN-12/6970), 05:49:21 (4828), 06:10:26 (1DC8). | high (analysis) | `VERIFY` |
| AN-15 | Four-cell roof puzzle | Session 92 confirmed the targets are the horizontal drums. Clear nearby enemies, stop, face a drum and recenter. Holding RT with the right stick up triggered the roof collapse after four cells. Verify `cells` separately under AN-18. | high | `RESOLVED` |
| AN-16 | Moving enemy in `w02_11` (Hod) | **RESOLVED in run 30:** all four platform drops lowered Hod, and the final ground fight reduced Hod from 23,146 to 0 HP. Close-range `face_toward` plus repeated 30-poll RT bursts dealt 141–423 HP per hit after escorts and barrier cells were cleared; melee landed 94. Hod relocated after sustained burst windows, so re-chase and re-face as needed. Evidence `/tmp/kilo/ch2-run30`, snapshot `toohuman-ch2-iceforest-clear-20261228`. | high | `RESOLVED` |
| AN-17 | Missing guest call near step 9069 | Run 23 logged `0x824D6DD0` once, LR `0x824E91D4`; registered through exclusive end `0x824D6DE4`. Run 30 reached the lower floor, defeated Hod and closed with `guest_faults: 0` and `unregistered_calls: {}`. | high | `RESOLVED` |
| AN-18 | Destructible telemetry | The December 27 build's expanded scan returned live `cells` in run 30. Cell HP/destruction guided barrier-gate emitters (HP 1577), ground objects (HP 100), and elevated platforms (HP 2628). | high | `RESOLVED` |
| AN-19 | Turbine lower checkpoint save/reload softlock (`w03_03_c3_turbinebarracks_pers`) | Discovered December 28 and worked around January 1: saving and closing after clearing only the visible lower wave, then reloading later, spawned at checkpoint `(11434,16109)`. The lower wave reset active (17 × `0x820f5640` + 2 × `0x82103798`), but clearing it did not open the west gate near `x~11065`. The trigger volume centered `(10891,16176)` was unreachable behind the closed gate, leaving later reinforcement squads and the exit monitor inactive, the final exit door closed and hostiles telemetry at zero after clears. Workaround: reload the earlier verified Ice Forest snapshot and replay Aesir and the World Serpent, entering the `(10891,16176)` trigger before clearing the lower wave. Do not save/reload at this checkpoint mid-encounter. Game/sequence-state bug, not root-caused in recomp code. | med | `CONFIRMED` |
| AN-20 | World Serpent entrance call | Run 33 logged `0x823E3620` with LR `0x829E3BC8`. The January 1 build includes the registered thunk. Run 34 started beyond this encounter. Replay the entrance before closing this issue. | med | `VERIFY` |

<details>
<summary>AN-15 research before the successful roof collapse</summary>

**Offline RE resolved the class/path (Session 91 research).** `0x62e25602` = `SK_ChunkTH1DestructableObj` / `ATH1DestructableObj` with a working damage path: part health 500, damage handler `0x8240dc38`, Tick `0x8240d700` → death `0x8240d998` → activates 8 per-cell `USeqEvent_Used` → per-cell interp → master `SeqCond_Increment` threshold 4 (`Var0=0/Var1=4`) → plate crash sequence. The actual ring-cell hitbox is a **256-unit cube (±128) at the record position, z 28248–28504** (record z 28376), not the big buttress; mesh `0x08ae4530`, material `0x74a2652d`. Walkthrough says cells are the roof-support canisters around the rim and guns work (no weak point); hall cell 500 HP/±256 (melee or guns). **2nd research pass:** `TargetModifierDestructable=10000.0` is an **aim-assist target-score modifier** (`0x8261ce40` loads config, `0x8261d380`/`0x8261d398` store at controller `+0xb60`; score = distance + modifiers), so auto-aim strongly avoids destructibles — it does **not** scale damage. Gun damage only reaches the cell through a `TRG_System` projectile-contact overlap with the part proxy (`part+0x60` box ±128): `0x8292a28c` → `0x8240ea28`/`0x8240d360` → `+0x454` `0x8240dc38`; ring-cell gates pass (`+0x3c0=3`, part `+0x60/+0x64=0`, `+0x774=0x3ff`). Gun range is script-driven (~1000 base; Assault ×2.37, Heavy ×2.84 per `GunTargetRangeScale`), so 3.7k/6.7k tests could not reach; 500 HP takes several Dmg 16/19 hits. **3rd pass:** `CSeqCond_Increment` evaluator `0x8293cbc0` outputs `<=,>,==,<,>=`; master `1a2eca3d` wires only `==` (`60eb9319`) with increment 1 / Var0=0 / Var1=4 → fires **once on the 4th cell completion** (5th–8th hit `>`, no refire). `TH1SeqAct_GameFlags c99f99f9` executes set on input0 with enum word15 `0xe3`=227 = **`GAME_F_TROLL_BAY_ROOF_COLLAPSED`** → check `game_flags` for that flag after 4 cells (success signal); normal child sequence camera actors at `(-187957.4,-53242.7,29103.2)`/`(-184600.6,-56279.7,28120.3)`, teleport `28653749` to `(-185261.1,-56353.6,28170.9)`. Attack-mask gate in `0x8240d360` at `0x8240d3f4`: `(actor+0x774) & (source+0x40)` = ring `0x3ff` & projectile/attack mask; if zero damage is zeroed before `0x8240dc38`. Player slug runtime `+0x40` isn't in XEX defaults (`TH1_TRG_Object` ctor `0x82330160`; slug descriptors `0x8222d228`/`0x8222e098`/`0x8222ea38`), so if impacts land without damage, inspect that runtime mask. Live negatives: ~77 Dmg 19 cannon bursts, ~30 Dmg 16 rifle bursts incl. `RT+ry` up-aim/reload and `ry` 3000–32000 sweeps, from 221/1k/1.8k/6.7k distances, plus 40 Dmg 1 bursts / 20 melee swings at the hall cell — no break/flag. Most likely explanation: **shots missed the elevated 256-unit cube** (level camera; auto-aim never targets cells; `RT+ry` elevation guesses wrong). Next test: stand ~400–800 units from a cell (inside gun range), **hold LB + right stick to free-look the camera up until the reticle is visibly on the canister**, confirm impact effects, then fire several short RT bursts. `tools/playtest_autopilot.py` now has `free_look(rx, ry, polls)` and LB-based `recenter()`. Evidence frames `/tmp/kilo/ch2-run16/run/frame-9996.png`, `frame-10065.png`, `frame-10084.png`, `frame-10138.png`, `frame-10198.png`, `frame-10230.png`; snapshot `toohuman-ch2-iceforest-4cell-final-20261223` (SHA `c28e43bc…cece`), game closed.

</details>

## 4. Guest dispatch watch list

The December 10 p20 run logged four skipped guest calls and advanced to
`w01_09` without a guest access violation. The screenshot times bracket the
calls below. An isolated Linux build includes all four registrations and
linked successfully. Replay from the matching checkpoint to check their
effect on gameplay and watch `summary.json` under `unregistered_calls`.

| Address | Exclusive end | Where observed |
|---------|---------------|----------------|
| `0x829C8060` | `0x829C8070` | `w01_05` canal, steps 780–781 at `(-13875,-54863,1341)` |
| `0x825F24F8` | `0x825F2510` | `w01_06` approach, steps 1576–1577 around `(-13679,-47131,1333)` |
| `0x823E38F0` | `0x823E38FC` | Grinding Beast fight, steps 2336–2337 at `(-14863,-37711,1333)` |
| `0x828A94E0` | `0x828A9500` | Grinding Beast fight, steps 2531–2532 at `(-15002,-39938,1333)` |

Four more thunks from the saved logs are now registered in the manifest.
The historical `port/out/observed-thunks-20261211` build included
SKILLS dispatch and allocation logging. For a new run use the current
[handoff build](DEEPSEEK-HANDOFF.md) and compare the matching segment.

| Address | Exclusive end | Retail dispatch and recorded occurrence |
|---------|---------------|----------------------------------------|
| `0x823E3758` | `0x823E3760` | Adds `0x7C` to the receiver and tail-calls `0x82627F68`. Five logs, including p16 Fissure steps 646–647. |
| `0x823E4E78` | `0x823E4E84` | Subtracts the adjustment word at receiver −4 and tail-calls `0x825AD348`. One log, between live09 Garage/Tram steps 972 and 973. |
| `0x823E6978` | `0x823E6980` | Adds `0x80` to the receiver and tail-calls `0x825D6EF8`, a bare return. Three logs, including p11 Fissure steps 302–303. |
| `0x824F6B58` | `0x824F6B68` | The retail `FireWeapon` delegate loads vtable slot `+0x8C8`. One log in `launch-9uskckpp/toohuman.log`. |

**Live smoke test.** A registration trace confirmed that all four entries were
installed during startup. The Fissure session completed 336 steps with zero
guest access violations and zero missed dispatches. The replay needed the
position hook to reach the original upper landing. None of the four traced
callbacks executed, so their campaign behavior still needs a targeted replay.
Evidence is in `/tmp/toohuman-thunk-replay-65gdnzck/run/`.

**GRNDL-1 boss (w01_11) — FIXED 2026-12-14 (first reached 2026-12-14).** These
two unregistered calls fired only when the `w01_11_HOHBossFight` arena/boss
loaded (campaign4's whole `w01_10` tram run had none). They coincided with the
boss staying dormant (see AN-8); both are now registered and the boss fight and
post-boss transition are verified clean.

| Address | Register context (from log) | Where observed |
|---------|-----------------------------|----------------|
| `0x823E3CD8` | `guest_lr=0x829E37AC guest_sp=0x7024FCB0 r3=0x43E61B08 r4=0xD657488B r5=0x00000004 r12=0x829E36EC r3_vptr=0x820E63F0 vptr_slot_49c=0x82509658` | `w01_11_HOHBossFight`, arena load 2026-12-14 02:57:37 |
| `0x823E1B18` | `guest_lr=0x829E3BC8 guest_sp=0x7024FD30 r3=0x43E61B08 r4=0xD657488B r5=0x00000004 r12=0x829E3B84 r3_vptr=0x820E63F0 vptr_slot_49c=0x82509658` | same instant, same object (`r3_vptr 0x820E63F0`) |

Both calls share receiver vtable `0x820E63F0` and slot `+0x49C → 0x82509658`, so
they are two methods of the same object (likely the boss/its controller).

**Root cause and minimal fix.** An isolated codegen probe (copy of
`port/toohuman_manifest.toml` with a temp out dir, without touching the real
manifest or build) decoded both as 12-byte virtual-base adjustor thunks in gaps
between existing thunks: `lwz r11,-4(r3); subf r3,r11,r3; b 0x824D5B40` at
`0x823E3CD8`, and `lwz r11,-4(r3); subf r3,r11,r3; b 0x824D5BB0` at
`0x823E1B18`. Both tail targets (`sub_824D5B40`, `sub_824D5BB0`) were already
generated functions. The original 8-byte decode (`end=start+8`) truncated at
the tail branch; codegen truncates at the `b`. Added ONLY the two exact 12-byte
entries to `port/toohuman_manifest.toml` under the receiver-adjusting-thunks
section (`end = 0x823E3CE4` for `0x823E3CD8`; `end = 0x823E1B24` for
`0x823E1B18`), then regenerated codegen and rebuilt `toohuman` after
`tools/install_runtime.sh` (runtime sha `19a7e966…`; new play build
`port/out/grndl-fix-20261214`).

**Historical warning.** Session 28 tried the community suggestion (rexglue-sdk
issue #551) of adding broad `0x823E3CD8–0x823E3F30` jump-table entries; codegen
succeeded but the binary then **stalled before VdSwap and hit CP packet
overflow**, so it was reverted. The minimal 12-byte entries do not stall.

**Verified.** Interactive playtest from the fight snapshot (`--telemetry
--lock-health`) logged zero `port-discovery`/`port-equip` lines and zero guest
faults. GRNDL-1 attacks (`damage_events` 26→8544, health lock at 1021, actor vt
`0x821aa368`, max HP 23934) and was defeated (HP 23314→0). Kill set
`GAME_F_GRENDEL_KILLED`, `GAME_F_LEAVING_W01`, `GAME_F_HALL_OF_HEROES_DONE`,
`GAME_F_W00_AIRPORT_DROPSHIP_ARRIVING`, checkpoint `CHK_HALL_OF_HEROS_3`; the
autosave reloaded into the Chapter 2 Aesir arrival cinematic with zero
faults/unregistered calls. Evidence: `/tmp/kilo/campaign6/run/frame-0104.png`,
`frame-0524.png`, `logs/launch-3hm5m5hk/toohuman.log`; snapshot
`~/.local/share/kilo/toohuman-ch2-aesir-20261214`.

The addresses below are unconfirmed candidates. Watch the active log when
opening SKILLS or STATS and when equipping or changing items.

| ID | Address | Notes | Confidence |
|----|---------|-------|-----------|
| HOLE-1 | `0x824F6B98`, `0x824F6BA8` | Retail thunks for vtable slots `+0x450` and `+0x6CC`. Both have references assembled by `lis` + `addi`. Their use in the RPG menus remains unverified. | low |
| HOLE-2 | `0x8256F1B0` | Returns the `CTH1NotificationMessage_SquadInformed` name. Two references in the retail data tables. | low |
| HOLE-3 | indirect target `0x00000000` | The target is already null when the dispatcher receives it. Trace the caller and receiver to find where that target came from. | confirmed |

For an observed nonzero target, verify the retail function and its exclusive end
before adding it to `port/toohuman_manifest.toml`. Check the tail call or vtable
load, rebuild the `toohuman_codegen` target, reconfigure and run the
[offline checks](../PORT.md#offline-checks). Verify registration and replay
the smallest segment that originally logged the miss.

## 5. Input / menu-mapping issues

| ID | Item | Detail | Status |
|----|------|--------|--------|
| IN-1 | Tab is **Back/close**, not "open equipment" | `PORT.md`/`README.md` said Tab opens equipment; corrected. Open EQUIPMENT via the pause ring (Start → 6×Down → A). Close with B. | `FIXED` |
| IN-2 | Contextual LB actions | Session 92 confirmed LB recenters when stationary and LB plus right stick controls free look. Start opens pause. Equipment uses LB for Next Page. | `RESOLVED` |
| IN-3 | Esc binding is profile-dependent | New/stock profiles bind `start=Escape,Return`; legacy/custom profiles may keep `Return` only (SDK stock default is `X,Return`). Check the active profile in F4. | `VERIFY` |

Harness (`tools/playtest.py`) `buttons` = `up/down/left/right/start/back/a/b/x/y`
(map to the XInput bits) plus `lb/rb/ls/rs`; it can drive the pause ring and the
RPG screens. There is **no** automated screen detector for EQUIPMENT/SKILLS/
STATS — use `observe` screenshots plus a post-run `grep port-discovery`.

## 6. Diagnostics — frame pacing (`swaps_per_2s`)

- `swaps_per_2s` = guest **VdSwap (present) calls per 2-second window**, *not*
  host FPS and not per-frame timing. `tools/launch.py` parses the
  `[port-diag] VdSwap rate` line; `tools/playtest.py` reports count/min/median/max.
- Healthy reference (p20): median ~68 (~34 guest presents/s), min dragged low only
  by load stalls.
- Regression signature: median/min collapsing toward <10, no rate line for ~60 s
  (presentation watchdog), `guest_faults>0`, PM4 indirect failures ≥3.
- **FIXED:** the runtime patch logged `swap_count` for *both* format args, so the
  "(total …)" number was wrong. Now logs only the per-window count.
- **Tooling timeout under host load (not a game bug), Session 81:** repeated
  "Window closing, shutting down…" exits were caused by `tools/playtest.py`
  input steps timing out at `max(20, polls/15)` seconds. At ~2.5–10 fps under
  unrelated host load (~20–40 load, full swap), 54–70-poll autopilot bursts
  exceeded 20 s and the runner aborted and closed the game gracefully. No
  guest fault occurred. The autopilot now sends explicit timeouts, and `goto` caps
  movement bursts at 20 polls. Verify under load. Raw runner input still
  uses the original default unless a timeout is supplied.

## 7. Save format reference (for tooling / diffs)

Big-endian `TH1` container in `.../4D5307DE/00000001/TH1_SaveGame*/savegame.txt`:

- Magic `0x12345678`, header size `0x30`, version `0x42`; 20-byte integrity hash
  at `0x10–0x23`, used-size u32 at `0x24`, type at `0x28` (3 SaveGame,
  1 UserProfile), payload at `0x48`.
- The writer at `0x828CDFC0` and verifier at `0x828CE0D0` set the hash field to
  byte `0x2A` followed by 19 zero bytes in the hash input. SHA-1 covers the
  32-byte `MyDigest` resource from the retail XEX followed by the used bytes
  of the normalized container. The [read-only checker](../PORT.md#offline-checks)
  matched all eight campaign and eight profile fixtures.
- **SaveGame file offsets** (reported by offline analysis; re-verify before
  trusting): level `+0x84`, XP `+0x40c`, skill/attribute points `+0x5cc`, skill
  table `0x410..~0x4b8`, equipment item records `~0x900..0x1100`, checkpoint map
  `~0x8af`. **UserProfile**: level `+0x58`, XP `+0x60` (mirror `+0x7c`), points
  `+0x5c`.
- These are **file** offsets, not in-memory pawn offsets. In-memory character
  object is at `pawn+0x17D0`; map `+0x48`, story flags `+0x210`, checkpoint flags
  `+0x248`.
- Both manual and automatic writes have been observed, including the
  interactive Aesir Airport save/reload. AN-7 records the verified Ice Forest reload.

## 8. Verification recipes (harness JSONL)

Pause-ring paths from `CONTROLS` (tap ≈ 10 polls, settle ≈ 0.6–0.8 s):

- EQUIPMENT: `start` → 6×`down` → `a`
- SKILLS: `start` → 3×`down` → `a`
- STATS: `start` → 4×`down` → `a`
- ADV.COMBAT: `start` → 5×`down` → `a`
- Close: `b`

Equipment actions: `a` Equip, `x` Insert, `y` Salvage, `b` Back, `lb`/`rb` page,
`lt`/`rt` weapon category.

Equip + damage-delta check (use the `w01_09` save, `--telemetry --lock-health`):

```jsonl
{"observe": true}
{"polls": 10, "buttons": ["start"]}
{"wait": 0.8}
{"polls": 10, "buttons": ["down"]}
{"wait": 0.65}
{"polls": 10, "buttons": ["down"]}
{"wait": 0.65}
{"polls": 10, "buttons": ["down"]}
{"wait": 0.65}
{"polls": 10, "buttons": ["down"]}
{"wait": 0.65}
{"polls": 10, "buttons": ["down"]}
{"wait": 0.65}
{"polls": 10, "buttons": ["down"]}
{"wait": 0.65}
{"observe": true}
{"polls": 10, "buttons": ["a"]}
{"wait": 1.0}
{"observe": true}
{"polls": 10, "buttons": ["a"]}
{"wait": 0.6}
{"observe": true}
{"polls": 10, "buttons": ["b"]}
{"wait": 1.0}
{"observe": true}
```

Then attack a known enemy before/after equipping and diff `actors[].hp` in the
`observe` payloads. After the run: `grep -i port-discovery <log>` and check
`summary.json` `guest_faults`.

## 9. Offline tooling

The [campaign toolkit](CAMPAIGN-TOOLS.md) now covers bounded navigation
and combat, maps, replay compilation, snapshot checks, idle detection
and guest error correlation. Further work includes exposing level, XP and
skill points after confirming native offsets, and adding visual checks for
EQUIPMENT, SKILLS and STATS. The existing save detector targets English
1280×720 captures. Run 33 observed autopilot `save` report `action_failed`
after its 15-second `check_save` timeout even though the save had been
written and a manual `check_save` returned `OK`; bump or retry the timeout.

## 10. Priority order

1. Cold-reload a copy of the run 34 upper save. Confirm the spawn on
   `w03_04_wellcontrolroom_pers`, check the second well and Walk on Water
   flags and verify a later save. Recheck AN-20 on the entrance route.
2. Reproduce and root-cause AN-19 (Turbine lower checkpoint mid-encounter
   save/reload). Until fixed, keep using the pre-lower-wave trigger workaround.
3. Test RPG-2, RPG-4, RPG-5, RPG-6 and RPG-8 with enough inventory space.
4. Recheck AN-1 and AN-2 with actor telemetry. Keep the GRNDL-1 and Ice Forest
   completion reload tests as regression cases.

## Historical evidence

Use the dated sections to identify the build and context of each finding.
The current priorities above supersede historical next steps.

## Session 77 (2026-12-11) — Equip thunk found, live receiver unknown

**RPG-2 root cause (partial).** Pressing **A Equip** in EQUIPMENT fired one
`[port-discovery] unregistered function call: 0x8249CBA0` at exactly the A-press
time (00:27:34.82, p22 run), and nothing changed. Raw retail bytes at
`0x8249CBA0` (codegen under gdb + capstone): `81830000 816c049c 7d6903a6
4e800420` = `lwz r12,0(r3); lwz r11,0x49c(r12); mtctr r11; bctr` — a 16-byte
virtual-dispatch thunk for **vtable slot +0x49C**, next prologue at `0x8249CBB0`.

**Experiment (failed, reverted).** Registered `0x8249CBA0`/`end=0x8249CBB0`,
regenerated and rebuilt (`port/out/equip-fix-20261211`). Re-testing A Equip then
logged `unregistered function call: 0x00000000` and the process died
(`BaseHeap::Alloc page count too big`, launcher exit code -5). That log
did not identify the null branch. The later SKILLS capture below places
a similar null branch in cleanup. The original Equip slot remains unverified.

**Equip callback setup.** Retail code at `0x82491834–0x82491848` builds
`0x8249CBA0` and queues it via `0x824918A4`. The callback holds the word from
the selected object's `+0x50` at `+0x08` and the function at `+0x18`.
`0x8249BF68` passes the supplied object through the inventory interface cast
at `0x8249CB38`, applies the adjustment from `+0x1C` and calls the thunk.
The expected return PC is `0x8249BF98`. The stored word alone cannot
identify the live receiver.

**Confirmed this session (RPG-1):** at Level 7 the WEAPONS list is populated —
Ceremonial Falchion (Dmg 5, State 10000/10000), Engineer's Mace (Dmg 5, State
4813/10000, EQUIPPED), Bounty 2795, Bio Engineer. Frame pacing during the menu
was healthy (77–91 swaps/2 s, 0 guest faults).

## Session 77 — SKILLS screen crashes on open

**Symptom (confirmed on dispatch-verification build).** Pause ring → SKILLS → A
opens the skill screen and the process dies. Log: `[port-discovery] unregistered
function call: 0x00000000` immediately followed by `BaseHeap::Alloc page count
too big for requested range`. The p24 game process exited on signal 5. The heap
code logs the rejection and returns failure. The SKILLS call's receiver and
branch site are still unknown. The matching Equip error sequence makes it a
comparison case.

An offline diagnostic build is staged at `port/out/skills-diagnostics-20261211`.
When ready for the live test, set both `TOOHUMAN_BUILD_DIR` and `SDK_LIB` to that
directory's absolute path. Start a playtest session on a copy of
`~/.local/share/kilo/toohuman-w01_09-cyberspace-20261211`, select Continue Campaign,
then open pause → SKILLS. Keep the first null-dispatch line and the following
allocator error from the active game log.

- The dispatch line includes guest LR and SP, `r3`–`r5`, `r11`, `r12`, and
  the readable words at `[r3]` and `[[r3]+0x49C]`. The latter is the Equip
  candidate slot. A linked branch normally sits at `guest_lr - 4`. A tail
  thunk inherits the caller's LR.
- The allocation line includes the rejected size, alignment, requested and
  available pages, address range, and guest LR/SP. Match the thread IDs and
  disassemble the guest return sites to trace the two operations.
- A synthetic SDK test verified both log lines, protected and uncommitted
  pointer handling, and deduplication.

**Live retest on the observed-thunks build.** Continue Campaign loaded
`w01_09_c3wellroom_pers` from the copied December 11 checkpoint, and the SKILLS
selection reproduced the crash in the real-world room. The null branch is
at `0x824FCF40` (LR `0x824FCF44`). It reads the first virtual slot on a
36-byte record at `0x41A2FA00` with a zero vptr. The saved caller LR
`0x83124540` places this in the registered global cleanup callback
`0x83124520`. On the same thread the allocator then rejects
`size=0x5C740000` at LR `0x82A6F7C4`. The error sequence occurs during
cleanup. The condition that starts that path still needs investigation.
Evidence is in `/tmp/toohuman-fixes-live.R8cT9K/run/` (`frame-0011.png` and
the runtime log in `logs/launch-gtmt8e_j/`, lines 9776–9777).


## Offline menu recovery build (2026-12-11)

The earlier manifest omitted CRT setjmp/longjmp recognition. For example,
after a script error, `0x82803B20` should jump back to the protected call
at `0x82803D30`. An ordinary C++ return instead continues at `0x82803B24`
into panic and exit. The regenerated build unwinds to the protected call
in synthetic tests including nested handlers. Whether the SKILLS crash
takes that path remains a live question.

The isolated build is in `port/out/script-recovery-20261211`. For a later
test on a copied profile, point both `TOOHUMAN_BUILD_DIR` and `SDK_LIB` at
that absolute directory. The default launcher selection remains unchanged.

- For SKILLS, set `TOOHUMAN_TRACE_SCRIPT_ERRORS=1` to record the VM's top
  string at error entry (up to 256 bytes). Check `[port-script]` and
  `[port-exit]` before interpreting any cleanup errors. Verify opening the
  tree, spending a point and preserving it through save/reload separately.
- For Equip, start with `TOOHUMAN_EQUIP_PROBE=trace` to record the receiver,
  table and target without forwarding. Check the `[port-equip]` line.
  `TOOHUMAN_EQUIP_PROBE=dispatch` enables experimental forwarding only for
  known retail pairs with a registered target. The default leaves the
  thunk unregistered. The base handler at `0x825D6EF8` simply returns.
  Derived tables point at `0x826E0488` or `0x82701640`. Compare the equipped
  marker, item stats and persistence. A dispatch line alone proves none of these.
- For AN-1 and AN-2, recapture actor counts. One p25 sample listed eight
  entries with only six live slots, including two stale duplicates. The new
  reader follows the live count and reports the actor pointer and raw
  damage words. Reassess coincident actors by pointer before inferring AI state.

## campaign1 verification, December 12

The overnight dispatch-verification log recorded two unresolved addresses,
each once. The run used a health lock. Save & Quit returned to the title.
The campaign and user profile both passed check_save. The local snapshot
is in `~/.local/share/kilo/toohuman-campaign1-20261212-102810/final`
(campaign SHA-256 `501e7f1c2340ff89789e623365a1875345696c31293828aca30cd71bfdffeed1`).
Use Continue Campaign. Ignore the inherited December 9 player-state file.

- `0x824F6BC8` is a four-instruction virtual call through slot +0x6DC.
  The manifest now generates it. The synthetic test invokes the generated
  body and checks the receiver, destination, link register and result.
- `0x8249CBA0` reached table `0x8214B5A8`, method `0x826E0488`.
  On a disposable manual-save copy with script recovery, A replaced
  Engineer's Mace with Ceremonial Falchion. SKILLS opened and one point
  in Idunn's Touch took the unused count from 21 to 20. After Save Game,
  a new process showed the Falchion equipped and Idunn's Touch at 1/8.
  See the sibling check/ and reload/ captures. Both items had damage 5.
  The saved campaign in final/ has no test allocations.
- Diagnostic logging still reports a nil call after Equip and missing
  List Navigation parents for skill clones. Protected recovery lets the
  menus continue. The script errors themselves remain open.

The staged build is `port/out/campaign1-20261212`. Set both
`TOOHUMAN_BUILD_DIR` and `SDK_LIB` to its absolute path. Guarded Equip
dispatch is now the default in this build. Set `TOOHUMAN_EQUIP_PROBE=trace`
to log without forwarding or `off` to disable registration.

The staged build loaded a copy of final/ at Level 8 in
`w01_09_c3wellroom_pers` near (-15183, 6812, -4804). Both saves lost
`GAME_F_HOH_WELL_3` on Continue. The replay used the overnight health lock
and steps 15–280 with idle delays removed. Positions diverged during combat.
Across 298 steps including another successful Equip with no override, the
runner reported zero guest faults and zero unregistered calls. No live
call counter was installed for the +0x6DC slot, so its exact hit is unproven.
All five offline tests passed.

## Session 92 live observations (2026-12-24)

- **Pause-ring Save Game selection/verification is location-dependent.**
  On run18 (old process, old `SAVE_CONFIRMATION` pattern) manual `s.save()`
  succeeded at w02_08 checkpoints and after the four-cell arena, but at the
  w02_09 circular arena center it reported `could not find Save Game on pause
  ring` and left the **SAVE & QUIT** confirmation (`Are you sure you would
  like to save & quit?`) open. Pressing A there would quit to title; B safely
  cancels. Do not auto-confirm after a failed `s.save()` without capturing the
  screen. New processes load the patched `SAVE_CONFIRMATION` signature.
- **`CellsJson` telemetry in run18/run20 is empty.** Run18 used
  `iceforest-thunks-20261224`, whose cell scan only walks the engine pawn
  list; all cells returned `[]`. `iceforest-thunks-20261224b` has the
  manager-based scan; run20 validated it live and cells were still `[]`. See
  Session 93–94 for the static cause (`num > 256` filter and category cap).
- **`face`/`_turn` is unsafe while the pawn is sliding/coasting.** After
  movement, `face` can make the pawn circle because native steering fights
  the forced yaw; recenter + camera free-look (`LB+right stick`) is safer for
  inspection. Right-stick alone is attack, and `LT+right stick` triggers
  `Slaughtering Fist`/targeting lock (do not use for camera).
- **Hidden arena `w02_arena01` instancing.** Entered via the sealed wall at
  w02_08 `(-214254,-80169,z29170)`; the arena runs at positive Y (~222k)
  under the same `w02_08_Tree_Forest_pers` map name and is stored in separate
  `w02_arena01_*` packages. The seven z≈34720 energy-cell spawners are
  upper-tier props, not shootable from the floor; progression is
  floor-clearing → lifts → launchpad → top reward room. Exiting near the
  arena spawn bridge auto-returns outside to `(-213615,-80064,29170)`.
- **Save & Quit dialog caution.** A failed `s.save()` can sit on the SAVE &
  QUIT prompt; always B-cancel it before issuing gameplay inputs.

## Session 93–94 live observations (2026-12-25)

- **Pause-ring `s.save()` false negative while the save actually writes.**
  At 17:31 on run20 the harness pressed Save Game and A after the confirmation
  appeared, then returned `Save Game did not produce a verified campaign save
  write`. However `TH1_SaveGame0/savegame.txt` did change at 17:31:31 (mtime,
  10528 used bytes vs 10512 in the previous `w02_11` snapshot) and
  `check_save` reports `OK (campaign, 10528 used bytes)`. The snapshot
  `toohuman-ch2-w0211-gate-open-20261225` therefore contains a **valid new
  `w02_11` campaign save**, SHA-256 `3fcf6dbc64232dedc50ff25ed3e4ef08e7a0ad8de05f533cc4ba90ab296a49f9`.
  The verifier likely rejected because `SAVE_CONFIRMATION` was still visible
  during its short post-write poll. **Do not trust `s.save()`'s failure message
  alone**: compare `savegame.txt` stat/hash before and after, run `check_save`,
  and check the dialog visually. Runs 21–23 reloaded the save outdoors
  with 38 flags.
- **`CellsJson` still empty on `iceforest-thunks-20261224b`.** Live run20
  produced `cells: []` throughout. Static cause in
  `port/src/playtest_state.cpp:288-295`: `scan` returns early when
  `num > 256`, and the category loop only covers `category <= 10`. At the
  close state category 5 had `num=2118` (skipped) and category 11 (`num=2`)
  was never visited. No code fix applied.
- **Cyberspace well/pad is a Lift hold, not an A-press switch.** Outdoor forest
  well (`(-163264,-151616,34416)`) A-prompt at
  `(-163096.88,-151637.19,34270.48)` enters `w02_c3_section11_art_D00`.
  On the Lift pad `(11332,6937,-140)`, stand still, face the golden door/tree
  `(11052,7284)`, tap LB to recenter, then hold LT for ~12 polls: white flash,
  gate opens (`InterpActor 5833fcaa`). A at the pad only jumps; LT at the door
  does nothing. Gate stays open after exiting and re-entering Cyberspace.
  LIFT (`GAME_F_LIFT_POWER_ACTIVE`, 0x89) and PUSH (`0x88`) were already active
  before this run; only `GAME_F_IF_WELL_3` was added during the run (total 39
  flags). Useful frames:
  `/tmp/kilo/ch2-run20/run/frame-19831.png` (Lift stance),
  `frame-19832.png` (flash), `frame-19833.png`,
  `frame-19834.png` (open gate), `frame-20955.png`/`frame-20960.png`/
  `frame-21062.png` (still open after re-entry; blocked trail).
- **Outdoor bridge remains closed after the Cyberspace gate opens.** Exited
  Cyberspace and followed w02_11 D03 north to `(-162560,-145468,34252)`;
  blocked before the bridge with the giant obelisk visible ahead. The bridge
  `InterpActor 05e79970 (-162582,-144830,34364)` / remote `01ed8e60` appears
  not to have fired. Unresolved: needs full gate interp/cutscene, another
  trigger, or another progression step before bridge `912e7728` applies.
- **Trail beyond the open Cyberspace gate is stuck at rock geometry.** Path
  reaches `(10877,7294,-53.1)` then blocks around `(10864,7283,-52)` to
  `(10886,7301,-54)`. `go_to` oscillates; jump and strafe cannot climb the
  gap. No `SK_CharacterBlockingVolume` found there; local rocks are static
  meshes (`3c4a2ead`, `1511420e`, `6d5a072b`, `bce58f9a`, `62a1b366`,
  `a38aa733`). Need an alternative approach angle/route or find the actual tree
  sequence (see `docs/DEEPSEEK-HANDOFF.md` section 93–94 notes).
- **Run stopped at user request.** Game pid `4013687` received SIGTERM after
  the save write; playtest runner and FIFO keeper exited; no game/playtest
  processes remain. Durable snapshot with final state, `out.log` and logs:
  `~/.local/share/kilo/toohuman-ch2-w0211-gate-open-20261225`.


## December 27 offline review of runs 20–28

- **Save confirmation.** The previous match accepted dark scenes and both
  dialog titles. The revised English 1280×720 detector uses the title.
  Stable writes are independent of the post-save screen. When the selected
  build includes `check_save`, a failed campaign check fails the action.
  Confirm timing on a live copied profile next time.
- **Cell telemetry.** The new scan includes category 11 before generic loot,
  accepts pools of 2,118 entries and checks readability through the last
  field at +0x840. Synthetic tests passed. Live counts remain unverified.
- **Guest dispatch.** Run 23 recorded one call to `0x824D6DD0` at
  17:20:28, LR `0x824E91D4`. The staged binary registers the exact
  five-instruction body ending before `0x824D6DE4`. Check runtime logs at
  the lower floor. The actor had already lost HP four times before the call.
- **Progress.** See the [current handoff](DEEPSEEK-HANDOFF.md) for the
  actual reload position and the run 30 completion result.

## December 27–28 live campaign completion (run 30)

- **Progress.** Continued from the run 26 stair snapshot through all four
  elevated Hod damage phases, lower-floor barrier emitters, final escorts, Hod,
  the post-boss cutscene and the Aesir C3 shrine transition. Hod's elevated
  HP verification sequence was `28930 → 27484 → 26038 → 24592 → 23146`, then
  the ground fight brought it from 23,146 to 0.
- **Barrier cells and gate access.** On the lower floor, HP-1577 cells at
  `z51025` controlled blocked corridor gates. Destroying the emitter cells
  `0x44687800` and `0x44686800` opened the route; direct-fire attempts needed
  fresh facing and often missed moving or poorly aligned targets.
- **Ground-floor combat.** Clearing five escorts first (including elevated
  `0x821060c8`) opened the direct Hod fight. Melee hits were slow to land;
  close-range sustained RT fire was productive. After each burst window Hod
  jumped away, so the working loop was dynamic `go_to` chase → approach under
  220 units → `face_toward` → repeated `fire(polls=30)`, re-facing after three
  misses or a target relocation. `campaign.py combat --execute` also landed
  damage but reported `approach_blocked` near its configured stop distance.
- **Save and reload.** During the post-boss transition the game wrote a
  campaign autosave at 08:17:30 local (`75225f11…a84a9fc67`, 11,448 used bytes;
  native `check_save` OK). `checkpoint --store` published it at
  `~/.local/share/kilo/toohuman-ch2-iceforest-clear-20261228/campaign-20261228-082045-11acd242`.
  Cold reload via `resume --latest` required `TOOHUMAN_BOOT_TIMEOUT=90` for
  first-boot Vulkan pipeline compilation (default 30s timed out), then title
  `start` → `Continue Campaign` `a`. The checkpoint resumed at
  `w00_03_AesirC3Shrine_pers`, `(-19728,-10976,92.7)`, 1,340 HP,
  `GAME_F_ICE_FOREST_DONE` present.
- **Shutdown evidence.** Run 30 closed via `campaign.py close --execute`;
  `summary.json` was `complete` with `guest_faults: 0` and
  `unregistered_calls: {}`. Run 31b verified the shrine reload. No source or tooling code changes were made for this run.

## January 1 — World Serpent Well Control Room checkpoint 1 (run 33)

- **Progress.** Continued from the cleared Ice Forest snapshot with the
  December 27 build. Triggered `GAME_F_GOING_TO_W03` at the Aesir C3 shrine
  north indentation, crossed Aesir Lobby/Junction, elevator, bridge, Airport
  approach and World Serpent arrival. Used the well at `(-3792,-3456,-720)`,
  solved Push at rune pad `(20760,9616)` facing boulder `(21021,10100)` (LB
  recenter, RT held 90 polls), followed Thor north through the walkway
  collapse (landing near `(-3952,1708)`), transitioned around `x~8500` into
  `w03_03_c3_turbinebarracks_pers`, crossed the spinning floor and cleared the
  upper y13k chamber (10 × `0x820f5640` + 2 × `0x82103798`). Descended and
  deliberately entered the lower reinforcement trigger `(10891,16176)`, then
  cleared three spawned squads (17 × `0x820f5640` + 2 × `0x82103798`; three
  distant `0x820f8150`/`0x820f96d0` left behind). The west gate opened and the
  corridor exit volume near `(12050,21100)` transitioned to
  `w03_04_c3_wellcontrolroom_pers` at `(12021.1, 21023.6, -2712.8)`, health
  `1340/1340`, 42 flags, with `CHK_WORLD_SERPENT_1`, `GAME_F_WS_WELL_1` and
  Push active.
- **Save.** Manual Save Game passed native `check_save`:
  `OK (campaign, 11520 used bytes)`, 14,336 bytes, SHA-256
  `b84b1efa1b6dea36bb8071ea33d66eb73e3a25f9b782e9c7a27a21349aa92a29`.
  Durable snapshot
  `~/.local/share/kilo/toohuman-ch2-worldserpent-wellcontrol-20270101/campaign-20270101-062041-b5abf70b`.
  Cold reload not yet verified.
- **AN-19 sequence softlock.** Saving/closing at the Turbine lower checkpoint
  after clearing only the visible lower wave, reloading later, spawned at
  `(11434,16109)` in `w03_03_c3_turbinebarracks_pers`. The lower wave reset but
  clearing it did not open the west gate near `x~11065`; trigger
  `(10891,16176)` was behind that gate, later squads and the exit monitor
  stayed inactive, the final exit door stayed closed and hostiles telemetry
  showed zero after clears. Workaround: reload the Ice Forest snapshot and
  replay Aesir plus World Serpent, entering `(10891,16176)` before clearing
  the lower wave. Game/sequence-state bug, not root-caused in recomp code.
- **Tooling.** Autopilot `save` reported `action_failed` after `check_save`
  timed out at 15 seconds, although the save file was written; manual
  `check_save` returned `OK`. Increase or retry the timeout.
- **Observation.** Orange spider actor `0x82196c70` (HP `492/592`) follows the
  player, shows an A prompt and takes no tracked damage; left alive. Identity
  unconfirmed. No source, tooling or game files changed for this run.
