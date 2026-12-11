# Known issues & verification backlog

Living tracker for making the Too Human recomp **playable and bug-free**, not just
completable. Add/close items as they are verified. Evidence and exact re-check
steps are included so a future session does not re-tread ground.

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
- Movement, camera, melee (right-stick), gun (`rt`), dodge; zone transitions.
- **EQUIPMENT → WEAPONS screen renders**: character model, weapon-category tabs
  (LT…RT), tutorial popup, and legend `Y Preview · A Equip · X Insert ·
  Y Salvage · B Back · RS Zoom · LB Next Page · RB Auto-Salvage`. Evidence:
  `/tmp/kilo/run3_north1.png`, `/tmp/kilo/run3_equip1.png` (1280×720 harness
  captures, Dec 3). This predates the DEVLOG and was not recorded there.

## 2. Open verification items — RPG / progression (highest priority)

The telemetry hook (`port/src/playtest_state.cpp`) reports only pawn
position/health/actors/flags/map. It does **not** expose level, XP, skill
points, equipment, or inventory, so these screens must be verified by
screenshot + save-file diff.

| ID | Item | Why it matters | How to verify | Status |
|----|------|----------------|---------------|--------|
| RPG-1 | Weapon/item list populates | Early capture `/tmp/kilo/run3_equip1.png` shows **empty** list panels at Level 1/Champion; may be "no items yet" or a list-render bug | Load the `w01_09` save (24 items) → pause ring → EQUIPMENT → WEAPONS; screenshot must list items | `VERIFY` |
| RPG-2 | **A Equip actually equips** + stats/damage change | Core loop; a silent no-op would make equipment useless | Note `EQUIPPED`/yellow outline + right-side stats; kill the same enemy with old vs new weapon and compare `actors[].hp` deltas from telemetry | `VERIFY` |
| RPG-3 | SKILLS screen + spending skill points | Levels grant "Skill Points!"; are they spendable? | pause ring → SKILLS (3×Down) → A; spend a point; confirm tree/values change | `VERIFY` |
| RPG-4 | STATS screen renders and tracks level | Growth feedback | pause ring → STATS (4×Down); compare values across levels | `VERIFY` |
| RPG-5 | ADV.COMBAT screen renders | Combo/ability UI | pause ring → ADV.COMBAT (5×Down) | `VERIFY` |
| RPG-6 | Loot pickup + X Insert + Y Salvage + auto-salvage | Inventory lifecycle | Kill enemy with drop, pick up with A, open EQUIPMENT, confirm count/IDs change; try X insert and Y salvage | `VERIFY` |
| RPG-7 | Persistence after save/reload | Equip/skill changes must survive | Equip + spend point → `{"action":"save"}` → restart from `profile/` → Continue → reopen EQUIPMENT/SKILLS; compare `savegame.txt` item records | `VERIFY` |
| RPG-8 | Armor / rune / charm / ability slots | Left-column equipment categories; class build system | Navigate each left-column category; equip in each | `VERIFY` |

## 3. Known gameplay anomalies

| ID | Item | Evidence / hypothesis | Confidence | Status |
|----|------|-----------------------|------------|--------|
| AN-1 | ~11 goblins frozen at one transform (`w01_07`, `(-13373.7,-21039.0,-32.8)`, hp 202, 690 samples, no faults) | Spawner emits a wave at one transform while AI/encounter tick never activates; not a missed-function symptom here (no `port-discovery`, no fault). Spawn-node tables exist but none match. | med | `VERIFY` |
| AN-2 | Blue mech `0x82197658` "point-blank gun immunity" | Likely a legitimate finisher/downed state (`+0x884` can-take-damage gate); `Config/TH1Combat.ini` has troll `__BulletProof` variants but none for this actor. Gun works on copper mechs at range. | med (intended) / low (recomp bug) | `VERIFY` |
| AN-3 | Grinding Beast "weakened phase invulnerable" | **Not a bug** — it is damageable; sustained `ry` flicks + `rt` killed it (362→152→dead). | high | `RESOLVED` |
| AN-4 | Cyberspace well trigger finicky | Walk onto the pad while tapping A; area must be enemy-clear. | high | `RESOLVED` |
| AN-5 | `w01_07`→`w01_08` lift needs standing at the lip | Stand on the lip so the lift carries the player into the next map. | high | `RESOLVED` |
| AN-6 | Save in Cyberspace | The p20 save wrote a new `w01_09_c3wellroom_pers` checkpoint. The final sample placed Baldur at the real-world well. Cold-reload the handoff to confirm the spawn and which flags persisted. | med | `VERIFY` |
| AN-7 | Chapter 2 checkpoint write | The earlier cinematics left a `w01_03_Garage_Tram_pers` save on disk. Several later Hall of Heroes room transitions did autosave. Check the write after reaching interactive Ice Forest. | high | `VERIFY` |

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

