# Generated-code edits

The generated files are under `port/generated/default/`. The filenames below
are from the current ReXGlue partition. Search by function name if a fresh
generation changes the partition.

## Event switch adapter

In `sub_826065E0` in `toohuman_recomp.175.cpp`, locate the vtable load
`lwz r11,0(r31)` immediately followed by `lwz r11,1460(r11)`. In that block,
replace the first load with:

```cpp
ctx.r11.u64 = 0x822C3AACull;
```

Keep the following load through offset 1460. The SDK patch also maintains the
vtable field in guest memory for other callers of the dispatcher.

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
