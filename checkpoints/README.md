# Campaign checkpoints

These eight Chapter 1 fixtures each contain a user profile and campaign
slot. Use a copy so a game write cannot change the tracked fixture.
From the repository root, validate a checkpoint without launching the game.

```bash
export TOOHUMAN_BUILD_DIR="$PWD/port/out/build/linux-amd64-release"
BASE=$(mktemp -d /tmp/toohuman-checkpoint.XXXXXX) || exit 1
export BASE
python3 tools/campaign.py resume --profile 07-frozen-plaza
```

Build [check_save](../PORT.md#offline-checks) first. To start a copied
session when ready, repeat the last command with `--execute --wait-ready`.
See the [campaign guide](../docs/CAMPAIGN-TOOLS.md) for save and shutdown.

For a standalone copy choose a **new destination**. The restore script
defaults to `port/userdata` and can delete an existing profile there.
It also follows destination symlinks. Use a fresh parent directory and
a child path that does not exist.

```bash
scratch=$(mktemp -d /tmp/toohuman-restore.XXXXXX) || exit 1
./tools/restore_checkpoint.sh 07-frozen-plaza "$scratch/profile"
```

Set `TOOHUMAN_USER_DATA_ROOT` to `"$scratch/profile"` for that launch.
The launcher creates `toohuman.toml` on first use.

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

The hashes identify the campaign slot in each fixture. Check the map
after Continue Campaign. A folder name describes the original test and can
differ from the location restored by the game.

Later tests defeated GRNDL-1 and verified Chapter 2 reloads in Aesir
Airport and Ice Forest through `w02_11`. Those later snapshots are local.
See the [current handoff](../docs/DEEPSEEK-HANDOFF.md) for paths and evidence.
