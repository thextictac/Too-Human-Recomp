# Generated code and runtime patches

The generated files are under `port/generated/default/`. The filenames below
are from the current ReXGlue partition. Search by function name if a fresh
generation changes the partition.

## Rebuild and verify

Apply the [runtime patch](rexglue-runtime-patches.patch) and then the
[diagnostic logging patch](port-diag-log-gate.patch) to the pinned SDK.
The [build guide](../PORT.md#build-layout) describes the order and paths.
Keep guest entry points in the [manifest](../port/toohuman_manifest.toml).
Rebuild `toohuman_codegen`, configure again and rebuild the executable
and native checks. Generated translation units stay out of Git.

The Ice Forest additions include the Session 91 receiver adjustments
and the run 23 callback at `0x824D6DD0`, ending before `0x824D6DE4`.
Check the dispatch entry after generation from the repository root.

```bash
grep -i '0x824D6DD0' port/generated/default/toohuman_init.cpp
```

Registration alone cannot establish encounter behavior. Compare the
same floor and caller with [the run 23 evidence](../docs/DEEPSEEK-HANDOFF.md)
and inspect `campaign.py diagnose` after a live run.

## Event switch adapter

The manifest handles this automatically. Its mid-assembly hook at
`0x82606628` calls `TooHumanEventVTable` from `port/src/guest_hooks.cpp` and
resumes at `0x8260662C`. This supplies `0x822C3AAC` in r11 while keeping
the original slot load at offset 1460. The SDK also maintains the vtable
field in guest memory for other callers. Leave generated sources untouched.

## Protected script calls

The manifest identifies `0x82EC5460` and `0x82A566A0` as the retail CRT
setjmp and longjmp routines. After regeneration, `sub_82803CF0` must contain
`ppc_setjmp` and `sub_82803A18` must use `ppc_longjmp`. The
[offline checks](../PORT.md#offline-checks) exercise both paths.

## Audio worker

Use the generated `sub_82A041B8` in `toohuman_recomp.70.cpp` as emitted by
ReXGlue. If updating a build with the old worker injection, remove the added
`DECLARE_REX_FUNC(sub_82A051C0);` and the insertion before `KeSetEvent` in
`loc_82A0425C`. The injection called the audio worker's title-termination
notification and caused it to stop submitting render frames. The original
worker still calls its own `KeSetEvent` at that location.

Older builds instrumented `sub_82746738` to capture the audio device.
The runtime locates the device directly. Regeneration needs no submit-path
trace.
