# Input recordings and playtest routes

## JSON routes

Run [hall-of-heroes-smoke.json](hall-of-heroes-smoke.json) with
`./tools/playtest.py run recordings/hall-of-heroes-smoke.json` to open the Hall
of Heroes checkpoint and send movement and attack inputs. The output directory
contains screenshots and logs for verification. See [PORT.md](../PORT.md#unattended-playtests)
for requirements and route commands.

To compile a recording offline, set `BASE` to the directory containing
`run/route.json` and `run/steps.jsonl`. Use a new output file.

```bash
python3 tools/campaign.py --base "$BASE" replay --output "$BASE/review.json"
```

The compiler preserves explicit waits and observed loading transitions,
removes recorded gameplay decision time and inserts map and flag checks.
Old delays stay intact unless you supply `--legacy-delay-cap`. That option
can shorten intentional waits. Review warnings about jumps, mismatched
events and `poses.jsonl` before replaying. A slice still starts from the
original checkpoint. A completed recipe confirms the inputs ran. Inspect
the game state or add a [visual goal](../PORT.md#verify-a-route-one-landmark-at-a-time)
to check the outcome.

## Legacy pad traces

Each `.input` file contains one `buttons lx ly rx ry lt rt` hex line per
controller poll. Record with `TOOHUMAN_INPUT_RECORD` and replay with
`TOOHUMAN_INPUT_REPLAY`. Use absolute paths and a disposable copy of the
original starting profile. Boot and load timing can change the outcome.
The third file contains only neutral inputs despite its filename.

| File | Polls | Covers |
| --- | --- | --- |
| `01-boot-skip-menu-reload.input` | 16,296 | Boot, title skip, menu navigation, checkpoint reload |
| `02-campaign-arena-to-vault.input` | 144,044 | Long campaign run from the post-ambush arena to the serpent vault |
| `03-chapter1-finale-to-ch2-title.input` | 38,034 | Neutral inputs only |

The recordings contain only controller states, not game data.
