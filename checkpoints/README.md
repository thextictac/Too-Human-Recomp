# Campaign checkpoints

Manual save games captured during development, ordered by campaign progress.
Each directory is a complete user-data root (profile + `TH1_SaveGame0`) and can
be used directly as `TOOHUMAN_USER_DATA_ROOT`.

Restore one for a run:

```bash
./tools/restore_checkpoint.sh 08-serpent-vault-and-ch1-finale
./tools/launch.py 0
```

The script copies the checkpoint into `port/userdata` (the launcher default),
so back up that directory first if it holds a character you want to keep. Pass a
second argument to restore somewhere else instead:

```bash
./tools/restore_checkpoint.sh 07-frozen-plaza /tmp/kilo/toohuman-userdata-test
```

| Directory | Save sha256 (short) | Where it resumes |
| --- | --- | --- |
| `01-hall-of-heroes-checkpoint` | `2ba5287fa835` | Hall of Heroes, before the first ambush |
| `02-post-ambush-arena` | `0c1d692440d0` | Post-ambush arena, run start |
| `03-arena-reload` | `d0e53780a2ed` | Arena reload after the shader-stall fix |
| `04-s2b` | `8c5c362badd8` | Statue hall approach |
| `05-s2b-save` | `5af2f5f8111a` | Statue hall |
| `06-frozen-exterior` | `1107f6d9422d` | Frozen World-Serpent exterior |
| `07-frozen-plaza` | `84f767de456e` | Frozen plaza before the serpent gate |
| `08-serpent-vault-and-ch1-finale` | `46cd443d6bab` | Older route with a `w01_03_Garage_Tram_pers` checkpoint. Session 59 recorded cinematics after walking through the gate. |

The December 10 test reached the `w01_09_c3wellroom_pers` checkpoint on the
same machine. See the [DeepSeek handoff](../docs/DEEPSEEK-HANDOFF.md) for the
local snapshot and the remaining Chapter 1 route. A cold reload into Chapter 2
gameplay still needs verification.

These are the user's own play progress, not game assets; the repository still
contains no original game content.

These directories contain only the profile and save files; they do not carry a
`toohuman.toml`. The launcher seeds one with the recommended defaults on first
use, and any settings you pick in the F4 overlay are saved there for that root.
