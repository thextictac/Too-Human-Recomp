# Too Human Recomp

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Platform](https://img.shields.io/badge/platform-Linux-blue)
![Recompilation](https://img.shields.io/badge/recompilation-ReXGlue-informational)

An unofficial static recompilation project for **Too Human** (2008), originally released for the Xbox 360 by Silicon Knights.

The goal is to bring Too Human to modern PCs as a native application, starting with Linux x86-64. The project uses [ReXGlue](https://github.com/rexglue/rexglue-sdk) to translate the original PowerPC executable into native host code, with a compatibility runtime and Vulkan graphics backend.

## Current status

**Early development — not playable yet.**

| Component | Status |
| --- | --- |
| Static recompilation and code generation | Working |
| Native Linux executable | Builds and launches |
| Audio initialization | Working |
| Vulkan/Xenos graphics initialization | Working, rendering incomplete |
| Boot and guest runtime | Partial; hangs and faults remain |
| Gameplay | Not yet verified |
| Windows and other platforms | Untested |

The current build can initialize its native window, audio and graphics systems, but rendering and guest runtime issues prevent normal gameplay. There is no playable release at this stage.

## Building from source

This is a developer-oriented build, not an end-user installation guide.

### Requirements

- Linux x86-64 with a Vulkan-capable GPU and drivers
- A legally obtained copy of the original Xbox 360 game (USA retail disc is the current development target)
- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk), compatible with the 0.10.0 development toolchain
- Clang/LLVM with C++23 support, CMake 3.25 or newer (with preset version 6 support), and Ninja
- An Xbox 360 disc extraction utility, such as `extract-xiso`

Clone the repository and extract your own game disc into the `extracted/` directory at the repository root. The entrypoint must be named `extracted/default.xex` (lowercase on Linux).

With the SDK installed and discoverable by CMake, the expected build workflow is:

```bash
git clone https://github.com/thextictac/Too-Human-Recomp.git
cd Too-Human-Recomp/port

cmake --preset linux-amd64-release -DCMAKE_PREFIX_PATH=/path/to/rexglue/install
cmake --build --preset linux-amd64-release --target toohuman_codegen
cmake --preset linux-amd64-release -DCMAKE_PREFIX_PATH=/path/to/rexglue/install
cmake --build --preset linux-amd64-release --target toohuman
```

Replace the SDK path with your installation location. The Linux preset expects `clang-20` and `clang++-20`; the original development build used LLVM 23 with compiler-name shims. Experimental SDK patches and local adjustments may be necessary to reproduce the current runtime behavior.

These commands describe the intended workflow; a clean build on another machine has not yet been verified. See [PORT.md](PORT.md) and [DEVLOG.md](DEVLOG.md) for toolchain details, runtime options and troubleshooting. The existing `run_game.sh` is a development helper with machine-specific paths and needs adjustment before use elsewhere.

## Project documentation

- [PORT.md](PORT.md) — port architecture, build notes and runtime instructions.
- [DEVLOG.md](DEVLOG.md) — chronological development history, findings and unresolved bugs.
- [FEASIBILITY.md](FEASIBILITY.md) — initial technical feasibility analysis.
- [Recompilation manifest](port/toohuman_manifest.toml) — ReXGlue configuration and manually identified guest functions.
- [Project metadata](.recomp.json) — recompilation directory listing metadata.

## Contributing

Technical contributions and reproducible bug reports are welcome, particularly in these areas:

- Xenos GPU emulation, Vulkan rendering and presentation.
- Xbox 360 kernel, synchronization and runtime compatibility.
- PowerPC function discovery and reverse engineering.
- Portable build tooling and testing.

Please include relevant logs, environment details and reproduction steps when reporting an issue. Do not upload original game files, extracted assets or disc images.

## Legal and distribution

This is an independent fan-made preservation and compatibility project. It is not affiliated with or endorsed by Silicon Knights, Microsoft or the original rights holders.

The repository does not provide the original game or its assets. Users must supply their own copy; generated recompilation output is excluded from version control. Too Human and its associated intellectual property remain the property of their respective rights holders.

## Credits

- **[thextictac](https://github.com/thextictac)** — project maintainer.
- **[ReXGlue](https://github.com/rexglue/rexglue-sdk)** — static recompilation SDK and runtime.
- **Silicon Knights** — original game development.
