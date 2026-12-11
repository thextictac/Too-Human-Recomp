# DeepSeek campaign handoff

## Resume from the well room

Start in the repository root. The December 10 p20 run reached the third
Hall of Heroes well and entered Cyberspace. Use this whole-profile snapshot.
The runner copies it into a new session directory.

```bash
th_profile="$HOME/.local/share/kilo/toohuman-w01_09-handoff-20261210"
th_session=$(mktemp -d /tmp/toohuman-w01-09.XXXXXX)
th_build="$PWD/port/out/dispatch-verification-20261211"
TOOHUMAN_BUILD_DIR="$th_build" SDK_LIB="$th_build" \
  ./tools/playtest.py session "$th_profile" --telemetry --screenshots milestones --output "$th_session/run"
```

The named build compiled and linked offline with all four dispatch addresses
registered. The first live boot and gameplay replay are pending.

Select **Continue Campaign**. Verify the first playing sample's checkpoint
map and position. The save names `w01_09_c3wellroom_pers` and has SHA-256
`9fff01e5acdee9106c79d44b2879e1e9c14068af4a8dd09396a05d42218b5355`.
The older `-cyberspace-glade` snapshot has the same campaign save as the
earlier well-room entry snapshot. The inherited `player-state-at-close.json`
in these snapshots describes the earlier Fissure run. Use the new session's
telemetry and the p20 `steps.jsonl` for current evidence.

Send one JSON command per line. Use `{"observe":true}` to get a fresh
screenshot before making a decision. With the FIFO autopilot, keep
`run/`, `stdin`, and `out.log` under a common `--base` directory. Use
`shot --fresh` for a new capture and `state` for live telemetry.
Keep one input writer active. Use the recorded route as a reference and
save short segments with explicit checks as you verify them.

## First live checks

1. **Equipment and skills.** From a copy of the handoff, use pause → Equipment →
   Weapons. Verify that the populated level-7 profile shows its items, equip a
   different usable weapon, and spend one skill point. Save, restart from that
   run's `profile/`, and verify both changes in the menus. Compare weapon
   damage at the same range against the same enemy type and phase. See
   [RPG-1 through RPG-7](KNOWN-ISSUES.md#2-open-verification-items--rpg--progression-highest-priority).
2. **Cyberspace.** Clear enemies as needed and walk onto the pad while tapping
   A. The working entry was near `(-12747,14435,-4533)` and landed near
   `(472,2445,4595)`. `GAME_F_HOH_WELL_3` marked entry. Follow the path
   toward increasing X. The last proven glade position was
   **`(3703,2351,4887)` in X/Y/Z order**. Follow the downhill path to the
   boulder, push it into the wooden gate with RT, and return via the well.
   Capture the boulder/gate and the real-world face door at
   `(-15210,16533,-4982)`. Confirm the unlock by walking through and waiting
   for `{"expect_checkpoint_map":"w01_10_SarcophagusEndRoom_pers","timeout":30}`.
3. **Tram and GRNDL-1.** Try the cube switches near `(-15183,23231)` and
   `(-14906,24426)`, wait for the platform, and ride to the arena approach
   near `(-15254,42795)`. The estimated entry band is near
   `(-15255,46497)`. The walkthrough suggests melee when GRNDL-1 is on
   all fours, ranged hits to the chest when it stands, and dodges to shake
   off drones. Capture each phase and the transition after the kill. Use
   normal health for the gameplay verification pass.
4. **Aesir and Ice Forest.** Reach controllable gameplay, verify the alignment
   choice and map/travel, then manually save in interactive Ice Forest.
   Cold-reload that copied profile and confirm it resumes in playable Ice
   Forest before calling the transition verified. The older cinematic run
   returned to title and its disk save still names `w01_03_Garage_Tram_pers`.

If a puzzle or encounter stalls, capture the screen and check the position,
enemy state, and flags before retrying. Use the smallest failing segment to
compare builds. Record the save hash, reload location, and timed log events
for each verified segment.

## References for debugging

- Session 74 in the [development log](../DEVLOG.md) and the recorded frames
  under `/tmp/kilo/p20/run/`, especially
  `frame-6851.png` for entry and `frame-7687.png` for the last glade position.
- [Archived walkthrough for the boulder, tram, boss, and Aesir](reference/too-human-walkthrough-retro-game.md)
  in the Hall of Heroes section around lines 312–361.
- [Guest dispatch watch list](KNOWN-ISSUES.md#4-guest-dispatch-watch-list).
  A resumed `w01_09` session starts after all four observed calls. Use the
  canal and `w01_06` snapshots to retest them, and inspect
  `summary.json` for `unregistered_calls` and `guest_faults`.