The addresses below are unconfirmed candidates. Watch the active log when
opening SKILLS or STATS and when equipping or changing items.

| ID | Address | Notes | Confidence |
|----|---------|-------|-----------|
| HOLE-1 | `0x824F6B98`, `0x824F6BA8` | Unaccounted 0x10-byte slots in the `0x824F6Bxx` thunk family (neighbours load vtable slots +0x4BC/+0x4C8); likely +0x4C0/+0x4C4 | med-high |
| HOLE-2 | `0x8256F1B0` | Next getter after delegate siblings `0x8256F180/190/1A0` (slots 0x4C/0x50/0x54); only a hole if invoked indirectly | low-med |
| HOLE-3 | vtable slot `0x00000000` | Runtime treats null slot as a no-op; a new screen can render but be inert | med |

**Fix procedure if a `port-discovery` address appears:** register it in
`port/toohuman_manifest.toml` with a byte-exact end address (disassemble to the
next entry / gdb-dump the bytes), rebuild the `toohuman_codegen` target, apply
`patches/generated-code-patches.md` if needed, then `tools/install_runtime.sh`
and rebuild. Note the address + boundary in this file.

## 5. Input / menu-mapping issues

| ID | Item | Detail | Status |
|----|------|--------|--------|
| IN-1 | Tab is **Back/close**, not "open equipment" | `PORT.md`/`README.md` said Tab opens equipment; corrected. Open EQUIPMENT via the pause ring (Start → 6×Down → A). Close with B. | `FIXED` |
| IN-2 | LB double-bound | `PORT.md` says LB recenters; `DEVLOG` notes `0x100` also opens pause; EQUIPMENT uses LB for Next Page. Verify recenter/pause conflict. | `VERIFY` |
| IN-3 | Esc binding is profile-dependent | New/stock profiles bind `start=Escape,Return`; legacy/custom profiles may keep `Return` only (SDK stock default is `X,Return`). Enter always pauses. | `VERIFY` |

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

## 7. Save format reference (for tooling / diffs)

Big-endian `TH1` container in `.../4D5307DE/00000001/TH1_SaveGame*/savegame.txt`:

- Magic `0x12345678`, header size `0x30`, version `0x42`; 20-byte integrity hash
  at `0x10–0x23` (guest-validated via `0x827709A0`→`sub_82A4D1F8`, **not** an
  md5/sha1 of on-disk ranges — do not hand-edit without resolving it); used-size
  u32 at `0x24`; save type at `0x28` (3 SaveGame / 1 UserProfile); payload chunk
  at `0x48`.
- **SaveGame file offsets** (reported by offline analysis; re-verify before
  trusting): level `+0x84`, XP `+0x40c`, skill/attribute points `+0x5cc`, skill
  table `0x410..~0x4b8`, equipment item records `~0x900..0x1100`, checkpoint map
  `~0x8af`. **UserProfile**: level `+0x58`, XP `+0x60` (mirror `+0x7c`), points
  `+0x5c`.
- These are **file** offsets, not in-memory pawn offsets. In-memory character
  object is at `pawn+0x17D0`; map `+0x48`, story flags `+0x210`, checkpoint flags
  `+0x248`.
- Manual saves only (see AN-7).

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

## 9. Proposed offline tooling improvements (not yet implemented)

- Expose `+0x884` (can-take-damage) and `+0xc64` per actor in `ActorsJson` to
  test AN-2 directly.
