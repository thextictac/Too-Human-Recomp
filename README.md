# Too Human Recomp

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Platform](https://img.shields.io/badge/platform-Linux-blue)
![Recompilation](https://img.shields.io/badge/recompilation-ReXGlue-informational)

An unofficial static recompilation of **Too Human** (2008), originally developed by Silicon Knights for Xbox 360. The project aims to bring the game to modern PCs as a native application, starting with Linux x86-64.

[ReXGlue](https://github.com/rexglue/rexglue-sdk) translates the original PowerPC executable into native host code and provides the compatibility runtime and Vulkan graphics backend.

## Current status

**In development — not ready for normal play.** (December 2, 2026)

| Component | Status |
| --- | --- |
| Static recompilation and native Linux build | Working |
| Cold boot | 40/40 successful in the recorded post-fix test |
| Intro, title screen and main menu | Render |
| Audio | Menu audio and restored startup soundtrack verified; full gameplay audio unverified |
| Campaign rendering | Gameplay scene reached during testing; character materials and environment render incorrectly |
| Input | Controller input reaches the guest; character creation and headless text input remain unresolved |
| Performance | Gameplay frame rate degrades to approximately 10 fps in sustained tests |
| Saves and complete progression | Not verified |
| Other platforms | Untested |

There is no end-user release yet.

## Building and running

See [PORT.md](PORT.md) for the pinned SDK revision, required patches, build commands, launchers and controls. A user-provided copy of the original USA Xbox 360 retail disc is required. A clean build on an independent machine has not yet been verified.

## Development resources

- [Port guide](PORT.md) — developer setup, building, running and troubleshooting.
- [Development log](DEVLOG.md) — chronological investigation, experiments and fixes.
- [Runtime patch](patches/rexglue-runtime-patches.patch) and [generated-code edits](patches/generated-code-patches.md) — required changes to reproduce the current development build.
- [Recompilation manifest](port/toohuman_manifest.toml) — ReXGlue configuration.
- [Disc file inventory](docs/reference/iso_listing.txt) and [Xenia reference log](docs/reference/xenia-canary-boot-75s.log) — diagnostic references, not game data.

## Contributions

Outside contributions and pull requests are not currently being accepted.

## Legal and distribution

This independent preservation and compatibility project is not affiliated with or endorsed by the original developers, publishers or rights holders.

The repository does not distribute the original game, its executable or assets. Users must provide their own copy; generated recompilation output is excluded from version control. Too Human and its associated intellectual property remain the property of their respective rights holders.

## Credits

- [thextictac](https://github.com/thextictac) — project maintainer.
- [ReXGlue](https://github.com/rexglue/rexglue-sdk) — static recompilation SDK and runtime.
- Silicon Knights — original game development.
