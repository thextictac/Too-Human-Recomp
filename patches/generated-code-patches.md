# Generated-code edits

The generated files are under `port/generated/default/`. The filenames below
are from the current ReXGlue partition. Search by function name if a fresh
generation changes the partition.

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

The local build also carries an optional submit-path trace in
`sub_82746738` in `toohuman_recomp.17.cpp`. It prints the device address and
writes a diagnostic copy of the device struct. The current runtime locates the
device itself.
