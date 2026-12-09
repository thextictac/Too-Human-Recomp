# Input recordings and playtest routes

Run [hall-of-heroes-smoke.json](hall-of-heroes-smoke.json) with
`./tools/playtest.py run recordings/hall-of-heroes-smoke.json` to open the Hall
of Heroes checkpoint and send movement and attack inputs. The output directory
contains screenshots and logs for verification. See [PORT.md](../PORT.md#unattended-playtests)
for requirements and route commands.

The legacy `.input` recordings are pad traces. Each file is one
`buttons lx ly rx ry lt rt` hex line per poll, produced with
`TOOHUMAN_INPUT_RECORD`.

Replay one:

```bash
TOOHUMAN_INPUT_REPLAY=recordings/03-chapter1-finale-to-ch2-title.input \
  ./tools/launch.py --mute 0
```

Use the same user data root the recording was made against, or the run will
diverge at the first menu prompt. These traces advance by controller poll and
can desynchronize when boot or loading timing changes.

| File | Polls | Covers |
| --- | --- | --- |
| `01-boot-skip-menu-reload.input` | 16,296 | Boot, title skip, menu navigation, checkpoint reload |
| `02-campaign-arena-to-vault.input` | 144,044 | Long campaign run from the post-ambush arena to the serpent vault |
| `03-chapter1-finale-to-ch2-title.input` | 38,034 | Neutral inputs only |

The recordings contain only controller states, not game data.