- Expose level/XP/skill points from the in-memory character object once the
  in-memory offsets are confirmed (the file offsets in §7 are not the same).
- Add pixel/OCR screen detectors for EQUIPMENT/SKILLS/STATS and a
  `menu_open(screen)` harness action, so these can be regression-tested.
- Decode/validate the 20-byte save hash to enable safe save-editing for tests.

## 10. Priority order

1. RPG-1/RPG-2 (does the item list fill and does Equip change damage?) — core loop.
2. RPG-3/RPG-7 (spend a skill point; does equip/skill survive save→reload?).
3. AN-2 (blue mech) and AN-1 (goblin pile) with the new damage/AI telemetry.
4. RPG-6/RPG-8 (loot/insert/salvage/armor/rune slots), then RPG-4/5.
5. HOLE watch on every new screen; register any `port-discovery` hits.
6. Continue Chapter 1 finale (Cyberspace boulder → face door → tram → GRNDL-1)
   once the RPG systems are signed off.

## Session 77 (2026-12-11): Equip thunk found; vtable slot +0x49C is null

**RPG-2 root cause (partial).** Pressing **A Equip** in EQUIPMENT fired one
`[port-discovery] unregistered function call: 0x8249CBA0` at exactly the A-press
time (00:27:34.82, p22 run), and nothing changed. Raw retail bytes at
`0x8249CBA0` (codegen under gdb + capstone): `81830000 816c049c 7d6903a6
4e800420` = `lwz r12,0(r3); lwz r11,0x49c(r12); mtctr r11; bctr` — a 16-byte
virtual-dispatch thunk for **vtable slot +0x49C**, next prologue at `0x8249CBB0`.

**Experiment (failed, reverted).** Registered `0x8249CBA0`/`end=0x8249CBB0`,
regenerated and rebuilt (`port/out/equip-fix-20261211`). Re-testing A Equip then
logged `unregistered function call: 0x00000000` and the process died
(`BaseHeap::Alloc page count too big`, launcher exit code -5): the slot target
is **null in guest memory**, so registration turns the silent no-op into a
crash. The manifest entry was replaced by a comment note (not enabled) and the
dispatch-verification build remains the safe play build.

**Next step for RPG-2.** Populate/HLE vtable slot +0x49C (as the vtable-HLE path
does for the GPU device), or find the static target the retail vtable holds for
the equipment-list object. Capture the object and its vtable while the
EQUIPMENT screen is open. Check whether **X Insert** and **Y Salvage** hit the
same thunk/slot.

**Confirmed this session (RPG-1):** at Level 7 the WEAPONS list is populated —
Ceremonial Falchion (Dmg 5, State 10000/10000), Engineer's Mace (Dmg 5, State
4813/10000, EQUIPPED), Bounty 2795, Bio Engineer. Frame pacing during the menu
was healthy (77–91 swaps/2 s, 0 guest faults).

## Session 77: SKILLS screen crashes on open (null vtable dispatch)

**Symptom (confirmed on dispatch-verification build).** Pause ring → SKILLS → A
opens the skill screen and the process dies. Log: `[port-discovery] unregistered
function call: 0x00000000` immediately followed by `BaseHeap::Alloc page count
too big for requested range`; launcher exit code 1. Run p24 (samples 3113,
median 80 swaps/2 s, 0 guest faults) ended this way.

**Same signature as the Equip thunk:** a menu object dispatches through a vtable
slot that is **null in guest memory**, so the indirect call targets address 0.
EQUIPMENT opens (renders) but its Equip action hits the null +0x49C slot; SKILLS
crashes during screen construction. This makes the RPG menu systems the highest-
priority portability gap after campaign progression.

**Next step:** find where the pause-menu objects' vtables are built/populated.
Extend the existing vtable-HLE path (which already supplies the GPU device's
slot 0 for `dev=400f8980`) to these menu vtables, or register/populate the
missing slots. Capture the crashing object's vtable pointer and slot index from a
debug run. Verify against STATS and ADV.COMBAT too, since they share the pause
ring and may crash identically.
