# Input recordings

Deterministic pad recordings for regression testing. Each file is one
`buttons lx ly rx ry lt rt` hex line per poll, produced with
`TOOHUMAN_INPUT_RECORD`.

Replay one:

```bash
TOOHUMAN_INPUT_REPLAY=recordings/03-chapter1-finale-to-ch2-title.input \
  ./tools/launch.py --mute 0
```

Use the same user data root the recording was made against, or the run will
diverge at the first menu prompt. Replay is deterministic only for a matching
boot timing; if a recording desynchronizes, it still exercises boot, menu and
input handling but won't reach the recorded gameplay state.

| File | Polls | Covers |
| --- | --- | --- |
| `01-boot-skip-menu-reload.input` | 16,296 | Boot, title skip, menu navigation, checkpoint reload |
| `02-campaign-arena-to-vault.input` | 144,044 | Long campaign run from the post-ambush arena to the serpent vault |
| `03-chapter1-finale-to-ch2-title.input` | 38,034 | Vault gate through the Chapter 1 finale cinematics to the Chapter 2 title |

The recordings contain only controller states, not game data.
