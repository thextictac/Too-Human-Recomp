# Too Human Port — Development Log

Chronological development record. Earlier entries describe the build and
open questions at that time. For current work see the [port guide](PORT.md),
[campaign handoff](docs/DEEPSEEK-HANDOFF.md) and [test priorities](docs/KNOWN-ISSUES.md#10-priority-order).

Format per entry: **SYMPTOM → ROOT CAUSE → FIX → EVIDENCE/PREVENTION**

---

## Session 1 — 2026-10-04 (disc analysis → toolchain → running binary)

### E1. `rexglue init`: "Entrypoint XEX not found: .../port/../extracted/default.xex"
- **Symptom**: init failed although `Default.xex` existed at the given path.
- **Root cause**: the on-disc file is `Default.xex` (mixed case); `rexglue init`
  lowercases the recorded manifest path (`default.xex`). ReXGlue normalizes Xbox
  guest paths to lowercase (fine for the console's case-insensitive FS) but the
  Linux host FS is case-sensitive, so codegen's file lookup missed.
- **Fix**: `mv extracted/Default.xex extracted/default.xex`.
- **Prevention**: keep all game-side filenames lowercase in `extracted/` (the
  disc is otherwise all-lowercase already; this was the only mixed-case file).

### E2. Project preset fails: "clang-20 ... not found in PATH"
- **Symptom**: `cmake --preset linux-amd64-release` in the generated port
  project failed to find the compiler.
- **Root cause**: the `rexglue init` template pins `clang-20`/`clang++-20`;
  host had no system clang at all (Ubuntu 26.04, no sudo) — we installed
  LLVM 23.1.2 under `/tmp/llvm-root/LLVM-23.1.2-Linux-X64`.
- **Fix**: created version-name symlinks in `/tmp/llvm-shim/`
  (`clang-20 → clang`, `clang++-20 → clang++`, `lld-20`, `lld-link-20`) and
  prepend `/tmp/llvm-shim` to PATH for all project builds.
- **Prevention**: keep the shim dir; or edit the generated `CMakePresets.json`.

### E3. Codegen analysis: 11 × `UnresolvedCall` (validation failed)
- **Symptom**: `Validate` phase failed: "11 unresolved calls … target not in
  any function", e.g. `b 0x82549E98 from 0x823E54C0`.
- **Root cause**: tail-call targets (`b` at function end) whose addresses were
  never seeded as functions — discovery only finds functions reachable from
  entries/`.pdata`/vtables; these were only referenced by raw branch.
- **Fix**: registered all 11 as `[entrypoint.functions."0x…"]` entries in
  `toohuman_manifest.toml` (empty tables = infer boundaries):
  `0x82549E98, 0x82628208, 0x8236D678, 0x825292D0, 0x825BA3C0, 0x826354E0,
  0x8251A2C8, 0x8251DF28, 0x825AABB0, 0x82A089E0, 0x82360288`.
- **Result**: analysis validated; codegen wrote 479 files in 165s.

### E4. Codegen warnings (non-fatal, logged for the record)
- `Function 0x8237BD08 is 1184677 bytes` and `Function 0x8315D708 is 1358333
  bytes` exceed `max_file_size_bytes` — over-merged gap-fill regions. Candidate
  future source of subtle glitches; fix via `[functions]` boundary hints if
  in-game symptoms appear.
- `Unexpected float16_4 pack instruction at 82997BD4` — VMX128-adjacent vector
  op; emitted non-fatally. Watch for bad math in that area.

### E5. Link failure: `undefined reference to PPCImageConfig`
- **Symptom**: `toohuman` link failed after the first `--target toohuman`
  build; only 3 app objects were linked, none of the 479 generated ones.
- **Root cause**: chicken-and-egg — CMake configure ran *before* codegen
  produced `generated/default/sources.cmake`, so the `toohuman_recomp` OBJECT
  library was empty. The generated `generated/rexglue.cmake` only picks up the
  source list at configure time.
- **Fix**: re-run `cmake --preset linux-amd64-release` after any codegen that
  creates/removes partition files, then build.
- **Prevention**: after `toohuman_codegen` changes the partition count,
  reconfigure. (Codegen that only rewrites existing files doesn't need it.)

### E6. Compile error: `use of undeclared label 'loc_82EF0764'`
- **Symptom**: `toohuman_recomp.28.cpp:30180` — branch to a label emitted in a
  different translation unit (`toohuman_recomp.158.cpp`).
- **Root cause**: shared-tail code block with two entry points
  (`sub_82EF06BC` at 28.cpp, `sub_82EF071C` at 158.cpp — overlapping ranges).
  A conditional `beq` in the 06BC copy targeted `0x82EF0764`, an interior
  address that only *071C's* body contained → generator emitted a local
  `goto` label that didn't exist in that file.
- **Fix**: carve the second function so the target address becomes a function
  entry (cross-function branches are emitted as calls, which link across TUs):
  ```toml
  [entrypoint.functions."0x82EF071C"]
  end = 0x82EF0764
  [entrypoint.functions."0x82EF0764"]
  ```
  Semantics stay correct: the continuation returns via the caller's saved `lr`.
- **Result**: both sites now emit `sub_82EF0764(ctx, base)` transitions.

### E7. Runtime fatal: "Call to invalid or unregistered function at 0x82A027C0"
- **Symptom**: guest aborted (SIGABRT) ~1s after audio endpoint init, during
  UE3 boot (configs + `Core.int` read OK before death).
- **Root cause**: runtime `function_dispatcher.cpp` resolves indirect calls
  through the registry of *discovered* functions; any guest function reachable
  ONLY via a function pointer stored in data (vtable slot, callback
  registration) is missing if analysis never seeded it. Trap was `REX_FATAL`.
- **Fix (two parts)**:
  1. Patched `src/system/function_dispatcher.cpp` `InvalidFunctionTrap` to log
     `[port-discovery] unregistered function call: 0x…` (once per address) and
     return, instead of aborting. Rebuilt SDK (`cmake --build … --target
     install`, ~1 min incremental). **Revert to REX_FATAL for release.**
  2. Each run then revealed the next missing targets; added over 4 rounds:
     - R1: `0x82A027C0` (audio init path)
     - R2: `0x823E7368` (boot path)
     - R3: `0x827C9558, 0x828CD340, 0x82A0B928, 0x82A22018` (batch from first
       patched run)
     - R4: `0x82B71E18` (UE3 shader backend path, right after
       `VFS: 'ShaderDumpxe:\CompareBackEnds' → [no device]`)
- **Result**: zero fatals, zero new discoveries in final runs. Total manual
  function registrations: 11 (E3) + 1 (E6) + 7 (E7) = 19.

### E8. GPU plugin "not found at …/librexgpu-x"
- **Symptom**: `--gpu_plugin xenos` → "GPU plugin 'xenos' not found" and app
  exited.
- **Root cause**: loader resolves bare names relative to the *app directory*;
  the plugin was only in the SDK install prefix.
- **Fix**: `ln -sf /tmp/rexglue-sdk/out/install/linux-amd64/lib/librexgpu-xenos.so .`
  next to the `toohuman` binary.
- **Result**: Vulkan initializes; RTX 4080 selected (llvmpipe also present as
  device 1 — use `--vulkan_device 0` if selection ever goes wrong).

### E9. Black screen — ROOT-CAUSE CHAIN IDENTIFIED (fix pending)
- **Symptom**: window opens fullscreen 3440×1440, presents, audio live, GPU
  executes real PM4 packets (pipelines built from the game's own VS/PS
  microcode), but display stays black. User confirmed visually.
- **Eliminated causes**:
  - Frame skipping: "Skipping Vulkan frame presentation due to async
    placeholder draw usage" → fixed with
    `--vulkan_async_skip_incomplete_frames=false` +
    `--async_shader_compilation=false` (skip warnings gone, presents proceed).
  - Guest stall on missing functions: zero unregistered-call logs.
  - Vblank/interrupts: `MarkVblank` ticks at refresh rate and dispatches the
    game's interrupt callback (`SetInterruptCallback(82746D20, 400F8980)`).
  - **Host presenting wrong thing**: instrumented the CP swap-packet handler
    (runtime patch #2, `patches/rexglue-runtime-patches.patch`): **the guest
    issues ZERO VdSwap calls** — every swapchain event seen was the host
    presenting its own placeholder frames. The black screen is "nothing was
    ever submitted", not "submitted but invisible".
- **Established root-cause chain** (debug log + gdb stack sampling):
  1. Boot proceeds ~1–3s: kernel init, UE3 RHI init, shader storage, pipeline
     creation — then ALL kernel/VFS/GPU logging stops for the rest of the run.
  2. gdb sampling (x25s, `kill -INT` on batch gdb; `perf` blocked by
     `perf_event_paranoid=4`, no root) shows exactly ONE guest thread running:
     `XThread…F6C0` spinning in guest call-chain
     `82A78630 → 8296CEA8 → 8296AA98 → 82989068 → 82746938 → 827462C8`
     (GPU-driver region — `82746D20` is the registered GPU interrupt callback;
     `827462C8` contains a poll loop reading a QWORD at `[r29]`).
  3. All ~15 other guest threads are parked in a handful of waits
     (`82A4BE68` ×many, `82EC66D8`, `82763E80`, `82A041B8`).
  4. Interpretation: a game thread polls a GPU-progress value (likely the ring
     buffer read pointer or a swap semaphore) that nothing ever updates; the
     frame loop never runs; VdSwap is never reached; everything else waits on
     the frame loop.
- **Note**: under gdb, the spinner shows SIGSEGV at its `REX_STORE_U32` — that
  is the runtime's page-protection write-tracking faulting by design; gdb just
  intercepts it before the runtime handler. Not a real crash (runs are clean
  outside gdb). Release build has no `ctx` symbols — use RelWithDebInfo for
  context inspection.
- **Session-2 deep dive — corrected + completed diagnosis** (all evidence via
  runtime instrumentation, see `patches/rexglue-runtime-patches.patch`):
  1. **gdb sampling caveat**: batch-gdb stops the process at the runtime's
     first guarded-page store (by-design SIGSEGV in memory tracking). Early
     "spinner thread" samples were frozen boot moments, not long-lived spins.
     Fix: `handle SIGSEGV nostop noprint pass` before `run`.
  2. **True 60s sample: ALL 17 guest threads blocked** in
     `rex::thread::PosixConditionBase::Wait/WaitMultiple` — no guest code
     running at all.
  3. **Wait/signal graph** (instrumented KeWait/NtWait/KeSetEvent): ~20 threads
     park on distinct kernel event handles (`0xf80000xx`, infinite timeout);
     only **2 SETEVENTs ever fire** — a thread 2 ↔ thread 14 handshake.
     **Thread 2 (main game thread) waits for TWO events
     (`WAITN 0x833328cc + 0x83332910`); thread 14 signals the first; nothing
     in the entire run ever signals `0x83332910`.** Two worker threads
     (18/19) poll on 30ms/0ms timeouts — the only live threads.
  4. **GPU interrupts fire correctly**: instrumented dispatch = 60/s at
     callback `0x82746D20` on the vsync thread. Yet no KeSetEvent from it —
     the interrupt handler runs but never signals the event the main thread
     needs.
  5. Read-pointer writeback IS implemented in the CP
     (`read_ptr_writeback_ptr_` written after each primary buffer execution).

- **Session-3 deep dive — the D3D driver boot handshake, fully traced**:
  Addressing convention note: `lis rN,-31949` ⇒ base `0x83330000`; events are
  `0x833328CC` (+10444), `0x833328F0` (+10480), `0x83332900` (+10496),
  `0x83332910` (+10512).
  1. **Guest stops feeding the GPU**: only 8 `UpdateWritePointer` calls ever —
     4 boot submissions (write idx 22→31) then the *same 4 values repeated*
     0.6s later (a second init attempt). Nothing afterwards. (Instrumented
     `CommandProcessor::UpdateWritePointer`.)
  2. **Vblank path works**: MMIO reg `0x7FC86544` (= dword 0x1951) is
     special-cased in `GraphicsSystem::ReadRegister` → returns 1 ("vblank");
     the guest vblank handler (`sub_82746D20`, source==0) sees bit0 set and
     calls its deferred-list worker (`sub_8274F528`) at 60Hz.
  3. **Sync design decoded** (generated code of `sub_82A04820` et al.):
     - main thread `sub_82A04820`: `KeSetEvent(0x833328F0)` (kick helper A),
       then `KeWaitForMultipleObjects(wait-all: 0x833328CC, 0x83332910)`.
     - helper A thread (start `0x82A041B8`): waits kick → works →
       `KeSetEvent(0x833328CC)` ✓ **observed working**.
     - helper B logic `sub_82A051C0`: would `KeSetEvent(0x83332910)` —
       **never executes** (verified: one-shot fprintf marker in generated
       code; zero hits in 25s stderr).
     - No thread ever waits on `0x83332900`; all 17 `ExCreateThread` calls
       succeed (start addrs logged); `sub_82A051C0` has **no static callers
       and no code references** — it is invoked only via a function pointer
       stored in guest DATA (the D3D driver's dispatch struct).
  4. **The source-1 (CP_INTERRUPT) path fires exactly once**: one
     `CP_INTERRUPT` PM4 packet in the whole run (from the boot init command
     buffer), `cpu_mask=0x4` → `DispatchInterruptCallback(1, cpu 2)` → guest
     handler source==1 path → `bctrl` to the driver's registered ISR at
     **`0x8274F628`** (verified via generated-code marker). The ISR runs once,
     does timing/queue bookkeeping, and the handshake to signal `0x83332910`
     never completes. (`sub_82A051C0` is *not* the ISR — it's a
     data-dispatched callback that should run via the ISR/deferred-list path.)
- **Conclusion (updated)**: the D3D driver's boot-time interrupt handshake —
  CP_INTERRUPT → ISR `0x8274F628` → (deferred callback `sub_82A051C0`) →
  `KeSetEvent(0x83332910)` → main thread proceeds — never completes. Only ONE
  CP_INTERRUPT arrives (from init). The stall is inside the emulated
  Xenos/D3D driver interaction, not codegen, not HLE coverage, not scheduling.
- **Xenia Canary comparison** (75s run from the same ISO on this machine,
  reference log: `docs/reference/xenia-canary-boot-75s.log`):
  - Under working xenia the game **also never calls VdSwap in the first 75s** —
    UE3 boot is simply slow; the guest keeps making progress (continuous
    `contents.zzz` streaming via DiscImageDevice, XamEnumerate etc.) the whole
    time, then exits cleanly on request ("Cheap-skate exit!" guest debug
    string — SK left debug prints in the binary).
  - Same guest thread names appear (XThreadE5FFD6C0 / E6FFE6C0 …) — identical
    thread set to our port.
  - **Reframe**: the port's bug is not "missed swaps" — nothing is supposed to
    swap this early. It is precisely the D3D-driver boot handshake stall
    (session-3 trace above). Once cleared, expect a slow streaming boot like
    xenia's, not instant menus.
- **Session-4 probes — ISR path resolved, registration gap isolated**:
  1. ISR `sub_8274F628` ran its increment path (passed queue-full/ms checks),
     then hit the callback dispatch: **`[drv+16540] == 0`** — skip-callback
     branch taken (verified with generated-code markers + slot-check print:
     `drv=400f8980 cb=00000000`).
  2. **drv is a HEAP struct (`0x400F8980`)** — the VdSetGraphicsInterruptCallback
     user_data — *not* the `0x8333xxxx` globals; the constant-based store sites
     (`sub_8312AFE8` → `0x833840AC`, never executes; `sub_82F52078` →
     `0x833440AC`, executes but different struct) are red herrings for this
     slot. Whoever registers `[0x400FBC94]` (+16540 on the heap struct) has not
     run by the time the single CP_INTERRUPT arrives.
  3. The single CP_INTERRUPT (cpu_mask=4) at boot may be normal-by-design
     (init-time, handler not yet registered = no-op). The abnormal part remains:
     **nothing ever signals `0x83332910`**, and its signaler `sub_82A051C0` is
     data-dispatched (no static callers) and never executes.
  4. Xenia comparison (see below) reframes the target: boot is supposed to be a
     slow streaming crawl; our port must simply survive the D3D boot handshake.
- **Session-5 probe — registration watcher (complete)**: added a 1Hz polled
  watcher in the vsync worker (`GraphicsSystem` vsync loop) for guest address
  `0x400FBC94` (`[0x400F8980+16540]`), plus a gdb hardware watchpoint on the
  host address (`0x1400fbc94`; guest arena maps identity at host
  `0x1_00000000`). Result across a 45–60s run: **the slot is never written —
  0x00000000 the entire time** (watcher + hardware watchpoint agree; gdb needs
  `handle SIGSEGV nostop noprint pass` due to the runtime's guarded-page
  faults). The D3D driver ISR callback registration never occurs.
  - Note: `GetPhysicalAddress(0x400FBC94)` returns unmapped — the
    `0x400xxxxx` region must be read via `TranslateVirtual` (physical-alias
    mapping).
  - Re-verified the wait semantics: main thread's
    `KeWaitForMultipleObjects(2, WaitAll, Timeout=NULL)` — truly infinite.
  - **Divergence quantified vs xenia**: 40s trace run — our port reads
    `contents.zzz` **0 times**; xenia's guest streams it continuously
    (UE3 boot). Our log tail is pure vblank dispatch (#2281 = 38s of 60Hz,
    all source=0). The D3D handshake stall is the sole blocker between us
    and a normal slow boot.
  - `--log_noisy` flag didn't produce import traces (flag parse or macro
    gating to revisit); REXKRNL_IMPORT_TRACE is wired to
    `REXCVAR_GET(log_noisy)` in `include/rex/logging/macros.h:25`.
  - Note: `sub_8312AFE8` (the never-run registration candidate) sits inside
    the import-thunk address region (0x8312Exxx = import thunks); treat
    "functions" there with suspicion — it may be a mis-analyzed import stub.
  - The registration code is not a constant-offset store in the generated code
    (all `+16540`/`-16540` constant sites target other structs or counters) —
    it must use a runtime-computed address, or live behind the same gate that
    parks the main thread.
- **Next steps (updated)**:
  1. Compare kernel-call traces: run xenia-canary verbose for the first ~30s
     and diff its F> kernel trace against our port's early boot — the missing
     call is likely the gate that unlocks D3D init (and eventually the
     registration).
  2. Investigate the stubbed `VdGetSystemCommandBuffer` (writes 0xBEEF0000/1
     markers) — if the guest dereferences those as pointers into its driver
     context, the ISR struct's registration field would never be reached.
  3. Examine `sub_8316E858`/`sub_8312AFE8` call chains (both data-dispatched)
     to find what schedule/queue they belong to.

- **Session-7 — WP write site found + structural reinterpretation**:
  1. **The CP_RB_WPTR write site is `sub_827460E0`**
     (generated `toohuman_recomp.21.cpp:10528`,
     `REX_MM_STORE_U32(ctx.r11.u32 + 1812, ctx.r29.u32)` — note the macro is
     `REX_MM_STORE_*`, not "PPC_MM_*"; 1812 = 0x714). The function is the
     D3D driver's command-buffer submit: iterates {ptr,count} pairs, copies
     into the ring, updates cursor [dev+10952], kicks WP, then pokes the
     notification struct [dev+21532]. It ran at boot (8 WP writes) and never
     again — the gate is upstream: **the driver's per-frame submit loop never
     starts**.
  2. **Guest-memory scan for ptr→`0x82A051C0`** found exactly two hits:
     `0x822d8ce0` (image data) and **`0x83332900`** — the "kick event" slot!
     Reinterpretation: the `0x833328xx/9xxx` globals are NOT plain events but
     **kernel-event + work-item records**: hexdump shows 16-byte records with
     "REX\0" tags and kernel handles (`0xF800013C`); `0x833328F0` reads
     `0x00000001` (dispatcher header, signaled) and `0x83332900` holds the
     callback pointer `0x82A051C0`. `sub_82A051C0`'s `r3 == 0x83332900` check
     is the handler matching its own work-item address.
  3. **`0x822D8CC0` is a static dispatch table** of {handler, param} pairs —
     8 entries (`82A04C38/82A04DB8/82A04F90/82A05078/82A051C0/82A05208/
     82A052E8/82A053F0` with heap params `0x4000xxxx`). Helper B is entry #4.
     Something must walk this table and dispatch (likely on the kick event).
  4. Dead ends closed: `VdCallGraphicsNotificationRoutines` is an identical
     stub in xenia; `VdRegisterGraphicsNotification` is never called by the
     game (only IoDismountVolumeByFileHandle fires as stub); the WP write
     never happens post-init because the submit loop never starts.
- **Next steps (updated)**:
  1. Find the walker of table `0x822D8CC0`: search generated code for
     `lis -32243` + loads at offsets 0x8CC0..0x8D00, or instrument the
     handler entries (marker in each of the 8) to see if ANY get dispatched.
  2. Check who wakes on event `0x833328F0` (helper A's thread waits on it —
     does the dispatcher share that wake?) and what pops `0x83332900`.
  3. Re-examine helper-B event signaling via `NtSetEvent` (instrumented now
     via the generic tracer) — the earlier "never signaled" used KeSetEvent
     only.

- **Session-8 — dispatcher identified, dispatch chain measured**:
  1. The dispatch walker is **`sub_82A049F0(table, id)`** (generated partition
     40): `clrlwi id`, skip if id==0, walk entries calling `handler(r3=table)`.
     Called from exactly 3 sites: main's `sub_82A04820` (AFTER the WaitAll —
     never runs), `sub_82A04280` (id=0 → no-op), and helper A's `sub_82A041B8`
     (id=1, `tbl=[thr+13584]`).
  2. **Measured dispatch trace** (60-call cap): `tbl=400a138c id=01` — always
     the driver context at `0x400A138C`, id 1, from helper A's thread. The
     static table `0x822D8CC0` is never dispatched (it is initial registration
     data, likely copied into per-context lists at init).
  3. Handler instrumentation across the 8 table entries: **4 dispatch**
     (`82A04C38`, `82A04DB8` with r3=0x400A138C; `82A052E8`, `82A053F0` with
     r3=0x7018F6D0 — a different context!). Helper B (`82A051C0`) and
     `82A05208`/`82A04F90`/`82A05078` never do. Helper B requires
     `r3 == 0x83332900` — its own work-item address — i.e. a dispatch with the
     work-item as "table", which **nothing ever performs**.
  4. Related find: `sub_8247BC50` does a test-and-set on bit0 of
     `[0x83382910]` (note: 0x8338 page — the *second* device's globals; the
     never-executed `sub_8312AFE8` writes `0x82243760` to `0x833840AC`). The
     0x8338 page (second device) is largely inert.
- **Next steps (updated)**:
  1. Decode helper A's full loop (`sub_82A041B8`, partition 70): after
     dispatching id=1 on the driver context, what does it wait on next, and
     does its loop ever process the `0x83332900` work item?
  2. Find any code calling *anything* with `r3=0x83332900`: scan generated
     code for `addi/lis` materializing 0x83332900 (constants `10512` with
     base `-31949`) near call/bctrl sites.
  3. Consider whether helper B's work item should have been queued by the
     driver during device init (check the second device's init path, 0x8338
     page, for writes to `0x83332900`).

- **Session-9 — helper A decoded; work item is static data; dispatch chain
  mapped to its roots**:
  1. **Helper A (`sub_82A041B8`) fully decoded** — its loop is:
     `KeWaitForSingleObject(0x833328F0 kick, infinite)` → bit-test `[ctx+300]`
     (work flag; main stores it before kicking) → if set: `sub_82A03800(ctx)`
     + `dispatcher(ctx, 1)` → `KeSetEvent(0x833328CC done)` → loop. It **never
     references `0x83332900`**; the loop exits (thread terminates) when
     `[ctx+300] == 0`. Helper A is healthy and unrelated to the work item.
  2. **The work item is STATIC XEX data**: gdb hardware watchpoint on the
     slot (`host 0x1833332900`; image arena maps at `+0x180000000`) never
     fired across a 40s run, yet the value is present — it ships in the
     image's data section. No runtime writer exists to find.
  3. **Dispatch chain mapped**: the queue processor is **`sub_82606DA0`**
     (partition 212): gates on `[r31+10500]` (enabled), `[r31+10496]` vs
     `[r31+10492]` (idx vs high-water), then `bctrl [[r31+0]+2004]` — the
     handler comes from `[device+2004]`. Sole caller: **`sub_826065E0`**, a
     switch on event ids 13–17 (storing `[+8440]`, poking `[+21532]`…),
     itself data-dispatched from `sub_82606D90` / `sub_8263B260` (no static
     callers — registered via guest data/vtables).
  - **Updated model**: the D3D driver registers a per-device handler
    (`[dev+2004]`) invoked by the id-13..17 event switch, which drains a
    command queue whose completion semantics signal `0x83332910` (via the
    helper-B-class handlers). In our port the switch never fires for the
    relevant id — the remaining question is what invokes
    `sub_82606D90`/`sub_8263B260` (vtable slot? kernel callback?) and why it
    stays silent while xenia's run drives it.
- **Next steps (updated)**:
  1. Print the host addresses of `sub_82606D90`/`sub_8263B260`'s registration
     sites: scan guest memory for pointers to them (same technique as the
     `82A051C0` scan) to find their vtables/callback registrations.
  2. Instrument `sub_82606DA0` and `sub_826065E0` entry markers to confirm
     they never execute in our run (expected) — then set gdb watchpoints on
     their registration sites to see if *registration* happens while
     *invocation* doesn't.
  3. Compare against xenia: the same vtable/registration scan on a xenia
     memory dump is not directly possible, but xenia's trace of the guest's
     MMIO/interrupt sequence for the same window (session-2 reference log)
     may show the trigger (e.g., a specific `Vd*` call or MMIO write) our
     port never performs.

- **Session-10 — registration-vs-invocation verified; kernel surface
  exonerated; E10 refocused as prime suspect**:
  1. **Registration scan** (guest-memory scan for both function pointers):
     - `sub_8263B260`: static image sites at `0x821F2478` and `0x822BA678`.
     - `sub_82606D90`: one heap hit at `0x401BFD00` — determined **volatile**
       (gdb watchpoint shows the slot being rewritten with timestamp-like
       values `0x687A5C43` → `0x68812B83`); false positive.
  2. **Invocation check**: execution markers in both functions — **neither is
     ever invoked** in a 30s run. Registration (static data) present,
     invocation absent — consistent with the whole-session picture.
  3. **Kernel-import diff vs xenia**: xenia's load-time import table dump
     (`docs/reference/xenia-canary-boot-75s.log`) shows the game imports
     **171 kernel functions; 17 unimplemented under xenia** (`__C_specific_
     handler`, `Io*ShareAccess/CompleteRequest/InvalidDeviceRequest`,
     `IoDismountVolume*`, `NetDll_XNetQosLookup`, `ObIsTitleObject`,
     `RtlCaptureContext`, `RtlUnwind`, `Stfs*Device`, `XamShow*UI`,
     `XeKeysConsoleSignatureVerification`). **Xenia works with those 17
     unimplemented → no missing kernel HLE call explains our divergence.**
     Our traced call set (~95 exports) is a subset consistent with xenia's
     early boot.
  - **CONCLUSION (session-10)**: the divergence is not at the kernel boundary
    at all. It is inside the emulated GPU/driver interaction. **Prime suspect
    returns to E10**: the boot-time `ExecutePacketType3 overflow (read count
    0xB0, packet count 0x10000)` skipped part of an init command buffer in an
    INDIRECT RINGBUFFER. If the skipped region contained the driver's
    ISR-callback registration or state-setup commands, everything downstream
    (vblank deferred dispatch, helper B, the WaitAll) never activates —
    exactly the observed behavior. Xenia processes the same buffer without
    overflow, which would explain the entire difference between the runs.
- **Next steps (updated)**:
  1. **Debug E10 in isolation**: in `ExecuteIndirectBuffer`, when the overflow
     fires, hexdump the failing packet region (ptr, read offset, the 8 dwords
     at the failure point) — identify the packet and why `count` reads as
     0x3FFF (max). Check whether the indirect buffer base/size from the
     submitting packet is being interpreted correctly (off-by-wrap?).
  2. Compare xenia's `ExecuteIndirectBuffer`/ring-wrap handling against
     ReXGlue's for the same packet sequence.
  3. If E10 skips driver-registration commands, fixing it may clear the ISR
     registration, the deferred dispatch, helper B, and the WaitAll in one
     move.

- **Session-12 — differential state dump (port side) + field analysis**:
  Added a t+6s state dump to the vsync watcher (`/tmp/our_state.bin`, regions:
  ISR struct `0x400F8980..0x400FF000`, dispatch ctx `0x400A1000..2000`,
  pages `0x83330000`/`0x83380000`). Note: the ISR fields extend to +21556 —
  the first dump range (0x3680 bytes) was too small; extended to 0x6680.
  Key state at t+6s (all values BE):
  - `[drv+16540]` ISR callback = **0** (unregistered — the whole-session
    blocker, now measured in-place).
  - `[drv+16548]` = **292 ≈ vblank count** → the driver ISR
    (`sub_8274F628`) runs EVERY vblank and increments its counter — vblank
    delivery and counting WORK; progress is not gated on vblank counting.
  - `[drv+16552]` = 0x1554B804 (timebase), `[drv+16556]` = 0x33 (last
    processed idx), `[drv+16564]`=1, `[drv+16568]`=1, `[drv+16704]` queue
    idx = **0** (deferred queue EMPTY), `[drv+21532]`=0, `[drv+21556]`=0x3C
    (60 — refresh rate).
  - `[drv+10900]` → `0xFF6A2000` (physical ptr); `[[10900]+16]` = 0 (the
    source==1 bctrl callback also unregistered), `[[10900]+4]` = 0.
  - dispatch ctx `0x400A138C`: `[ctx+300]`=0 (no work pending),
    `[ctx+304]`=1. page8333: `0x833328CC`=signaled, `0x83332910`=**0**
    (helper B event — the deadlock). page8338: `0x83382910`=1 (TAS flag
    set), `0x833840AC`=0 (second device's callback never registered,
    consistent with `sub_8312AFE8` never running).
  - **Model refinement**: the driver reaches "ISR ticking per vblank, queue
    empty, both device callbacks unregistered". The late-init stage that
    registers `[drv+16540]` / `[dev+2004]` never executes. xenia's identical
    guest must reach that stage — the gate is whatever input the late init
    awaits (a state set by earlier CP commands, a semaphore, or an event we
    under-signal).
- **Next steps (updated)**:
  1. Find the writer of `[drv+16540]`: it is a plain guest store — scan the
     generated code for stores where a base register is derived from
     `[0x822008BC]`-chain (the drv pointer chain) with offset 16540/0x40AC
     (include negative and SDA-style addressing).
  2. Identify what calls `sub_8312AFE8`-equivalent for THIS device (the
     0x8338-page twin `sub_8312AFE8` registers `0x82243760` for the other
     device — the same function may serve both via its drv argument).
  3. Cross-check in xenia: run xenia under gdb (AppImage extracted to
     `/tmp/xenia-extract/squashfs-root`; guest memory is on-demand-mapped,
     no flat base — read via /proc/pid/mem per page or xenia's own debugger)
     and dump the SAME fields at the equivalent boot point for comparison.
  4. **Static-search result (addendum)**: offset `16540` appears ONLY as
     `lfs` float READS (partitions 103–112, D3D helper cluster) and in the
     ISR's `lwz` — **no store to +16540 exists anywhere in the generated
     code**. The registration store comes from code that never executes in
     our run (or via a bulk SIMD copy from a source structure that itself is
     never populated). xenia extraction for its-side dumps:
     `/tmp/xenia-extract/squashfs-root/usr/bin/xenia_canary` (stripped; guest
     memory on-demand-mapped — no flat base).

- **Session-13 — live device struct dumps; submit path corrected; blocker
  precisely scoped**:
  1. **The device pointer MOVES between boots** (`0x400F8980` in some runs,
     `0x400F8A80` in others — heap allocation order varies with thread
     timing). All fixed-address state dumps before this were potentially
     reading stale/other allocations. The submit-path marker now dumps the
     live device struct (`/tmp/dev_struct.bin`, hit #3) and the ISR dumps
     its own struct (`/tmp/isr_struct_live.bin`).
  2. **Submit-path correction**: `[dev+21532]` (the "gate") only applies to
     **path A** (`[dev+10941]` bit30 SET). Our device has bit30 CLEAR
     (`[dev+10941]=0x00`), so submits take **path B** which bypasses the gate
     and reaches the WP write via `sub_82745F28` + the ring-write loop. The
     live dump confirms: cursor `[dev+10952]`=0x19, ring mask `[dev+14900]`=
     0x1FFF, `[dev+300]`=0x8274D720 / `[dev+304]`=0x8274D078 (function
     pointers). **Submits work.** (The earlier "gate cleared after init"
     theory is dead; the gate=0 readings from the fixed-address dump were
     artifacts.)
  3. **Blocker, final form**: the per-vblank driver callback
     **`[drv+16540]` = 0** after 35+ vblanks (ISR counter `[drv+16548]`=
     0x23 and climbing), and the queue-processor handler **`[dev+2004]`** is
     likewise unregistered. Both are driver-internal late-init registrations
     whose code never executes in our run. Everything else (vblank ticking,
     submits, ring processing, kernel surface) is verified healthy.
- **Session-14 — full dispatch-architecture decode; root cause stack refined
  one level deeper; first downstream progress**:
  1. **Event argument tracer** (`REX_EXPORT` wrapper, logs r3/r4 of first
     20000 KeSetEvent/KeWait*/KeReset* calls): in 75 s there are 200+
     `KeSetEvent(0x833328F0)` (main thread waking workers) and 200+
     `KeSetEvent(0x833328CC)` (workers signaling "free") — and **ZERO
     signals of the completion event 0x83332910**. Nobody ever signals it
     naturally.
  2. **Dispatcher fully decoded** (`sub_82A04330` init in recomp.121):
     - semaphore `KeInitializeSemaphore(0x833328DC, 0)`
     - work item at `0x83332900` = `{handler=0x82A051C0, ...}` (list node
       self-linked at init)
     - completion event at `0x83332910` (byte flag + refcount + list)
     - 6 worker threads via `ExCreateThread` running loop `sub_82A041B8`
       (and variant 0x82A04280): wait on 0x833328F0 → if `[ctx+300]!=0`
       exit; else run DPC processor `sub_82A03800` + dispatcher
       `sub_82A049F0(ctx,1)` (audio/voice work) → signal 0x833328CC → loop.
     - Main thread's flusher `sub_82A04820` (via tail-call wrapper
       `sub_82A0F4F0`, dispatched indirectly): sets `[ctx+300]=[r13+256]`,
       `KeSetEvent(0x833328F0)`, then
       `KeWaitForMultipleObjects(2, {0x833328CC, 0x83332910},
       wait_type=1)` and **loops until the result is 1** (i.e. wait-any
       picked the completion event).
     - Helper B `sub_82A051C0(0x83332900)` = the title-terminate
       notification registrar: calls `sub_82A05208` →
       `ExRegisterTitleTerminateNotification(0x83332900, create=0)` →
       zeroes `[0x83332900]` → `KeSetEvent(0x83332910)`.
     - On HW the item is dispatched BY A WORKER during the flush, before
       that worker signals 0x833328CC, so the flusher's blocking wait-any
       wakes on the completion event first (index 1) and proceeds.
  3. **Runtime wait semantics confirmed live** (`WAITM` logging in
     KeWaitForMultipleObjects_entry): 200/200 waits return
     `result=0` (index 0 = the always-signaled 0x833328CC) — the game
     polls forever. 803 other wait calls returned
     X_STATUS_INVALID_PARAMETER early (native-object lookup) — wait-any
     with transient object availability.
  4. **The completion event's KeSetEvent is a silent NO-OP**: the guest
     header at 0x83332910 has a garbage type byte (0xC0, low byte of the
     stored handler pointer), so `XObject::GetNativeObject` falls to
     `default: assert_always; return NULL` and `xeKeSetEvent` returns 0
     without signaling. **This is the direct reason the HLE injection
     (calling 0x82A051C0 from the vsync watcher, 6×) did not unblock the
     flusher.** Fix candidates: force-create the native object for
     0x83332910 as an auto-reset event, or have
     `KeSetEvent_entry` special-case it.
  5. **Worker-side injection (experiment)**: patched the generated worker
     loop (recomp.70.cpp, `sub_82A041B8`) to call
     `sub_82A051C0(0x83332900)` once, right before its own
     KeSetEvent(0x833328CC). Helper B executed (first time in any run),
     `sub_82A05208` dispatched — and the run then entered **new
     territory**: a tight `Unhandled guest access violation: read of
     guest 0x00000001` loop on a worker thread (handle 0xF80000C4),
     ~100 MB of log spam, title kept running. Next step: backtrace that
     fault (gdb `break xmemory.cpp:547` + `bt` — pending-breakpoint
     variant needed since the symbol lives in librexruntime.so), and
     force-create the 0x83332910 native event so its KeSetEvent actually
     lands. The flush protocol itself is now fully understood.
  5b. **Force-created native event + boot advance**: patched
     `KeSetEvent_entry` to force-create 0x83332910 as an auto-reset XEvent
     (`GetNativeObject<XEvent>(state, ptr, as_type=1)` overrides the
     garbage header type). With both injections active the boot now gets
     FURTHER than ever: after helper B runs and the completion event
     actually signals, the flusher's wait-any wakes with index 1 and the
     boot advances into previously unreached code — which currently
     faults in a tight loop (`Unhandled guest access violation: read of
     guest 0x00000001`, ~27k violations, game keeps running). This is the
     NEXT bug: backtrace the faulting guest PC (gdb breakpoint on
     `xmemory.cpp:547` never resolved via pending breakpoint — try
     breaking on the mangled `Memory::AccessViolationCallback` symbol
     after libs load, or add the guest LR/PC to the violation log line).
  6. Misc corrections: earlier "0x83332930" readings were hex/decimal
     conflations (10512 dec = 0x2910); the GPU-interrupt dispatch runs at
     ~58 Hz (dispatch #4321 in 75 s — earlier "4 prints" was a marker
     cap); the ISR doorbell MMIO write 0x7FC86110 is a display-flip
     fallback register (AVIVO D1GRPH_PRIMARY_SURFACE_ADDRESS), ignored
     by xenia too — not a blocker.

- **Session-15 — THE BOOT DEADLOCK IS BROKEN**:
  1. **Root cause of the guest-0x1 fault was my own injection bug**: the
     worker-loop injection called `sub_82A051C0(0x83332900)` right before
     the worker's `KeSetEvent(0x833328CC)` — but helper B clobbers r3/r4/r5
     (caller-saved in the PPC ABI), so every subsequent KeSetEvent received
     garbage r3 (=0x1) → `GetNativeObject` dereferenced guest 0x1 → the
     100 MB violation-spam loop. Fix: save/restore r3/r4/r5 around the
     injected call in recomp.70.cpp.
  2. **Diagnostics that got there**: unconditional `FAULT-MARK15` logging
     (guest lr + sp) adjacent to the "Unhandled" log line in
     `Memory::AccessViolationCallback` — `guest_lr=0x82A0426C` identified
     the worker-loop KeSetEvent call site immediately. (Earlier attempts
     failed: the conditional gdb breakpoint never fired under gdb due to
     timing differences, and an intermediate stack-walk diagnostic crashed
     the process by doing raw loads inside the signal handler. The
     FAULT-MARK15 lines only appeared in a rotated log file — grep the
     WHOLE logs dir, not just the latest file.)
  3. **Result — the flusher completed for the first time ever**: with the
     register fix + the force-created auto-reset event at 0x83332910, the
     flusher's wait-any returned **index 1** (8×, vs only index-0 spins in
     every previous run), the boot advanced past the flush, and new kernel
     activity appeared (XNotifyGetNext, NtReadFile, RtlUnicode/MultiByte
     conversions, XeCryptShaUpdate). Violation count dropped from ~100k to
     **zero**. GPU driver chain unchanged so far (6 boot submits, ISR cb
     slot still 0) — that stage comes next.
  4. Runtime side-fixes kept in the SDK: `KeSetEvent_entry` force-creates
     auto-reset natives for 0x833328CC and 0x83332910; FAULT-MARK15 diag;
     WAITM result logging; ARG tracer (Ke*Set/Wait/Reset, r3/r4, wait-list
     dump). Game side: worker-loop one-shot dispatch of helper B with
     register save/restore (recomp.70.cpp), vsync-thread HLE dispatch
     (6×, now redundant but harmless while [0x83332900]=0 after first run).
- **Session-15 addendum — 3-minute soak**: with the fix, a 180 s run shows
  the title's main loop alive (XNotifyGetNext polling, NtReadFile,
  crypto/string conversions), zero access violations, and the flush
  protocol completing every time it runs. The GPU driver stage is unchanged
  (6 boot submits; [drv+16540] still 0; no per-frame ring activity yet) —
  the title is past the dispatcher deadlock but the driver late-init (which
  registers the per-vblank callback) still has not executed; that is the
  next gate toward rendering.
- **Session-16 — RENDER PUMP UNLOCKED**:
  1. **vsync-thread HLE injection removed** (graphics_system.cpp) — the
     worker-side dispatch is now the only path, per plan.
  2. **5-minute soak (run 090, worker-only, one-shot dispatch)**: zero
     violations, GPU interrupts at 60 Hz (#17881), ISR running every
     vblank, flush protocol completes (8×) — but `[drv+16540]` still never
     registers and ring submissions stayed at 6. Steady state identified:
     driver worker threads 18/19 do timed waits (30 s) on 0x400FB67C /
     0x400FB6CC from lr=0x82763F14 (driver queue workers waiting for work
     that never arrives); main thread runs the flusher only occasionally
     (18 wake signals in 300 s).
  3. **Root cause of the stall found**: the flush protocol pumps ONE work
     item per cycle; the one-shot worker injection fed only the FIRST
     cycle — later cycles completed vacuously against the pre-signaled
     completion event (auto-reset event created with initial_state from
     the garbage header — nonzero), so all subsequent init work items were
     starved. **Fix: dispatch the work item on EVERY flush cycle**
     (recomp.70.cpp worker loop, register save/restore kept).
  4. **Result (run 091, 150 s)**: ring submissions went from 6 (all boot)
     to **50+ and counting** — the game's render pump is alive for the
     first time; the CP advances the write pointer (updates #1→22, #2→25)
     and processes the buffers. Zero violations. The known-benign E10
     indirect-buffer overflow appeared once at t+1s as before.
  5. **Still missing for a visible frame**: `[drv+16540]` per-vblank
     callback still unregistered (ISR slot-check cb=0), no XE_SWAP packet
     processed yet, VdSwap still only the boot one — presentation has not
     begun. Next: watch whether sustained rendering eventually registers
     the driver callback, or trace what the first EndScene/Present path
     waits on.
- **Session-16 addendum — 4-minute run 092**: steady state stable — zero
  violations, pump alive (submits ≥50, every-50th marker; same command
  buffer resubmitted — a loading-style loop), CP advancing, no XE_SWAP
  processed, VdSwap still boot-only, `[drv+16540]` still 0. The driver
  worker threads (18/19) keep doing 30 s timed waits on 0x400FB67C /
  0x400FB6CC (lr=0x82763F14). Conclusion of the gate analysis: nothing in
  the emitted code stores to +16540 (verified statically earlier), no
  write occurs at runtime in 5+ minutes (hardware watchpoint, session-13)
  — the registration must be a COMPUTED/indirect store (register-held
  offset, e.g. an init loop over callback slots) in code we have not
  identified, or a stage the title still has not reached. Next options:
  (a) find the init loop via stwx-pattern search in the driver init
  region; (b) HLE-register a stub into [drv+16540] once its expected
  behavior is inferred from the ISR call site (args: r3=&stack struct
  {flags, [drv+16564], computed, r8, r7}); (c) check whether the game's
  own Present path eventually runs once asset loading completes (pump
  currently resubmits one buffer — possibly waiting on streaming).- **Session-17 — [drv+16540] gate investigation; pipeline NOT wedged on
  coherence; drain path verified live**:
  1. **Static hunt for the +16540 writer exhausted**: enumerated all 699
     functions in the driver region (0x82740000–0x82770000) — 363 indexed
     (stwx) stores, none matching a small-data-fed callback-slot write;
     the only +16536/+16540 offset-family sites are the STATIC-instance
     creator (sub_828718E0, stores a data-section descriptor — not code),
     the ISR/counter accesses, and float (`lfs`) readers of a DIFFERENT
     struct view. No registration store exists in reachable code.
  2. **WAIT_REG_MEM instrumented** (`WRM` log): every wait in the submitted
     buffers polls `XE_GPU_REG_COHER_STATUS_HOST (0xA31)` for bit31 clear
     — and packets COMPLETE (24+ separate WRM packets processed, same
     buffer resubmitted by the game's loop). **The CP is not wedged**;
     MakeCoherent works. (A first fix attempt conflated 0xA31 with
     VGT_EVENT_INITIATOR — reverted, duplicate-case compile error exposed
     the identity.)
  3. **Queue-drain path verified live**: sub_8274F528 (the ISR's sibling,
     called from int-cb source==0 when MMIO 0x7FC86544 bit0 is set — our
     ReadRegister 0x1951 returns 1) runs at 60 Hz: increments the vblank
     counter [drv+16548], stamps [drv+16552], and DRAINS the ISR ring
     ([drv+16700] read idx → [drv+16704] write idx), dispatching CPU
     doorbells. The ISR→ring→drain chain works.
  4. **Remaining gate refined**: the app-side Present path never runs (no
     XE_SWAP, VdSwap boot-only, one buffer resubmitted — a loading loop).
     Whether that is gated on the never-registered [drv+16540] callback
     (registered by code that does not exist as an analyzable store — its
     value/behavior still unknown) or on unarmed driver queues
     ([dev+10500]=0) is the open question for the next session.
- **Session-17 addendum — loader is gated, not slow**: in run 092 all file
  I/O (46 opens, 40 reads, 23 writes) completes within the FIRST 0.5 s and
  then stops for the rest of the run; the title renders its loading loop
  for minutes with no further I/O. The loading pipeline is blocked, most
  plausibly circularly: loader → driver queues → queue arming
  (`[dev+10500]`, still 0) → driver late-init. **Best next lead**: the
  `[dev+10500]` writers ARE identifiable statically (recomp.52:7921,
  141:30569, 175:7589, 61:35780 store it; sub_82606DA0's reset path clears
  it) — determine which writer targets the heap device (0x400F8980), why
  it never runs, and what gates it. This is more tractable than the
  +16540 hunt because the writers exist as analyzable code.- **Session-18 — the [dev+10500] gate decoded end-to-end; the missing
  stimulus is a HARDWARE payload injection**:
  1. **Writer identification**: of the four [dev+10500] writers,
     `sub_826065E0` (175.cpp:7589) is the arming path — it is the DRIVER
     EVENT SWITCH: on event ids 13–17 it stores r28 into [dev+10500], sets
     [dev+10496], and calls the queue processor (sub_82606DA0).
     sub_83122F68 only arms the STATIC instance (0x8338 base) with a
     data-section descriptor; sub_825D6F08 is a struct copy.
  2. **Dispatch chain**: the switch is called by `sub_82606D90` — a pure
     THUNK: `r4 = event block; event_id = [r4+8]; tail-call switch(r3, id)`
     — and by `sub_8263B260`. Both are indirect-dispatch handlers
     registered in a heap table (runtime scan found ptr->82606D90 at
     0x401BFD00). Marker-verified: the switch NEVER fires.
  3. **The interrupt payload block is hardware-filled**:
     [drv+10900] = **0xFF6A2000** — a hardware block (the ISR vector is
     programmed there by the guest: [sec+16]=0x8274F628). On HW the
     interrupt controller writes the EVENT BLOCK pointer into [sec+20]
     when raising the interrupt; the ISR reads it as r3 and dispatches
     via the callback with r4=payload. In our runtime [sec+20] is always
     0 → payload=0 → the ISR runs with a null payload and nothing ever
     dispatches driver events. (Also fixed two diagnostic crashes I
     introduced: unguarded TranslateVirtual reads of [sec+20]/
     payload with 0 bases wedged the vsync thread in a fault loop —
     run 095; guards + retry-until-nonzero added.)
  4. **Next concrete step**: emulate the payload injection — on each
     graphics interrupt dispatch (DispatchInterruptCallback), write a
     small event block (guest-allocated by the runtime) containing the
     appropriate event id at +8 into [sec+20] (guest 0xFF6A2014) BEFORE
     invoking the callback chain, with ids from the 13–17 range the
     switch handles; then verify sub_82606D90/826065E0 fire, [dev+10500]
     arms, and the loader unblocks. NOTE: the ISR passes r3=&stack-ctx
     (not drv) into the callback — the switch stores [r3+10500]; if the
     stack-ctx form corrupts state, dispatch sub_826065E0 directly with
     r3=drv from the runtime instead of going through the guest thunk.
- **Session-19 — payload injection implemented; event switch FIRES; the
  real root cause surfaces: the heap device's constructor never ran**:
  1. Implemented the payload injection (runtime allocates a 16-byte guest
     event block via SystemHeapAlloc, writes its pointer to 0xFF6A2014
     with the event id at +8, cycled/13 by default, every vblank before
     the interrupt dispatch). Injection verified live (block=0x300A2000).
  2. The ISR still couldn't dispatch (its own [drv+16540] callback slot is
     empty), so the runtime now dispatches the event switch DIRECTLY after
     each interrupt: `ExecuteInterrupt(0x826065E0, {dev, id})` with
     dev read from the guest's own global `[[0x820008BC]]` (the
     executable↔.so shared-global trick failed — drv=0 in the .so's view;
     the guest global chain is authoritative). **The switch now fires with
     the correct device (EVSWITCH r3=400f8980 r4=13).**
  3. The id-13 case then faults reading guest 0x5B3 — and reading the case
     body shows why: it dereferences `[[dev+0]+1460]` — a VTABLE. Our live
     dump (session-13) showed `[dev+0..24] = 0xFFFFFFFF`: **the heap
     device object's CONSTRUCTOR never ran**. Everything else (fields,
     ISR registration, worker threads) was initialized field-by-field by
     later code, but the ctor that stores the vtable at [dev+0] never
     executed — which breaks every virtual-method path through the device
     and is almost certainly the true root cause behind ALL the missing
     late-init (per-vblank callback registration, queue arming).
  4. Fix candidates (next session): (a) find [static_drv+0] (the
     constructed static instance at 0x83380000) and HLE-copy its vtable
     pointer into [heap_dev+0]; (b) find the device constructor in the
     code (the function storing a data-section vtable into [r3+0] whose
     callers include the device-creation path) and work out why it's
     skipped — possibly the allocation path bypassed the ctor (malloc
     without placement-new pattern in the analyzer's view).
- **Session-19 addendum — vtable HLE experiment (run 102)**: copying
  [0x83380000] (static instance [+0]) into [heap_dev+0] did NOT trigger —
  the static instance's first word is NOT a code-range vtable (the static
  instance is also uninitialized, or its layout differs). Violations
  dropped 30k → 451 with the injection + direct dispatch active. The
  correct vtable must come from the device constructor path: next session
  should find the ctor (search for stores of a data-section constant into
  [r3+0] early in a function whose callers allocate the ~21KB device, or
  capture the true vtable via a guest-side dump from xenia) and either
  HLE-write it at the right moment or un-block the constructor's call
  path.- **Session-20 — vtable hunt progress**:
  1. Driver-region ctor scan (lis-built data constant → [reg+0] stores):
     123 KB of hits saved to
     `~/.zcode/cli/exec/sess_997d39e6-2f55-4996-95aa-a0d4b05e160e/call_c921abe210a34d73ac48ab2f-stdout.log`
     (e.g. sub_827613B0/sub_8276EB48/sub_82768098 — large factory/init
     functions with many object constructions). Too generic to eyeball;
     needs pairing with the ~21 KB allocation site.
  2. Embedded-table hypothesis TESTED AND REFUTED: the device object DOES
     embed 184 code-range method pointers at [dev+296..+2100]
     ([dev+296]=0x8274D6E8, +300=0x8274D720, ...), but the entry the
     switch needs ([table+1460] with table=dev+296 → [dev+1756]) is 0 —
     so [dev+0] must point at a STATIC data-section vtable, written by
     the ctor that never ran.
  3. Fastest remaining path: boot the title under xenia (binary at
     /tmp/xenia-extract/squashfs-root/usr/bin/xenia_canary), dump guest
     memory at the heap device ([dev+0..8]) to capture the true vtable
     value V, verify [V+1460] is code, then HLE-write V into [dev+0]
     after device creation in our runtime and re-test the event switch.
     Alternative: pair each ctor-scan hit with the allocator call site
     (sub_82A4C650 family, ~21 KB size immediate) to identify THE device
     ctor directly.- **Session-20 addendum — xenia capture prepared (Yama workaround)**:
  xenia launched fine (PID visible, storage root ~/.local/share/Xenia) but
  /proc/PID/mem reads are blocked by ptrace_scope=4 for non-children.
  Working approach prepared and scripted: launch xenia UNDER gdb
  (`/tmp/xenia_capture.sh` → gdb batch runs the title, external SIGINT at
  t+75s stops the inferior, then gdb `find /w` locates the device's
  embedded method-table signature
  {8274D6E8, 8274D720, 8274D078, 8274D098} across the large mappings
  logged in this session (guest mappings include 0x100010000–0x170000000
  ≈1.75GB and 0x190000000–0x220000000); filter hits to the heap range,
  dev=hit−296, read [dev+0] → true vtable V, verify [V+1460] holds code,
  then HLE-write V into [dev+0] post-creation and re-test.- **Session-20 addendum 2 — first xenia find attempt negative**: the
  gdb+SIGINT capture ran (xenia booted, SIGINT at t+75s stopped it, find
  executed over all three mapping ranges) but reported "Pattern not
  found" — either the device's method table is written later than t+75s
  under xenia, or xenia's guest-heap mapping was outside the searched
  ranges in that launch. Next attempt: SIGINT later (t+120s), and/or
  first verify under xenia the title reaches the device-creation stage by
  grepping xenia's log for the boot markers from
  docs/reference/xenia-canary-boot-75s.log. Scripts remain at
  /tmp/xenia_capture.sh + /tmp/xenia_capture.gdb (edit the sleep and
  ranges there).- **Session-20 addendum 3 — capture pipeline fixed; definitive negative:
  xenia's title also lacks the device at t+120s**: the earlier "Pattern
  not found" runs were invalid — gdb was stopping the inferior at the
  FIRST SIG35 real-time event (xenia thread signaling), seconds into
  boot. With SIG33–SIG38 handled (nostop/noprint/pass), the inferior now
  runs the full 120 s before the stop, and the mapping-aware find sweeps
  every large region cleanly (no exceptions, all ranges searched). The
  signature is still absent in xenia's memory. Interpretation: under
  xenia the title has not created the D3D device by t+120 s — device
  creation happens later there (menus/profile gating), while in our port
  the flush-injection path drove early creation through partially-
  initialized code paths. This reframes the whole late-init mystery: the
  device object we are patching may be a PRE-CONSTRUCTION allocation in a
  healthy environment, and our injected dispatch may be racing the title's
  own init order. Next session should verify WHERE xenia's boot stalls
  (log comparison, guest call tracing via xenia's own logging) before any
  further HLE writes.- **Session-21 — complete data-section scan: the missing vtable is from
  an UNKNOWN interface**:
  1. Dumped the guest data sections from the live runtime
     (/tmp/guest_data.bin, first 0x82000000+4MB then 0x83000000+8MB — the
     full data coverage) and scanned offline for static tables containing
     the device's method pointers. Result: **no static table anywhere
     contains 0x8274D720** (or any long code-pointer run matching the
     embedded table). Only two long code-word runs exist in the post-text
     region (0x831977AC, 16962 words — a jump/dispatch table; and an
     88-word run) — neither related.
  2. Conclusion: the vtable the event switch needs ([[dev+0]+1460])
     belongs to a DIFFERENT interface than the embedded method table —
     its entries are methods we have not identified, written by the
     never-run constructor. Empirical candidates: the ctor-scan hits
     (persisted 123 KB log, lis bases 0x820C/0x8215/0x821E/0x8222/0x8225–
     0x8228) — filterable offline by requiring [V+1460] to be code
     (computable from /tmp/guest_data.bin for bases in the first dump).
  3. Boot-order verification under xenia (capture retries) established
     that xenia's title also lacks the device at t+120 s — so no vtable
     capture is possible there without progressing xenia's own boot
     further (profile/menu gating).
- **Next steps (final for this phase)**:- **Next steps (final for this phase)**:
  1. Identify the registration writer for `[drv+16540]`/`[dev+2004]`: bulk
     copy (SIMD memcpy from a template — instrument `sub_82A45878` when its
     destination is inside the device struct), or a never-reached init
     branch. A gdb watchpoint on the LIVE host address (`base + dev`, dev
     captured from the submit marker's stderr line) catches the writer if
     one ever runs.
  2. If no writer exists in our run: diff the same struct against xenia at
     the equivalent point (xenia binary extracted at
     `/tmp/xenia-extract/squashfs-root`; guest memory on-demand-mapped — use
     gdb `find` over its writable mappings for the device struct pattern,
     e.g. the `{0x8274D720, 0x8274D078}` function-pointer pair) to see the
     registered values xenia's run achieves.
  3. Consider HLE workaround: registering a minimal `[drv+16540]` handler
     ourselves (via a runtime patch that populates it after
     `VdSetGraphicsInterruptCallback`) to emulate the missing late-init —
     riskier, but could unblock the pipeline for experimentation.

- **Session-11 — E10 decoded and EXONERATED (red herring)**: instrumented
  `ExecuteIndirectBuffer` with a failure-region dump (in `patches/`). Result:
  - Failing indirect buffer: base `0x1F470000`, 64 words, read offset `0x50`
    at failure, capacity `0x100`.
  - The failing packet is the dword at `+0x4C`: **`0xFFFFFFFF`** — read as a
    type-3 header it yields count `0x4000` words ("packet count 0x10000")
    against `0xB0` available — the exact overflow values. It is filler after
    ~19 words of valid commands (type-0 writes incl. `RB_BC_CONTROL=0x200E`,
    a type-3 indirect-buffer-priv header, scratch-register traffic).
  - Behavior comparison: xenia's `ExecutePacket`/`ExecuteIndirectBuffer` are
    equivalent (`packet==0` skip, overflow → fail → break; `assert_always` is
    a no-op in release). **Both engines skip this packet identically** — E10
    is either filler the CP never was meant to execute or an intentional
    error-handling probe by the driver. It is NOT the root cause; the
    session-10 refocusing on E10 was wrong.
  - Diagnostic left in place (fires once per boot); candidate for removal.
- **Where this leaves the hunt**: with the kernel boundary (session-10) and
  the CP packet stream (E10) both exonerated, the remaining divergence is in
  guest-internal driver state reached only through *timing- or GPU-side-event
  dependent* paths — i.e., something our runtime state doesn't match xenia's
  by the time the driver finishes init. Candidate techniques for the next
  session, in order of expected yield:
  1. **Differential memory snapshot**: dump the driver context regions
     (`0x400F8980` struct, `0x8333`/`0x8338` pages) from our port at t+5s;
     run xenia with a memory-dump capability (or gdb) at the equivalent point
     and diff the driver state — the first differing field is the stalled
     state machine.
  2. **Vblank-count dependence**: check whether any driver progress is
     gated on the vblank COUNT (e.g., "after N vblanks, advance init state")
     — our vblank counter behavior may differ (xenia increments a guest-
     visible counter per vblank; verify ours matches location + rate).
  3. **XamUI/XMP thread review**: the single VdSwap came from XAM; check
     whether XAM's device (0x8338 page) completion is what unblocks the
     game's device — i.e., trace what XAM does after its present in xenia's
     run (thread states over time) vs ours.

- **Session-6 — generic kernel-call tracer + MAJOR CORRECTION**:
  - Added a generic tracer to `REX_EXPORT` in `include/rex/hook.h`: every
    kernel export now logs its first 40 invocations ("[port-diag] CALL
    __imp__<Name> (n)"). Necessary because **kernel imports are direct host
    calls** (`__imp__X` symbols in the generated code) and never pass through
    `FunctionDispatcher::Execute` — the earlier "guest issues ZERO VdSwap
    calls" conclusion was an **instrumentation artifact** (the CP-side
    swap-packet handler can't see kernel-entry calls).
  - Corrected picture from a 45s run (1930 traced calls, ~95 distinct exports):
    - **`VdSwap` IS called — exactly once**, 0.6s after a *double* D3D init
      (VdInitializeRingBuffer ×2, VdEnableRingBufferRPtrWriteBack ×2 — the
      device was created twice, matching the doubled boot WP writes).
    - `VdCallGraphicsNotificationRoutines` called once between the inits.
    - After VdSwap(1): zero ring submissions, zero WP register writes, zero
      MMIO writes of any kind ("Unknown GPU register" warnings: 0) — the
      guest driver never submits another buffer.
    - 34 exports hit the 40-call cap (XeCryptShaUpdate, XNotifyGetNext,
      XAudio*, Rtl*CriticalSection, NtWait*, Ke*SpinLock…); the trace tail is
      pure `NtWaitForMultipleObjectsEx` (the park).
  - Xenia's reference `VdSwap` is behaviorally identical (fills packet, no WP
    update) and its `VdGetSystemCommandBuffer` has the same 0xBEEF stub — so
    the WP advance after VdSwap must come from the guest driver (MMIO
    `0x7FC80714` = CP_RB_WPTR) in xenia's working run too.
  - **Current blocker, restated**: the guest driver completes init (2 device
    creations, 8 WP writes, 1 CP_INTERRUPT, 1 VdSwap) but never enters its
    per-frame submission loop. The gate between "init done" and "frame
    submissions begin" is the next target — likely the swap-completion or
    deferred-callback event for the single XAM present.
  - Tracer location: `include/rex/hook.h` REX_EXPORT (in patches/).

### E10. `ExecutePacketType3 overflow (read count 000000B0, packet count 00010000)` (OPEN, once per boot)
- **Symptom**: one failed PM4 packet right as the game first touches the
  ring buffer (19:41:50.629, immediately after `ShaderDumpxe` VFS probe).
  Non-recurring afterwards; game continues.
- **Root cause**: not yet diagnosed — `read count 0xB0` (176 dwords requested)
  vs `packet count 0x10000` suggests a read-pointer/wrap edge on the primary
  ring (or the game writing a packet the disassembler sizes differently).
- **Impact if unfixed**: could zero out early render state; prime black-screen
  suspect #2.

### E11. Benign stubs/warnings (no action needed yet)
- `IoDismountVolumeByFileHandle(0x…) - stub` ×2 per boot — harmless.
- `SDL GameControllerDB: file 'gamecontrollerdb.txt' does not exist` — fixed by
  dropping `gamecontrollerdb.txt`
  (488 mappings) next to the binary. Input untested in-game.
- `VulkanTextureCache: k_Cr_Y1_Cb_Y0_REP … fallback format` — informational.
- `VulkanPresenter: Presentation … dropped as … outdated` at mode switches —
  informational (720p window → fullscreen resize).

---

## Session 2 — 2026-10-04 (diagnostics deep-dive, repo setup)

- Created this DEVLOG; exported the two runtime patches from the volatile
  `/tmp/rexglue-sdk` checkout to `patches/rexglue-runtime-patches.patch`
  (#1: discovery trap logs instead of aborting; #2: per-2s VdSwap rate
  diagnostic in the CP swap-packet handler).
- Instrumented VdSwap rate → discovered the guest never swaps (E9).
- gdb stack-sampling methodology that works without root: run the game under
  `gdb -batch -ex run -ex "thread apply all bt 15"`, `kill -INT <gdb pid>`
  from the shell after N seconds; gdb prints all stacks and exits. Sampled
  twice + once with `info args` (Release build → no `ctx` symbol; use
  RelWithDebInfo next time).
- Set up this git repo (main branch), pushed to
  `github.com/thextictac/Too-Human-Recomp`. Remote had a README stub —
  integrated via `git pull --rebase --allow-unrelated-histories`.

## Environment notes (volatile!)

- SDK source/build/install: `/tmp/rexglue-sdk` — **wiped on reboot**. Move to a
  persistent path if keeping long-term. The `InvalidFunctionTrap` patch (E7)
  lives only in this checkout.
- LLVM 23.1.2: `/tmp/llvm-root/LLVM-23.1.2-Linux-X64`, shims `/tmp/llvm-shim`.
- Runtime logs land in `port/out/build/linux-amd64-release/logs/toohuman_NNN.log`
  (auto-numbered). Stdout only shows the SDL line.

## Open questions for gameplay progress

1. What does the guest block on after engine init? (debug log run)
2. Is the logo movie path ever reached? (grep logs for XMedia/XamMovie/XMV)
3. Does the PM4 overflow (E10) eat the first frame's state? (packet trace)
4. Are the over-merged 1MB+ functions (E4) on the boot/render path?

- **Session-22 — VTABLE FOUND AND APPLIED: LOADER I/O RESUMED**:
  1. Offline filter of the data-section dump (require code at V+0,
     V+1456, V+1460, V+1464): 16,596 candidates in the post-text region
     (dominated by the 0x831977AC jump table), ZERO with driver-region
     code at +1460. Re-dumped the PRE-text region (0x82000000, 0x330000
     bytes): **214 hits** — a `{handler, 0x4000xxxx tag}` pair-table at
     ~0x822C3A98+ (driver methods interleaved with command-id tags).
  2. HLE-tested candidate V=0x822C3AAC (its +1460 = 0x827577D0): wrote it
     into [dev+0] at the watcher one-shot point. **Results: the 0x5B3
     fault is ELIMINATED (zero violations), the event switch runs its
     full id-13 case, and the loader's file I/O RESUMED (NtReadFile
     active again — dead after t+0.5s in every prior run). Submits
     continue (#50+).**
  3. Remaining for the next session: cycle/verify the correct event id
     (13 vs 14-17) and the real r5/r6 arguments for the switch (current
     leftovers are ASCII garbage from the prior ISR frame - r5=35393200
     r6=20202000 - the case bodies may read them); then check
     [dev+10500] arming per id, and whether sustained loading reaches
     the first XE_SWAP/VdSwap. Other vtable candidates (0x822C3AE4+,
     stepping 8, methods 0x82757A18..0x82758D98) if id-13 semantics
     prove wrong for V=...AAC.

- **Session-23 — id cycling, windowed runner, regression fixes, and an
  open mystery**:
  1. **Event-id cycling tested**: ids 14–17 fault immediately (12k
     violations, loader stalls — their cases expect un-emulated state);
     id 13 is the only clean case. Event-id cycling REVERTED to fixed 13.
  2. **r5/r6 lesson**: passing synthetic r6=0 to the switch faults (the
     case body reads r6 as a pointer); session-22's 2-arg form (r5/r6 =
     register leftovers) is clean. Reverted to 2 args.
  3. **Windowed runner (user request)**: `run_game.sh` — kills stale
     instances, launches the game windowed, watchdog kills on 60s log
     freeze / violation-spam crash loop / timeout. Working.
  4. **Two run-to-run regressions fixed**: (a) the vtable HLE was gated
     behind sec!=0 (never true in some runs) — decoupled to a drv!=0
     one-shot reading [[0x820008BC]]; (b) the dispatch chain now gates on
     the driver's HW block registration ([drv+10900]!=0) — before that,
     the guest ISR faulted reading [0+16] and wedged the dispatching
     thread.
  5. **OPEN MYSTERY**: since the session-22 run (106), the driver HW
     block registration ([drv+10900]) has not been observed again, and
     today's runs show a single repeating fault (read of guest 0x5,
     ~24k/run) with NO FAULT-MARK15 lines even though the MARK15 code is
     verified present in the installed librexruntime.so (string check +
     mtime) — today's runs appear to execute different runtime behavior
     than yesterday's identical-source build. First action next session:
      resolve this (verify the actually-loaded .so path via /proc/PID/maps
      during a live run, or add a unique build-ID log line at startup)
      before chasing guest-side logic further.

---

## Overnight setup — 2026-12-01 (environment restoration / handoff)

State found on arrival: working tree clean at session-23; live build is under
`/home/nick/Desktop/Coding/Roms/Too Human/` (same commit as this checkout);
**entire `/tmp` toolchain was wiped** (SDK, Clang, shims), GPU-plugin symlinks
dangling, so nothing could run or rebuild.

What was restored / changed:

1. **Persistent SDK**: cloned `rexglue/rexglue-sdk` to
   `/home/nick/toolchains/rexglue-sdk`, pinned to `bd833a2a` (2026-10-01) —
   identified by matching all five pre-image blob hashes in
   `patches/rexglue-runtime-patches.patch`. Submodules initialized; patch applies
   cleanly; built with `cmake --preset linux-amd64` +
   `--target install` (Release) to `out/install/linux-amd64`. `/tmp/rexglue-sdk`
   is now a symlink to it (GPU-plugin symlinks resolve again).
2. **Persistent LLVM**: downloaded/extracted LLVM 23.1.2 to
   `/home/nick/toolchains/LLVM-23.1.2-Linux-X64` (needs
   `zstd -dc --long=30 | tar -xf -`); shims `clang-20`/`clang++-20`/`lld-20`
   etc. in `/home/nick/toolchains/llvm-shim`.
3. **PORT.md** (both checkouts) rewritten with persistent paths + the patch-gap
   warning below.
4. **run_game.sh** (both checkouts): persistent `SDK_LIB` (env-overridable);
   now logs loaded `librexruntime.so`/`librexgpu-xenos.so` paths and ELF build
   IDs from `/proc/PID/maps` during a live run (session-23 mystery); fixed a
   latent watchdog bug — the rotated-log filter `grep -v "\."` removed *every*
   `.log` file, so freeze detection never worked; now uses
   `grep -vE '\.[0-9]+\.log$'`.

**CRITICAL GAP**: the exported runtime patch stops at ~session 12. All later
runtime-side edits (FAULT-MARK15, WAITM/ARG tracers, force-created
`0x83332910` native, vtable HLE `0x822C3AAC`, HW payload injection at
`0xFF6A2014`, direct event-switch dispatch, `[drv+10900]` gate) existed only in
the wiped `/tmp` SDK and are NOT recoverable from this machine. The freshly
rebuilt `librexruntime.so` contains only the session-1–12 diagnostics (verified:
`port-diag`/`WRM` strings present; `FAULT-MARK15`/`EVSWITCH`/`WAITM` absent), so
the existing Oct-7 `toohuman` binary will behave like a pre-session-13 run until
those edits are reconstructed from the DEVLOG descriptions.

**Overnight next actions (in order)**:
1. Reconstruct the missing runtime edits in `/home/nick/toolchains/rexglue-sdk`
   from DEVLOG sessions 13–23 (each entry names the file, hook point, and
   constants). Export the result into `patches/rexglue-runtime-patches.patch`
   so a reboot cannot lose it again; add a startup build-ID/version log line.
2. Rebuild/install the SDK; confirm diagnostic strings are present.
3. `./run_game.sh 150` and read `[watchdog] LOADED ...` lines to resolve the
   session-23 mystery before trusting any guest-side conclusion.
4. Then continue the guest frontier: verify id-13 dispatch arming
   `[dev+10500]`, chase the first XE_SWAP/VdSwap, and the `read of guest 0x5`
   fault.

**Setup verification (same day)**:
- Fresh SDK built/installed; `toohuman` rebuilt from preserved generated sources
  (the Oct-7 ELF expected a newer `rex::ui::Window::Create` ABI — undefined
  symbol at load; backup `toohuman.oct7.bak`). Codegen rewrote the hand-patched
  `.70.cpp`/`.17.cpp` twice; patches re-applied and
  `touch generated/default/codegen.build.stamp` keeps ninja from undoing them.
- Startup aborted in `libgdk-3` on a missing `antialiasing` GSettings key (GNOME
  moved it to the `.deprecated` schema). Fixed with a patched schema copy in
  `/home/nick/toolchains/glib-schemas` + `GSETTINGS_SCHEMA_DIR` in both
  `run_game.sh` copies.
- `./run_game.sh 45` smoke run: boots, `sub_82746738` markers + 60 Hz GPU
  interrupts in log, `LOADED` lines report the persistent `.so` paths with
  SHA-256 fingerprints (no ELF build IDs in these libs), watchdog timeout works.
- Last log (`toohuman_122.log`) confirms the patch gap behaviorally: only 8
  boot submits, zero EVSWITCH/vtable-HLE/FAULT-MARK15 lines, no violations —
  i.e. a pre-session-13 run, exactly as predicted. Nothing guest-side should be
  concluded from this build until the late runtime edits are reconstructed.

## Session 24 — 2026-12-01 (late runtime patches reconstructed; boot stable)

Reconstructed all lost runtime-side edits from DEVLOG sessions 13–23 into
`/home/nick/toolchains/rexglue-sdk` and exported the complete diff (614+ lines)
to `patches/rexglue-runtime-patches.patch` (both checkouts):
- `hook.h`: REX_EXPORT ARG tracer (Ke*Set/Wait/Reset, first 20000) + sparse
  file-I/O counter (every 50th Nt*File).
- `xboxkrnl_threading.cpp`: force-create auto-reset natives for 0x833328CC /
  0x83332910 on KeSetEvent; WAITM result+wait-list log; (CALL/WAIT1 tracers from
  earlier patch already present).
- `xmemory.cpp`: FAULT-MARK15 now logs guest lr/sp/last_indirect/r3/r4/r31/r11.
- `command_processor.cpp`: WRM packet logger (0xA31 COHER_STATUS_HOST polls).
- `graphics_system.cpp`: guarded guest-memory helpers; one-shot vtable HLE
  (V=0x822C3AAC, [V+1460]=0x827577D0 verified); hardware payload block at
  0xFF6A2014 with event id 13; direct event-switch dispatch (ExecuteInterrupt
  0x826065E0 with 2 args).

Key findings/fixes this session:
1. **0x5B3 fault loop root cause**: guest code resets [dev+0] to 0/0xFFFFFFFF
   after an early one-shot vtable write; the event switch then loads its vtable
   from zero and faults (`guest_lr=826065F0`, `r31=dev`, `r11=0`, ~480k lines).
   Fix: rewrite V on EVERY interrupt dispatch — verified zero violations.
2. **Repeated event-switch dispatch wedges the GPU thread** (gdb: SIGSEGV in
   `__imp__sub_827462C8`, recomp.146.cpp:10567 `REX_STORE_U32`) — the id-13 case
   re-initializes critical sections on a live device. Fix: dispatch ONCE.
3. Stable state now (log 131/132, 90–120 s): zero violations, 60 Hz GPU
   interrupts for the full run, flusher WAITM result=1 (8 cycles), ~50 file
   I/O calls then silence, 8 boot ring submits, no XE_SWAP/VdSwap, black screen.
   Worker-loop injection (generated .70.cpp) fires only 4 times — the flusher
   stops being woken after boot. `[drv+16540]` still 0.
4. Macros inside REX_EXPORT need `/* */` comments with trailing backslashes — a
   `//` comment silently terminated the macro and broke the SDK build.

Next gate: find what the title's main thread waits on after boot (instrument
NtWaitForMultipleObjectsEx handles), and why the flusher stops being woken.

**Session-24 addendum — post-boot stall localization**:
- Sparse counters corrected the picture: the boot burst is ~50 submits (#10–50
  all at t+0.5s), 100 file-I/O calls, 8 flusher completions (WAITM result=1),
  then ALL guest signaling stops (no SETEVENT past #19, no worker injection
  past #4). 60 Hz GPU interrupts and the title's XNotifyGetNext spin continue
  for the whole run; zero violations; black screen. No XE_SWAP/VdSwap.
- Title polls `XNotifyGetNext(handle=F80000D0, match=0)` ~100x/s and always
  gets dequeued=0. That listener was created with mask 0x5 (signin/player-list
  family). Signin state is already 1 (signed in); XamInputGetState returns no
  device (controller has no SDL mapping).
- Differential env-gated experiments (all negative on XE_SWAP/IO/submits):
  `TOOHUMAN_NO_EVSWITCH/NO_PAYLOAD/NO_VTABLE=1` (isolating injections),
  `TOOHUMAN_VTABLE=0x822C3A98..0x822C3AFC` (8 vtable candidates — all behaved
  identically), `TOOHUMAN_PRESS_A=1` (synthetic A pulses), `TOOHUMAN_VSYNC_HLE=1`
  (100 dispatcher pumps), `TOOHUMAN_WAKE_FLUSHER=1` (periodic KeSetEvent of
  0x833328F0), `TOOHUMAN_NOTIFY=1` (enqueue signin notifications into all
  mask-0x1 XNotifyListeners). None advanced the stall; all remained stable.
- gdb sampling found a recurring host SIGSEGV in `__imp__sub_827462C8`
  (recomp.146.cpp:10567, `REX_STORE_U32` into guest physical alias 0xBF4xxxxx
  via r3/r11). Last valid destination logged: 0xBF480760. The MMIO handler may
  not cover that physical-mirror alias, or the guest buffer is exhausted. A
  submit-path fprintf diagnostic was used to find this and then removed.
- New env-gated diagnostics/features are OFF by default; `run_game.sh` default
  behavior is unchanged. Complete SDK diff exported (817 lines) to
  `patches/rexglue-runtime-patches.patch` in both checkouts.

Next steps: identify the notification/event the title actually blocks on
(trace guest caller of XNotifyGetNext and the wait in `sub_82A78630`), or make
the 0xBF4xxxxx physical-mirror writes safe in the SDK memory layer.

## Session 25 — 2026-12-01 (boot unblocked: ~60 fps presentation, zero faults)

Two actual root causes of the post-boot stall were found and fixed:

1. **Blocking Winsock recvfrom parked the main thread.** gdb showed the game's
   main XThread inside `NetDll_recvfrom` → libc `recvfrom`, called from guest
   `sub_82776268 → sub_8276B788`. The title calls `ioctlsocket(FIONBIO)`
   (Winsock code `0x8004667E`), but `socket_posix.cpp` passed that raw code to
   POSIX `ioctl`, which fails, leaving the socket blocking forever. Fixed by
   mapping `FIONBIO` to `fcntl(F_GETFL/F_SETFL, O_NONBLOCK)`, mapping
   `FIONREAD` (`0x4004667F`) to POSIX FIONREAD, and returning WSAEWOULDBLOCK
   (10035) from `NetDll_recv`/`recvfrom` on EAGAIN. This immediately resumed
   loader I/O (100 → >1500 calls) and ring submissions (50 → 100+).
2. **CP wedged in WAIT_REG_MEM on physical 0x1F6A3006.** The driver writes 1
   into that GPU interrupt handshake cell and waits for it to become 0;
   nothing in the recomp acknowledged it. Fixed inside
   `ExecutePacketType3_WAIT_REG_MEM`: when polling that cell for zero with
   value==1, clear it and re-read. (An earlier broad `value != 0` clear was
   wrong — it zeroed a pointer value and caused a fault loop; narrowed to
   `value == 1`.) The sequence 0x1F6A3006==1, +3002==4, +3016==0x100,
   +3012==ISR pointer (0x8274F628), +3002==0, +3006==0 now completes.

**Payload injection disabled by default.** With the HW payload injection at
0xFF6A2014 enabled, the deeper boot reached the ISR's `bctrl` at
`0x82746D78` and faulted in a tight loop (`read of guest 0x5C`, r3=payload
block). `TOOHUMAN_PAYLOAD=1` re-enables it for experiments. Combined with the
socket fix, disabling it gives a **stable run**:
- zero FAULT-MARK15 / Unhandled lines, 60 s runs clean;
- `VdSwap rate: 119 swaps in last 2s` (~60 fps) sustained;
- ~1500+ ring submissions/sec, 1500+ file I/O calls, one-shot EVSWITCH,
  repeated vtable HLE still active;
- GPU errors are now rare (one benign Type3 overflow; occasional
  `[port-discovery] unregistered function call` from guest code paths).

Still not visually rendered: screenshots of the X11/Wayland window are black,
and no XE_SWAP packet is seen, although VdSwap gets 60 calls/sec. Next lead:
verify Vulkan presenter actually copies the frontbuffer (screenshot capture
may be the problem), inspect VdSwap's frontbuffer translation, and the few
remaining unregistered guest functions.

All changes exported to `patches/rexglue-runtime-patches.patch` (987 lines) in
both checkouts. Default `./run_game.sh 45` now gives the stable 60 fps run.

**VISIBLE FRAME CONFIRMED.** `scrot` was capturing the wrong layer; capturing
the X11 window directly with python-xlib `get_image()` (BGRX → PIL) shows the
actual game output: the Silicon Knights intro logo with green energy effect,
letterboxed, rendering continuously. Screenshot saved to
`/tmp/kilo/xlib_window.png`. This is the first confirmed visible frame of the
recomp. Next: let the intro finish and verify the title menu / gameplay.

**Gameplay confirmed (same session).** A ~4 minute run with the default config
stayed at ~60 fps with zero faults and advanced past the intro into 3D gameplay:
python-xlib capture `/tmp/kilo/xlib_later.png` shows the player character in
armor standing on a tiled platform (dark/black-and-white shading, geometry and
perspective intact). 4+ million submit-path hits, 292k logged WP updates
(every 10th), no access violations. The recomp now boots and runs the game.
Remaining polish: lighting/colour artifacts, a few `[port-discovery]
unregistered function call` addresses, and rare CP ring overflows.

## Session 26 — 2026-12-01 (input works; campaign is playable)

- A nondeterministic fault loop reappeared: `write of guest 0x4`,
  `guest_lr=8274F544` — the ISR notification routine writing through a null
  pointer when the hardware payload is disabled. Fixed by running with
  `--protect_zero=false` (SDK CVar), which makes the null page writable;
  default `run_game.sh` (both checkouts) now passes this flag. Multi-minute
  runs with it are deterministic: zero faults, ~60 fps.
- Added a **file-driven virtual controller**: set `TOOHUMAN_INPUT_FILE=<path>`
  and write five hex values `buttons lx ly rx ry` (XInput button bits, e.g.
  A=0x1000, D-pad up=0x1, Start=0x10); `XamInputGetState_entry` reads it on
  every poll and increments `packet_number` so button edges register. The old
  `TOOHUMAN_PRESS_A` auto-pulse remains for boot automation.
- Verified interactively with python-xlib window captures:
  * main menu renders fully (TOO HUMAN logo, Start Campaign, Options, etc.);
  * an A press selected **Start Campaign**, the loading screen (Nietzsche
    quote) appeared, and the campaign loaded;
  * left stick forward (`thumb_ly=-0x5000`) moved/turned the armored character
    on the tiled floor — the game accepts gameplay input.
- Screenshots: `/tmp/kilo/xlib_menu_a.png`, `/tmp/kilo/xlib_gameplay2.png`,
  `/tmp/kilo/xlib_move.png`. The game is now playable via emulated input.

**Soak + frame-rate validation (3 minutes, scripted inputs)**: zero faults,
sustained 120–123 VdSwaps per 2 s (~60 fps, no drift), 25 sparse file-I/O
reports, only 14 errors total (one benign CP Type3 overflow + 13 one-shot
`[port-discovery] unregistered function call` addresses, including one null).
Script: `/tmp/kilo/soak.sh`, log `toohuman_192.log`. The noisy
`sub_82746738 ENTRY` fprintf in generated `.17.cpp` was throttled from every
50th to every 10000th hit (binary rebuilt, codegen stamp refreshed, generated
patches verified intact); `patches/generated-code-patches.md` updated in both
checkouts. Remaining polish: register the discovered-but-unregistered guest
functions, and reduce the black background/lighting artifacts in gameplay.

**Runner finalization**: `SDL_VIDEO_DRIVER=x11` is now the default — with SDL's
Wayland backend the title stays in its input/menu loop and never advances,
even with emulated buttons; X11/Xwayland advances reliably. The runner also
defaults to a file-driven virtual controller (`/tmp/kilo/toohuman_input`,
five hex values `buttons lx ly rx ry`) and sends one A press at t+15 s when no
input file was supplied by the caller. Verified: `./run_game.sh 70` reaches
gameplay with zero faults, 91 VdSwaps/2 s, and 40 sparse I/O reports
(`toohuman_200.log`). The auto-pulse path also now increments `packet_number`,
but the timed file-driven press is the reliable default.

## Session 27 — 2026-12-01 (texture-correctness investigation, unresolved)

User reported broken textures / incorrect rendering. Confirmed by direct X11
window capture: the title screen (blue armored figure, ornate hall, TOO HUMAN
logo) is **fully textured and correct**, but the subsequent 3D character scene
renders a flat black/white mannequin on a gray tiled platform with a black
void. It is not a capture problem.

Investigated:
- Texture archives are present in the extracted disc
  (`engine_Tex.zzz.gz`, `w04_scene00_*_Tex.zzz.gz`, etc.) and are opened by the
  game (new env-gated `TOOHUMAN_FILE_LOG`, 173 opens logged; no VFS failures).
- No GPU texture errors: only benign format-fallback infos
  (k_Cr_Y1_Cb_Y0_REP / k_Y1_Cr_Y0_Cb_REP via Vulkan format 37), one benign
  Type3 overflow, occasional `PM4_DRAW_INDX_2 Failed in backend` preceded by
  `Resolve region is empty` (only with clear_memory_page_state=true).
- New env-gated `TOOHUMAN_TEX_LOG`: fetch constants in the broken scene are
  valid (type=2, mostly format=2/k_8, bases ~0x1c9xxxxx/0x1cbxxxxx, plausible
  sizes) — these look like EDRAM resolve surfaces, not DXT model textures, so
  the shader appears to sample render targets rather than the model's maps.
- Cvar sweep with in-game captures: `gpu_allow_invalid_fetch_constants=true`,
  `clear_memory_page_state=true/false`, `readback_resolve=fast/full`,
  `vulkan_readback_resolve=true`, `occlusion_query_enable=true` — none fixed
  the black/white model; readback modes made the title screen black.
- Stopping the repeated vtable HLE after boot (`TOOHUMAN_VTABLE_LIMIT=600`)
  did not restore textures (no faults, scene still flat). `TOOHUMAN_NO_VTABLE`
  prevents boot (stalls), so the HLE remains required.
- Searched guest memory for the real vtable (many code pointers, or +1460 ==
  event switch 0x826065E0): no better candidate found. The current
  V=0x822C3AAC (+1460=0x827577D0) may still be wrong, and guest code may be
  calling arbitrary methods through it during rendering — leading suspect.

New opt-in diagnostics (off by default): `TOOHUMAN_FRAME_LOG` (per-swap
microseconds), `TOOHUMAN_FILE_LOG`, `TOOHUMAN_TEX_LOG`, `TOOHUMAN_VT_SCAN`,
`TOOHUMAN_VT_FIND`, `TOOHUMAN_VTABLE_LIMIT`. Full SDK diff exported (1158
lines). Frame timing measured: first ~30 s of boot/loading runs at 30–40 ms
per swap, then steady gameplay at ~16.8 ms (~60 fps) with occasional 33 ms
frames.

Next: identify the correct device vtable / driver initialization path so the
game binds DXT model textures, rather than the k_8 resolve surfaces.

## Session 28 — 2026-12-01 (startup crash caused by leaked shm mappings)

After many repeated runs the game began crashing deterministically at startup
with `SIGBUS` in `rex::memory::Memory::Initialize()`. Cause: the SDK creates a
4.6 GB `/dev/shm/xenia_memory_*` mapping per run and never unlinks it — 125
stale objects had consumed 25 GB of `/dev/shm`, leaving too little for the next
mapping. Removing them immediately restored normal boot (~60 fps gameplay,
zero faults). **Fix**: `run_game.sh` (both checkouts) now kills stale game
instances and deletes `/dev/shm/xenia_memory_*` before every launch. This also
addresses the user's observation about multiple game windows: all my direct
launch scripts bypassed that cleanup; from now on use `run_game.sh` or `pkill
-x toohuman` first.

User also pointed to rexglue-sdk issue #551: another recomp reported that
adding 0x823E3CD8–0x823E3F30 jump-table entries to `toohuman_manifest.toml`
fixed Exit:22 softlocks, and that UI stat recalculation crashes are a known
title-specific issue. I tried those manifest entries (plus log-derived
unregistered addresses) with this SDK: codegen succeeded, but the resulting
binary stalled before VdSwap (and extra addresses caused CP packet overflow).
Reverted the manifest to its committed state and regenerated; generated-code
patches were re-applied three times during these cycles. Current manifest is
back to the known-good version; SDK patch and generated patches remain exported.

**Session-28 addendum (SDK issue research)**:
- rexglue-sdk issue #341's `clear_memory_page_state` fix is already present in
  this SDK (`SharedMemory::SetSystemPageBlocksValidWithGpuDataWritten()` is a
  straight copy of the GPU-written flags), so there is nothing to patch there.
- TTT2 issue #447 showed `readback_resolve=full` fixes character materials;
  with it the Too Human XAM menu renders fully (Start Campaign, Create
  Character, "No Character Selected"), but boot is much slower and A presses
  did not reach character creation within ~75 s. `fast`/`none` and
  `vulkan_readback_resolve=true` produced black frames.
- With `--gpu_allow_invalid_fetch_constants=true
  --clear_memory_page_state=false --occlusion_query_enable=true` the full menu
  also renders (captured `/tmp/kilo/tex_combo3.png`). Selecting **Create
  Character** leads to a long loading transition (black → white screen) that
  did not complete within 45 s; the game remains at ~60 fps VdSwap with zero
  faults. This suggests the flat mannequin is the unconfigured-character
  preview, and the remaining blocker is character creation / save setup —
  consistent with issue #551's report of title-specific UI/save failures.
- No permanent runtime flag changes were made from these experiments.

**Keystroke injection experiment**: added a virtual-controller mirror into
`XamInputGetKeystrokeEx_entry` (XInput VK codes, down/up events) because the
title polls keystrokes 60x/s. A default run with it enabled hit a 51k-line
fault loop (`write of guest 0x820958D8`, `last_indirect=0x82985F08`), so the
feature is now opt-in via `TOOHUMAN_KEYSTROKE` and OFF by default. Default
`./run_game.sh` remains stable (zero faults, sustained VdSwap).

## Session 29 — 2026-12-01 (outside-the-box: generated-code adapter + UE3 saves)

User noted Too Human is an older Unreal Engine 3 title. New work:
- **Generated-code adapter**: replaced the event switch's guest read
  `lwz r11,0(r31)` with the constant V=0x822C3AAC directly in
  `toohuman_recomp.175.cpp` (`sub_826065E0`), so the runtime no longer races
  with guest code over `[dev+0]` for that read. The runtime guest-memory write
  was kept because other guest paths still read `[dev+0]` — adapter-only runs
  stalled before Start Campaign. Both changes are in the exported patch.
- **Texture telemetry fixed**: earlier TEXFETCH logging was capped at the
  first 300 calls (boot/title) and misleading. With sparse later sampling,
  gameplay does bind textures: per-draw counts reach pt=12/ps=6, and fetch
  constants include DXT1 (format 18) and DXT4_5 (format 20) with bases
  ~0x16xxxxxx/0x18xxxxxx. So model textures ARE fetched; the flat appearance
  is likely wrong texture *data* or shader/lighting state, not missing binds.
- **UE3 save layout**: confirmed from docs that UE3/Xenia saves live under
  `<content_root>/<XUID>/<title_id>/...` with a profile tree under
  `FFFE07D1`. Created directories for SDK's default XUID
  `B13EBABEBABEBABE`, title `4D5307DE`, in `port/userdata`. Character creation
  still returns to the menu with "No Character Selected"; A/X/Y/Start/LB/RB
  and long holds on "Create Character" had no effect. Input works (D-pad
  navigation changes the highlight), so the menu item appears disabled by
  engine/save state — consistent with the title-specific UI issue in #551.
- Boot remains timing-sensitive: roughly 1 in 2–3 launches reaches sustained
  VdSwap; added `run_game_reliable.sh` (both checkouts) which retries up to 5
  times until VdSwap appears in the newest log. Repeated A pulses in the
  runner were tried and reverted because they made stalls more frequent.
- **Texture data check**: added a raw 8-byte sample to TEXFETCH (via a public
  `SharedMemory::debug_memory()` accessor). Gameplay DXT textures contain
  plausible block data (e.g. `bdf7b5b7a22a75ff`, `a8dfa7ff68a05898`), not
  zeros — so the flat model is not missing or empty texture data.
- Extended the file-driven virtual controller with optional left/right trigger
  values (`buttons lx ly rx ry lt rt`; old 5-value files still work).
  Trigger presses did not advance "Create Character".
- Re-enabled keystroke injection once to test the XAM UI path: three attempts
  all stalled before VdSwap (0/3), confirming it breaks boot. Reverted to
  opt-in `TOOHUMAN_KEYSTROKE` (off). `run_game_reliable.sh` reached rendering
  on attempt 2 afterwards, zero faults.
- Tried registering the recurring fault's indirect target `0x82985F08` in the
  manifest and regenerating: 0/3 runs reached VdSwap, so it was reverted and
  the generated patches were re-applied. The fault remains a known
  nondeterministic issue.

next step: the remaining fault pattern is a guest write to XEX data
(`0x8228F60C` / `0x820958D8`, guest_lr `0x82A3CB50`) after an unregistered
indirect call — likely wrong guest state rather than a missing function.

**Session 30 — store adapter attempt (reverted)**: patched generated
`toohuman_pch.h` so `REX_STORE_U32` skipped destinations in the XEX range
(`0x82000000–0x83800000`) to suppress the recurring fault loop. It removed the
faults but broke boot completely (0/5 retry attempts reached VdSwap) — some
guest stores into that range are legitimate (function-table/IAT patching).
Reverted the macro and rebuilt; the retry launcher booted on attempt 1.

**Fail-to-start mitigation**: comparing failed/successful logs showed failed
runs stop after ~8–130 ring submissions with driver workers spinning in 30 ms
`KeWaitForSingleObject` timeouts and XAM notifications empty; successful runs
keep the CP ring pump alive. Retrying the event switch until the write pointer
passes 8 did not change the outcome (2/5 stalls), so the cause is deeper guest
state rather than dispatch timing. Hardened `run_game_reliable.sh` instead:
8 attempts by default, and success now requires at least 5 two-second VdSwap
reports (~10 s of sustained rendering), so a brief false start is not accepted.
Each attempt is now only 20 s (successful boots present within the first
second), so stalls are detected and retried quickly. Auto A-pulse was tested
directly (3/5 boots) — no better than the timed file press. An SDK readiness
signal (`TOOHUMAN_READY_FILE`, written after 20 input polls) now lets the
runner press A only when the title is actually polling input; boot success
rate was unchanged (2/5), so the stall is not input timing. A-only keystroke
injection was also tried and reverted (2/5 boots, with faults). A burst of three A
presses after readiness improved boots to 4/5 and 3/5 in two samples, but two
runs fault-looped; the retry launcher now also rejects any run with
FAULT-MARK15 lines. Checked the other
guest `lwz r11,0(r31)` in the ISR — it reads the spinlock at `[sec+0]` where
`sec=[dev+10900]`, not the vtable, so there is no second vtable read to patch.
PORT.md now recommends `run_game_reliable.sh` as the entry point.

**UE3 config experiment (reverted)**: set `Map=`/`LocalMap=` in
`extracted/Config/TH1Engine.ini` to a real gameplay map
(`w01_05_canal01_fountainroom_pers`) to skip the title/menu. It did not boot —
the guest spun in `RtlEnter/LeaveCriticalSection` with no VdSwap. Config was
restored from `/tmp/kilo/TH1Engine.ini.bak` and normal boot verified.
Validated: boot succeeded on attempt 1 with zero faults. A second experiment
(re-applying V after every ISR) gave 2/5 boots and was reverted; the original
single vtable write plus the generated-code adapter is the current state.

## Session 31 — 2026-12-01

- The previous retry script terminated its successful smoke test and started a fresh
  process for the real session. The launcher now monitors each attempt's own log and
  input marker, verifies sustained VdSwap activity, and keeps that PID running.
  Three consecutive cold launches of the final build passed on the first attempt.
  A controlled failure/success test verified two launches, PID retention, distinct
  logs, and cleanup. The SDK now uses Linux `memfd_create` for its shared guest
  memory arena. Live process inspection confirmed the anonymous descriptor.
- The old generated worker injection called `sub_82A051C0`, the audio worker's
  termination notification. Removing the call and restoring normal event handling
  let the guest submit audio continuously. SDL now reads the endpoint's preferred
  channel count before opening the stream, which kept the Arctis stereo endpoint
  at two channels. Frame diagnostics now interpret the guest's big-endian samples.
- The Microsoft logo uses WMA Pro 5.1 and produces severe distortion in the guest.
  A host decoder played the original track cleanly. Replacing the movie with an
  ASF remux stalled during startup, so the original movie and all disc data are
  intact. The launcher enables a scoped mute while that specific movie is open.
  An isolated stereo capture was silent during the logo, with normal menu audio
  after the file closed.
- ReXGlue's keyboard/mouse driver supplies the bindings in `PORT.md`. SDL/X11
  testing confirmed Enter, arrows, WASD, mouse movement, and both mouse triggers
  in guest input logs. The host keyboard dialog accepted a name on a separate test
  profile.
- Submitting the name hung on a black frame. XMA was retrying an invalid input
  read offset of `0x03666666` inside one worker call. The SDK now drops the bad
  input and reports a decode error. The next test logged three invalid offsets,
  then rendered the 3D class-selection room. Several character materials rendered
  bright green in that capture. Frame presentation stopped at the class room and
  subsequent input did not advance it. No campaign gameplay or save creation was
  verified.
- With the rendering flags listed in `PORT.md`, the class room stayed responsive
  and accepted keyboard input to browse from Champion to Commando. Confirming
  the class stopped presentation again. The launcher also recovered from the
  first timed-out startup in this test and retained the successful retry.
- The native executable and SDK were rebuilt and the complete patch was checked
  against the pinned SDK revision `bd833a2a`. The working launchers and port
  documentation are present in both local checkouts.

## Session 32 — 2026-12-01

- The Microsoft startup logo now plays its original soundtrack. On first
  launch, FFmpeg or GStreamer decodes the track from the disc WMV to 48 kHz
  5.1 float PCM. The launcher caches it by the WMV's SHA-256 and publishes it
  only after decode succeeds. The runtime feeds those samples into the existing
  SDL mix for that movie. Closing the movie returns to the guest audio path.
- A raw guest mixer trace showed the screech on the front pair before SDL
  conversion. Changing the guest speaker configuration to stereo left the
  distortion in place. An ASF remux with WMA2 decoded clean audio but stalled
  the guest video, including when tested with normal directory entries and an
  explicit EOF status. The launcher keeps the original movie.
- An isolated stereo recording of an actual game launch matched the expected
  downmix at 0.999998 normalized correlation over six seconds. The full
  soundtrack played in 8.83 seconds, and an X11 capture and the same recording
  confirmed the main menu and its audio after leaving the logo. The guest
  still renders the logo movie slowly, so the restored soundtrack can finish
  before the picture.

## Session 33 — 2026-12-01 (isolated boot harness; fast stall detection)

User asked for the game to boot reliably to the start screen, on a virtual
display, with no sound going to the headset.

- Added `run_game_virtual.sh` (both checkouts). It starts/reuses Xvfb on
  `TOOHUMAN_VDISPLAY` (default `:99`, 1920x1080x24), sets `DISPLAY` and
  `SDL_VIDEO_DRIVER=x11` for the game, then calls `run_game_reliable.sh`.
  The desktop display is never touched.
- Audio is isolated **per process**, not system-wide: the wrapper exports
  `SDL_AUDIODRIVER=alsa` and `SDL_AUDIO_ALSA_DEFAULT_PLAYBACK_DEVICE=null`, so
  only the game's SDL stream goes to ALSA's null PCM. The PipeWire default sink
  (the Arctis headset, id 128) was verified unchanged before, during and after
  runs. An earlier attempt that switched the system default to a null sink was
  rejected and reverted: it redirected unrelated applications' audio too.
- **`SDL_AUDIODRIVER=dummy` prevents boot**: eight consecutive attempts stalled
  before VdSwap. The guest audio worker needs a timed SDL device to drive its
  callbacks. ALSA `null` and a real PipeWire null sink both boot normally.
- Cold-boot first-attempt reliability is still ~60–70%: stalls are a PM4 ring
  decode race, not a setup problem. Log comparison across six runs gave a clean
  signature: healthy boots emit exactly 1 benign `INDIRECT RINGBUFFER: Failed
  to execute packet` and 0 `ExecutePacketType0 overflow`; stalled boots emit
  10 and 8 respectively, then the CP pump stops after ~130–190 submissions and
  the guest spins in `KeSetEvent`/`KeWaitForMultipleObjects`.
- `tools/launch.py` now watches that signature during boot only (limit 3
  indirect failures or 2 type-0 overflows) and restarts the attempt
  immediately instead of waiting out the 30 s boot timeout. Verified: a stalled
  attempt was abandoned in seconds and the next attempt booted and was kept.
  The check is disabled after boot verification so in-game PM4 errors cannot
  terminate a healthy session.
- Booted runs on `:99` capture correctly: the Silicon Knights green-energy
  intro renders, then the 3D class-selection room (armored character on a tiled
  platform). `xdotool` key events are not accepted on the headless display (no
  window manager / XTest path), so input testing used the SDK's file-driven
  virtual controller. A presses reached `XamInputGetState`, but the class room
  transitions to a black frame and does not advance — consistent with the
  class-confirm / save-setup stall already recorded in sessions 29–31.
- No SDK or runtime patch changed this session. The shipped patch still
  corresponds to the pinned SDK revision `bd833a2a`.

## Session 34 — 2026-12-02 (boot race fixed at the SDK level)

Chased the remaining ~30–40% first-attempt boot stall.

- Instrumented `ExecutePacketType3_INDIRECT_BUFFER` to keep a 16-entry history
  of indirect buffers and dump it on a PM4 parse failure. In stalled boots the
  buffers at `0x1f480160`, `0x1f470ae0`, etc. contained float/vertex data
  (`3f800000 439fc000 bf000000`) instead of the expected PM4 sequences
  (`00000a31 01000000 ...`). The first ten submissions were identical between
  stalled and healthy boots; divergence appeared only after the guest's third
  `VdInitializeRingBuffer` (session 33 already noted the stall clusters there).
- Ruled out a Type-3 length bug: added a diagnostic to `ExecutePacketType3_INTERRUPT`;
  `count` was always 1, so the handler was not leaving unconsumed words.
- **Fix**: serialize CP ring state changes onto the command processor thread.
  `GraphicsSystem::InitializeRingBuffer` and `EnableReadPointerWriteBack` now
  use `CommandProcessor::CallInThread`, and the `CP_RB_WPTR` MMIO path queues
  `UpdateWritePointer` the same way. The guest can no longer mutate the CP's
  read pointer / buffer base while the worker is decoding a batch, and ring
  submissions stay in program order with reinitialization.
- **Result**: 0 stalls in 40 consecutive cold boots (two batches of 20), versus
  3/30 with only ring-init serialization and ~30–40% before any fix. Booted
  sessions keep presenting (98k+ write-pointer updates in a long run) and
  render correctly on `:99`: intro at ~28 fps, class-selection room at ~10 fps.
- Patched SDK source re-exported to `patches/rexglue-runtime-patches.patch`
  (both checkouts). Installed libraries rebuilt and verified; no game-side
  binary change was needed.

## Session 35 — 2026-12-02 (game state, input, frame-rate profile)

- Rechecked the "class-selection room" with the documented rendering flags
  (`--clear_memory_page_state=false --gpu_allow_invalid_fetch_constants=true
  --occlusion_query_enable=true`). It is actually the in-game scene: boot plays
  the logos, then the Nietzsche loading quote, then the armored character on a
  tiled floor in a black void — pixel-identical to `xlib_gameplay2.png` from
  session 26, which was confirmed as campaign gameplay.
- File-driven virtual controller input reaches the guest with the new boot fix:
  `VIRTINPUT` lines show the button/axis values, and left-stick right rotates
  the character (captures `test_lstick_right.png` etc.). A/A+B/Start/LB/RB/X/Y
  pulses do not change the visible scene or stop presentation; with the boot
  race fixed, A presses no longer fault-loop. Presentation stays alive (>59k
  write-pointer updates, zero faults in idle runs).
- **Frame-rate finding**: `TOOHUMAN_FRAME_LOG` shows a reproducible ramp.
  Boot/intro/menu present at 60 fps (63 swaps / 2 s), then over roughly 10–20 s
  the frame time climbs from ~33 ms to ~98 ms and plateaus at ~10 fps
  (21 swaps / 2 s). RSS plateaus at ~1.14 GB (no leak), GPU is at 44 °C / 38 %
  with no throttling, and per-thread CPU shows the game loop, one guest thread
  and the SDL audio thread at ~100% each on a 16-core machine.
- Ruled out: queued `UpdateWritePointer` (same ramp with and without it),
  `--mnk_mode`, `--vulkan_allow_present_mode_immediate=true`, active vs idle
  controller input, and SDL audio backend choice (`SDL_AUDIODRIVER=disk` and
  `dummy` both prevent boot; ALSA `null` is the only working process-scoped
  option). The frame-time plateaus are exact vsync multiples (2 and 6), but
  changing present mode does not help, so the bottleneck is guest/render work,
  not swapchain pacing.
- Next: identify what guest work starts ~30 s in (likely game logic/texture
  binds in this scene) and why it triples frame time; rendering correctness
  (black void / flat mannequin) remains the larger unresolved issue from
  session 27.

## Session 36 — 2026-12-02 (frame-rate ramp: audio pacing helps)

- Verified gameplay binds valid DXT1 textures with plausible block data
  (`TOOHUMAN_TEX_LOG` shows format 18, bases ~0x11ea…/0x1d03…); the flat
  mannequin is still a shader/lighting issue, not missing texture binds.
  File telemetry shows the expected gameplay archives plus
  `w04_scene00_pers_tex.zzz.gz` and `Argon_720p5994_DD.wmv` opening.
- Profiled the 60→10 fps ramp. RSS plateaus (~1.14 GB, no leak), GPU is idle
  (44 °C / 38 %), CPU has 16 cores, but three threads saturate: game loop, one
  guest thread, and the SDL audio thread. The drop correlates within ~3 s with
  a wave of `ExTerminateThread` calls and a 50× spike in
  `KfAcquireSpinLock`/`KfReleaseSpinLock` (9→453 per 10 s), while
  `RtlEnter/LeaveCriticalSection` halves. Looks like UE3 worker-thread
  teardown after level load, not a swapchain or allocation problem.
- **Improvement**: ALSA's `null` PCM has no hardware timing, so SDL's audio
  callback was spinning at 100% CPU and the guest submitted audio far faster
  than real time. `SDLAudioDriver::SDLCallback` now sleeps ~5.33 ms per
  256-sample chunk when `SDL_AUDIO_ALSA_DEFAULT_PLAYBACK_DEVICE=null`. Audio
  thread CPU dropped from ~100% to ~1%, and the frame-rate plateau is delayed
  from ~30 s to ~70 s (30 fps sustained for the first ~1500 frames instead of
  ~600). The later ramp still exists, so guest-side work remains the limit.
- SDK patch regenerated and verified; the change is scoped to the null-audio
  path used by `run_game_virtual.sh`, so headset/default sinks are unaffected.

## Session 37 — 2026-12-02 (frame-rate ramp: eliminated causes)

Follow-up after the audio-pacing improvement. All tests used the virtual
display with the file-driven controller, default rendering flags unless noted,
and a fresh cold boot per trial.

- `--vsync=false`: frames stay at ~33 ms through frame ~2100 instead of ~1800,
  but the session still reaches the same ~98 ms plateau (10 fps). The plateau
  is therefore not a vsync/swapchain pacing artifact.
- Keeping the Xvfb window focused every 2 s (`xdotool windowfocus`) did not
  prevent the ramp — not focus/idle detection.
- Temporarily removing `scene00_hologram_wmv.wmv` and
  `Argon_720p5994_DD.wmv` from `extracted/Video` did not change the ramp;
  both files were restored afterwards. Not cutscene playback.
- `--clear_memory_page_state=false` did not change the ramp (retested with
  audio pacing in place). Not the per-frame page-state refresh.
- Continuous gentle left-stick movement for 90 s (zero faults) did not change
  the ramp. Not an idle/autopause state.
- Audio pacing remains useful: the SDL audio thread drops from ~100% to ~1%
  CPU and the 30 fps region lasts ~70 s instead of ~30 s, but a guest-side
  state change around that point still triples frame time. RSS stays flat at
  ~1.14 GB, GPU remains at 44 °C / 38 %, and no CPU throttling is present.
- Remaining hypothesis: UE3 worker-thread teardown (12 `ExTerminateThread`
  calls, 50× spinlock spike) around the transition leaves the render path with
  too few workers. Resolving it needs guest-side identification of those
  threads rather than more SDK flag sweeps.

## Session 38 — 2026-12-02 (identified the guest spin loop)

- Added an env-gated spinlock diagnostic (`TOOHUMAN_SPIN_DIAG`, since reverted)
  logging lock address and guest LR for `KfAcquireSpinLock`. The late-game hot
  loop is `lock=0x400FB484` (`dev+11012`, the D3D device's ring lock) with
  `lr=0x82746778`. Generated code maps that LR to `sub_82746738`, the driver's
  ring-submit routine: it acquires `[dev+11012]`, checks `[dev+11008]`, writes
  a command plus `sub_827460E0` (write-pointer update), then releases. The
  caller (`sub_82764278`) invokes it in a tight loop, so the late-game state is
  a rapid submit/ring-space wait, not an SDK lock bug — the SDK spinlock
  already yields on contention.
- The diagnostic was removed and the SDK rebuilt; installed libraries match
  the audio-pacing build. No patch change from this session.

## Session 39 — 2026-12-02 (menu state and keystroke path)

- Captured the full title/menu flow on `:99` with a file-driven controller:
  the "Press START" screen and the main menu both render completely (TOO HUMAN
  logo, menu items, textured background, portrait). Start opens the menu;
  D-pad moves the highlight; "No Character Selected" remains, and Start
  Campaign / Create Character do not transition on A/X/Y/Start with gamepad
  input alone — matching the disabled-item finding in session 29.
- **Keystroke injection is no longer fatal**: previously enabling
  `TOOHUMAN_KEYSTROKE=1` stalled boot 3/3 times. With the ring-state boot fix
  in place, 8/8 cold boots succeeded with it enabled, zero faults. This
  re-opens the XAM keystroke/name-entry path that was unusable before. A
  keystroke is forwarded for the A button; D-pad continues through
  `XamInputGetState`. Selecting Create Character with the A keystroke still
  left the menu in this test, so the remaining blocker is save/profile state
  or a non-A confirm in that flow.
- Full menu capture: `/tmp/kilo/after_start.png`; title screen:
  `/tmp/kilo/keystroke_create.png`.

- Follow-up: typing a name with `xdotool type --window` after selecting Create
  Character produced no visible change and left the menu selection on Start
  Campaign; no save files appeared under `port/userdata`. XAM text input is not
  reachable through XSendEvent on the headless display, so name entry remains
  blocked there.

## Session 40 — 2026-12-02 (character creation and save validation)

- With the normal keyboard driver and XTest events aimed at the focused
  Xvfb window, **Start Campaign** on an empty profile led to save-device
  selection and then Manage Characters. The name dialog accepted normal
  keyboard input. The detailed class chooser opened after the wide class
  preview, and the right arrow moved from Champion to Commando.
- The GPU workaround now uses the registered interrupt context as its
  device pointer. At a class-room transition the old `VdGlobalDevice`
  lookup returned `0x3F19999A`, which the workaround treated as writable
  guest memory. The command processor now protects its callback queue
  across producer threads and clears the previous write index when
  reinitializing a ring.
- The save path passed the encrypted allocation address directly to
  `NtFreeEncryptedMemory`. The SDK used the first word of the allocation as
  a page index. It now releases the actual allocation in the encrypted heap.
  The test build freed the title's save buffers at `0x8C000000` and above.
- The title uses `0x827709A0` as an indirect buffer-copy callback when
  writing and checking the 20-byte save hashes. Adding this entry to the
  manifest restored save validation. A native build created `TH1_SaveGame0`
  and `TH1_UserProfile` on a clean profile. A cold restart read the save and
  listed the named character on the main menu.
- Confirming a class starts loading the campaign. Registering indirect
  calls from the streaming and scene paths restored the opening cinematic
  from the ship through the entrance to the mural chamber.
- The saved Commando loaded from the main menu on subsequent cold starts.
  A 730-second isolated run reached the mural chamber and continued
  presenting frames. Keyboard events reached the guest, but movement and
  pausing were still unverified at the last camera shot.
- The runtime trace exposed four unresolved virtual calls during the chamber
  load. With those registered, a fresh boot from the same character save
  played through the entrance sequence and handed over control. Forward,
  left, and right movement, pause, and resume all responded to keyboard input.
  The HUD appeared and the first in-game autosave changed the save payload.
- A cold restart of that profile showed Continue Campaign. Selecting it
  loaded directly into the first chamber with the HUD and movement available.
  A second restart reproduced this with no extra launcher flags.
- The rebuilt executable passed three cold boot checks on the first attempt
  with the SDK's default rendering settings. The launcher uses the two
  rendering overrides tested through the first chamber by default.
- The release build stages its patched SDK runtime and Xenos plugin
  alongside the executable. The launcher prints the loaded paths and
  fingerprints so development runs can verify which runtime was used.

## Session 41 — 2026-12-02 (Vulkan presentation during the opening cinematic)

- On the stock build, the 1280×720 Xvfb run settled at about 10 guest swaps
  per second. Debugger samples found the command processor waiting for
  `VulkanDevice::AcquireQueue` while the presenter was inside NVIDIA's XCB
  image upload. In the same run, changing only the host window to 640×360
  raised the rate to 39 swaps per second. Restoring 1280×720 brought it
  back to about 10. Waking the command processor explicitly on queue
  insertion left the slowdown in place, so that experiment was reverted.
- When the graphics family has a second Vulkan queue, the presenter now uses
  it for `vkQueuePresentKHR`. Guest rendering and composition submit on the
  first queue. Presentation semaphores are tied to swapchain images, and
  retirement waits for the present queue after draining rendering. The
  semaphore change backports the
  [SDK fix for swapchain semaphore ownership](https://github.com/rexglue/rexglue-sdk/commit/18e4581).
- With the same guest vblank setting and 1280×720 window, the 30–90 second
  window improved from 9.82 to 58.78 swaps per second. Median swap interval
  dropped from 98.00 to 16.99 ms and the 95th percentile from 129.91 to
  20.99 ms. The new build played the opening through the first chamber and
  accepted pause. The virtual launcher now keeps the default guest vblank
  timing. An unpaced run stalled on the title screen after exceeding 140
  swaps per second.
- The staged release reloaded the first autosave and moved after four
  swapchain recreations. Khronos validation was enabled and reported no
  semaphore reuse or swapchain retirement violations in that run.
- With the native logo soundtrack replacement disabled, five live
  blocks at the logo voice's mixer input matched the independently
  decoded disc soundtrack above 0.99999 normalized correlation. The
  voice has six channels and selects the float32 mixer path at
  `0x82A1C2B8`. An isolated recording through ALSA's file plugin, with
  the replacement disabled, matched the disc's stereo downmix over
  the full 8.83-second track at 0.991 left and 0.989 right. The guest
  soundtrack is now the launcher default. The cause of the old
  distortion was not established. A separate XMA decode warning
  persists near the outdoor landing.

## Session 42 — 2026-12-02 (landing audio and control handoff)

- The landing XMA trace reached packet 61 of a 64-packet input block. This
  packet carries a continuation with a skip count of two. The SDK looked at
  the next physical packet, which contained padding, and interpreted its
  zero-length frame as audio. The packet lookup now follows the stream's
  skip count across continuation packets. The captured block and a synthetic
  interleaved stream both reproduced the bad offset before the change and
  returned the expected offsets afterward.
- The opening played through the ship, outdoor landing, and snowy entrance
  with no XMA warning on that route. Movement is already active while the
  camera frames Baldur from inside the doorway. Walking across the threshold
  switched the camera, displayed the HUD, and updated the autosave. The
  staged release repeated that unskipped route and changed the save payload.
- Restoring the chamber autosave with the launcher defaults displayed the
  textured mural and HUD. A separate run with the SDK's frame-end memory-page
  update enabled hit a guest read fault while loading and reported another
  zero-length XMA frame. That run did not reach the same camera, so it
  cannot establish the page update's effect on rendered materials.
- Per-call kernel diagnostics and ring write-pointer messages now require
  `--log_noisy=true`. In two 55-second runs at the first chamber, the
  default log fell from 53,669,256 to 1,168,317 bytes. Boot, faults, and guest
  swap rate remain visible in the default log. The staged release cold-booted
  on the first attempt, restored the chamber autosave, and emitted both
  detailed traces on a separate verbose boot.
- At 1280×720 on Xvfb, sampling the actual window pixels during 12 seconds
  of movement from the same chamber autosave showed 9.8 distinct updates per
  second on the shared-queue baseline and 27.2 on the staged release. The
  95th percentile between observed changes fell from 141.7 to 61.7 ms.
  Disabling immediate present produced 29.9 updates per second and a 48.9
  ms 95th percentile in a single run. The default present mode is unchanged.
  These are Xvfb measurements. The guest swap counter can report more
  updates than become visible in the window.
- A fresh profile on the staged release showed textured armor and correctly
  shaped button prompts in the wide class lineup and all five class previews.
  This matches the materials and prompts in a
  [class lineup screenshot from the Xbox 360 version](https://gamefabrique.com/storage/screenshots/xbox360/too-human-01.png).
  The same previews also worked on the older shared-queue runtime with the
  launcher's current graphics defaults and guest vblank timing. Changing guest
  vblank, frame-end memory-page updates, and invalid fetch handling one at
  a time on that runtime left the sampled previews textured. The trigger
  for the earlier color corruption remains unknown.

## Session 43 — 2026-12-03 (opening cinematic virtual-dispatch crash)

- **Symptom**: the 0.10.1 build faulted during the opening cinematic before the
  title screen. `logs/launch-hw3kn1x7/toohuman.log` first reported
  `[port-discovery] unregistered function call: 0x8256F1A0` at 21:04:40,
  then `0x82A3D778` at 21:05:46. From 21:06:30 the same run repeated
  `Unhandled guest access violation: write of guest 0x82400045` 3,991 times
  on one thread. The guest was executing a virtual call whose target had no
  recompiled body; the trap returned with stale `r3`, and the caller used that
  as a pointer.
- **Root cause**: three intro-time virtual dispatch targets were absent from
  the manifest and from the generated dispatch table. Codegen's vtable scan
  did not seed them, so the runtime could not enter recompiled code at those
  exact addresses.
- **Fix**: register the three entry points with exact boundaries in
  `port/toohuman_manifest.toml`. The first two are four-instruction vtable
  thunks: `0x8256F1A0` loads slot `+84` (`lwz r12,0(r3); lwz r11,84(r12);
  mtctr r11; bctr`), and `0x82A3D778` loads slot `+144` with the same shape.
  Both are 16 bytes, so their ends are `0x8256F1B0` and `0x82A3D788`. The
  third, reached after the first two were registered, is an 8-byte method at
  `0x82DA65F0`: `li r3,1; blr`, ending at `0x82DA65F8`.
- **How the boundary was confirmed**: the guest image maps at host address
  `0x100000000 + guest_address`. Loading the XEX under gdb and breaking at
  `rex::codegen::BinaryView::fromModule` allowed reading the raw instructions
  at `0x182DA65F0`: `38 60 00 01` / `4e 80 00 20`, followed immediately by
  the known function prologue at `0x82DA65F8` (`7d 88 02 a6`). This avoids
  guessing an inferred end that could swallow the adjacent function.
- **Evidence**: regenerating wrote 6 files in 130.6 s and kept the partition
  count at 236, so no CMake reconfigure was needed. The rebuild linked, and
  four Xvfb runs (90 s, 180 s, 300 s, and 400 s; logs `launch-mphdl_ln`,
  `launch-ug1h0t6n`, `launch-p0wcqg88`, and `launch-xsv7a_xk`) each reported
  0 guest faults and 0 `port-discovery` lines. The 400 s run played the
  Silicon Knights logo, hooded figure, outdoor red-tree scene, frozen giant
  in space, Hel close-up, Valkyries bar, and the bar confrontation with the
  gun to the head. The 300 s run previously ended while still in the bar; the
  400 s run continued past that point at a steady 50–60 guest swaps/s.
- **Prevention**: when the trap names a virtual-call target, dump the raw
  guest bytes before adding it. Small virtual methods and thunks can be 8 or
  16 bytes and sit immediately before a known function; an inferred boundary
  can absorb the neighbor. Record the exact `end` in the manifest.

## Session 44 — 2026-12-03 (main-menu virtual dispatch and gameplay entry)

- **Symptom**: after the intro fix, the main menu opened but stopped
  responding after one stick movement. The log showed two unregistered
  indirect calls while the menu was live: `0x828C30E8` at 22:59:06 and
  `0x82D589D0` at 22:59:12. Earlier menu-path runs had also reported
  `0x826A0178` and `0x823E69B0`. There were no guest faults, but the menu
  state machine was running against stale return values.
- **Root cause**: four more virtual dispatch targets reachable from the menu
  were absent from the manifest. They are small thunks and getters:
  `0x828C30E8` tail-calls vtable slot `+0x56C`; `0x82D589D0` is a one-
  instruction `blr`; `0x826A0178` loads `+0x11E0`, then tail-calls slot
  `+0x4C` with `r4=0`; `0x823E69B0` adjusts `this` by `+0x4C` and tail-calls
  `0x824E19A0`.
- **Fix**: registered all four with exact boundaries:
  `0x828C30E8–0x828C30F8` (16 bytes), `0x82D589D0–0x82D589D4` (4 bytes),
  `0x826A0178–0x826A0190` (24 bytes), and `0x823E69B0–0x823E69B8` (8 bytes).
  The 4-byte no-op needed an explicit end so codegen would not decode the
  following zero padding and would not absorb the next function.
- **Evidence**: regeneration wrote 9 files in 127 s, kept the partition count
  at 236, and the rebuild linked. A fresh-profile run (`launch-qlqzk9m7`,
  `/tmp/kilo/toohuman-userdata-fresh`) reported 0 guest faults and 0
  `port-discovery` lines. The menu accepted stick navigation, and the game
  advanced from the intro into the snowy entrance and the mural chamber.
  Forward movement with `ly=-0x6000` moved the character and the chamber
  rendered with HUD-era geometry at about 40 guest swaps/s.
- **Open item**: `Create Character` on the empty-profile Manage Characters
  screen still does not transition, and a fresh run produced no save files.
  Gameplay entry above used the intro path rather than a saved character.
  The save-device/Continue path therefore remains unverified with the current
  menu stubs.

## Session 45 — 2026-12-03 (statue-hall virtual thunks)

- **Symptom**: a fresh campaign run that reached the Hall of Heroes reported
  six unregistered indirect calls while the statue hall rendered:
  `0x823E6508` and `0x823E59C0` (same instant), then `0x823E15B8`,
  `0x823E4B60`, `0x00000000`, and `0x823E2808` ten seconds later
  (`launch-jbyimmci`). There were no guest faults and the renderer kept
  running, so these are dispatch targets reached from live scene/UI code
  rather than a corrupted call path.
- **Root cause**: five virtual thunks in the `0x823E****` cluster were absent
  from the manifest. Each is an 8-byte method that adjusts `this` and
  tail-calls a shared implementation:
  - `0x823E6508`: `addi r3,r3,0x78; b 0x8262BEA8`
  - `0x823E59C0`: `addi r3,r3,0x74; b 0x825D6EF8`
  - `0x823E15B8`: `addi r3,r3,0x7C; b 0x82628390`
  - `0x823E4B60`: `addi r3,r3,-0x14; b 0x825E4198`
  - `0x823E2808`: `addi r3,r3,0x74; b 0x82627C28`
  The sixth target, `0x00000000`, is a null slot in the guest vtable, not a
  recompilable function. The port-discovery trap treats it as a no-op; it did
  not recur once the five real thunks were registered.
- **How the boundaries were confirmed**: dumped raw guest bytes with the
  codegen binary under gdb (break on
  `rex::codegen::BinaryView::fromModule`, `finish`, then read
  `0x100000000 + guest_address`), and disassembled with capstone. Each method
  is exactly two instructions (8 bytes), and the next dword at `end` begins
  the next thunk, so no inferred boundary could absorb a neighbor.
- **Fix**: registered all five with explicit `end = start + 8`. Regeneration
  wrote 14 files in 126.8 s with 465 unchanged and kept the generated file
  count at 236; the rebuild linked.
- **Evidence**: the 40-minute run `launch-0a3hna2i` reached the Hall of Heroes,
  walked the statue floor, opened the pause/CONTROLS screen, and returned to
  the hall with 0 guest faults and 0 `port-discovery` lines. The session also
  confirmed the retail control mapping from the in-game CONTROLS screen:
  X skips cinematics (Battle Cry in combat), A jumps, B dodge-rolls, Y uses
  the Spider, RB fires a Ruiner, LB recenters the camera, RT/LT fire guns,
  and the right stick drives melee.
- **Open item**: the first ambush still has not triggered. The squad reached
  the guarded gate at the far end of the Hall of Heroes by way of the snowy
  left-side passage around the bier, and no spy/ambush script fired. The next
  run will enter the hall through its main door and follow the central axis,
  which is where the walkthrough places the first ambush trigger.

## Session 46 — 2026-12-03 (Hall of Heroes story helpers and spy-sequence thunk)

- **Symptom**: three distinct unregistered indirect calls appeared while
  playing the Hall of Heroes after the statue-hall thunks were registered.
  The level-start pair `0x824F6BB8`/`0x824F6C08` fired as the level began;
  `0x826E5350` fired in run `launch-ys_l_wah` (log line 146783, 16:15:38)
  while approaching the light-shaft corridor and its ghost soldiers; and
  `0x8256F180` fired in run `launch-xbd0_v6k` (17:18:30.496) at the
  bench-hall threshold, immediately before the spy/ambush sequence.
- **Level-start stubs**: `0x824F6BB8` and `0x824F6C08` are 16-byte virtual
  dispatch stubs that load a vtable slot and tail-call through it. Registered
  with `end = start + 0x10`.
- **Lookup helper**: `0x826E5350` is a 72-byte leaf
  (`0x826E5350–0x826E5398`) with no prologue. It returns `-1` by default and
  otherwise maps `r5` to `r5*3`, with `r5==4` returning `0xf` and `r5==5`
  returning `0xc`; `r4` must be one of `0`, `4`, `0x1e`, or `0x21`. The next
  function prologue begins at `0x826E5398`. Registered with that exact end.
- **Delegate thunk**: `0x8256F180` is a 16-byte virtual-call thunk
  (`lwz r12,0(r3); lwz r11,0x4c(r12); mtctr r11; bctr`) and belongs to a
  three-thunk family at `0x8256F180/0x190/0x1A0` (slots `0x4c/0x50/0x54`)
  followed by a 16-byte getter at `0x8256F1B0` and the next real function
  prologue at `0x8256F1C0`. Registered the called thunk with
  `end = 0x8256F190`; siblings are left unregistered until they fire.
  Boundary bytes were dumped with the codegen binary under gdb and decoded
  with capstone (PPC big-endian).
- **Fix**: regeneration wrote 6 files (133.0 s, 473 unchanged) for the
  lookup helper and 5 files (145.3 s, 474 unchanged) for the delegate thunk;
  the partition file count stayed at 236 and the `toohuman` rebuild linked.
  Verified the register table entries for all four new addresses.
- **Evidence**: the 5400 s run `launch-xbd0_v6k` replayed the campaign to the
  bench-hall threshold with 0 guest faults and 0 `port-discovery` lines after
  the `0x826E5350` registration. At the threshold the character stopped
  accepting movement input while the delegate callback fired, matching a
  scripted sequence waiting on the missing thunk. `0x8256F180` is compiled
  into the current build; in-game verification of the spy/ambush transition
  is the next run.
- **Control findings**: the pause ring contains ADV. COMBAT, EQUIPMENT,
  CONTROLS, STATS, SKILLS, and QUIT GAME (no MISSIONS tab; an earlier note
  misread ADV. COMBAT). D-pad up/down moves the selection; analog-stick
  values up to full deflection do not; `0x100` also opens the pause menu.
- **Open items**: the first ambush has still not been observed; the bench-hall
  sequence now has all known entry points registered and needs a replay to
  confirm it transitions into combat. The save-device/Continue path remains
  unverified, and a live keyboard/mouse session was left running for the user.

## Session 47 — 2026-12-03 (save-device selection and checkpoint reload)

- **Additional live-session dispatch targets**: the 27 indirect calls observed
  during the 17:40 live Hall of Heroes session were registered with exact
  boundaries. They cover the `0x824F6B28..0x824F6C38` thunk family, the
  `0x8256F190`/`0x8256F1A0` delegate siblings, and the remaining scene/menu
  helpers listed in the manifest. Code generation wrote 36 files with 443
  unchanged and 0 deleted; the rebuilt port loaded the checkpoint and played
  the hall with 0 guest faults and 0 `port-discovery` lines.
- **Symptom**: with the file-driven virtual pad, a copied profile and
  `TH1_SaveGame0` were present but the main menu showed no Continue Campaign.
  Start Campaign raised `PROCEED WITHOUT SAVING`, and Create Character showed
  `CANNOT SAVE`/`NoManageProfileIfNoDeviceSelectedOrNotLoggedIn`. No
  `XamShowDeviceSelectorUI`, `XamContentCreateEnumerator`, or
  `XamContentGetDeviceData` call occurred in those runs.
- **Control experiment**: a headless run using the real mnk keyboard (no
  `TOOHUMAN_INPUT_FILE`) showed Continue Campaign and Character: Test 1.
  The log then recorded `XamShowDeviceSelectorUI(user=0, type=00000001)` and
  `XamContentGetDeviceData(id=1, known=true)`. Pressing A loaded the Test 1
  checkpoint into the Hall of Heroes.
- **Root cause**: the virtual pad implementation in `XamInputGetState` returned
  the same successful state for user indexes 0-3. The title treated four
  controllers/profiles as present and suppressed its save-device selection
  flow. It was not a save-file, profile-XUID, or mnk-controller problem.
- **Fix**: the injected pad now answers only user 0; users 1-3 return
  `X_ERROR_DEVICE_NOT_CONNECTED`. With that change, the default virtual-pad
  launcher (mnk disabled by `launch.py`) produced the same Continue Campaign
  menu and loaded the checkpoint. `TOOHUMAN_KEEP_MNK=1` remains available only
  for tests that also need host keyboard/mouse events.
- **Evidence**: `launch-39vwfgqp` recorded the device selector at 19:39:20 and
  loaded the save at 19:39:21. The 6144-byte save payload and 328-byte header
  were rewritten at 19:30:10 during the checkpoint session. Screenshots:
  `/tmp/kilo/nomk_menu1.png` (Continue Campaign/Test 1) and
  `/tmp/kilo/vinput_spawn1.png` (Hall of Heroes after reload).
- **Operations note**: do not overwrite the mapped `librexruntime.so` in place
  while the game is running; replacing it with `cp` caused one test process to
  exit with SIGSEGV. Stop the process or install the new library with an
  atomic rename.
- **Open items**: replay from the hall checkpoint through the first ambush,
  verify autosave/Continue after a fresh campaign, then test
  `--resolution_scale=2` and implement the mnk camera/attack remap.

## Session 48 — 2026-12-03 (first ambush, synchronous pipeline freeze, async fix)

- **Control experiment (checkpoint → first ambush)**: restored the verified
  checkpoint backup, loaded Continue Campaign, and walked the Hall of Heroes
  into the first ambush arena. Movement is camera-relative and **forward is
  `ly=+0x6000`**; negative `ly` backs into the rear wall. A/D-pad and the
  virtual pad buttons all reached gameplay (A melee, right-stick attacks).
- **Symptom**: at the ambush the guest stopped presenting at 20:39:01. The
  render thread had just logged four new pipeline pairs
  (`VS 973ABD83B46CBE09` with `PS 41B3799149A9A761`, `AE53B3DBA1023CD9`,
  `6A7516B94EAEAE0C`, `B6FC43C0F09A0BDC`) and then entered
  `vkCreateGraphicsPipelines` synchronously. Kernel/GPU MMIO logging continued
  for another 60 s, but there were no more `VdSwap` packets, so the launcher's
  presentation watchdog killed the run (`Guest has stopped presenting frames`).
  No guest fault and no `port-discovery` unregistered call was logged.
- **Fix/experiment**: reran with `--async_shader_compilation=true` (appended
  after the launcher's default; command-line flags are last-wins). The same
  checkpoint and route then presented ~90-110 VdSwap packets per 2 s through
  the ambush, combat, the scripted spider grab, the fissure crossing, and
  several follow-up fights. Zero "Skipping Vulkan frame presentation" warnings.
  The screenshots include `/tmp/kilo/async_combat1.png`,
  `/tmp/kilo/async_cut2.png`, `/tmp/kilo/async_cut3.png`, and
  `/tmp/kilo/async_fight3.png`.
- **Decision**: `tools/launch.py` now passes `--async_shader_compilation=true`
  by default. It had been forced off only to avoid placeholder-frame
  presentation during the old black-screen investigation; the guest now issues
  real VdSwap packets and presents continuously, so that workaround is no
  longer needed. Explicit `--async_shader_compilation=false` after `--` still
  overrides it for cache-warming/debug runs.
- **Navigation notes for future runs**: the pause ring is radial; the D-pad
  (not the analog stick) changes selection. `QUIT GAME` opens a `SAVE & QUIT`
  prompt — cancel it when the checkpoint should not be overwritten, because
  loading a checkpoint rewrites the save immediately. The chase camera makes
  long stick holds overshoot; short (0.5-1.5 s) bursts with screenshots are
  more reliable. The first ambush arena's far exit is reached via the wide
  floor and the bright causeway, not the narrow left ledge.
- **Open items**: the exit walk from the ambush arena was still in progress
  when the session ended (the zone transition was not captured). Next: finish
  that traversal, verify the next checkpoint/autosave, then test
  `--resolution_scale=2` and implement the mnk camera/attack remap. The
  synchronous pipeline hang itself remains undiagnosed at the driver level; a
  gdb-parent run with SIGINT on the stuck render thread is the follow-up if
  async is ever reverted.

## Session 49 — 2026-12-03 (2× scaling, full mnk mapping, input record/replay)

- **Resolution scaling**: `--resolution_scale=2` works on the Xenos/Vulkan
  path. The log confirms `Vulkan draw-scale swap sizing: packet=1280x720,
  src_scaled=2560x1440, active=2560x1440` and the runtime emits the expected
  "experimental" warning. The 720p guest image is rendered at 2560x1440 and
  downsampled to the 1280x720 swapchain; the title screen, main menu, Hall of
  Heroes checkpoint, HUD, and combat all render correctly and visibly sharper.
  Measured `VdSwap` rates at 2×: 85-119/s in menu/intro scenes and 106-116/s
  during hall movement, i.e. no systematic regression versus 1×.
- **KB/M remap for all inputs**: the launcher now maps the pad to Too Human's
  actual layout: Space=A (jump), C=B (dodge/skip), X=battle cry, Y=spider,
  Q=LB, E=RB, U=LT (secondary fire), LMB=RT (primary fire), V=LS press,
  R/MMB=RS press (reload), WASD=LS, IJKL=RS, arrows=D-pad, Tab=Back,
  Return=Start. The runtime's `mnk_look_key` (default RMB) holds a partial LT
  (value 48, below secondary fire) while feed mouse motion into the right
  stick, so mouse free-look matches the title's hold-LT scheme; releasing RMB
  taps LT, which re-centers the camera. Without RMB, mouse motion is ignored
  by the attack stick. Verified in-game: WASD moved Baldur, RMB+right-stick
  and RMB+mouse rotated the camera, RMB release/LT tap recentered, LMB fired.
- **Input record/replay**: `TOOHUMAN_INPUT_RECORD=<path>` writes every polled
  pad state as seven hex fields per line; `TOOHUMAN_INPUT_REPLAY=<path>` feeds
  those lines back deterministically, separately for the virtual pad branch and
  the host mnk branch. Replay from a recording of the boot/skip/menu/checkpoint
  sequence reproduced the same checkpoint load and forward movement in a fresh
  process at 2× scale (screenshot `/tmp/kilo/replay_state2.png`).
- **Evidence**: recordings at `/tmp/kilo/th_record.txt` (14,540 polls, 48 A
  presses, 5 Start presses; seven fields per line) and the 2x screenshots
  `/tmp/kilo/scale2_state1.png`, `scale2_title1.png`, `scale2_menu1.png`,
  `scale2_spawn1.png`, `scale2_move1.png`, plus the mnk look tests
  `/tmp/kilo/look2.png` and `/tmp/kilo/mouse_look1.png`.
- **Patch maintenance**: `patches/rexglue-runtime-patches.patch` regenerated
  from the SDK working tree plus the untracked `port_diag.h` (31 files,
  2,282 lines, trailing whitespace stripped) and validated with
  `git apply --check --reverse` in the SDK checkout.
- **Open items**: campaign traversal from the red-tendril chamber still needs
  a full pass; the synchronous pipeline hang remains undiagnosed at the driver
  level (async compilation is the default workaround). Autosave after the
  first ambush is still unverified.

## Session 50 — 2026-12-04 (manual save, post-ambush resume, 2× campaign)

- **Manual SAVE GAME verified**: after clearing the first-ambush arena and
  walking into the statue hall, the pause-ring SAVE GAME wrote a fresh
  6144-byte `savegame.txt` plus the profile at 00:06:02, well past the
  original checkpoint. Save files:
  `/tmp/kilo/toohuman-userdata-test/B13EBABEBABEBABE/4D5307DE/00000001/TH1_SaveGame0/savegame.txt`
  (backed up to `/tmp/kilo/toohuman-userdata-arena-save` after the write).
- **Reload verified**: a fresh process at `--resolution_scale=2` showed
  Continue Campaign / Character: Test 1, passed the save-device selector,
  and resumed in the post-ambush statue hall facing the lit archway
  (`/tmp/kilo/reload_spawn1.png`, `/tmp/kilo/next_zone1.png`). This confirms
  manual saves are usable checkpoints, not just autosave.
- **2× campaign progress**: the reloaded save was carried through the statue
  hall, the fissure/causeway fight (spider mech plus gold elite), the
  wrecked-ship hall, and into a new red-tendril arena with a copper mech
  cinematic. Presentation stayed at ~96–115 guest `VdSwap` packets per 2 s,
  with zero `port-discovery` unregistered-call lines.
- **Controls confirmed on the live path**: LT tap recenters, hold LT + right
  stick free-looks, and the virtual pad D-pad navigates the pause ring.
  Manual save needs D-pad down twice from CONTROLS (CONTROLS → QUIT GAME →
  SAVE GAME) then A, and A again on the confirmation.
- **Remaining**: finish this arena's exit route, look for the next zone
  checkpoint, then continue toward the first boss. The synchronous pipeline
  hang and the exact zone-transition autosave remain open items.

## Session 51 — 2026-12-04 (runtime install trap, thunk verification)

- **Dispatch targets**: three `port-discovery` calls appeared during the
  copper-mech cinematic at the arena exit: `0x823ED140`, `0x824F6C38`, and
  `0x00000000` (a null vtable slot, already treated as a no-op). Dumped raw
  guest bytes with the codegen binary under gdb: `0x823ED140` is a 16-byte
  r3-adjustor thunk (tail branch at +0xC) and `0x824F6C38` is the next vtable
  thunk after the existing `0x824F6C28` entry (loads slot +0x494). Both were
  registered with exact ends `0x823ED150` and `0x824F6C48`; manifest now has
  95 functions, codegen wrote 7 files, and the port rebuilt.
- **Important build trap**: `port/out/sdk-linux-amd64` is the isolated SDK
  install the port links against (`CMAKE_PREFIX_PATH` and `rexglue_DIR`), and
  the `toohuman` POST_BUILD step copies `rex::runtime` from there beside the
  executable. Rebuilding the SDK only updates
  `rexglue-sdk/out/linux-amd64/Release`, so a rebuilt game silently ran the
  stale Dec 2 install-tree runtime and lost every patch (no
  `ShowDeviceSelectorUI`, no Continue Campaign, no save-diag/instrumentation).
  **Fix**: `tools/install_runtime.sh` atomically installs the patched runtime
  into both `port/out/sdk-linux-amd64/lib` and
  `port/out/build/linux-amd64-release`. Run it after every SDK rebuild and
  before rebuilding `toohuman`.
- **Verification**: with both copies at sha256 `e5b4cac3...`, the rebuilt
  binary booted into the intro, `GetSigninState user=0 -> 1` and
  `ShowDeviceSelectorUI ... device=1` appeared again, Continue Campaign /
  Test 1 loaded, and the checkpoint ran at ~114-116 swaps/s at 2× with 0
  `port-discovery` lines and no faults.
- **Status**: resolution scaling (2×), full KB/M mapping, and input
  record/replay are implemented, verified in-game, documented in PORT.md, and
  committed. Campaign play has reached the post-ambush statue hall and the
  arena-exit cinematic; the remaining work is continued traversal. Manual
  free-look camera + WASD remains awkward for blind scripted navigation, so
  further campaign passes are best done interactively or with recorded input.

## Session 52 — 2026-12-04 (second render stall, scale/frame-skip isolation)

- **Second stall**: after clearing the post-ambush arena and walking back into
  the statue hall, the guest stopped issuing `VdSwap` again. Unlike Session
  48, there were **no** new `Creating graphics pipeline` lines. GPU interrupt
  dispatch kept ticking every ~10 s and MMIO/XNOTIFY traffic continued, but
  the render thread never presented again; the 60 s watchdog killed the run
  (`launch-hnxysmjh`, last swap 02:33:49, kill 02:34:49).
- **Isolation runs**, same save and same scripted route:
  - 1× + async shaders: passed the stall point, cleared combat, reached the
    exit, 103–118 swaps/s, `launch-fekqeu9o`.
  - 2× + async shaders + `--vulkan_async_skip_incomplete_frames=false`
    (the old launcher default): froze again at the same spot.
  - 2× + async shaders + `--vulkan_async_skip_incomplete_frames=true`:
    survived the identical sequence at 108–112 swaps/s, `launch-89kn2f_y`.
- **Cause/fix**: async pipeline creation can leave a frame drawn with a
  placeholder pipeline. With frame skipping disabled those frames were
  presented; presenting a placeholder-pipeline frame is what stalled the
  driver. `tools/launch.py` now sets
  `--vulkan_async_skip_incomplete_frames=true` alongside
  `--async_shader_compilation=true` (commit 9ed86ce). The runtime logs
  "Skipping Vulkan frame presentation due to async placeholder draw usage"
  at most once, so this can be confirmed if visual hitches appear.
- **Notes**: the 1× run's save was rewritten at 02:48 by the game while
  loading; the arena checkpoint at
  `/tmp/kilo/toohuman-userdata-arena-save2` (sha256 `d0e53780...`) is the
  current post-ambush state. 2× is visually much sharper and remains the
  target default; 1× is the fallback if another scale-specific stall appears.

## Session 53 — 2026-12-04 (post-ambush arena exploration, nav tooling)

- **Arena exit state**: the post-ambush red-tendril arena has a circular
  bulkhead door with a glowing green porthole at the far wall. Walking to it
  and pressing A did not open it; the pack (gold elites, goblins, spider
  mechs) repeatedly downs Baldur, and the Valkyrie resurrection drops him back
  near the entrance. A fresh manual SAVE GAME at 03:49:06 captured this state
  (6144-byte save, backed up to `/tmp/kilo/toohuman-userdata-s2b-save`).
- **Zones still unseen**: the save sits in the arena after the statue hall;
  the next zone (`w01_05`/`w01_06`) has not been reached. This is the first
  run to survive the arena long enough to save past the ambush.
- **New dispatch target**: `0x823E3430` (8-byte `addi r3,r3,0x7C; b ...`
  adjustor thunk) fired during the Valkyrie death/respawn sequence. Bytes were
  dumped with the codegen binary under gdb; registered with `end=0x823E3438`
  (the next thunk starts there). Manifest now has 96 functions; codegen wrote
  6 files and the port rebuilt.
- **Tooling**: added `tools/auto_navigate.py`, a diagnostic closed-loop
  virtual-pad driver. It screenshots the Xvfb display, finds the widest bright
  doorway blob (excluding HUD/foreground), steers toward it, and backs out
  after repeated identical frames. It is not part of the game and writes only
  `TOOHUMAN_INPUT_FILE`. First live run moved Baldur across the arena but
  could not solve the sealed bulkhead; it is useful for traversal, not puzzle
  doors.
- **Verification run started** on the rebuilt binary (`launch-*` after
  03:50) to re-check the Valkyrie sequence with the new thunk registered.

## Session 54 — 2026-12-04 (World Serpent exterior reached and saved)

- **Route cleared**: from the post-ambush arena save, the run passed the
  circular bulkhead, the red-tendril halls, the wrecked-ship corridor, the
  rune gate, the giant-statue hall, the World-Serpent bridge, the frozen
  ruins with spider husks, and the serpent gateway into the **frozen exterior
  hall** (statue, ice, arches, snowy mountain vista). This is the first time
  the port has been played past the statue hall into the serpent exterior.
- **New manual checkpoint**: SAVE GAME at 02:44:47 play time wrote a fresh
  6144-byte save at 05:05:03, backed up to
  `/tmp/kilo/toohuman-userdata-serpent-save` (sha256 to be recorded below).
  The save reload path was already verified in Session 50.
- **Stability**: the entire traversal held ~75–118 guest swaps/s at 2× with
  0 `port-discovery` calls and no presentation stalls. The
  `vulkan_async_skip_incomplete_frames=true` + async-shader pairing from
  Session 52 has now survived multiple combat waves, several Valkyrie deaths
  and revives, and a zone transition.
- **Combat notes**: the post-ambush arena is a survival fight; the pack will
  revive-loop Baldur if fought statically. Sprinting through the lit gates and
  dodging past the elites is more effective than clearing every wave. The
  frozen serpent hall contains no enemies so far.
- **Next**: explore the frozen exterior route (arches to the right of the
  statue lead onto the mountain vista), find the next scripted encounter, and
  verify the save reloads into this hall.

## Session 55 — 2026-12-04 (deep World-Serpent progression, frozen plaza save)

- **Reached**: from the frozen serpent exterior save, the run climbed the
  serpent gate stairs, crossed the tendril chamber, entered the colossal Odin
  statue hall, climbed the great stairway between the statue legs, passed the
  vault ledge, and reached a second **frozen plaza** with the giant serpent
  statue, ice spikes, and mountain arches. Play time 3:30 at capture.
- **New manual checkpoint**: SAVE GAME at 05:52:15 (6144 bytes), backed up to
  `/tmp/kilo/toohuman-userdata-frozen-plaza`. This is the second new
  post-ambush checkpoint this session and the deepest the port has been
  played.
- **Stability**: ~75–118 guest swaps/s at 2×, zero `port-discovery` calls,
  no render stalls across multiple death/revive cycles, the Odin mini-boss
  grapple cinematic, and two zone transitions.
- **Navigation**: the door-seeker (`tools/auto_navigate.py`) successfully
  steered Baldur from the vault ledge back into the plaza; manual free-look
  plus WASD remains the fallback for ledges. The Odin hall's side ledge is a
  dead end; the usable route is the central great stairway.
- **Remaining**: continue from the frozen plaza up the next stairway
  (w01_11 HoH boss / later zones), find the next scripted encounter, and
  verify the plaza save reloads.

## Session 56 — 2026-12-04 (deep serpent vault, final checkpoint chain)

- **Reached**: from the frozen plaza save, the run crossed the serpent-head
  gate, the tendril chamber, the Odin statue hall (great stairway and ledge),
  the serpent throat, the frozen plaza's outer stairway, the crashed red-hull
  arena, and the ornate serpent-head door hall. Play time 4:18. This is the
  deepest progression so far (the `w01_10`/`w01_11` end rooms).
- **Checkpoints created this session**: frozen exterior 05:05, frozen plaza
  05:52, and deep serpent vault 06:38:55 (all 6144-byte saves). Backups:
  `/tmp/kilo/toohuman-userdata-serpent-save`,
  `/tmp/kilo/toohuman-userdata-frozen-plaza`,
  `/tmp/kilo/toohuman-userdata-serpent-vault` (sha256
  `46cd443d...`).
- **Stability**: ~87–118 swaps/s at 2×, no presentation stalls this run,
  multiple Valkyrie death/revive cycles handled. Two dispatch misses:
  `0x826158E8` (8-byte `addi r3,r3,-8; b 0x825D8964` adjustor, now
  registered with `end=0x826158F0`) and the known null slot.
- **Nav tooling**: `tools/auto_navigate.py` steered across the frozen plaza;
  the serpent-head door pedestal is not interactive, and the metal stair
  structures under the statue are visually ambiguous with the virtual pad.
  Manual free-look plus short bursts remains the reliable method.
- **Next**: continue from the ornate serpent-head hall into the remaining
  `w01_11` boss room, then verify the vault save reloads to this hall.

## Session 57 — 2026-12-04 (vault save reload verification)

- **Reload verified on the rebuilt binary**: fresh process at 2× with async
  shaders and incomplete-frame skipping showed Continue Campaign / Character:
  Test 1, then loaded the deep serpent-vault save (06:38:55, sha256
  `46cd443d...`) back into the ornate serpent-head hall facing the giant
  statue. 0 `port-discovery` lines in the run, ~113 swaps/s, no stalls.
- **Checkpoint chain proven this session**: original Hall of Heroes checkpoint
  → post-ambush arena (01:49) → frozen exterior (05:05) → frozen plaza
  (05:52) → deep serpent vault (06:38). Each was written by the pause-ring
  SAVE GAME and at least one reload was verified per stage. The port is now
  resumable deep into `w01` without any dev instrumentation.
- **Input/scale features remain verified**: 2× internal resolution, full
  keyboard/mouse mapping with RMB free-look, LT-tap re-center and LMB fire,
  and deterministic input record/replay. All are documented in PORT.md and
  committed; `tools/install_runtime.sh` keeps the isolated SDK install in
  sync with the patched runtime.

## Session 58 — 2026-12-04 (in-game settings: persistent config, FPS cap, rebinding)

- **Settings now live in user data.** `ToohumanApp::OnConfigurePaths` points
  the cvar config at `<user_data_root>/toohuman.toml`, so keybinds, scale and
  the new frame cap belong to a profile instead of the build directory.
- **Launcher no longer defeats the settings overlay.** It used to pass every
  keybind, sensitivity, resolution and GPU workaround on the command line;
  command-line values outrank the config file in `cvar`, so every edit made in
  the F4 overlay was silently discarded on the next launch. Now the launcher
  *seeds* missing defaults into the TOML and passes only boot-critical flags
  (`--vulkan_async_skip_incomplete_frames`, `--async_shader_compilation`,
  paths, GPU plugin). Resolution scale and the full keybind table come from
  the config: verified `active=2560x1440` at 2x with no `--resolution_scale`
  on the command line. Boot-critical workarounds deliberately stay on the
  command line so an old or hand-edited config cannot reintroduce the ambush
  shader stall.
- **FPS cap added**: `present_fps_limit` (double, UI/Presenter, hot-reload).
  Paced in `Presenter::RefreshGuestOutput`, the one choke point every guest
  swap passes through on either backend or thread, before the refresh so the
  guest is throttled rather than building a backlog.
- **The F4 overlay is usable in a running game.** Interactive dialogs
  (settings, console, achievements, debug) now mark themselves
  `captures_input_`; `ImGuiDrawer` publishes a process-wide
  `IsHostUiInputCapturing()` flag, and the mnk driver reacts by releasing the
  pointer and reporting a neutral pad. Before this the cursor was locked to
  the window centre and mouse motion rotated the camera, making the overlay
  impossible to operate. Achievement toasts stay non-capturing.
- **Fixed a heap-corruption crash while rebinding.** The guest thread copied
  cvar `std::string`s (`REXCVAR_GET(keybind_*)`) every poll while the overlay's
  `SetFlagByName` assigned them: an unsynchronized concurrent read/write that
  produced `malloc` assertion failures (`_int_malloc: size >= nb`). The mnk
  driver now reads a bind snapshot refreshed through the registry's own lock
  (`GetFlagByName`), once at startup and once after the overlay closes.
- **Fixed lost overlay clicks.** Direct writes to `io.MouseDown` lost a press
  and release that both arrived between two UI frames (the release looked like
  the only event). Buttons now use `io.AddMouseButtonEvent`, with the physical
  state tracked separately in `button_down_state_` so queued events are not
  misread, and mouse moves queue `io.AddMousePosEvent` for ordering.
- **Save to config no longer bakes in the launch setup.**
  `SerializeToTOML` persists only values whose source is runtime or config, so
  `log_file`, `game_data_root`, `user_data_root`, `protect_zero` and
  `gpu_plugin` (all command-line) are no longer written into the user's file
  and replayed on a later launch from a different directory.
- **Virtual-screen audio**: the game plays through the host output device
  while rendering to Xvfb, so `tools/launch.py --mute` forces `audio_mute` for
  scripted runs without changing normal play.
- **Verified live**: A button rebound to F in the overlay, saved, and still F
  after a full restart; settings tree navigation, field editing and Save all
  respond to real clicks; 0 crashes across repeated rebinds; ~100 swaps/s at
  2x; 0 `port-discovery` lines.

## Session 59 — 2026-12-04 (Chapter 1 finale played through to Chapter 2 cinematics)

- **Campaign breakthrough**: from the deep serpent-vault save the run walked
  through the ornate serpent gate, which triggered the Hel confrontation
  cinematic, the Silicon Knights / end-of-chapter reel, the tavern scene and
  the Baldur sequence, then returned to a changed title background (the World
  Tree). Continuing from that title ran the Chapter 2 opening cinematics
  (Valkyries tavern, the tattooed warrior, the red-eyed construct, the
  golem reveal, the crystalline vision) before returning to the title again.
  This is the first time the port has carried the game across a chapter
  boundary.
- **Health through the transition**: 0 `port-discovery` lines, 0 crashes and
  no stalls across roughly 40 minutes of cinematics; guest presentation held
  90–120 swaps per 2 s at 2x. The heaviest story cinematics render correctly.
- **The chapter transition does not autosave.** The on-disk save remained the
  vault checkpoint (sha256 `46cd443d...`) throughout, so resuming still starts
  in the vault hall rather than in Chapter 2. A pause-ring SAVE GAME is needed
  after the first interactive Chapter 2 section before the new chapter is
  resumable.
- **Recorded run**: a second run was captured with
  `TOOHUMAN_INPUT_RECORD=/tmp/kilo/th_record_ch2.txt` (about 14,000 polls by
  the time it returned to the title) driving the boot, Continue Campaign and
  the full cinematic skip chain with the virtual pad. It is a usable replay
  artifact for the Chapter 1 ending sequence, though it ends at the title
  rather than at saved gameplay.
- **Screenshot note**: the main session is Wayland, so `scrot` on `:0` captures
  a black root window even though the game window is mapped and presenting.
  Verification on the real display therefore relies on the runtime log (audio
  endpoint, swap rate, draw-scale sizing) rather than screen captures.
- **Test profile vs. player profile**: all of today's progress lives in
  `/tmp/kilo/toohuman-userdata-ch2` (`46cd443d...`). The checked-in default
  profile under `Roms/Too Human/port/userdata` holds an older save
  (`e1e2e67...`, 2026-12-03) and was deliberately left untouched.

## Session 60 — 2026-12-04 (durable checkpoints and recordings)

- **Progress moved out of `/tmp`.** The manual checkpoints and input recordings
  were only in `/tmp/kilo`, which is wiped on reboot. Eight distinct saves
  (deduplicated by savegame hash) are now in `checkpoints/` and three input
  recordings in `recordings/`, both with indexes in the repository.
- **Added `tools/restore_checkpoint.sh`**: copies a checkpoint into the
  launcher's user-data root (or an explicit destination), replacing an existing
  profile only when it already contains a Too Human save. A destination without
  one is refused so an unrelated directory cannot be overwritten by mistake.
- **Repaired two recordings** whose final line was truncated mid-write when the
  capture process stopped; replay now always ends on a complete poll.
- Checkpoints referenced above in Sessions 49–59 have a stable home now, so
  resuming the campaign no longer depends on `/tmp` surviving.

## Session 61 — 2026-12-08 (live serpent-vault exploration, pause-ring save)

- **Live godmode run.** A long interactive session was driven from checkpoint
  `08-serpent-vault-and-ch1-finale` through the FIFO harness
  (`tools/playtest.py session ... --telemetry --lock-health`) so stick and
  button input could be scripted while the health lock kept the character
  alive. It reached step 2667 at world `(-29689, -96122, -160)` on
  `w01_03_Garage_Tram_pers`, 898/898 health, `damage_events` 1796, and closed
  with 0 guest faults and a ~84 swaps / 2 s median. The run explored the deep
  vault (grand stair, medallion and upper halls, rail descent into the cavern,
  red chute, tram tracks) and fought two dwarven-spider waves plus the Conan
  mission cutscene. The ornate serpent-gate / Hel-confrontation transition was
  **not** re-triggered in this run; the map stayed in the vault.
- **Sim is not wall-clock deterministic.** Replaying a recorded route is not
  reliable; positions drift run-to-run, so navigation has to be closed-loop on
  live telemetry (`position` from the playtest state file) with short bursts
  and re-probing of the camera-relative axes.
- **Pause ring decoded (and it *is* captured).** The pause overlay renders to
  the presented frame and shows up in ordinary playtest screenshots once the
  wheel settles — an earlier assumption that it was invisible was wrong. It is
  a 7-slot radial with the highlighted label box pinned at the right;
  D-pad **Down rotates clockwise** through: `CONTROLS → QUIT GAME → SAVE GAME →
  SKILLS → STATS → ADV.COMBAT → EQUIPMENT` (and back to `CONTROLS`). SAVE GAME
  is two Down presses from CONTROLS; A opens an "Are you sure you would like to
  save? (A YES / B NO)" dialog and a second A commits. Stick movement is frozen
  while paused; a `ly` probe is the reliable way to confirm the ring state.
- **Manual save written.** At 18:33:56 the pause-ring SAVE GAME wrote a fresh
  6144-byte save (sha256 `93c31471c2b20cd1…`) for character "Test 1" naming
  `w01_03_Garage_Tram_pers` with the paired `w01_03_Tram_D00` door. The profile
  savegame was rewritten with it; the save header was unchanged. A durable copy
  of the whole post-save profile lives at
  `/home/nick/.local/share/kilo/toohuman-live09-vault-20261208` so progress is
  not lost if `/tmp` is cleared. The game was then closed cleanly (no
  `toohuman`, `playtest.py`, or `Xvfb` processes left).
- **Level data cross-check.** The decompressed `w01_03_Garage_Tram_pers.zzz`
  carries a 212-byte-stride world-position record table whose entries match
  known gameplay points (spawn `(-43277, -93940)`, lower-vault entry
  `(-36693, -95378)`, and a cluster around `(-29400, -96000)`), plus a door
  pairing table linking `w01_03_Garage_Tram_D00 ↔ w01_03_Tram_D00`. The
  companion `Doors.zzz` places a tall doorway near `(-30300, -96031)`. These
  give concrete coordinates for the next attempt at the walk-through gate;
  note that the serpent-head pedestal is not interactive and the transition is
  a walk-through doorway.
- **Still open.** The Chapter 1 finale has been played through once (Session 59,
  from an earlier run) but is not yet re-triggered live from this save, and no
  Chapter 2 pause-ring save exists yet. Resume from the durable profile above
  and approach the serpent gate head-on.

## Session 62 — 2026-12-09 (tram-side route into the `w01_04` Fissure zone)

- **Correct save lineage found.** The Chapter 1 finale is *not* reproducible
  from `checkpoints/08` (spawn `(-43277,-93940)` in the statue hall, flags only
  `CONAN_MOMENT/MENU_INV_WEAPONS/PRE_CONAN_BRIDGE`). Following the old live09
  telemetry east from there dead-ends at the closed `Garage_Tram_D00` door
  (`x≈-30478`). The further-progressed save is the durable
  `/home/nick/.local/share/kilo/toohuman-live09-vault-20261208`
  (`93c31471…`); it spawns at the tram save `(-29352,-95975)` and already
  carries **`GAME_F_TRAM`** and **`GAME_F_W01_RM03_Valkyrie`** on the
  `enm001`/`w01_03_Tram_D00` side of the door.
- **Route that opens a new zone** (resume from the durable profile, `--lock-health`):
  walk east along the tram tracks (this sets `GAME_F_TRAM`); the ornate carved
  serpent face at `x≈-28514` and the circular gantry where the tracks end
  (`x≈-26760`) are decorative. Go **north** up the corridor (the level's own
  position-record chain: `(-26560,-86928)→(-26124,-92644)→(-26592,-88032)→
  (-25616,-85773)→(-25235,-85662)`) through a huge "crashed red-hull"-style
  hall. That hall is a survival gauntlet of dwarven warriors and red elites —
  sprint/jump past them rather than clearing (clearing just revive-loops); it
  reached a broken platform edge at `y≈-85155` and then a jump-run **east**
  broke through to a map transition at about `(-23250,-85654)`.
- **New map reached: `w01_04_Fissure_pers`**, with the transition flag
  `GAME_F_W01_RM04_ENTER_CAM`. This is deeper gameplay than any prior session
  (previous furthest was the `w01_03` vault and the finale *FMVs*). In the
  Fissure the run cleared a pillared elite arena (reached Level 3, health 915)
  and stood in an open clearing at `(-22631,-85001)`.
- **New manual checkpoint.** Pause-ring SAVE GAME succeeded there and wrote a
  fresh 6144-byte save naming `w01_04_Fissure_pers` (sha256
  `24147c8f607aefca456604292b948cf3c9751c7fd956d5f18a42cf73a8c68217`). A
  durable copy of the profile is at
  `/home/nick/.local/share/kilo/toohuman-fissure-w01_04-20261209`.
- **`S00.zzz` scenario anchors.** The 15 KB `w01_03_Garage_Tram_S00.zzz`
  contains seven `de ad be ef`-delimited anchor positions, useful as script /
  trigger landmarks next time: `(-44576,-91312,304)`, `(-25952,-85440,-176)`,
  `(-26369,-86959,-148)`, `(-36897,-94347,-452)`, `(-26127,-93854,-160)`,
  `(-30210,-96034,-210)`, `(-37269,-91441,656)`. The `RM03` (Valkyrie) anchor
  near `(-26369,-86959)` lies on the gauntlet route; `RM04` is the Fissure.
- **Still open.** The Hel confrontation *FMV* (the Session 59 chapter-end reel
  into Chapter 2) is still not re-triggered live, and no Chapter 2 save exists.
  Next: resume `/home/nick/.local/share/kilo/toohuman-fissure-w01_04-20261209`
  and push through the Fissure (exits between the pillars; a red weapon pickup
  and a fiery fissure vent are landmarks) to find the chapter-end trigger, then
  pause-ring SAVE inside Chapter 2.

## Session 63 — 2026-12-09 (Fissure Troll "Skullhammer" defeated; canal gate blocked)

- **New boss kill.** Resuming the tram save again reached `w01_04_Fissure_pers`
  and this time **defeated the Fissure Troll boss "Skullhammer"** (its on-screen
  boss bar). Kill method that worked: stand point-blank and hold the gun (RT)
  aimed at the glowing purple chest core; after a sustained barrage the core
  erupted, the boss vanished, and it dropped "Willful Heavy Staff of Pounding".
  New flag `GAME_F_W01_RM04_TROLL` appears at the encounter.
- **Fissure layout decoded.** The arena is a three-tier vertical space:
  - a fire-pit floor at `z≈-160` (small damaging fire patches everywhere);
  - a wide **east ramp that climbs** from the pit up to platforms at
    `z≈600→1600` (climb by jumping while pushing east; the nav helper cannot
    climb it because its solver is 2-D, so use `{"buttons":["a"]}` + east
    stick in bursts);
  - the giant carved **face-gate to the north is the canal (`w01_05`) exit**
    (door frame at `(-17081,-82031,1580)`), and it stayed **solid**;
  - the **east is a fire wall** (impassable fissure chasm), and the ornate
    relief-doors (one west, the "mural" style) are decorative.
  - The `w01_04_Fissure_S00` trigger cluster is three tight anchors at
    `(-16480..-16683, -85734, -144)`; the level's pers nodes run east to
    `x≈-10160` and the `w01_04a/b` arenas sit far SE at `(-10523,-98936)`.
- **New manual checkpoint (durable).** Pause-ring SAVE GAME at the post-Troll
  position wrote a fresh 6144-byte save (sha256
  `c39b6f4ecbb31e6b50d7626ce755df2116c527f0ff8cc68b8c214da9c05e494e`). Durable
  copy: `/home/nick/.local/share/kilo/toohuman-fissure-troll-clear-20261209`.
  The earlier `24147c8f…` pillared-arena save is untouched.
- **Root cause of the blocked canal gate.** A walkthrough confirms the intended
  post-Troll flow: *death cutscene → you appear in **cyberspace** → gain the
  "push" ability → push a door open → exit to the canal.* That automatic
  cyberspace cutscene matches the **blue radial wipe + fire eruption + full
  input lock** seen right after the kill. The run then soft-locked: the fire
  knocked the pawn **down**, and because `--lock-health` keeps it from dying to
  respawn, a downed pawn cannot act (mashing A/B/right-stick eventually recovered
  it but cancelled/aborted the transition). The `eff_c3_well_*` /
  `w01_c3wellterminal` names in the Fissure are just the **shared material bank**
  (the real c3 well room is the finale `w01_09_c3wellroom`), so there is no
  manual well in the Fissure to re-enter cyberspace.
- **Recovery note.** A pawn stuck knocked-down/in geometry freezes its position
  to the decimal but the HUD and pause ring still work; mashing `a`/`b`/right-
  stick got it upright, and Start→(pause ring) still opens. Do **not** "SAVE &
  QUIT" while wedged (it overwrites the save with the wedged pose).
- **Next.** To actually open the canal gate, win the Troll without being caught
  in the fire: reload the clean pre-Troll save `24147c8f…`
  (`toohuman-fissure-w01_04-20261209`), re-climb the east ramp, then kill the
  Troll **from range while standing clear of the fire**, and let the death →
  cyberspace cutscene play without mashing (only wait). Then use the push ability
  on the cyberspace door, exit, and continue `w01_04 → w01_05 canal`.

## Session 64 — 2026-12-09 (Fissure post-Troll cutscene does NOT trigger — blocker)

- **Goal this session**: trigger the mandatory post-Troll `spider_moment`
  cutscene that opens the `w01_05` canal gate, then reach the well/cyberspace
  and the push ability.
- **p7 (pre-Troll save `24147c8f…`)**: killed Skullhammer with sustained
  `rt:255` gunfire. `GAME_F_W01_RM04_TROLL` is set **at the encounter**, not on
  the kill, so it does not by itself mean "Troll defeated". After the kill (fire
  burst VFX, "Skill Points!" level-up) the run stayed in `w01_04_Fissure_pers`
  with the player controllable and **no cutscene ever started**. The canal
  face-gate (`~(-17081,-82031,1580)` / alcove seen at `~(-17708,-86326)`)
  remains solid. Waiting (no input) for minutes changed nothing; the earlier
  "blue radial wipe" in Session 63 was the pause ring, not a cutscene.
- **p8 (post-Troll save `c39b6f4e…`)**: this save is genuinely post-Troll — it
  spawns at the Fissure **entrance** (`-23670,-85514,-159`) but the world state
  is preserved (Troll dead, its weapon loot on the ground; RM04 flags get
  re-set on re-entering the arena). Clearing the copper "spider mech" wave here
  did **not** fire the cutscene (the Troll death event was already past).
- **p9 (pre-Troll save again)**: spawned clean (RM04 flags unset). Climbed the
  west ramp to the red-tendril statue hall (z≈1681) and found a **6–7 strong
  copper spider-mech wave** — unlike p7, where **Skullhammer spawned
  immediately** at `~(-17669,-86377)` by the stone archway. In p9 the wave was
  cleared but **Skullhammer never spawned**, even after ~3 min of waiting and
  orbiting the arena centre; no cutscene. A barrier near `y≈-86900` blocks the
  southern ledge from this approach.
- **Data notes**: the intended cinematic is
  `Cinematics/w01_area04_spider_moment.stm` — a pre-rendered `STOC` container
  (`XMA ` audio + `VIDS` video), not a script, so it carries no trigger info.
  `w01_04_Fissure_S00.zzz` decodes to **persistent-object placements** (sequential
  node IDs `0x9c5d…`), not trigger volumes. `D00/D01/D02/DC01` are geometry/decal
  meshes (material names: `w01_halloheroglow`, `w01_c3wellterminal`). Telemetry
  exposes only position/health/flags/map — no enemy count, objective, or `scene`.
  The README states cinematics render in-engine ("story cinematic close-ups") and
  the campaign reaches Chapter 2, but the developer's documented route ran the
  **post-ambush** red-tendril arena's "copper mech cinematic", which is a
  different room from this `w01_04_Fissure` arena — so this specific Fissure
  `spider_moment` may be untested.
- **Open question (blocker)**: what fires `w01_area04_spider_moment`? Candidates:
  (a) the Troll must die via the walkthrough's **scripted climb-stab** finisher
  (break head armour → climb → balance → down-stab), not a health-depletion kill;
  (b) a specific area-clear/trigger condition; or (c) a recomp gap for this
  cutscene. Skullhammer's non-deterministic spawn (present in p7, absent in p9
  after clearing the same wave) needs explaining before the scripted kill can be
  attempted. p9 left running at the cleared arena for further tests.

## Session 65 — 2026-12-09 (Fissure encounter and recomp callbacks)

- **Skullhammer spawned in p9.** Frames `0213` and `0214` show it emerging
  from the rubble. Frames `0225`–`0244` show it fighting while the smaller
  enemies are still active. The flag `GAME_F_W01_RM04_TROLL` first appears in
  frame `0210` at roughly `(-18099, -86384, 1535)`. The same flag appears at
  the top of the ramp in p7 and p8. A full stair-wave clear is unnecessary for
  the Troll to appear.
- **Story progression diverges by the death milestone.** The retail XEX
  registers `GAME_F_W01_RM04_GOBLINS_CLEARED`, `GAME_F_W01_RM04_TROLL`,
  `GAME_F_W01_RM04_TROLL_DEAD`, and `GAME_F_W01_RM4_SPIDER` separately. Of
  those, the runner samples only show `TROLL` in p7, p8, and p9. In p7,
  frames `0338` and `0339` bracket the ranged defeat, followed by continued
  gameplay without the death flag. The samples leave the required kill
  method and the exact progression condition open.
- **Cinematic assets and native requests.** `w01_04_Fissure_DC01.zzz` contains
  the ViDS tracks for both scenes. In the retail PPC code, `0x827348B8`
  passes `w01_area04_spider_moment` to a virtual method at slot `+0x118`.
  `0x82734038` does the same for `W01_IG_FissureFlashBack`. Both STM archives
  passed gzip integrity checks, and the running p9 process has both open.
  An open handle gives no evidence of scene activation or playback.
- **Confirmed missing guest dispatch.** The Fissure logs record
  `0x823EE308` at the encounter flag in all three runs, `0x826158D8` during
  gameplay in all three runs, and `0x823E2800` later in p9. Retail PPC confirms
  all three are real thunks. The respective exclusive ends are `0x823EE314`,
  `0x826158E8`, and `0x823E2808`. An isolated ReXGlue codegen run emitted
  and registered all three from these bounds. Their effect on progression
  still needs a run with the resulting code linked. The latest available
  gameplay logs contain no scene request trace.
- **The Fissure does have a manual well.** The blue basin and console sit on
  the circular statue platform reached by the short causeway. The approach
  changed the camera in p9 (frame `0607`). A beside the basin and at the
  approach side of the console produced a jump and no transition (frames
  `0639`, `0692`, and `0738`). This agrees with the retail route putting the
  flashback before manual well entry. Projectile effects and incoming-damage
  events continued in this area, so the run provides no clean area-clear
  control. p9 is still running next to the well. The source pre- and
  post-Troll saves retained their recorded hashes.

## Session 66 — 2026-12-09 (three missed thanks linked; new build verified live)

- **Rebuild with the three missed thunks.** Appended the retail thunk bounds
  from the isolated codegen run to `port/toohuman_manifest.toml`:
  `0x823EE308`/end `0x823EE314`, `0x826158D8`/end `0x826158E8`,
  `0x823E2800`/end `0x823E2808`. `toohuman_codegen` wrote 9 files; the tree now
  defines and registers all three (`toohuman_register.cpp`:
  `SetFunction(0x823EE308, sub_823EE308)`, `0x826158D8`, `0x823E2800`).
- **Build note (stale PCH).** The first link failed because glibc headers changed
  mtime since the PCH was built (`/usr/include/stdint.h` "modified since the
  precompiled header ... was built"). Deleting
  `…/toohuman_recomp.dir/cmake_pch.hxx.pch` forced a clean PCH regen, and the
  full 241-object rebuild linked a fresh `toohuman` (Dec 9 12:14, 254,411,584 B).
  Pre-rebuild binary saved at `/tmp/kilo/toohuman.pre-thunks-20261209-120823`.
- **Dispatcher gap is closed at runtime.** A fresh playtest from the pre-Troll
  save now logs **zero** `[port-discovery] unregistered function call` lines.
  Session 65 recorded three (`0x823EE308` at the encounter, `0x826158D8`,
  `0x823E2800`); all three are gone. The `[port-diag] vtable HLE … [V+1460]=827577d0`
  event dispatch ticks every frame.
- **No generated-code adapter needed.** The event-switch adapter the README asks
  for is already supplied at runtime: the log shows
  `vtable HLE #1: dev=400f8980 [dev+0] 00000000 -> 822c3aac ([V+1460]=827577d0)`,
  i.e. the SDK patch maintains the vtable field, so the regenerated code does not
  need the hand edit.
- **What the thunks are.** `0x823EE308` adjusts a virtual `this`
  (`r3 -= [r3-4]`) then tail-calls `0x824D2BE8` (a two-instruction setter that
  stores 0 at object `+1608`); `0x826158D8` tail-calls the vtable slot `+176` of
  its object; `0x823E2800` adds 120 to `this` then tail-calls `0x8233F9B0`. These
  are adjustor / virtual-dispatch thunks used by the event handler, not the spawn
  controller.
- **Cinematic-request functions are present but only virtually reachable.**
  `0x827348B8` (requests `w01_area04_spider_moment`, vtable slot `+0x118`) and
  `0x82734038` (requests `W01_IG_FissureFlashBack`) are recompiled and registered,
  but have **0 direct callers** in the generated code — they are dispatched only
  through a vtable after the death event, so exercising them still requires the
  Troll kill.
- **Troll still spawns on the new build.** In the fresh run a large copper
  hammer-arm mech emerges from rubble at `(-17746,-86147,1681)` (frames `0282`/
  `0283`); `GAME_F_W01_RM04_TROLL` sets at step 277. The Troll is easy to run
  past and drops aggro once the player crosses into the statue hall; no boss
  health bar showed because it was never engaged at point-blank range.
- **Red-tendril spider hall located.** Frame `0464` shows the huge red organic
  "spider" mass (`Hw01_IG_Spider`, the `spider_moment` subject). Walking through
  it on the fixed build did **not** start any cutscene, so mere proximity is not
  the trigger.
- **Open blocker (unchanged step).** Need a controlled Troll engagement to set
  `GAME_F_W01_RM04_TROLL_DEAD` — the retail route is the scripted mount-stab
  (break the chest core, circle behind, A on the mount prompt, counterbalance
  with the left stick, right-stick down to stab). Only then can we observe
  whether `0x827348B8` runs and the STM plays on the fixed build. A follow-up
  run climbs and immediately auto-targets gunfire on the emerging Troll to test
  whether a ranged kill sets the death flag on the new code.
- **p11 controlled test results (inconclusive, blocked on combat visibility).**
  Reloaded the pre-Troll save and climbed. A 40-burst auto-target sweep after the
  climb, plus a sustained clear loop, plus a stationary 4-direction gun sweep at
  the hall centre, killed copper adds but never set `GAME_F_W01_RM04_TROLL_DEAD`
  nor `GAME_F_W01_RM04_GOBLINS_CLEARED`; the arena read empty (`damage_events`
  flat) with only `GAME_F_W01_RM04_TROLL`/`_ENTER_CAM` present. No scene request,
  no STM/cinematic activity, and no errors in the log. The blind sweeps cannot
  reliably engage the Troll (it drops aggro into the hall) and telemetry exposes
  no enemy count/positions/HP, so the scripted mount-stab is an unverifiable
  blind QTE as-is.
- **New one-off discovery gap.** p11's log shows a single
  `[port-discovery] unregistered function call: 0x823E6978` during the climb
  (12:58:20); unlike the three fixed thunks it fires only once and may be benign,
  but it is an unlinked guest call worth checking.
- **Next (unblocker).** Expose enemy pawn positions/health in
  `port/src/playtest_state.cpp` (walk the game's actor/pawn list from
  `kGameEngine 0x833332e0`, the same root used for controllers) so the harness can
  target the Troll precisely and confirm the death flag and `spider_moment`; or
  obtain a save positioned at the Troll/mount prompt for a scripted-Kill test.

## Session 67 — 2026-12-09 (enemy telemetry; Fissure room cleared; spider moment; saved)

- **Enemy telemetry implemented (the Session 66 unblocker).** `port/src/playtest_state.cpp`
  now emits an `actors` array in the per-sample `player-state.json`: each entry
  `{x,y,z,hp,max,vt,player}`. The game actor list is `*(engine+0x12c)` where
  `engine = *(0x833332e0)`. Real actors are entries whose first word is an image
  vtable in `0x82000000–0x82330000` with a sane health pair (`0 ≤ hp ≤ max ≤ 0x100000`)
  and a finite in-world position; the local pawn is flagged `player:true`
  (matches `vt=0x821ed530`, its position and hp). Also added a
  `TOOHUMAN_PLAYTEST_DUMP=1` diagnostic writing `<state>.dump` (engine block, one
  level of followed pointers, controllers/pawn, and compact per-actor lines for
  candidate arrays). Built via the `toohuman` target; verified live against the
  real player, goblins, and mechs. Thresholds chosen because the same list holds
  non-pawn objects (`vt=82282e90`) whose `+0x840` is unrelated data.
- **Actor classes observed.** Small goblin adds `vt=0x820f5640` (hp ~115–142);
  copper "spider" mechs `vt=0x820f8150` (hp 774); goblin types
  `0x821c0768/0x821c3ea0/0x821c2de8` (hp 31, five left-overs from the frozen
  intro area ~21 k units away); friendly `0x821c6358` (hp 100); troll/emergent
  `0x8211c230` (hp 1161). `damage_events` is the *player* being hit, not damage
  dealt. Health at `+0x840`, max at `+0x880`, position at `+0x26c` for all of these.
- **Fissure room cleared.** Directional melee (`ry+` forward flicks while nudging
  up-ramp, `lt` 180° flips) killed every `0x820f5640` add (live hostile count
  20→8); then **`rt` (hold) is the gun and auto-targets the nearest enemy** — this
  finally dropped the two kiting `0x820f8150` mechs (774→0). Earlier "gun does
  nothing" runs were position/range errors, not a broken input.
- **Soft-lock recovered.** One melee sweep wedged the player at
  `(-21031,-84615,14)` (z fell 486→14); a single roll (`b`) freed it and movement
  resumed. Not permanent.
- **Milestones reached.** With the room cleared the flags
  `GAME_F_W01_RM04_GOBLINS_CLEARED` and `GAME_F_W01_RM4_SPIDER` both set; the
  spider-moment sequence then transported the player to a serene forest glade
  with a glowing **cyberspace well** at `(25056,8339)` (map still
  `w01_04_Fissure_pers`). A "Skill Points!" prompt appeared (level-ups from the
  fight).
- **Saved.** Used the harness `save` action (vision-verified pause-ring Save Game)
  → wrote `TH1_SaveGame0` (`.../4D5307DE/00000001/TH1_SaveGame0/savegame.txt`), so
  the post-spider progress is durable.
- **Open: glade → canal not yet routed.** The glade is enclosed: the NE trail
  dead-ends into rock, and loop paths keep the player inside. A golden ornate gate
  (Tir Na Nog style) is visible west of the well; that is the likely exit toward
  the `w01_05` canal. Next step is to route to and through that gate, confirm the
  map changes to `w01_05`, then continue toward the Chapter 1 finale.

## Session 68 — 2026-12-09 (cyberspace glade decoded; dead-input soft-lock; clean restart)

- **Walkthrough confirms the post-troll flow** (portforward "Hall of Heroes" +
  Retro Game Walkthroughs): after the troll you appear in a **cyberspace flashback
  forest**, look around for loot, then *run down the path toward Freya*; approaching
  her ends the flashback. Afterwards go to the **well and press A to enter
  cyberspace**, gain the **"push" ability**, *push open the door, take the loot, then
  exit cyberspace* and continue toward the `w01_05` canal. (The old DEVLOG "push a
  door open" note is the same step.)
- **Glade actors decoded** via the new `actors` telemetry:
  - the two hp-100 actors are a **follower companion glued to the pawn** (the near
    one tracks the player to ~20 units) and the **stationary Freya-style NPC at
    `(21422,13851)`** — the "down the path" objective west of the hedge;
  - the tall **black obelisk with golden runes + down-arrow near
    `(25080..25100,11200)` is the cyberspace well terminal**; looking at it shows a
    **"The Maiden"** nameplate (well/Freya dialogue);
  - the **golden ornate trellis gate** sits on the hedge line to the west; the
    **hedge is a solid boundary at x≈25084** (east face). The golden gate is the
    closed "door" the push ability opens.
- **Dead-input soft-lock (blocker).** While wall-following the hedge the nav helper
  wedged the pawn at `(25084.14,11259.89,-224.06)`; afterwards the position froze to
  the millimetre and **every** input (move, roll `b`, jump `a`, melee right-stick,
  `start`/`back`/`rs`/`ls`, and long 120-poll holds) was ignored, while the engine
  kept running and rendering (GPU dispatch #883k→#1.10M over ~21 min, ~175/s) and
  telemetry `sequence` kept advancing. The pause ring would not open, so a
  menu-side recovery was impossible. The static-looking frame reads as a soft lock,
  not a real game render.
- **Recovery: clean restart.** Stopped the 1h39m session (pid 3923081) and
  relaunched from the durable post-spider save
  (`~/.local/share/kilo/toohuman-fissure-spider-saved-20261209`) as **p14**
  (`bgp_25c7b9e410015i7aCJyYniVJpK`) to re-enter the glade with a live input path.
  Next: from the clean glade run down the path to Freya `(21422,13851)`, then return
  to the well and press A to enter the deeper cyberspace, gain push, open the golden
  door, take the loot and exit to `w01_05`.
- **Housekeeping.** Enemy `actors` telemetry lives in the new
  `port/src/playtest_state.cpp`; the 3 adjustor/virtual-dispatch thunks remain in
  `port/toohuman_manifest.toml`; the playtest harness (`tools/playtest*.py`) and
  `PORT.md` §207 land in this same commit.
- **Save-lineage correction (important).** Both candidate "progress" saves boot to
  the **Fissure entrance**, not the glade:
  - the durable `toohuman-fissure-spider-saved-20261209` slot
    (`TH1_SaveGame0`, md5 `8ba975e6…`, 14:13) and
  - the later p13-profile autosave (md5 `35c898b0…`, 15:04; backed up to
    `~/.local/share/kilo/toohuman-fissure-glade-autosave-20261209`)
  both spawn the pawn at `(-23670,-85514,-159)` with only the early flags
  (`CONAN_MOMENT`, `MENU_INV_WEAPONS`, `PRE_CONAN_BRIDGE`, `TRAM`,
  `W01_RM03_Valkyrie`) — i.e. **pre-RM04** — and the arena re-spawns its goblins
  and 774-hp copper mechs. Conclusion: the save game only restores the level-entry
  checkpoint, **not** mid-arena/glade progress, so the glade cannot be checkpointed
  and must be **replayed from the Fissure entrance** on every load. The RM04 flags
  are re-derived on entering the arena (consistent with Session 64's p8 note).

## Session 69 — 2026-12-09 (cyberspace push ability + plate; exit mechanic unclear)

- **Fresh replay in p15** (from `toohuman-fissure-glade-autosave-20261209`,
  `35c898b0…`): cleared the Fissure arena again (goblins + 774/852 copper mechs via
  `rt:255`), climbed the wide staircase, killed the 1161-HP Troll with sustained
  `rt:255` → `GOBLINS_CLEARED` + `W01_RM4_SPIDER` → spider-moment teleported to the
  glade `(25056,8339,-115)`. Approached the stationary Freya `0x821d1588` at
  `(21422,13851)` → flashback ended → returned to the real Fissure hall at
  `(-18432,-85701,1677)`. Walked to the glowing blue **stone well on the central
  altar** and pressed **A** → teleported into deeper cyberspace at
  `(19015,21317,3769)`; **`GAME_F_HOH_WELL_1`** now set.
- **Push ability acquired (confirmed).** Walked the Tir Na Nog forest up to the tall
  **golden Tree-of-Life rune obelisk** (leaning, at the west edge of the clearing),
  pressed **A** → **`GAME_F_PUSH_POWER_ACTIVE`** set and the **"NORN Novice (5G)"**
  achievement** popped, followed by an acquisition cinematic (Balder cyber-lined).
  So `A` at the Tree shrine = grant Push; the beast-head wooden gate to the north is
  a separate object.
- **Push control = RT on a glowing stone circle (walkthrough-confirmed).** Sources:
  PortForward Hall-of-Heroes ("press RT to activate the push ability to open the big
  door … opens the big door in the real world behind the Skullhammer") and PCWorld
  ("step on a glowing stone circle and pull a trigger to open a door"). Empirically:
  standing on the large **concentric stone circle** in front of the beast gate and
  holding **`rt:255`** makes Balder do a **push stance (arm thrust out)**; the
  concentric **rings light up blue and the sky brightens/clears**, i.e. the plate
  activated. This is the mechanism that opens the real-world **canal face-gate**
  (`~(-17081,-82031,1580)`), not something that opens the cyberspace gate itself.
- **Cyberspace exit still unresolved.** What was tried and did NOT exit:
  - the mossy **glowing stone well** beside the spawn (`~18800,21250`, blue water +
    fountain particles): **A just makes Balder jump** (z oscillates 3769↔4050), no
    prompt, no map change — it is not an A-interactable exit;
  - the **beast-head gate** (north, `~(17200,18300)`, jagged cyan "seal" + two tusked
    skull carvings): solid to walking; it is the cyberspace **echo** of the real door;
  - the distant **golden arch** (bright golden portal in the background): fenced by a
    cliff at `y≈20750` (nav wedges, z briefly climbs then drops) — appears to be a
    non-walkable background element, not the exit light.
  - Clearing is bounded: north cliff `y≈20750`, east bush/terrain block; the open
    corridor is the east–west leg at `y≈21300` between the shrine `(16475,21347)` and
    the spawn `(19015,21317)`.
- **Actor note.** In this deeper cyberspace the hp-100 follower `0x821c6358` is glued
  to the pawn as a guide (tracks to ~20 units); no hostile actors.
- **Next (open question).** The push milestone is solid, but the exact cyberspace
  **exit** (portal/well/light) is not yet identified. Options to try: re-approach the
  beast gate centre and walk through *after* the plate is lit (in case the echo also
  opens); look for an "exit light"/prompt elsewhere in the clearing; or confirm via an
  alternate route. Do not "SAVE & QUIT" while experimenting (it can overwrite the
  checkpoint).
- **Paused for PC handoff (2026-12-09).** The in-game **pause-ring SAVE GAME is
  unavailable in cyberspace** — the harness `save` action returned
  *"could not find Save Game on the pause ring"* and did not write `TH1_SaveGame0`
  (still md5 `5fbbfae5…`, the earlier pause-ring autosave). `start` in this area
  plays a short scripted camera vision rather than opening the ring. To preserve the
  run without risky blind menu navigation, the **whole profile was snapshotted** to
  `/home/nick/.local/share/kilo/toohuman-cyberspace-push-20261209` (includes
  `TH1_SaveGame0` md5 `5fbbfae5…`, achievements incl. "NORN Novice", and
  `player-state-at-close.json` with pawn `(18750,20776,3769)`, map
  `w01_04_Fissure_pers`, flags incl. `GAME_F_PUSH_POWER_ACTIVE` +
  `GAME_F_HOH_WELL_1`). **Resume plan:** relaunch from this profile, expect the
  usual level-entry reload (Fissure entrance) per the save limitation, replay the
  Fissure → well → cyberspace, then test the exit hypotheses (walk through the
  beast-gate centre with the plate lit; hunt an exit light/prompt; re-approach the
  well). The background playtest process was stopped for shutdown.

## Resume walkthrough — Hall of Heroes cyberspace well #1 (prepared 2026-12-09)

Sources: PortForward *Hall of Heroes* + *World Serpent*, Retro Game Walkthroughs
(Black8704), PCWorld review, Too Human Fandom "Arenas/Secret Areas". This is **well
#1** of the Hall of Heroes — "top of a steep set of stairs after the Troll; you learn
the Push ability." (The "odd-looking stone / turn the rock" puzzle is **well #2**, a
different, later well.)

Intended loop, in order:
1. **Real world → cyberspace.** At the top of the stairs after Skullhammer, the
   glowing well; **A** to enter. (Done this run; spawn `~(19015,21317,3769)`.)
2. **Grant Push.** Run to the tall **golden Tree-of-Life obelisk** (leaning, west edge
   of the clearing) and **A** → `GAME_F_PUSH_POWER_ACTIVE` + "NORN Novice" achievement.
3. **Open the big door.** PCWorld: "step on a glowing stone circle and pull a trigger
   to open a door." Stand **centred on the big concentric stone circle** in front of
   the beast-head gate, **face the gate**, and **hold RT** (push). The rings light blue
   / sky clears = push fired; the cyberspace big door opens (and the real-world door
   behind Skullhammer opens). The push is aimed in Balder's *facing* direction — if the
   gate stays sealed, walk one step toward it to face it, re-centre on the circle, and
   press RT again (a clean press shows the arm-thrust push stance). Verify the gate
   actually opens this time (earlier attempts lit the rings but never confirmed the
   door swung/passed).
4. **Loot behind the open door.** Walk through the opened big door to the obelisk
   behind it: **Willful Mattock of Vengeance** (Dmg 26, Val 130), **Agression
   Impedance Node**, assorted **Runes**.
5. **Exit cyberspace = "walk into the light."** PortForward *World Serpent*: "Now walk
   into the light, and you will appear back outside." A vertical **beam of light** is
   the exit — walk into it to return to the real Fissure. (`A` at the mossy stone well
   only makes Balder jump; the light, not a button, is the way out, and it likely only
   activates once the door/loot objective is done.)
6. **Real world → next area.** Go through the now-open big door behind Skullhammer →
   outside onto a **snowy bridge** (`w01_05` canal) → Gut Rip + Goblin mob → continue
   the campaign.

Save note: in-cyberspace pause-ring **Save Game is unavailable** (the harness `save`
action reports "could not find Save Game on the pause ring"); the durable resume
artifact is the profile snapshot at
`/home/nick/.local/share/kilo/toohuman-cyberspace-push-20261209`. Reload restores the
Fissure entrance per the save limitation, so replay to cyberspace, then use steps 2–6.
Never confirm QUIT GAME / SAVE & QUIT while the pawn may be wedged.

Local full-walkthrough references (downloaded 2026-12-09, in-repo so they work
offline): `docs/reference/too-human-walkthrough-retro-game.md` (Retro Game
Walkthroughs / Black8704 — complete A→Z, Hall of Heroes → Endgame) and
`docs/reference/too-human-walkthrough-portforward.md` (PortForward, concise, all
five acts). The Hall of Heroes cyberspace well #1 steps above come from both.

## Session 70 — 2026-12-10 (Fissure replay → cyberspace well #1: Troll killed, Push acquired; exit still blocked)

- **p16 launched** from the snapshot `toohuman-cyberspace-push-20261209`. As
  expected, the save restores the **Fissure entrance** `(-23670,-85514,-159)` with
  pre-RM04 flags only — mid-run progress cannot be checkpointed.
- **Harness FIFO input gotcha (cost real time).** Writing steps to the FIFO must be
  **one raw step object per line**, exactly like `drive.py` `send_one` (e.g.
  `{"polls":40,"rt":255}`). Wrapping them in `{"steps":[...]}` is rejected
  (`"expected a polls, wait, observe, action, expect_log, or expect_flag step"`) and
  silently does nothing — which looked like a "frozen/stunned" pawn for a long time.
  Axis ranges: `lx/ly/rx/ry` = −32768..32767, `lt/rt` = 0..255.
- **Climbed the wide east ramp** with `b`-roll + `lx` (dashed z −159 → 1681); reached
  the upper hall (z≈1677) and set `GAME_F_W01_RM04_TROLL`.
- **Skullhammer `0x8211c230` (hp 1530) killed.** Gun alone does nothing (armour). Right
  stick melee (`ry±`, `x`/`y`) chipped 1530 → 903; at the "weakened" phase, jump +
  **fierce attack** (both sticks same direction, held) + mash **A** climbed/damaged it
  (player z peaked ≈1956). Once low, the glowing purple **chest core** became
  gun‑vulnerable: point‑blank **RT** with `ry` up + `rx` sweep dropped 306 → 198 → 0
  (boss vanished). So the damage path was melee → exposed‑core gunfire.
- **SPIDER needs the whole wave.** Troll + all goblins dead but the two copper
  **spider‑mechs** `0x820f8150` were still alive in the lower pit; killing them
  (gun works on them at ~900–1400 range) set `GAME_F_W01_RM04_GOBLINS_CLEARED` +
  `GAME_F_W01_RM4_SPIDER` → the spider‑moment cutscene fired.
- **Glade → Freya → back.** Spider moment teleported to the glade `(25056,8339,-115)`;
  nav NW to stationary Freya `0x821d1588` `(21422,13851)`; she despawns, the vision
  plays, and the run returns to the real Fissure hall `(-18432,-85701,1677)`.
- **Entered cyberspace well #1.** The blue‑lit altar pedestal on the central dais is
  the well; the trigger is finicky — walking onto it while tapping A (a/x/y) near the
  pedestal fired the teleport to `(19015,21317,3769)` (`GAME_F_HOH_WELL_1`).
- **Push acquired.** Nav to the golden Tree‑of‑Life obelisk (west edge). `A` only
  registered once Balder stood fully west at `x≈16481` (≈`16475,21347`) and settled —
  then `GAME_F_PUSH_POWER_ACTIVE` set.
- **Push fired.** Nav to the concentric stone circle in front of the beast‑head gate
  (`~17250,18610`, z 3758); hold **RT** → push stance, rings light blue = the
  **real‑world** canal door behind Skullhammer opens.
- **BLOCKER (same as Session 69): cyberspace exit unresolved.** The golden arch shows
  a path + a bright vertical **light beam** beyond it, but the arch/fence is solid
  (wedges at `x≈17640` / fence line `y≈18250`); the pawn cannot pass through to the
  light, and nav/odometry wedges against the enclosure while the orbiting camera makes
  fine positioning to the light unreliable. The "walk into the light" exit is still
  unlocated/unreachable. The real canal door is now open, so once the exit is solved
  the run continues to `w01_05`.
- **Live process left running for resume:** `bgp_25e6d1d04001akEZDzyYHrXNsA`
  (pid 918260), `/tmp/kilo/p16`, currently `(18072,18277,3758)` in cyberspace with
  Push +   `HOH_WELL_1` + `GOBLINS_CLEARED` + `SPIDER`. Do **not** stop it — in‑run
  progress is not in the save; if it dies, replay from the snapshot (entrance).

### Cyberspace exit SOLVED — clear the canal, new checkpoint (same session)

- **The exit is not the light/tomb; it is "back the way you came" — the well/portal
  lane.** After the push, the pawn was boxed in near the circle/arch. The lesson: the
  low stone ring and ledges only yield to **jump** bursts (`buttons:["a"]`); plain
  walking stalls. Walking/jumping **east along the `y≈21300` lane** from the golden
  Tree obelisk (`x≈16475`) toward the entrance/well (`x≈19015`) is the route. At
  `~(18545,21345)` the next step **transitioned out of cyberspace** into the real
  Fissure hall (`(-18824,-84829,1159)` → z 1681 upper hall).
- From the real Fissure upper hall we continued and **entered `w01_05`**:
  telemetry `checkpoint_map` became **`w01_05_canal01_fountainroom_pers`** (frozen
  canal/fountain room; "Skill Points!" toast; a distant enemy). So the push‑opened
  door behind Skullhammer correctly leads on to the canal.
- **Save limitation broken:** entering `w01_05` made the game **autosave a new
  checkpoint** — `TH1_SaveGame0/savegame.txt` was rewritten (md5 `5fbbfae5…` →
  `3c5181a2…`, mtime 04:14:30) and contains the string
  `w01_05_canal01_fountainroom_pers`. This is the first non‑entrance checkpoint of the
  run. Snapshotted as **`/home/nick/.local/share/kilo/toohuman-canal-entry-20261210`**
  (md5 `3c5181a2…`, plus `player-state-at-capture.json`), so the canal is now a safe
  resume point (no more compulsory full Fissure replay).
- **Nav takeaway:** `jumpnav` (probe‑solve per cycle + `a` jump bursts, ~22–40 polls)
  escapes the low stone ring and covers ground where plain `drive.py nav` wedges;
  camera orbit still requires per‑cycle re‑probe. `savegame.txt` under
  `.../4D5307DE/00000001/TH1_SaveGame0/` is the ground truth for what a checkpoint is.
- Live process `bgp_25e6d1d04001akEZDzyYHrXNsA` (pid 918260) left running, now in
  `w01_05` canal at ~`(-15962,-78547,1681)`.

### Canal level `w01_05` — fights, checkpoints, and the larger room (same session)

- **Level layout found by play.** The canal (`w01_05_canal01_fountainroom_pers`) is a
  long north‑running plaza (world `+y`). Entry `(-15962,-78547,1681)` → goblin mob
  (`0x820f5640` hp~142) → a `0x820f96d0` spider‑mech (hp 582) → themed halls, then a
  **grand staircase down** into a huge carved pit/arena (z 1681→957→~1341).
- **Mob types seen this level:** `0x820f5640` goblins (hp 129–186; some carry a glowing
  orange crystal), `0x82196c70` goblin leaders (hp 162), `0x820f8150` copper mechs
  (hp 852–1116), `0x820f96d0` spider‑mech (hp 582). Gun (`rt:255`) still clears them;
  melee (`x`/`y` + sticks) mops the adjacent ones. Stacks of identical position/hp
  actors are spawn clusters; killing the typed group advances the wave set.
- **Autosave checkpoints now work through the level.** The game rewrote
  `TH1_SaveGame0/savegame.txt` as we progressed:
  - `3c5181a2…` = canal entry (`w01_05_canal01_fountainroom_pers`) → snapshot
    `/home/nick/.local/share/kilo/toohuman-canal-entry-20261210`.
  - `11ac77f7…` = deeper checkpoint, save now also contains `w01_05a_fountainroom_`
    (mtime 05:23) → snapshot
    `/home/nick/.local/share/kilo/toohuman-canal-05a-20261210`.
  So the canal is resumable past the entrance; mid‑room position still lives only in
  the live process.
- **In the large room now (per walkthrough):** after the stairs‑down "larger room" the
  route is: optional cyberspace **well** (skip) → go to the **locked door on the other
  end** with an **item obelisk** beside it → touching the obelisk triggers the
  **Groin Ripper ambush** (Retro walkthrough line 255) → after clearing, a **cube
  switch at the top of the steps (far‑left)** opens the opposite passage to a
  timed **challenge room** (Retro line 266).
- **Where the run was left off.** Went up the grand staircase and along the upper
  hall to the far end (`~(-19540,-57480,1435)`), reaching a **large ornate closed
  double door** at `y≈-57347` — very likely the "locked door on the other end of the
  room." The **item obelisk** that must be touched to start the Groin Ripper ambush
  (which opens that door) was **not yet located/triggered**: walking the door area,
  A‑taps, and proximity produced no ambush (`Groin Ripper`/new enemy spawns) and no
  loot popup. A red‑glowing orb‑on‑pedestal object and stone chests were seen in
  nearby spots but pressing A on them did nothing. Confirmed this room's side exit is
  a timed challenge room (optional), so the obelisk door is the real progression.
  Next steps: identify the actual item obelisk (tall pillar, auto‑activates on
  approach, not the red orb) near this double door, or approach the door from the pit
  floor side; touching it should spawn Groin Ripper + cronies → clear → door opens →
  long hall with the **Grinding Beast** (Skullhammer variant).
- Levels gained this run: 4 → 6 (Skill Points toast). Health lock keeps the pawn at
  ~950 hp through every wave.

### Session 71 — teleport dev hook, canal checkpoint resumed past the blocker, exterior + manual save

- **New dev hook: file-driven teleport.** `port/src/playtest_state.cpp` now watches
  `<state dir>/teleport` (next to `player-state.json`). Writing `x y z` (space or comma
  separated) once, then touching the file, writes those floats straight into the pawn's
  world position (`+0x26c`). This lets objective coordinates be reached directly in the
  canal, where the auto-follow camera keeps flipping camera-relative stick→world mapping
  and plain `nav` wedges on the multi-level geometry. Rebuilt + committed.
- **Canal checkpoint resume works — you must press "Continue Campaign".** Launching
  `session <canal snapshot>` boots to the attract cinematic (a red "Conan moment" vision)
  → main menu showing **Continue Campaign / Character: Test 1**. Selecting Continue loads
  the checkpoint into `w01_05` in real gameplay (not a hang). The opening black screen is
  just the attract/menu sequence.
- **Checkpoint spawns PAST the old fountain-room blocker.** Continue spawns at
  `~(-17088,-63382,1681)` in a dark corridor near two goblin leaders (`vt 0x82196c70`,
  hp162) at `~(-17469,-62723)`. Killed both with auto-target gunfire (`rt:255`). So the
  05:23 autosave had already advanced beyond the ornate double door that stalled the
  prior live run — the obelisk/ambush path need not be re‑solved to proceed.
- **Reached the canal exterior / upper halls.** Teleport probes found valid walkable
  floors (z≈1341) at `(-11518,-58150)` — a spot with an on‑screen **"A" interactable
  prompt** (item obelisk / pickup; A does not set a story flag) — and at
  `(-7628,-53752)` (ornate metal floor grate / machinery). A cycling icy exterior with
  recurring monstrous **face‑monument gateways** connects the halls; `(-17218,-77447,3018)`
  is an elevated (z≈3018) marker whose floor drops to z1681 (no platform there).
  `(-20468,-41320,1980)` is **void** (falls to z≈-1680) — that cube‑switch guess is wrong.
- **Manual Save Game works and was snapshotted.** Pause ring → rotate Down to **SAVE GAME**
  → A → A (YES). `TH1_SaveGame0/savegame.txt` re‑wrote (6144 B, mtime 09:31) →
  snapshot `/home/nick/.local/share/kilo/toohuman-canal-exterior-20261210`. The harness
  `save` action can miss the ring highlight at this spot; manual Down×2 + A×2 confirmed
  the write.

## Session 72 — 2026-12-10 (autopilot tooling; canal walked through the pit arena to the exit door)

- **New autopilot tool: `tools/playtest_autopilot.py`.** A reusable client over the
  interactive playtest FIFO that plays by world coordinates instead of blind sticks:
  each navigation cycle it differentially probes the two stick axes to rebuild the
  camera-relative stick→world basis, inverts it to aim a stick vector at the target,
  and commits a burst; a stall triggers strafe/jump/backoff recovery. `go_to` and
  waypoint `follow` walk the level (no teleport), with `jump=True` to clear lip/step
  drops so it can descend a staircase into a pit and climb back out. Combat helpers:
  `fire` (hold `rt`, auto-targets nearest), `fight_nearby`/`clear_hostiles`, and
  `melee` — melee turned out to be right-stick flicks (`ry`/`rx`), not the face
  buttons; the gun is what actually damages. Inert "downed"/finisher-state mechs
  (`vt 0x82196c70`) keep residual hp and take no damage, so they are excluded. Also
  `interact`, `save`, `teleport`, `recenter`, and a CLI (`goto`/`follow`/`fire`/
  `melee`/`clear`/`interact`/`save`/`tp`/`state`/`shot`).
- **Played the canal `w01_05` with the tool (walked, not teleported).** From the
  checkpoint spawn `(-17088,-63382,1681)` the autopilot went through the demon-face
  doorway, down into the large octagonal pit arena (z 1681→957), fought the goblin
  mob and copper mechs, climbed the far side back to z≈1341, and traversed the upper
  route to the exit-door approach `(-15056,-50098,1350)` — ~10k world units of real
  terrain, including two elevation changes.
- **Encounter validation:** goblin leaders render as downed/inert mechs
  (`0x82196c70`, residual hp, no damage); goblin mobs `0x820f5640` (hp 142–186) die to
  gunfire; copper mechs `0x820f8150` (hp 1020–1116) take gun damage slowly (1116→426).
  The fire-vent patches in the pit are present.
- **Blocker for next session (door logic, not navigation):** crossing the RE-derived
  "big glowing door" threshold (y≈−49580, x≈−15050) did **not** transition the map —
  it stayed `w01_05_canal01_fountainroom_pers` at `(-14939,-49158,1333)`, and the pawn
  wedged in a dark corner. This matches the walkthrough order: the far door opens only
  after the intended sequence (item‑obelisk → **Groin Ripper** ambush → clear → cube
  switch at the top of the far‑left steps → timed challenge room), which the pit cut
  bypassed. Next: return to the ornate-door/obelisk area (obelisk trigger near
  ~(-19104,-54976..-57632), z≈864) and actually run the obelisk → ambush → switch →
  challenge‑room sequence, watching each trigger for breakage.

### Session 72 addendum — reached `w01_06` and the Grinding Beast

- **The canal exit is a walk to ~(-14000,-47793), not a door plane.** After the pit
  climb the autopilot walked the upper route and, at `(-13998.8,-47793.2,1333)`, the
  map changed to **`w01_06_powerstruggleroom_pers`** — a real zone transition by
  walking. The earlier failure at (-14939,-49158) was just not far enough along the
  route; the RE "glowing door" plane was a proxy, the actual trigger is further NE.
- **New zone autosaved.** `TH1_SaveGame0` re-wrote to `w01_06_powerstruggleroom_pers`
  (6144 B, mtime 12:40) and `checkpoint_map` updated live. Durable snapshot taken:
  **`/home/nick/.local/share/kilo/toohuman-canal-w01_06-20261210`** (whole profile).
- **Grinding Beast engaged.** w01_06 opens into the "long hall" boss: a big
  `0x8211c230` brute (hp 1818, boss bar "Grinding Beast") plus two `0x820f8150` mechs
  (hp 1116). Point-blank `rt` gunfire drove the beast **1818→362**, then it entered a
  weakened/invulnerable phase where gun, `ry` melee flicks, fierce both-stick+A, and
  jump+xy+A all did **0** damage and can drift the player off it. Frame time during the
  fight measured ~20 fps-equivalent over a 60-poll burst (includes per-step ack
  overhead, so not a clean regression signal — watch `summary.json` on a `run`).
- **Next:** solve the Grinding Beast weakened phase (target the exposed core with the
  gun while aimed, or the grapple/fierce QTE) to kill it, then continue w01_06 toward
  w01_07; if it will not die, instrument the phase transition in `playtest_state.cpp`.

### Session 73 — Grinding Beast killed; w01_06→w01_07→w01_08 advances

- **Grinding Beast solved (not a bug).** The 362-hp "weakened" floor was not
  invulnerable: sustained point-blank melee right-stick flicks (`ry` ±) combined with
  `rt` gunfire drove it 362→152→dead. The earlier pure-gun/core attempts drifted the
  pawn off the beast; alternating `ry` sweeps with `rt` stayed in range. Loot dropped,
  leveled to 7.
- **w01_06 → `w01_07_deathfromabove_pers`** by walking north along the main floor
  (not the side ledges) from the arena; map changed at `(-15575,-29128,585)` after
  descending z 1333→1053→585. Autosave fired (6144 B) and a durable snapshot was taken
  at **`/home/nick/.local/share/kilo/toohuman-w01_07-20261210`**.
- **w01_07 "death from above" layout.** Courtyard mob (goblins `0x820f5640`) cleared,
  then north through the big door, dropping into a z≈-39..217..615 canyon with a
  **spawner pile of ~20 identical goblins stuck at one coordinate** (dies slowly to
  sustained `rt`; not fatal, likely an emulation spawn-gate quirk worth noting). RE
  (subagent) established the exit: a walk-through trigger band at **y≈-15730, x
  −16000..−14360, z≈600–700**, reached by a **lift** whose frame centers near
  `(-15216,-17030)`; boarding at the ledge lip `(-15004,-17086,~594)`. Standing on the
  lift/lip carried the player across.
- **w01_07 → `w01_08_canal02_liftarea_pers`** triggered at `(-15011,-16580,594)` on
  the lift. Autosave 6144 B (14:36); durable snapshot
  **`/home/nick/.local/share/kilo/toohuman-w01_08-20261210`**.
- **w01_08 canal02 liftover so far.** Large hall mob (copper `0x820f8150`, new blue
  mech `0x82197658`, goblins) cleared at z≈585. Continuing north the floor drops
  (−5400) onto a lower ornate platform at z≈−4803 beneath the **big red chute**; a
  second mech group there was cleared. Layout is a bounded ornate platform (x
  −15700..−14550, y 343..3300) with big circular floor engravings — the Cyberspace
  well is the next objective (opposite the red chute), then the boulder-push to unlock
  the big face-imprinted door, the cubular-switch train platform, and boss **GRNDL-1**.
- **Combat/nav notes:** blue mech `0x82197658` (hp ~170-190) resists gun at point-blank
  in a finisher state — melee `ry` flicks finish it. Godmode held hp≈986 throughout;
  frame time steady, no regression observed.
- **Next:** find and dive into the Cyberspace well on the w01_08 lower platform, finish
  the boulder push to unlock the face door, then ride the train platform to GRNDL-1.

## Session 74 — 2026-12-10 (w01_06→w01_07→w01_08→w01_09; Cyberspace well reached; saved + closed)

- **Grinding Beast finished** (see Session 73): sustained right-stick melee flicks + `rt`
  took 362→152→dead; leveled to 7.
- **Zone march (walked, godmode hp≈986):** `w01_06` main floor → **`w01_07_deathfromabove`**
  at (-15575,-29128,585) after a z1333→1053→585 descent → exit was a **lift** (frame
  ~(-15216,-17030)); standing at the lip (-15004,-17086,~594) rode the lift into
  **`w01_08_canal02_liftarea`** at (-15011,-16580,594) → big hall mob cleared; floor then
  drops −5400 onto a lower ornate platform (z≈−4803) under the **big red chute** → north
  past a walk-through band (-15240,3405) and a door into **`w01_09_c3wellroom`** at
  (-15335,6769,-4801).
- **w01_09 cleared** (copper `0x820f8150`; blue mech `0x82197658` resists gun point-blank
  and needs `ry` melee; goblins). The **big face door** at (-15210,16533,-4982) is
  **locked** until the Cyberspace puzzle is done.
- **Entered Cyberspace via the well.** Trigger is finicky: **walk onto the pad while
  tapping A** (Sessions 68–70). Teleported to the `w01_12_C3_D00_areaC` glade pocket at
  ~(458,2411,4595); the level's teleport pair is glade **(472,2444,4426)** ↔ well room
  **(-13087,14100,-4544)** (both inside the w01_09 level). New flag **`GAME_F_HOH_WELL_3`**
  set; checkpoint flags `CHK_HALL_OF_HEROS_1/2`.
- **areaC layout:** flat grass basin with the mossy blue well. The p20 trace extends
  along increasing X to **(3703,2351,4887)** in X/Y/Z order (step 7686). Follow the
  downhill path from there to find the **boulder→wooden-gate push (RT)** that
  unlocks the real-world face door, then return via the well. The boulder
  location and the route beyond the last captured position still need a live check.
- **Save + close (handoff).** The pause-ring SAVE *did* work in this map:
  `TH1_SaveGame0` wrote 6144 B at 17:17 (md5 `097a972e…`, checkpoint_map
  `w01_09_c3wellroom_pers`). Game stopped cleanly (no toohuman proc). Durable snapshots:
  `~/.local/share/kilo/toohuman-w01_09-handoff-20261210` (full profile with this save) and
  `…-w01_09-cyberspace-glade-20261210` (the same campaign save as the earlier
  `-w01_09` snapshot) plus the `-w01_07/-w01_08` checkpoints. Resume with
  **Continue Campaign** and verify the w01_09 well-room spawn.
- **Next session plan:** re-enter the well (walk onto pad and tap A), follow the path in areaC to
  the boulder, push it into the wooden gate with **RT**, return and descend into the well
  to exit cyberspace, then pass the now-open face door (-15210,16533) into
  `w01_10_SarcophagusEndRoom` (long tram track): switches ~(-15183,23231) / (-14906,24426),
  ride the train to ~(-15176,42789), boss door (-15254,42795) → **GRNDL-1** in
  `w01_11_HOHBossFight` (entry band ~(-15255,46497)).
- **RE tooling:** `/tmp/kilo/re_w0108/` (decompressed w01_08/09/10/11/12 + `rec212.py`,
  `dump.py`, `posscan.py`); `/tmp/kilo/s00_parse.py`. Trigger rows: 212-byte, pos at
  rec+0x54 BE-f32, ext at +0x90; portal sig ext(0,0,50,89).

## Session 75 — 2026-12-10 (offline audit: RPG systems + anomalies; docs + diagnostic fix)

Offline only — the game was **not** launched. Goal reframed by the user: verify
*playability and correctness*, not just progression.

- **Corrected a false assumption.** EQUIPMENT → WEAPONS *does* render in this
  build: `/tmp/kilo/run3_north1.png` (tutorial + legend `A Equip / X Insert /
  Y Salvage / B Back / LB Next / RB Auto-Salvage`) and `/tmp/kilo/run3_equip1.png`.
  But the early Level-1 capture shows an **empty item list**, so "list populates
  with real inventory" is unverified → test with the `w01_09` save (24 items).
  No equip action, stat/damage delta, skill-point spend, or save→reload
  persistence of equipment has ever been verified.
- **Input mapping corrections.** Tab is **Back/close**, not "open equipment"
  (open EQUIPMENT from the pause ring: Start → 6×Down → A). LB is double-bound
  (recenter vs pause vs equipment Next Page). Esc binding is profile-dependent;
  Enter always pauses. Fixed `PORT.md` and `README.md`.
- **Likely unimplemented guest functions** on the RPG UI path (watch for
  `port-discovery`): `0x824F6B98`/`0x824F6BA8` (med-high, `0x824F6Bxx` thunk
  family, likely vtable +0x4C0/+0x4C4), `0x8256F1B0` (low-med), and null vtable
  slots. Registered neighbours at `0x824F6B88`/`0x824F6B48` are already generated.
- **Save format.** Big-endian `TH1` container, magic `0x12345678`, version
  `0x42`, 20-byte guest-validated hash at `0x10–0x23`. SaveGame file offsets:
  level `+0x84`, XP `+0x40c`, skill points `+0x5cc`, skill table `0x410..~0x4b8`,
  item records `~0x900..0x1100`. Several room transitions autosave. The
  earlier Chapter 2 cinematic sequence left the on-disk save at the prior checkpoint.
- **Anomalies.** Goblin pile: 11 actors at one transform for 690 samples, no
  fault and no `port-discovery` in `w01_07` → spawner/AI tick, not a missed
  function (med confidence). Blue mech "gun immunity" is likely a
  finisher/downed can-take-damage gate (`+0x884`); no matching `BulletProof`
  entry in `Config/TH1Combat.ini` (med it is intended, low it is a port bug).
- **Diagnostic bug fixed.** `patches/rexglue-runtime-patches.patch` (and the live
  SDK `command_processor.cpp`) logged `swap_count` for both format args, so the
  "(total …)" value was wrong; now logs only the per-2s window count.
  `swaps_per_2s` is guest VdSwap/2 s, not host FPS (healthy median ~68).
- **New tracker:** `docs/KNOWN-ISSUES.md` — prioritized RPG verification items,
  anomalies, function-hole watch list, save-format reference, and ready-to-run
  harness JSONL recipes (pause-ring paths, equip + damage-delta check).
- **Next:** run the KNOWN-ISSUES verification pass in-game, RPG-1/RPG-2 first
  (does the item list fill and does Equip change damage?), then AN-2/AN-1 with
  damage/AI telemetry, then finish the Chapter 1 finale (Cyberspace boulder →
  face door → tram → GRNDL-1).

## Session 76 — 2026-12-11 (offline handoff and dispatch fixes)

- Registered the four p20 dispatch targets from retail PPC. ReXGlue codegen
  emitted all four registrations and the isolated Linux executable linked.
  The runnable build is under `port/out/dispatch-verification-20261211`.
  Live validation needs the canal and Grinding Beast checkpoints.
- The autopilot reads acknowledgments from the new part of its output log,
  waits for a new position sample after steering probes, and uses right-stick
  melee in `clear_hostiles()`. The runner can capture just milestones and
  now asserts an exact checkpoint map and counts skipped calls by address.
- The [DeepSeek handoff](docs/DEEPSEEK-HANDOFF.md) records the corrected glade
  coordinates, resume profile, RPG check, and Ice Forest save/reload target.

## Session 77 (2026-12-11): equip-thunk root cause; Cyberspace re-entered; well gating found

**Equip bug root-caused (RPG-2).** A-Equip in EQUIPMENT logged `unregistered
function call: 0x8249CBA0` exactly at the keypress and did nothing. Retail bytes
(`81830000 816c049c 7d6903a6 4e800420`) make it a 16-byte virtual-dispatch thunk
for **vtable slot +0x49C** (end `0x8249CBB0`). Registering it alone and rebuilding
(`port/out/equip-fix-20261211`) turned the no-op into a crash: the slot target is
**null**, so the call becomes `0x00000000` and the process dies in
`BaseHeap::Alloc` (launcher exit -5). The enable was reverted to a manifest
comment; the dispatch-verification build remains the safe play build. Next step:
populate/HLE slot +0x49C. Details in `docs/KNOWN-ISSUES.md`.

**RPG-1 confirmed.** At level 7 the WEAPONS list is populated (Ceremonial
Falchion Dmg 5, Engineer's Mace Dmg 5 EQUIPPED, Bounty 2795, Bio Engineer).

**Well gating found (gameplay, not a bug).** Re-entering the C3 well appeared
broken: standing exactly on the pad `(-12746.9,14434.5,-4532.75)` and tapping A
did nothing. The room's encounter was still live (two copper mechs `0x820f8150`
and spider-mechs `0x820f96d0` at the far side). After killing them all (gun for
coppers, melee for spider-mechs; the hp-100 `0x821c6358` wisp at the pad is
harmless/invulnerable), the well unlocked and A teleported us to the areaC glade
`(472,2444,4595)` with `GAME_F_HOH_WELL_3`.

**Progress this session.** Level 8 (skill points pending). Pause-ring SAVE wrote
a fresh `TH1_SaveGame0` (6144 B, md5 `8d8219afba6e5d53ea0e0ff1b90ba1f4`,
sha256 `75362286…`) at the w01_09 checkpoint. Durable profile snapshot:
`~/.local/share/kilo/toohuman-w01_09-cyberspace-20261211`. Frame pacing held
70–91 swaps/2 s with 0 guest faults and 0 `port-discovery` during gameplay.

**Cyberspace exploration.** Followed areaC east: `(3765,2344,4888)` → pond shore
→ north/downhill `(7502,6599,4814)`. The p20 trace ended at `(3703,2351,4887)`,
so the boulder/wooden-gate location remains a live check. Near `(7670,6390)` a
distinct dark boulder sits left of the shore path and a wooden post/gate
structure sits right, but direct east navigation stalls on cliffs/water edges
(the autopilot cannot climb the rock shore). Next: reach the wooden structure
(east side of the basin) and test RT boulder pushes from the uphill side.

**SKILLS screen hard-crashes (new).** Opening pause-ring SKILLS crashed the run:
`unregistered function call: 0x00000000` → `BaseHeap::Alloc` abort (launcher
exit 1), the same null-vtable-dispatch signature as the Equip thunk. EQUIPMENT
at least renders; SKILLS dies during construction. Documented in
`docs/KNOWN-ISSUES.md` as the top RPG portability gap. The Cyberspace run had
already been saved (`8d8219af…`) and snapshotted before this.

## SKILLS diagnostics — 2026-12-11

The p24 game process exited on signal 5 after a null indirect call and a heap
allocation rejection on the same thread. The heap path returns failure. The
old log lacks the SKILLS return address and receiver, so the Equip thunk's
`+0x49C` slot remains a hypothesis for SKILLS.

Rebuilt the SDK runtime with guest-register and guarded receiver/vtable
logging for unresolved calls. The allocator reports the requested size,
page counts, range, and guest LR/SP. The isolated diagnostic build and
reproduction steps are recorded in [Known issues](docs/KNOWN-ISSUES.md).
The game was left for a later live test.

## Observed thunk registrations — 2026-12-11

Registered three retail receiver adjustors (`0x823E3758`, `0x823E4E78`,
`0x823E6978`) and the `FireWeapon` virtual thunk (`0x824F6B58`). Codegen
added exactly those four entries. A synthetic test of the generated bodies
verified each tail target, receiver adjustment, and preserved guest LR.
Staged the Linux build with the SKILLS diagnostics at
`port/out/observed-thunks-20261211`. The mechanic and menu checks remain
for live testing.

## Offline script recovery and save verification — 2026-12-11

The guest CRT setjmp at `0x82EC5460` and longjmp at `0x82A566A0` now use
ReXGlue's native recovery path. Codegen emitted five setjmp and 24 longjmp
sites. A synthetic VM call reached its handler on error and restored the
stack, LR, r31 and the previous handler, including nested calls. The event
switch adapter now survives regeneration through a manifest hook.

The Linux build in `port/out/script-recovery-20261211` includes the existing
runtime diagnostics, optional script logging and a guarded Equip probe.
The generated delegate and type-check path passed synthetic tests for
trace, dispatch and rejected targets. The SKILLS and Equip outcomes still
need a live test. See [Known issues](docs/KNOWN-ISSUES.md#offline-menu-recovery-build-2026-12-11).

[Offline checks](PORT.md#offline-checks) also cover live actor bounds,
interrupted playtest commands, saved-log reports and TH1 digest validation.
All sixteen bundled save containers matched. Changes inside the used region
failed verification while a padding-only change passed. No game was launched.

## Campaign1 overnight run and live verification — 2026-12-12

The overnight run reached the third well and remained in Cyberspace. Save &
Quit completed, both save containers passed validation, and Continue resumed
at the Level 8 well-room entrance. The third-well flag did not persist.

Registered the missing virtual call at `0x824F6BC8` and enabled guarded Equip
dispatch by default. On a copied profile, changing equipment and spending
one skill point survived a cold restart. The rebuilt port completed 298
steps without guest faults or unresolved calls. All five offline tests
passed. See [campaign1 verification](docs/KNOWN-ISSUES.md#campaign1-verification-december-12)
for remaining script errors, coverage limits and replay details.

## Session 78 — 2026-12-13 (well #3 boulder push: real Push VFX, boulder moved; state preserved, game closed)

Fresh run on the `port/out/campaign1-20261212` build (profile
`~/.local/share/kilo/toohuman-campaign1-20261212-102810/final`). Re-entered
the w01_09 well #3 glade (areaC) from the well room and worked the
boulder→wooden-gate puzzle.

- **RT pose clarified.** The "arm thrust out" pose seen earlier when holding
  RT is the **gun-aim** pose, not the Norn Push. The real push dislodges
  objects and plays a **green-ribbon shockwave VFX**. This is why many prior
  RT attempts appeared to "push" yet moved nothing. The push only has an
  effect when the pawn is positioned/facing correctly; a plain RT tap while
  idle does not roll the boulder.
- **Push plate located.** The `0x6691420f stride=356` well-pad rec6
  `P=(6134.1,6268.7,4946.1)` renders as the visible **concentric-ring disc
  with blue flame wisps** on flat ground; the pawn can stand on it. This is
  the "glowing stone circle" analogue for this glade.
- **Boulder moved.** The cracked, cyan-glowing boulder perched on a ring of
  flat cut slabs at ~`(5650,6250)` was displaced by a westward-facing push
  fired from near the plate (green VFX). Verified by walking a straight line
  through `(5650,6250)` afterward with no collision. Its post-push position
  was not re-located reliably.
- **No objective flag changed** (still the same 12 flags; no new boulder/gate
  flag). The wooden dead-tree gate (~WNW, see trigger below) and the ornate
  carved gate by the plate were not confirmed opened/smashed.
- **RE pointers for the retry.** Trigger volumes `0x63df772e stride=276` at
  `z≈4909.1` include centres `(4813,6328.2)`, `(6018.7,7876.9)`,
  `(4358.7,7876.9)`, `(6473,6328.2)` etc.; `(4813,6328.2)` sits WNW of the
  boulder and matches the dead-tree wooden gate, i.e. the boulder is meant to
  be rolled **west** into it. A plain round boulder also sits near the
  concentric plate (~`5850,6570`); whether it or the cracked rock is the true
  target is unresolved.
- **Harness limitation (cost real time).** `_axis_basis()` performs a 4-way
  ±S differential probe; on restricted ground (on the plate disc, or pressed
  against the boulder/slabs) the probes barely move the pawn, so the returned
  basis is tiny/noisy and `_solve`/`go_to`/manual walkers **drift and
  oscillate**. `teleport()` does not set facing, and the right stick is inert
  in cyberspace (no camera control), so "stand centred on the plate, face the
  boulder, clean RT" is hard to execute. A future fix is a non-probing facing
  method (e.g. read the pawn's yaw from telemetry) so the push can be aimed
  deterministically.
- **Final state:** pawn `(4832.0,6170.2,4773.8)`, map `w01_09_c3wellroom_pers`,
  health 1003, 12 game flags (`…HOH_WELL_1`, `…HOH_WELL_3`,
  `…PUSH_POWER_ACTIVE`, the RM04 set, etc.). In-cyberspace menu **Save Game is
  unavailable**, so the run was preserved with a full profile snapshot at
  `~/.local/share/kilo/toohuman-w01_09-boulderattempt-20261213` (resume doc in
  its `RESUME.md`). The background playtest/emulator process was stopped; no
  game processes remain.

**Next (on resume):** from the snapshot, find the displaced boulder in the
basin, get east of it, and push **west** toward the `(4813,6328)` trigger /
dead-tree gate until the flag changes and the wooden gate opens; then check
the ornate `face` gate and leave cyberspace via the "walk into the light"
lane. Consider adding pawn-yaw telemetry to make push-aiming deterministic.

## Third well solved on a copied profile — 2026-12-13

Session 78's snapshot resumed at the w01_09 room entrance, before the
encounter. I used the playtest health lock and walked in. A second wave
appeared on the approach. After clearing the room, I walked up the stairs
and pressed A at (-12716,14408) with the interaction prompt visible.
Jumping directly ahead in an earlier run left the prompt missing.

In Cyberspace I used the development teleport to (6134.1,6268.7,4946.1).
The pawn settled at Z 4806.424. I set the pawn rotation copies at +294
and +2A0 to target 182.2° and read 182.197° at +288. One RT press for
11 polls started the rolling rock and face-door cutscene. The object
at the original disc coordinates (vtable 822242E0) moved to approximately
(4166,9405,3988). The game still showed 12 flags. There was no need to
chase the rock or make a second push.

I returned to (472,2444,4595) with the development teleport and pressed
A to exit. I repositioned in front of the lit door at (-15210,15800,-4860)
and walked through to Y 17237. The checkpoint changed to
`w01_10_SarcophagusEndRoom_pers`. The 205-step run had zero guest faults
and zero unresolved calls. Save Game wrote the campaign container.

The autopilot now supports [world facing](PORT.md#world-facing-in-development-sessions).
The solve used a debugger to test the two rotation fields before both
were wired into the native command. No flags or gate state were edited.

Both save containers passed check_save. A cold reload of another copy
started at (-15164,17174,-4881) in w01_10 with GAME_F_HOH_WELL_3 intact.
Use `~/.local/share/kilo/toohuman-w01_10-sarcophagus-20261213/final`.
Its sibling RESUME.md has the session command and evidence. The rebuilt
autopilot reached 182.214° in place and 90° via tp --yaw on the reload.

The earlier run that skipped part of the encounter logged four unresolved
calls. One target was a retail secondary-interface thunk at 826158C0.
I added its eight-byte range to the manifest after the live test.
Regeneration and a synthetic type query verified the receiver adjustment.
The other three targets looked like invalid pointers and remain unresolved.
The final build in `port/out/well-facing-20261213` passed all eight offline
tests. The extra thunk has only been tested offline.

## Session 79 — 2026-12-14 (w01_10 tram → GRNDL-1 arena reached; boss is inert)

Resumed the `w01_10_SarcophagusEndRoom_pers` checkpoint at
`(-15164,17174,-4881)`. Cleared the mech group at the base of the brick
staircase (reached LVL 9) and worked out the navigation model that had blocked
earlier sessions: **`face` sets pawn yaw but not the camera; a `recenter` (LT)
snaps the camera behind the pawn, after which `ly+` walks straight in the faced
direction.** `go_to` thrashes badly in the z≈-5021 pit/crystal channel and the
tram dock, so straight `face`+`recenter`+forward bursts (and jump-walk,
`buttons=["a"]` with varied sticks) are the reliable primitives there.

Walked the brick staircase on the north side of the pit up to the tram deck
(z rises -5021→-4660→-4370; the deck holds at z≈-4365). The tram platform was
boarded incidentally (a `go_to` thrash stepped us onto the moving rail at
y≈33967) and carried the pawn north `y 33967→46436`, through the boss door, into
**`w01_11_HOHBossFight_pers`** — the first time the port has reached GRNDL-1.
The documented switch/ride points are still the switches ~`(-15183,23231)` /
`(-14906,24426)`, door `(-15254,42795)`, entry band ~`(-15255,46497)`; we did
not clearly "push a switch" (the platform patrols and can be boarded), but the
heads-up health bar shows the encounter engages regardless.

The autosave wrote `w01_11_HOHBossFight_pers` at the entry band. A clean cold
reload from that save (profile snapshot
`~/.local/share/kilo/toohuman-w01_11-grndl-20261214`) spawned at
`(-15264,46509,-5236)`; walking north through the big arch reaches a large
**circular arena** whose far end holds the dormant brass construct, **GRNDL-1**.
Approaching it raises the green boss health bar and reticle (`frame-0010`).

**Blocker — the boss is inert.** Over sustained melee (`ry` flicks), gun, and
`Y`/`LB`/`RB`/`LT+RT` attempts the boss bar never left full (~667 px measured
from the bottom bar), `damage_events` stayed 0 (it never grabs/attacks), and its
body traps the pawn at `(-15219,50680,-5195)` (only vertical jump-walk escapes).
Exactly two `port-discovery` unregistered calls appear as the arena loads:
`0x823E3CD8` and `0x823E1B18` (shared `r3_vptr=0x820E63F0`, slot
`+0x49C→0x82509658`). The multi-hour `w01_10` run logged none, isolating them to
the boss spawn. This is the primary lead: the boss init calls unimplemented
guest methods, which no-op, leaving it dormant. Full repro + register context in
`docs/KNOWN-ISSUES.md` (AN-8, §4).

Evidence: `/tmp/kilo/campaign5/run/frame-0008.png` (arena/dormant boss),
`frame-0010.png` (engaged, full bar), `frame-0026.png` (still full after all
attacks). Engaged-state snapshot:
`~/.local/share/kilo/toohuman-w01_11-grndl-fight-20261214`.

**Next:** disassemble the retail bodies of `sub_823E3CB8` and `sub_823E1B08`.
The two missed calls are *interior* offsets (`0x823E3CD8 = sub_823E3CB8+0x20`,
`0x823E1B18 = sub_823E1B08+0x10`), so a computed branch is resolving
mid-function. Do **not** simply re-add `0x823E3CD8–0x823E3F30` to the manifest:
Session 28 tried that community fix and the binary stalled before VdSwap / hit
CP packet overflow, so it was reverted. Find the true branch target and replay
from the snapshot to see GRNDL activate and take damage. The pause radial
selection is still broken, so the LVL 9 skill points cannot be spent yet.

## Session 80 — 2026-12-14 (GRNDL-1 soft-lock fixed: two virtual-base adjustor thunks registered; boss defeated; Chapter 2 Aesir reached)

**Symptom.** The `w01_11_HOHBossFight` arena loaded with 2 unregistered guest
calls, `0x823E3CD8` and `0x823E1B18`, and GRNDL-1 stayed inert and invulnerable
(AN-8).

**Root cause.** Both addresses sit in gaps between already-generated adjustor
thunks. An isolated codegen probe (a copy of `port/toohuman_manifest.toml` with
a temp out dir, without touching the real manifest or build) decoded both as
12-byte virtual-base adjustor thunks:

- `0x823E3CD8`: `lwz r11,-4(r3); subf r3,r11,r3; b 0x824D5B40`
- `0x823E1B18`: `lwz r11,-4(r3); subf r3,r11,r3; b 0x824D5BB0`

Both tail targets (`sub_824D5B40`, `sub_824D5BB0`) were already generated
functions. The original 8-byte decode (`end=start+8`) cut off the tail branch;
codegen truncates at the `b`.

**Fix.** Added ONLY the two exact 12-byte entries to
`port/toohuman_manifest.toml` under the receiver-adjusting-thunks section:

- `[entrypoint.functions."0x823E3CD8"]` with end `0x823E3CE4`
- `[entrypoint.functions."0x823E1B18"]` with end `0x823E1B24`

The Session 28 broad range `0x823E3CD8–0x823E3F30` had stalled the binary;
these minimal 12-byte entries do not. Regenerated codegen and rebuilt
`toohuman`. The build trap re-confirmed: run `tools/install_runtime.sh`
(installs patched runtime sha `19a7e966…`) before rebuilding `toohuman`,
otherwise the build links against the stale Dec 8 SDK runtime.

New play build: `port/out/grndl-fix-20261214` (with `SHA256SUMS`):
`toohuman` sha256
`c6499e92d10095217b8b3ef83a164b94bf28dd45c70006b85f389d7f5a210e78`,
`librexruntime.so` `19a7e966c160fd96dfa39dca4b821148e2b7965b324812ddb6da58d10d98009c`,
`librexgpu-xenos.so` `77776ceb713e66efa4024a12e1c80d67f49b1191dbc42616040efed022d45180`.

**Evidence / verification.** Loaded the `w01_11` fight snapshot in an
interactive playtest session (`--telemetry --lock-health`). Zero
`port-discovery`/`port-equip` lines and zero guest faults for the whole run.
GRNDL-1 now activates: it attacks the player (player `damage_events` climbed
26 → 8544, health lock kept HP at 1021) and appears in telemetry as actor vt
`0x821aa368` with max HP 23934. Defeated it with a melee + `rt` gun loop; boss
HP tracked 23314/23934 → 0.

On kill the flags set were `GAME_F_GRENDEL_KILLED`, `GAME_F_LEAVING_W01`, then
`GAME_F_HALL_OF_HEROES_DONE`, `GAME_F_W00_AIRPORT_DROPSHIP_ARRIVING`; checkpoint
flag `CHK_HALL_OF_HEROS_3`. The game autosaved at the transition
(`savegame.txt` 8192 B, only 74 bytes differ from the pre-kill save; sha256
`1ea15999c60c5f4a27c4e5a3b2d024114f00aedbdf7933436718540713f08f22`; map string
still `w01_11_HOHBossFight_pers`). Durable snapshot:
`~/.local/share/kilo/toohuman-ch2-aesir-20261214`. Reload from that snapshot
resumes in the Chapter 2 Aesir arrival cinematic (Aesir landing pad coords
around `(-1304, 26750, -134377)`), so the post-boss transition loads cleanly
with 0 faults/unregistered calls. Evidence frames/logs:
`/tmp/kilo/campaign6/run/frame-0104.png` (GRNDL active),
`/tmp/kilo/campaign6/run/frame-0524.png` (post-kill Aesir),
`/tmp/kilo/campaign6/run/logs/launch-3hm5m5hk/toohuman.log`.

**Prevention / tooling note.** Under heavy unrelated host load (load avg ~40 on
16 cores) the guest swap rate fell to 2–20 swaps/2s, and `tools/launch.py`'s
boot verifier (5 consecutive VdSwap reports with ≥10 swaps) timed out. Added an
env override in `tools/launch.py`: `TOOHUMAN_MIN_SWAPS` (default 10, unchanged).
Also made a local copy of the Aesir snapshot with `resolution_scale = 1` (the
original snapshot remains 2x) to speed the slow cutscene; the Aesir arrival
cinematic is long (~25 min at the reduced frame rate).

## Session 81 — 2026-12-14 (Chapter 2 Aesir Airport: RPG persistence verified, level layout mapped; repeated exits traced to playtest step timeout)

**Chapter 2 interactive + RPG check.** Resumed the Chapter 2 Aesir snapshot
(1× `resolution_scale` copy for speed) through the long Aesir arrival
cinematic into interactive `w00_05_AesirAirport_pers`. The pause ring works
there: EQUIPMENT equipped `LVL 8 Strong Long Staff of Ensnaring` and SKILLS
allocated Bio Engineer points (`Idunn's Touch` 8/8, `Warrior of the Battle-Oar`
4/10, `Warrior of Tyr's Way` 3/10; 6 points left; achievement `First Step
toward Destiny` 5G). Player level 9. Manual save wrote
`TH1_SaveGame0/savegame.txt` sha256
`f1c758e39163aafb2243b61fb45551a2ac07e778c75ffb57d32f20dbec62ed09`; a cold
reload spawned at `(-1296.986, 27310.652, -88545.336)` playing with the
equipment/skills intact. Durable snapshot:
`~/.local/share/kilo/toohuman-ch2-skilled-20261214`.

**Aesir Airport layout (for the central-hall route).** Spawn is on the upper
walkway at `z≈-88545`; the circular glowing landing pad is at `z≈-88600`. The
raised parapet/rim (`z≈-88570…-88521`, e.g. `(-2050,26800)`) is decorative and
dead-ends. The narrow strip with green glass panels / “001” kiosk at
`z≈-88545` is separated from the patterned floor by a wall at `x≈-2940` for
`y≈27370–27690`. The lower plaza is at `z≈-88677.7` around `(-1300, 26440)`;
continue south to the terrace at `(-1315, 25733, -88678)` and steps south
(`z≈-88727`, around `(-1298, 25123)`). The **wide ramp on that lower terrace
is the intended route up into the central hall** (not yet walked). Key
screenshots: `/tmp/kilo/campaign7/run/frame-1503.png` and `frame-1524.png`
(terrace + ramp up-left to white building doors), plus
`frame-0833/0837/0951/1117/1324.png`. A blue item obelisk and a directory
orb/terminal are visible in the plaza/terrace area. Walkthrough reference:
`docs/reference/too-human-walkthrough-retro-game.md` lines ~365–440.

**Repeated exits root-caused (tooling, not a game bug).** Several sessions
ended with “Window closing, shutting down…”. Corrected the earlier
external-Xvfb-kill hypothesis: `tools/playtest.py` input steps default to
timeout `max(20, polls/15)` seconds. With unrelated host load around 20–40 and
swap full, the guest dropped to ~2.5–10 fps; `Session.go_to` bursts up to
`polls=70` (campaign7 was pending 54 polls, campaign8/9 70 polls) exceeded the
20 s step timeout, so the runner aborted the session and closed the game
gracefully. No game crash or guest fault was involved. Pending fix before the
next long navigation run: add an explicit `timeout` field to input steps in
`Session.move`/scripts and cap bursts at ≤12–20 polls; `go_to` also overshoots
on ramps (campaign9 jumped `y=27311 → 23613, z=-88882`). All `campaign7/8/9`
sessions were closed and verified gone (no `toohuman`, `playtest.py`,
`launch.py`, or `Xvfb` processes remain). Evidence log:
`/tmp/kilo/campaign9/run/logs/launch-3cl0sn3n/toohuman.log`.

**Tooling docs/fixes.** Added `TOOHUMAN_XVFB` override in `tools/playtest.py`
(default `Xvfb`) for a uniquely named Xvfb binary on shared desktops (local
copy `/tmp/kilo/xvfb_th`); `tools/launch.py`'s `TOOHUMAN_MIN_SWAPS` override
from Session 80 is now documented in `PORT.md`. Updated `README.md`,
`PORT.md`, `docs/KNOWN-ISSUES.md`, and `docs/DEEPSEEK-HANDOFF.md` to the
current Chapter 2 resume point.

## Session 82 — 2026-12-15 (Chapter 2 Hub → Docking Bay → Ice Forest; manual save cold-reloads playable Ice Forest)

**Progress.** Resumed the Chapter 2 lobby snapshot and completed Feasting Hall
(`GAME_F_AES104`), Heimdall's Office (`GAME_F_W00_AIRPORT_DROPSHIP_LEAVING`),
and the return to Aesir Hub (`GAME_F_GOING_TO_W02`). Mapped the correct
Docking Bay route from the Hub directory orb: **north** through the Aesir-logo
elevator alcove at `(-1804, 22248, -88880)` onto the curved bridge/ramp,
continuing north to the Airport lower plaza at `(-1266, 26448, -88677.7)`
(matching Session 81's layout). The east-side metallic corridor at
`x≈82..1300, y≈15717..14880` instead descends to a deep obelisk chamber (lift
at the far end returns to the corridor). The Hub directory map overlay marks
Docking Bay 1 east of the Hub icon; in this Hub plane that route is north.
`GAME_F_GOING_TO_W02` was already set; checkpoint map still read
`w00_10_AesirJunctionRoom_pers` while physically in the Airport plaza.

**Ice Forest transition.** Approaching the dropship on the plaza triggered the
departure cutscene (top-down ship view; new flag `GAME_F_AES099`; crude
telemetry coordinates/camera values during cinematic). The cutscene completed
into `w02_00_Tree_Forest_c_pers` at `(108926.2, 67158.8, 83.0)` with Ice Forest
intro frames and then playable combat. Evidence: `/tmp/kilo/ch2-run5/run/frame-13336.png`,
`frame-13340.png`–`frame-13347.png`; run5 log
`/tmp/kilo/ch2-run5/run/logs/launch-7n08jukq/toohuman.log`.

**Manual save + cold reload (AN-7 resolved).** After clearing the first Ice
Forest combat, the pause ring exposed Save Game; the harness `save` action
found the option but missed the confirmation signature, so the dialog was
confirmed manually with `A`. Save wrote `TH1_SaveGame0/savegame.txt` SHA-256
`1579aebdfebde86be5fffddde202c00ef3e4fd630e464c80244e969fc34b2433` at
`(106934.1, 67208.1, 102.0)`, snapshot
`~/.local/share/kilo/toohuman-ch2-iceforest-20261215`. Cold-started a new
session from that snapshot (`/tmp/kilo/ch2-run6`), pressed START → Continue
Campaign; it loaded to `playing` in `w02_00_Tree_Forest_c_pers` at
`(108973.5, 67238.0, 90.0)`, health `1072/1072`, Level 9, with enemies, HUD,
and movement verified (frame `0016.png`); reload log
`/tmp/kilo/ch2-run6/run/logs/launch-932eg_zh/toohuman.log` has zero guest
faults, unregistered calls, or `port-discovery` lines.

**New log finding (AN-9).** The run5 departure cinematic logged one
`[port-discovery] unregistered function call: 0x82EBE340 guest_lr=0x82EBBF70
guest_sp=0x706CF770 r3=0x0151DB04 …` at 2026-12-15 15:52:12, ~16 s before the
first Ice Forest cutscene frame. No guest fault followed, gameplay and the
cold reload worked; track for disassembly/registration if it recurs.

**Tooling/docs.** Kept the `Session.move` explicit-timeout and `go_to`
burst-cap fixes with regression tests in `tools/test_offline.py`. Updated
`README.md`, `PORT.md`, `docs/KNOWN-ISSUES.md` (AN-7 resolved, AN-9 added), and
`docs/DEEPSEEK-HANDOFF.md` to the Ice Forest resume point.

## Session 83 — 2026-12-15/16 (Ice Forest `w02_05_Tree_Forest_pers` to upper terrace; internal arena explored and saved)

**Progress from the rung2 snapshot.** Resumed
`~/.local/share/kilo/toohuman-ch2-iceforest-rung2-20261215` (save SHA-256
`53ff23457aca9b7129306bc884396447dfc62fd6768ca45908396798226641c5`). It loaded
to `playing` in `w02_05_Tree_Forest_pers` at
`(-117150.12,-24072.611,16358.916)`, health `1155/1155`. Cleared the first
landing wave, which autosaved `503a4921524f0d83008c8cc38e6531d7762140dd00d6bec7b299833f2ece74d6`
at 2026-12-15 23:54:46; continued through the red-mirror plaza, bridge wave and
fire-arena encounter (two copper mechs plus a dormant dark elf), chased/killed a
far `0x82104180` actor, and climbed the purple-beam pylons to the upper terrace
at `(-133159,-35751,17796)`. Cleared the terrace spider and golden-warrior
wave, then checked the dome walkways, closed gate, broken bridge/purple-beam
platform and hull/lift doorway. Evidence frames/logs are under
`/tmp/kilo/ch2-run9/run/`.

**Internal arena entry and exploration.** At the hull doorway
`(-134312,-36167)` melee triggered a green A prompt; pressing **A** teleported
the player to `(-204424.3,222368.6,30086.3)`, an internal arena whose geometry
and spawn coordinates match `w02_arena01_pers` (spawn record in
`w02_arena01_pers` 0x71ce3cf2 rec1). Cleared the golden-warrior wave
(`0x820f5640`, ~25 kills); telemetry then consistently reported zero hostiles
in the area. Explored the hall, circular arena, tree-base octagonal/medallion
platforms, outer floor, raised orange bridges and blue doorway/portal areas.
Attempted push interactions at `0x6691420f` rec0 `(-200349,224377)`, the
medallions at `(-201913,223395)`, and the tree-base medallion
`(-199997,222747)` with RT holds/yaw sweeps; the pawn stayed in gun-aim pose
and no VFX/cutscene/flag change occurred. Tried the west hall blue doorway near
`(-205018,222438)` (boundary around x `-205035`) and the side-room doorway
near `(-204273,222137)` with walking, jumping and **A** taps, plus **A** on the
pads; no map transition occurred. `checkpoint_map` remained
`w02_05_Tree_Forest_pers` throughout.

**Offline map-package findings.** Extracted-package scans under
`/tmp/kilo/re_w0205`, `/tmp/kilo/re_w02c3`, `/tmp/kilo/re_w0104`,
`/tmp/kilo/re_w0109` and `/tmp/kilo/re_w0112` show:
- `w02_arena01_D00` has two `0x6691420f` records at
  `(-200349.453,224377.016,30214.777)` and
  `(-196125.891,223375.5,31901.496)`; `w02_arena01_D01`–`D03` each have one at
  `(-200437.453,225208.562,38892.797)`. `w02_arena01_DC01` has six
  `0xc647956e` records, including the west doorway at
  `(-205018.69,222438.08,30149.36)`. `w02_arena01_D00` also has 723
  `0x63df772e` trigger volumes; `0x247af574` is absent from the arena maps.
- `w02_c3_*` packages contain lush forest/cyberspace art and materials,
  `0x247af574` records in `w02_c3_C00` (7), plus `0x6691420f` pads in
  `w02_c3_art`, `w02_c3_art_areaC` and `w02_c3_section05/11_art_D00`. This
  supports a working hypothesis that the internal room reached through the
  terrace door is a secret arena (`w02_arena01/02`) rather than the story
  cyberspace map (`w02_c3`); this has not been verified in-game. Re-verify the
  upper-terrace well/door route on the next run instead of repeating the arena
  doorway attempts.

**Save, exit and log findings.** The pause-ring Save Game action again returned
`could not verify the Save Game confirmation` while leaving the English
confirmation dialog open; pressing **A** confirmed it. The save wrote
`w02_05_Tree_Forest_pers` at `(-204429,222140,30114.5)`, yaw `118.185°`,
health `1155/1155`, 32 game flags (checkpoint flags `CHK_HALL_OF_HEROS_1..3`),
SHA-256
`714a5d0489304d1fbb254785c26a164a7f15b2905adb77f09c339482cbb02eeb`
(mtime 2026-12-16 17:15:17 -0500). Final telemetry is preserved at
`/tmp/kilo/ch2-run9/player-state-at-close.json`. The full profile was copied to
durable snapshot `~/.local/share/kilo/toohuman-ch2-iceforest-arena-20261216`
with the run9 log; run9 playtest/game processes were stopped and confirmed
gone. A cold reload of this arena save has not been tested and is the first
check for the next session.

Run9 (10,358 steps) had zero guest faults and 7 unregistered `port-discovery`
calls (AN-9's `0x82EBE340` recurred once at the 23:54:46 autosave transition;
six new addresses are tracked as AN-10 in KNOWN-ISSUES). No code changes were
needed; docs updated.

## Sessions 84–86 — 2026-12-16/19 (Ice Forest descent, arena gates, Cyberspace well; AN-9/AN-10 thunk fix)

**Arena save reload and hidden terrace chamber (run10).** Cold-reloading
`toohuman-ch2-iceforest-arena-20261216` (save `714a5d04…02eeb`) spawned at the
start of `w02_05_Tree_Forest_pers` at
`(-117150.12,-24072.611,16358.916)`, health 1155, so the saved position inside
the internal arena did not persist. Re-ran the landing wave, red-mirror plaza,
fire-arena bosses and purple-beam pylons to the upper terrace. Revisited the
ornate hull wall at `(-134267,-36301)`; attacking it with melee opened the
hidden-well chamber shutter (the barrier had been closed in the fresh reload),
but the well behind it at `(-134651,-36665)` remained unreachable because the
`GAME_F_IF_ARENA_5_DONE` arena portal is already complete in this profile.
Entering the chamber triggered the hidden checkpoint and autosave
`0b7628e7…6150`; snapshot `toohuman-ch2-iceforest-well-20261217`. Cold reload
of that autosave spawned at `(-134110.31,-36332.07,17779.14)` on the terrace.

**First lower-arena attempt and runtime fix (runs 11–12).** Followed the Ice
Forest main route west across the terrace bridges to the circular platform at
`(-142493,-34952)` (its disc is a teleport destination from the well source,
not a forward launchpad). Descended the long south-canyon path and cleared the
canyon waves, but the lower arena's first pass hit stuck/invulnerable behavior:
some `0x820f5640` enemies stayed at `damage_884=0`, the player became frozen
near `(-132368,-38144)`, and the logs recorded new `port-discovery` calls
(`0x825051F8` on `0x820f5640`, `0x8235C2D0/E0` on `0x82105460`,
`0x82529290/A0/B0` on `0x821060c8`, `0x826527C0`, `0x8266BB18`, plus AN-9
`0x82EBE340`).

Subagent disassembly found all nine addresses were instruction-exact
thunks/stubs whose tail targets already existed: AN-9 `0x82EBE340` (r3
adjustor), `0x8235C2D0` (vtable dispatch `+0x818`), `0x8235C2E0`
(`ATH1DarkelfLeaderPawn` name accessor), `0x825051F8` (virtual wrapper setting
`+0x908` then dispatching `+0x818`), `0x82529290/A0/B0` (vtable dispatch
`+0x980/+0x974/+0x978`), `0x826527C0` (setter), and `0x8266BB18` (vtable
dispatch `+0x68c`). Added the exact minimal ranges to
`port/toohuman_manifest.toml`, regenerated codegen, and staged build
`port/out/iceforest-thunks-20261219` (`toohuman` SHA-256
`693ea6517700f1a11ac103c8ebecbd795ba3a065bd07583bf8551afb9254c238`);
`tools/test_offline.py -v` passed 10/10. The fix controls `damage_884=1`
windows: the Darkelf Leader (`0x82105460`) is vulnerable during its slam
animation, and the golden `0x825051F8` wrapper resets the gate.

**Fixed-build run13 — lower route to Cyberspace (run13).** Resumed from
`toohuman-ch2-iceforest-bridge-20261219` (save
`3f662590…da85`); cold Continue spawned at `(-139040,-33322,17770)` in
`w02_05_Tree_Forest_pers`, health 1174. Cleared the platform wave (5×
`0x820f5640` + `0x82196288`), the canyon trail waves, then the lower arena:
killed both Darkelf Assault Pawns (`0x821060c8`) and the Darkelf Leader
`0x82105460` (HP 3826→0 after baiting its slam/vulnerability; the red
forcefield gate at `(-132207,-37949)` opened once the arena was clear). Followed
the lower ring west; at the second red gate near `(-140806,-34674)` cleared
6 Ice goblins (`0x82197658`) and 6 Exploding goblins (`0x82196c70`) — note
`IGNORE_VTS` in `playtest_autopilot.py` omitted `0x82196c70`, so they had to be
targeted explicitly; used gun bursts, reload, dodge/roll and Ruiner to avoid
ice freeze. The gate opened and the route continued through ring nodes
`(-141687,-34182)` → `(-142092,-34322)` to the lower source pad
`(-143710,-34345,16080)`. Stepping on the pad teleported to the well platform
at `(-145960,-33346,17470)`.

At the well platform, pressed **A** at the blue basin `(-145976,-32457,17727)`
and entered Cyberspace (`GAME_F_IF_WELL_1` set); skipped the intro cutscene
with B. Explored the Cyberspace clearing: blue well basin at
`(9068,5022,96)`, ground item obelisk at `(6336,3124,-64)`, blue push tree at
`(7200,4432,179)`, and the rune pad around `(6704,3296,-3.4)`. Attempts to
hold **RT** on/near the pad produced push stance and a brief tree zoom/VFX, but
the tree did not fall and no bridge/push-gate completion flag was set yet.
Manual save confirmed via pause ring **SAVE GAME → A** wrote
`50c9ec4460946bda41cebad5047bfdd357880cba8c7bef21d3e971b6b6905925`
(mtime 2026-12-19 12:24:34 -0500) with player in Cyberspace at
`(6690.5588,3187.9873,-8.4724)`; snapshot
`toohuman-ch2-iceforest-cyberspace-20261219`. Game processes were stopped and
confirmed gone.

Run13 (4,436 steps) had **zero guest faults** and **zero occurrences of the
AN-9/AN-10 addresses**; two new unregistered calls logged at 11:04:52 during
Cyberspace entry/transition: `0x823E5140` (vptr `0x820E9380`) and
`0x823E3CD0` (vptr `0x820E9478`, guest_lr `0x825D26E0`). Tracked as AN-11.
No further code changes beyond the manifest thunks were needed.


## Sessions 87–90 — 2026-12-19/20 (Cyberspace push solved, w02_07 arenas, final-gauntlet wave, autopilot target fix)

**Cyberspace cold reload and tree push (run15).** Reloaded
`toohuman-ch2-iceforest-cyberspace-20261219` with the
`port/out/iceforest-thunks-20261219` build. Cold Continue spawned at the
`w02_05_Tree_Forest_pers` checkpoint `(-139040.11,-33322.45,17769.83)`,
health 1174, and dropped the live `GAME_F_IF_WELL_1` flag until the well was
re-entered, confirming AN-6 again. Replayed the platform wave, canyon waves,
lower arena, second red gate, lower source pad, story well and Cyberspace, and
picked up the Cyberspace item pillar (`Striking` rune; the HUD later showed
`Inventory Full`). On the rune pad at `(6459.98,3199.29,-1.58)`, calling
`face_toward(6016.4,2880.4)` and tapping **LB** to recenter the camera, then
holding **RT**, produced the push stance, a tree zoom and a white flash
(frames `4390`–`4392`); the cyan-cracked tree toppled and left a broken stump
(`frame-4393`–`frame-4395`). **The tree-push puzzle is solved.** No new
game flag changed (`GAME_F_PRE_CONAN_BRIDGE` was already present from Chapter 1
and is not the Ice Forest bridge flag). Exiting via the blue basin returned to
the `w02_05` well platform area.

**Back through w02_05 to w02_07.** From the well platform the next launchpad
(`(-145027,-32413)` record point) led to the arrival pad at
`(-142493,-34951,17671)`. Walked the northern deck and circular arena, cleared
a 6-goblin wave (`0x82103798`), followed the curved bridge into the large inner
room, cleared its `0x821060c8` / `0x8219dad8` enemies, then stepped onto the
purple-cross elevator trigger near `(-150338,-44398,17908)`. The lift rose to
**`w02_07_Tree_Forest_pers`** at `(-150941,-44026,22370)`, health 1192.
Inside `w02_07`, cleared the first circular-arena grunts and both named bosses:
**The Cruel Death from the Dark** (`0x82105460`, HP 4004) and **Spine Breaker**
(`0x8211c230`, HP 3640). Melee only registered reliably when the camera was
recentered behind the pawn (`LB`) and the pawn faced the target; Death from the
Dark died to repeated melee combos. Spine Breaker stopped losing HP around
HP 522 under melee, then took point-blank gun sweeps (`RT` + `ry`/`rx`) down to
0. Entry autosave `33847c51…` was snapshotted as
`~/.local/share/kilo/toohuman-ch2-iceforest-w0207-20261220`.

**Southern arenas, launchpads and final-gauntlet wave.** Followed the hub
walkway nodes to launchpad `(-153997,-53796)` (records store pads ~100 units
below the walk surface), which teleported to `(-154209,-59372,22319)`. Cleared
the 13-enemy arena: **Waster of Skulls** (`0x8211c230`, HP 3337), **Rending
Fire** (`0x8211b1d8`, HP 3640), and grunts (`0x82103798`, `0x821060c8`). After
the last grunt chase around `(-157085,-63523)`, walked to the next launchpad at
`(-159087,-62214)` and landed at `(-167723,-59860,23685)`; cleared two
`0x82104180` (HP 1178/1080) and stepped on launchpad `(-170911,-59156)`, which
teleported to `(-175555,-58320,22350)` and then `(-176981,-57785,22349)`.
That landing autosaved `171594c2d7c4eccf7f62ae353e5cad310cff25e9157b5e99edf07c22a7487aaa`
(snapshot `toohuman-ch2-iceforest-w0207-south-20261220`). Cleared the first
final-gauntlet wave (8 hostiles including another `0x8211b1d8` HP 3337,
`0x821060c8` and `0x82103798`), setting
**`GAME_F_IF_VALKYRIE_PRT2_DONE`**. Followed the hall nodes
`(-178906,-59286) → (-179369,-59842) → (-179398,-60380) → (-179804,-60919) →
(-180670,-61457) → (-180712,-61991) → (-180598,-62527) → (-180835,-63065) →
(-181118,-63603)`, then worked down to the lower corridor and west toward
`(-182400,-61320,22533)`; no further enemies spawned. Manual pause-ring save
wrote `329e2324be22c2190548c5097b06e4aba7c17d9840c289abdb4d82f852dd39a2`
at `(-182415.5,-61274.4,22397.1)` with `GAME_F_IF_VALKYRIE_PRT2_DONE` set;
snapshot `toohuman-ch2-iceforest-w0207-gauntlet-20261220` (cold reload not
yet tested). The remaining route continues toward the item obelisk and the
end-of-path elevator to the next level.

**Autopilot fix.** `tools/playtest_autopilot.py` had `0x82196c70` in
`IGNORE_VTS`, but that vtable is `ATH1GoblinMeleePawn__Exploding`, an active,
damageable Ice Forest enemy (not an inert finisher prop). `IGNORE_VTS` is now
empty so `hostiles()` targets exploding goblins normally; discovered during
run13 and fixed/tested in run15.

Run15 (10,136+ steps continuing from the Cyberspace save) logged **zero guest
faults** and two `port-discovery` unregistered calls: AN-11 `0x823E5140`
recurred once at 03:06:10 (Cyberspace transition), and new `0x823E6968`
appeared once at 04:48:28 (`guest_lr=0x824E912C`, `r3_vptr=0x82147EB8`),
tracked as AN-12. No fault followed either call. Manual save via the pause
ring (**SAVE GAME → A**) was verified by a changed save hash; the harness
`save` action still reports it cannot verify the English dialog. Run15 game,
playtest and keeper processes were stopped and confirmed gone after
snapshotting.

## Session 91 — 2026-12-23 (w02_07 cold reload, upper-arena lift, weapon swap, Ruiner; cells unresolved)

**Cold reload of the gauntlet snapshot and southern re-clear (run16).**
Launched `tools/playtest.py session` with `port/out/iceforest-thunks-20261219`
from `toohuman-ch2-iceforest-w0207-gauntlet-20261220` (`--telemetry
--lock-health`, output `/tmp/kilo/ch2-run16`). Title flow (logo → START →
Continue Campaign) loaded the save with health 1211, `checkpoint_map
w02_07_Tree_Forest_pers` and flags retained (`GAME_F_IF_VALKYRIE_PRT2_DONE`
present), but the pawn spawned at the map checkpoint
`(-168690.1,-60048.7,23663)` rather than the saved dead-end
`(-182415.5,-61274.4,22397.1)` — checkpoint respawn, not the manual save
position. Cleared the respawned platform pair `0x82104180` and the southern
landing wave (Rending Fire `0x8211b1d8`, 3× `0x821060c8`, 4× `0x82103798`)
with melee. The friendly wisp `0x821c6358` (HP 100) correctly stayed
non-targeted by `FRIENDLY_VTS`.

**Retraced to the east-arm lift.** Walked (no teleport) the hall nodes
`(-178906,-59286) … (-181118,-63603)`, confirmed the earlier
`(-182415,-61274)` ledge is a dead-end with no route onward, then walked back
north along the north arc and east-arm nodes to the lift at
`(-178728,-58202)`. Stepping onto it rose z 25543 → 27442 → 28105 onto the
`w02_07` upper level at `(-178667,-58857,28105)`: the four-cell arena of the
walkthrough, with 19 hostiles listed (`0x82105460` Cruel Death from the Dark,
`0x8211c230` Spine Breaker, `0x8211b1d8`, `0x821060c8`, `0x82103798`,
`0x8210eae0`/`0x8219dad8` HP 452).

**Combat mechanics verified in the arena.**
- `0x8211c230` HP 1060: pure melee was slow/erratic, but aimed `RT` bursts at
  860 killed it (HP 801 → 57 over 10×24-poll bursts; auto-aim turned to it).
- `0x8211b1d8` stalled at HP 665 under ordinary melee, then the **Finisher**
  (LS + RS same direction held, `ly≈30000/ry≈±30000`, polls 14) dropped it
  665 → 435 at close range.
- **Ruiner (RB)** finally connected at the center swarm (frame `9707`):
  one activation did ~1.9-2.0k AoE to every target in radius — `0x82103798`
  2869→998, another `0x82103798` 3003→1214 (at ~780), `0x82105460`
  4004→2215 — and depleted the star gauge; it had no effect while the combo
  ring showed 0.
- Melee with `face_toward` + **LB** recenter + alternating `ry` flicks finished
  the weakened center wave: `0x82103798` (998/1214), the `0x82105460` boss
  (to 0) and a second `0x8211b1d8`; the arena then held only a distant
  `0x821060c8` (HP 232 at 3693). Gunfire at 3.7 km did not reduce its HP
  (auto-aim locked it, bullets presumably out of range); at ~1 km an aimed
  `RT` burst did damage.
- **Inventory Full** toasts appeared repeatedly at the arena center and SW rim
  (10/10), blocking pickup of dropped loot cylinders (several green/white item
  drops visible on the floor).

**Equipment swap works in the live save.** Pause ring → EQUIPMENT (remembered
highlight; one B backs out one level, so closing the equipment screen takes
two B presses and the pause ring screenshot must be checked before reading
`player-state`). The WEAPONS screen lists weapon types down the left column
(swords, staves, hammers, pistols, rifles, cannons) and the inventory carousel
along the bottom. Equipped in turn (all showed `EQUIPPED` in the bottom pane
and changed the model):
`Engineer's Alloyed Rifle` LVL1 Dmg 1 → `Strong Particle Rifle of Growling`
LVL8 Dmg 7 → `Stout Mechanized Cannon of Toughness` LVL11 Dmg 19 (Ruiner:
Jormungand's Passing) → `Stout Support Rifle of Explosion` LVL11 Dmg 16
(Value 690, Ruiner: Asgard's Fist). Item list included 7 rifles (e.g. `Ancient
Rifle of Ensnaring` LVL7 Dmg 9, `Strong Alloyed Rifle of Slowing` LVL8 Dmg 6,
`Willful Hybrid Rifle of Patching` LVL4 Dmg 3) and a `Stout Mechanized Cannon
of Toughness` LVL11 Dmg 19. Left-column navigation is D-pad Up/Down; Right
cycles items.

**Energy cells — unresolved.** Recon on `/tmp/kilo/re_w0207` found the eight
`0x62e25602` records (stride 400, class unchanged) ringed around arena center
`(-184263,-57394)` at radius ≈6.9-7.05k, z ≈28376 (center offset approx
`(-188394,-63107,28356)` after yaw; local tuple word36-38 `1024/425/550`,
word63 `500`, word42-44 `-100/-30/-20`). The hall cell `rec15`
`(-189141.05,-60078.43,25358.15)` uses the same class with `128/64/64` and
`174`, co-located with `0x3dc78115/0xc89133a3/0x4eb2c9c1/0xf7b8c776`; arena
cells have no colocated class records. No `0x63df772e`/`0x6691420f`/`0x247af574`
hit box or "destroy 4" record exists at arena cells (nearest triggers are
sector/wave volumes ~900+ away).

Attempted destruction produced **no visible cell break, no new flag and no
new checkpoint** (still `CHK_ICE_FOREST_1`): 40×24-poll bursts with the Dmg 1
rifle at the hall cell (plus ~20 melee swings at its drums from the closest
approach, blocked at ~330 from center); 77×36/40-poll bursts with the Dmg 19
cannon and ~30×24-poll bursts with the Dmg 16 rifle at the SW arena cell
`(-188294.5,-63077.4,28376)` from 1.0-1.2 km, including `RT` + `ry=+12000/
+26000` direct up-aimed fire and `RS`-click reload cycles; `face_toward+LB`
kept yaw on the cell bearing (215°) for 18+ bursts while only the distant
`0x821060c8` (3693) periodically stole auto-aim. One 8-burst window switched
yaw after the burst where the cell could have died; subsequent tests kept
holding yaw 215, so destruction is not confirmed. After the 07:05 save, went
to the SW rim slab itself (221 units from its record XY, directly under the
red-slit buttress at `(-188215,-62914)`): 4 bursts `RT+ry=32000` (straight-up
direct fire), then 32 bursts `RT+ry=12000` from the arena side ~1.8 km away,
plus 8-burst elevation sweeps `ry=3000/6000/10000/16000` from 1 km — still no
visible break, explosion, flag or checkpoint, though the purple/white tracer
streaks were clearly crossing the rim structure. Also tried a full-gauge RB
at the SW cell at ~1 km (no visible event; Ruiner's radius may be too small,
and the combo ring read 0 there). Hypotheses: (a) elevated target/core needs
manual aim the current harness doesn't achieve (`RT` shots hit the lower
hull/slope), (b) the cell's durability/damage handling or scripted destruction
is missing/broken in this build, (c) cells need a different attack (Ruiner
inside radius / Fierce). The four-cell trigger (upper plate crash, enemy flow
stops) was therefore not reached. Done in this run: moved from gauntlet
snapshot through lift to the upper arena, cleared two arena waves, upgraded
and saved equipment.

**Manual saves, final close and snapshot.** Pause ring → SAVE GAME → A → YES
wrote `TH1_SaveGame0/savegame.txt` (10240 B) and `TH1_UserProfile/savegame.txt`
at 07:05:26 local; save SHA-256
`10a700062032c9705475c5deba428cf825bdae8001fb028de1f65711275de003`.
Profile snapshot: `~/.local/share/kilo/toohuman-ch2-iceforest-4cell-20261223`
(player state `(-187474,-62499,28101)`, health 1228, LVL 15, Dmg 16 rifle
equipped). Further cell probing (below) was done without a break, then a
second manual SAVE GAME at 13:39:23 local (SHA-256 `cc052e1c…f7fb75`) and
finally **pause ring → QUIT GAME → A → "SAVE & QUIT / Are you sure…" → A
(YES)** at 13:41:49 local wrote the final save SHA-256
`c28e43bcaf566fdca6c2a2131db5c7bf4128bcdbe31cc4f675182b0ab4c4cece` and
returned the app to the title logo. The playtest/background session was then
stopped; `pgrep` confirmed no `toohuman`, `playtest.py session` or `Xvfb`
processes remain, leaving the PC free. Final snapshot:
`~/.local/share/kilo/toohuman-ch2-iceforest-4cell-final-20261223` (same
profile contents; `player-state-at-save.json` recorded from the last playing
step at `(-187465.47,-61423.39,28099.23)`, health 1228, flags
`GAME_F_IF_ARENA_5_DONE`/`GAME_F_IF_VALKYRIE_PRT2_DONE`/`GAME_F_IF_WELL_1`,
checkpoint flags `CHK_HALL_OF_HEROS_1..3` + `CHK_ICE_FOREST_1`).
Log: `/tmp/kilo/ch2-run16/run/logs/launch-z7e352qn/toohuman.log`, **zero guest
faults**, five `port-discovery` unregistered calls: AN-11 `0x823E5140` again
at 05:20:39 (during the first RB press, frame `6832`; later RB at `9707`
applied full Ruiner damage), AN-12 `0x823E6968` at 05:22:25 plus new sibling
`0x823E6970` at 05:22:24 (`guest_lr=0x825CCA40`, `r3_vptr=0x82147EB8`,
slot 49c `0x829C81D8`), new `0x823E4828` at 05:49:21 (right after unpausing
with the new equip; `guest_lr=0x8261C778`, `r3_vptr=0x820ED738`, slot 49c
`0x823E3420`), and new `0x826C1DC8` at 06:10:26 (during the mech fight;
`guest_lr=0x8270BB70`, `r3_vptr=0x82231F90`, slot 49c `0x826C0420`, r3
`0x46273F08`, r4 `0x832B9B4C`, r5 `0x20`). Tracked as AN-14.

### Offline research after close — energy cells (2026-12-23, game closed)

Two offline research passes (web walkthroughs + map/XEX RE; game not running)
explained the four-cell arena and narrowed the failed cell tests to **aim /
hit routing rather than a missing damage/script path**.

**Walkthrough consensus (four-cell arena).** The energy cells are the large
cylindrical canisters/pillars holding up the roof, spaced around the outer
edge/rim of the circular arena (IGN: "large canisters lining the arena";
Fandom: "power canister type things holding up the roof … around the outer
edge"). Guns are the stated method ("Shooting them works best, so equip your
best rifle/pistols" — Freeola; IGN: "shoot and destroy the large canisters");
no weak point, lock-on trick, weapon class or hit count is mentioned. Destroy
4 (of 8) → roof/upper plate crashes on the enemies and the flow stops
(Freeola, TrueAchievements), then the center item obelisk and the large red
gate. The Death Blow hall cell is a wall-mounted "giant machine along the back
wall" (melee or guns). No forum reports of cells refusing gunfire; sources:
walkthrough.freeola.com/game/99261/xbox-360/too-human.html,
toohuman.fandom.com/wiki/Arenas/_Secret_Areas,
trueachievements.com/a24534/unstoppable-ice-forest-achievement.

**RE: cell class, hitbox, damage and 4-cell script.** `0x62e25602` resolves to
`SK_ChunkTH1DestructableObj` (native `ATH1DestructableObj`, class-name getter
`0x8240aeb0`, factory `0x82410498`, ctor `0x8240c650`, base vtable
`0x82152488`; LootObj subclass `0x82151f80`, physics subclass `0x82152948`).
The serialized 400-byte records mirror `TH1DestructableObjResource`:
`record +0xfc` is **health** (500 for ring + hall cells). Each ring record's
part array is the paired type-0 blob at D00 `0x1ee57c` (16×0x68): ring cells
0–7 have **part health 500, AABB ±128** (a ~256-unit cube at the record
position, i.e. z 28248–28504 centred at 28376 — not the huge buttress), mesh
`0x08ae4530`, material `0x74a2652d`, flag word +0x20=1; hall rec15 is
500 HP/±256/mesh `0x404f878a`; lower rec8–11 500 HP/±64; rec12–14 800 HP
z -256..175.
`ATH1DestructableObj` vtable: Tick `0x8240d700` (`+0x104`) calls death
`0x8240d998` (`+0x458`) when actor `+0x790<=0`; part damage
`0x8240dc38` (`+0x454`) clamps/subtracts from part +0 health and actor
`+0x790`, fires Destroy/Hit effects and sets flags; `+0x450=0x8240db48`.
Death `0x8240d998` → `0x82411970` activates attached `CSeqEvent_Used`
(`USeqEvent_Used`, class 0x82410e10) nodes — confirmed 8 ring cells each own
one event (record IDs rec0 `2c68a8e9` `(-185429,-50515,28392)`; rec1
`de55dcb7` `(-189962,-53385,28368)`; rec2 `1eb26234`
`(-191135.5,-58578.4,28376)`; rec3 `e0c119cd` `(-188294.5,-63077.4,28376)`;
rec4 `3b5dfdf6` `(-183096.5,-64265.4)`; rec5 `b050fe58`
`(-178587.5,-61429.4)`; rec6 `d7ec7af4` `(-177368.5,-56221.4)`; rec7
`1d350130` `(-180230.5,-51684.4)`). Each event drives a per-cell
`SeqCond_Increment` + Gate → Interp (camera shake/ToggleCombat/etc.), and
each Interp feeds master `SeqCond_Increment 1a2eca3d` linked to `SeqVar_Int`
`Var0=0`, `Var1=4` (threshold); 4 increments → master output ToggleCombat,
all interps/gates, child sequence `1cd7de03` (camera interp `9e18e3cf`,
camera actor, Delay → ModifyProperty → Teleport, `TH1SeqAct_GameFlags
c99f99f9`), with Wwise events
`Play_w02_00_destructable_sheild_generator_personal`,
`Play_w02_00_destructable_debris_large`, `Stop_w02_00_shield_generator_MED`,
`Play_w02_07_troll_roof_moment_podium_start/impact`. So the destruction and
4-cell trigger path is intact in the data; exact `SeqCond_Increment`
`>=`/`==` semantics and the GameFlags payload still to decode.

**Hit/damage routing research (2nd offline pass).** `TargetModifierDestructable
=10000.0` (`Config/TH1Combat.ini`; per-weapon-type entries 1..19, 0 for None)
is an **aim-assist target-score modifier**, not a damage multiplier:
`0x8261ce40` loads the config tables into `ATH1BalderPlayerController`
(`+0xb00..b90`), `0x8261d380` reads the value and `0x8261d398` stores it at
`+0xb60`; the config comments define `Total Score = distance + modifiers`, so
+10000 strongly makes auto-aim avoid destructibles. Gunfire damage to a
destructible only happens through the `TRG_System` contact/overlap pipeline:
`0x8292a28c` dispatches owner vtable `+0x270` → `0x8240ea28`/`0x8240d360` →
slot `+0x454` `0x8240dc38`, i.e. a weapon projectile (`ATH1ProjectileAssaultSlug`
vtable `0x820c4c54`, Heavy `0x820c4cac`, Pistol `0x820c4ce0`) must overlap the
part proxy (`part+0x60`, box ±128 around the cell center) and resolve through
`TRG_System`; there is **no separate auto-aim/lock-on damage channel** for
cells. Ring cells' gates are permissive (`Role +0x3c0=3`, part `+0x60/+0x64=0`,
`+0x774=0x3ff`, +0x790=500), so 0x8240dc38 passes its role/part/health checks
once a real contact arrives. Gun range is script-driven: `GunTargetRangeScale`
is 2.37 (Assault Slug) / 2.84 (Heavy Slug) with a ~1000-unit base suggested by
live data (enemy at 3693 unaffected, at ~1 km damaged); `TargetRange_Glassgun
=5000.0` only for Glassgun. Aim/free-aim is UnrealScript state
(`CTH1BalderPlayerControllerRangedState` vtable `0x820d8f90`,
`HeavyRangedState` `0x820d909c`, `HeavySlugRangedState` `0x820d90fc`,
`CTH1BalderPawnAttackRangedState` `0x820c4ad8`, camera-look
`CTH1BalderPlayerControllerCameraLookState` `0x820d920c`; properties
`bFreeAimLeft/Right`, `fvFreeAimTarget0/1`, `fvAimLocation0/1`
`0x821e4184..0x821e42a8`) — the actual LB-hold+RS pitch mapping lives in
script bytecode not the XEX.

**Corrected implication.** A functional 500-HP part with a 256-unit hitbox
exists at z≈28376; our bursts missed it: auto-aim never targets cells
(TargetModifierDestructable), and the camera stayed level while the cube is
275 above the floor. Next live test: stand ~400–800 units from a cell (well
inside assault/heavy gun range), **hold LB + right stick to free-look the
camera upward until the reticle is visibly on the canister**, confirm visible
impacts, then fire multiple short RT bursts (500 HP needs several Dmg 16/19
hits; `TargetModifierDestructable` does not scale damage). If impacts land
but health does not drop, inspect the projectile/attack `TRG_Object` `+0x40`
attack-mask `& 0x3ff` and the `TRG_System` contact. Tools from this research:
`/tmp/kilo/xex_image.bin` (VA = file+0x82000000), `/tmp/kilo/xexdump`,
`/tmp/kilo/type_map.tsv`, `/tmp/kilo/skchunk_map.tsv`, decompressed packages
`/tmp/kilo/aw0207/`, `/tmp/kilo/aw02global/`.

**AN-14 thunks decoded offline; manifest entries staged.** The three new calls
are exact 8-byte `addi r3,r3,imm; b target` receiver adjustors sitting in
codegen gaps, with targets already generated (plus the earlier AN-11/AN-12
ones, which were also still absent from the manifest):
`0x823E5140` (`3863ffcc 4bf55c44`, -0x34 → 0x8233AD88),
`0x823E6968` (`38630080 480efe4c`, +0x80 → 0x824D67B8; owner+0xba4=2 if
owner+0x39c==2), `0x823E6970` (`38630080 480efe74`, +0x80 → 0x824D67E8;
sets owner+0xba4=1), `0x823E4828` (`38630094 482537d4`, +0x94 → 0x82638000;
indexed event/registry bookkeeping), `0x826C1DC8` (`3863fff8 4bffbe3c`, -8 →
0x826BDC08; observed r4 equals singleton 0x832B9B4C so effectively a no-op
on that path), plus `0x823E6978` already present. Exact minimal ranges added
to `port/toohuman_manifest.toml` (ends addr+8 each). **Codegen + staged
build done offline (game stayed closed):** re-ran preset configure in
`port/out/build/iceforest-thunks-20261219` with explicit
`-DCMAKE_CXX_COMPILER=$HOME/toolchains/llvm-shim/clang++-20` and
`-DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"` (the cache's release-flags entry
was empty; a first rebuild emitted an unoptimized 254 MB `toohuman` /
`.ltext` 137 MB — with `-O2` the replicated function `sub_8240DC38` returned
to the old 0x4de-byte size and the binary back to 141 MB, so any later
rebuild **must** pass the -O2 release flag explicitly). `toohuman_codegen`
wrote 14 files/465 unchanged; `toohuman`, `check_guest`, `check_save` rebuilt
(binary contains `sub_823E5140/6968/6970/4828/826C1DC8` symbols),
`tools/test_offline.py` 10/10 OK. New staged runtime:
`port/out/iceforest-thunks-20261223` (`toohuman` SHA-256
`16ae89223bbf0beb2c8afc017b17eccaf94aeb4480dc188b29c0025da5550a0b`);
old `iceforest-thunks-20261219` left untouched for fallback. Live
verification of AN-11/12/14 absence still pending the next session.

**4-cell gate + success flag decoded (3rd offline pass).** `SeqCond_Increment`
is native `CSeqCond_Increment` (getter `0x82863520`, vtable `0x82274bb8`,
evaluator slot `+0x54` = `0x8293cbc0`; deserializer `0x8293cd58` loads
increment `+0x80`, counter `+0x78`, threshold `+0x7c`). Evaluation adds
increment to the linked Int var, stores it, compares against the threshold,
and emits five outputs in order `<=, >, ==, <, >=` (object offsets
`+0x1c/+0x44/+0x6c/+0x94/+0xbc`). Master node `1a2eca3d` has increment 1,
Var0=0, Var1=4 and only the **`==` output** wired (hash `60eb9319`, 18
targets incl. child sequence `1cd7de03`), so it fires **exactly once on the
4th cell completion**; increments 5–8 hit `>` and cannot retrigger it.
`TH1SeqAct_GameFlags c99f99f9` (vtable `0x8216b328`, execute `0x8264f890`;
input0 sets / input1 clears; record word15 is the enum index) has word15 =
`0xe3` = **227 = `GAME_F_TROLL_BAY_ROOF_COLLAPSED`** and all child outputs
target input0, so the roof-crash event **sets `GAME_F_TROLL_BAY_ROOF_COLLAPSED`**
(visible in `game_flags` telemetry!) — concrete success signal after 4 cells.
Child success sequence normal path: camera actors `791375e7`
`(-187957.4,-53242.7,29103.2)` / `6755816f` `(-184600.6,-56279.7,28120.3)`,
Delay `8bcb0582` → ModifyProperty `1b92df42` → Teleport `28653749` to
PlayerStart `8bb8a5a2` `(-185261.1,-56353.6,28170.9)`; alternate path
(`GAME_F_DISABLE_INGAME_MOMENTS` set) teleports to `8d00eb26`
`(-190628.6,-55856.7,28170.9)`.

**Attack-mask gate.** In `0x8240d360`, at `0x8240d3f4`: `r11 = actor+0x774`
(destructible accepted attack mask), `r10 = source+0x40` (hitting
projectile/attack mask), `and. r11,r11,r10`; if zero, damage is zeroed before
`0x8240dc38`. Ring cells have `+0x774 = 0x3ff`, so any of bits 0–9 passes.
Native ctor/descriptors don't initialize `source+0x40` (TH1_TRG_Object ctor
`0x82330160`; slug descriptors `0x8222d228`/`0x8222e098`/`0x8222ea38`), it is
set at runtime by weapon/attack setup; exact player-slug default mask could
not be decoded from XEX. So the primary suspect remains camera aim/collision;
if a visible impact still yields no damage, inspect the projectile/attack
`+0x40` runtime mask (`& 0x3ff`).

## Session 92 — Ice Forest live run: roof arena, w02_08, hidden arena, w02_09 (2026-12-24)

**Live run18** uses staged build `port/out/iceforest-thunks-20261224` (first
`CellsJson` extension only; its engine pawn-list scan returns `cells: []`).
The expanded manager-based `CellsJson` build `iceforest-thunks-20261224b`
(toohuman SHA `219bf388…e97877`) is staged but **not yet live-validated**.
Run18 session dir `/tmp/kilo/ch2-run18/run`, FIFO
`/tmp/kilo/ch2-run18/stdin`, harness log `/tmp/kilo/ch2-run18/out.log`.
Health lock was active; player finished at LVL 17 / HP 1266.

**Arena control corrections (live).**
- **LT is not free-look.** `LT partial + right stick up` triggered
  `Slaughtering Fist` and locked targeting/camera. `LB+right stick` is the
  camera free-look chord (`ry>0` pitched the camera up); right-stick alone
  performs melee/attack flicks. LB recenter only works cleanly when the pawn
  is stationary; issuing `face` while coasting from movement makes it circle.
- Successful roof-cell recipe: stand on the arena floor with the cell
  unobstructed (kill visible enemies so they do not steal aim), face the cell
  xy, recenter, then hold **`RT=255, ry=32000` for ~320 polls**. Confirmed
  destroyed drums for `rec5`, `rec4`, `rec3`; `GAME_F_TROLL_BAY_ROOF_COLLAPSED`
  fired immediately after `rec3`, so a fourth earlier cell (likely `rec6`) was
  also destroyed. The huge horizontal cylindrical drums are the cells; the
  vertical orange-ringed towers are background/buttresses.
- `RB` (Ruiner) is highly effective against grouped weak enemies and armored
  `0x821060c8` (typically ~600–900 AoE, depleted then recharged via kills).
  `0x821060c8` and blade `0x82197658` need right-stick melee flicks up close
  once gunfire stops damaging them. Spider/boss `0x82105460` died to repeated
  right-stick melee loops (`s.melee(n=3..4)`).

**Completed progression.**
- Roof collapse teleported player to `(-190295,-56015,28088)`; center item
  obelisk touched (drops: `Myomer Reticulation Mask of Ventilation`, `Silver
  Skull Staff of Effectiveness`; inventory full so not picked up). **Large red
  gate / exit is on the southwest rim**, not the inner platform. Follow the
  outer rim to path nodes around `(-190800,-60825)` → `(-191488,-61150)` →
  `(-191837,-61334)` onto the bridge; continued via w02_07 nodes 18..164.
- Crossed into `w02_08_Tree_Forest_pers` at `(-198072,-64264,27797)`
  (autosave `b2fd4e6d…13c0c`). Cleared w02_08 main-path waves: 12 grunts → 9
  grunts → 3 blade dark elves → 7 grunts → spider boss `0x82105460` (4963 HP)
  + grunts at launchpad. Stepped on launchpad `(-209520,-72400)` and landed
  on upper platform `(-213487,-75120,29164)`.
- Upper platform: cleared 3 enemies, touched item obelisk at
  `(-214654,-76440,29292)` (drops; inventory full), cleared path waves (14
  grunts at node68; 5 including boss at red gate; 16 more after crossing red
  gate). Found hidden-room entrance: sealed metal door with **A prompt** at
  `(-214254,-80169,z29170)`; tap A faded to hidden instanced arena at
  `(-204423,222315,30086)` (map stays `w02_08`, coordinates y≈+222k are dynamic
  arena space).
- Hidden arena is **`w02_arena01`**, a multi-floor wave minidungeon (not a
  floor-level roof puzzle):
  - 7 elevated `e2d34920` spawners at z≈34720 are not shootable from below;
    cells on the floor are irrelevant/upper-tier props.
  - Cleared floor1 waves, then stepped on east lift `(-193992,222181)` to
    upper floor z≈34356. Cleared two upper waves (including `0x820f96d0`,
    `0x821060c8`); west lift `(-202432,222218)` then auto-rose to floor3
    z≈38812.
  - Cleared floor3 waves (17 weak grunts, then mixed `0x82103798` /
    `0x821060c8` / `0x820f8150` / `0x821004b0` / `0x820f96d0`; ~47+ loops).
    Floor3 launchpad is at `(-200759,224878,z38826)`; reaching it requires
    walking the outer ring (direct path blocked by launchpad enclosure wall)
    around via nodes 102→…→56→…→67→pad. Pad arcs to top floor
    `(-201989,223041,40231)`.
  - Top floor bridge from `(-201923,222468)` heads east to reward room; wave
    of `0x82105460` (5168) + 2×`0x82103798` + `0x8219e498` cleared. Reward
    obelisks at x≈-191.5k..-191.0k, y≈221.9k..222.9k, z≈40320–40360; touch
    center obelisk (auto-saved). **`GAME_F_IF_ARENA_8_DONE`** is now set.
  - Return/exit: walking west to the spawn/bridge area near
    `(-204770,222351)` auto-teleported outside to w02_08 near the door
    `(-213615,-80064,29170)`. (Top bridge has a hole near x≈-196.4k that
    drops back to floor; taking a shortcut north-east after node198 dropped
    us to floor1.)
  - Snapshot after completion: `toohuman-ch2-w0208-arena8done-20261224`,
    save SHA `229756e8…e59d`.
- Resumed main path: second w02_08 item obelisk at
  `(-217545,-86816,z29139)` (top marker `(-217533,-86735,29283)`; prompt
  base is the lower coordinate). Followed nodes 64 → 81 → 82 → 84 → 83 into
  the ice-tunnel bridge and up the ramp; cleared wave at node81 (17 grunts),
  node84/83 (29 enemies incl. `0x82196c70`/`0x82103798`), four `0x82103798`
  elites at nodes 91/90, and the exit squad at tunnel mouth. Jumping across
  the gap past node90 at `(-218586,-122071)` triggered
  **`w02_09_Tree_Forest_pers`**; **`CHK_ICE_FOREST_2`** added, autosave
  `66d16df1…f4b9`. Snapshot `toohuman-ch2-w0209-start-20261224`.
- w02_09 progress: cleared first landing wave (11 grunts) around node53
  `(-218983,-122786)`; walked to circular arena center
  `(-218998,-125635,z31269)`, where the center platform rose and revealed the
  horizontal double-drum energy cell. No hostiles currently spawned; cell not
  yet destroyed. Video evidence: `/tmp/kilo/ch2-run18/run/frame-19209.png`,
  `frame-19214.png`; current screenshots
  `/tmp/kilo/ch2-run18/w0209_circle_center.png`,
  `/tmp/kilo/ch2-run18/w0209_centercell_b1.png`.
- Manual-save caveat: run18 loaded old `SAVE_CONFIRMATION` pattern. At
  w02_09 center `s.save()` returned `could not find Save Game on pause ring`
  and left the **SAVE & QUIT** dialog open; never press A on that dialog.
  B cancelled it. Earlier manual saves at w02_07/w02_08 succeeded after
  `s.save()` + `A`; the patched `SAVE_CONFIRMATION` on disk applies only to
  new processes.

**Snapshots created this session (profile dirs under
`~/.local/share/kilo/`; savegame SHA-256):**
- `toohuman-ch2-iceforest-4cell-done-20261224` — `d4f00914…91d4` (before
  center obelisk; roof collapse set)
- `toohuman-ch2-iceforest-afterbridge-20261224` — `b2fd4e6d…13c0c`
- `toohuman-ch2-w0208-bossdone-20261224` — `cdd91a15…1fc06`
- `toohuman-ch2-w0208-arena8done-20261224` — `229756e8…e59d` (includes
  `GAME_F_IF_ARENA_8_DONE`, exterior return position)
- `toohuman-ch2-w0209-start-20261224` — `66d16df1…f4b9` (autosave with
  `CHK_ICE_FOREST_2`, w02_09 landing)

## Sessions 93–94 — 2026-12-24/25 (w02_09 → w02_10a → w02_11; Cyberspace Lift gate; valid w02_11 save; stopped)

Run19/20 played continuously from the `w02_09` snapshot without teleporting for
navigation.

- **Main-route progression.** Cleared `w02_09_Tree_Forest_pers`, completed the
  full `w02_10a_Tree_Forest_pers` route/boss, cleared the C3 arena, and
  transitioned into `w02_11_Tree_Forest_pers` with **`CHK_ICE_FOREST_3`**
  (`GAME_F_IF_WELL_1`, `GAME_F_IF_WELL_2`, `GAME_F_LIFT_POWER_ACTIVE` and
  `GAME_F_PUSH_POWER_ACTIVE` active; health 1303).
  - `toohuman-ch2-w0209-run19-20261224` — end-of-run19 save
    `0d3a6e09f969178be9fe72d5ef3beb98f778a368f3116ada2a35218a8bd27521`
    (position `(-218810.95,-127367.88,31269.15)`, 36 flags).
  - `toohuman-ch2-w0210a-c3done-20261225` — `w02_10a` snapshot save
    `aef533b24213c1a17886bc0d2c7b158d988286f799309ac9444af0bfd213820d`
    (position `(-192725.02,-150910.17,32709.16)`, 38 flags incl. LIFT/PUSH).
  - `toohuman-ch2-w0211-enter-20261225` — `w02_11` entry save
    `c2bd78f4dfd97e72c07e75f03f0788b30ce4edb1b06a53fcbbd1b296848f238d`
    (savegame written at 15:09 local; 38 flags, no `IF_WELL_3`; cold reload
    untested).
- **Outdoor `w02_11` traversal.** Walked the D03 nav route to the forest well,
  cleared the hostile grunts, and activated the well interaction. Walking into
  the well prompt at `(-163096.88,-151637.19,34270.48)` and pressing A entered
  story Cyberspace `w02_c3_section11_art_D00` at
  `PlayerStart (13846,7428.027,-18.657)` (map telemetry remains
  `w02_11_Tree_Forest_pers`). The well can be re-entered from the same outdoor
  prompt after exiting.
- **Cyberspace Lift gate solved.** The pad at `(11332,6937,-140)` is the Lift
  power/focus pad, not an A-press switch. Standing on it, facing the golden
  gate/tree at `(11052,7284)`, recentering with **LB**, and holding **LT**
  (Lift) for ~12 polls produced a white flash and opened the golden gate
  (`InterpActor 5833fcaa`, sequence `SeqAct_Interp 17cb588b`). Pressing A at
  the gate only jumped, and LT aimed at the gate did nothing. The gate remains
  open after leaving and re-entering Cyberspace. The event chain also references
  `SeqAct_Interp 17cb588b`'s camera/remote `01ed8e60` (outdoor bridge) and tree
  emitters; `b3f2c9f5` is a Matinee camera actor, not the door.
- **Game flag id evidence.** Strings/registry order plus live flags identify
  `0x88 GAME_F_PUSH_POWER_ACTIVE`, `0x89 GAME_F_LIFT_POWER_ACTIVE`,
  `0x8a GAME_F_SUMMON_FIRE_POWER_ACTIVE`, `0x8b
  GAME_F_WALK_ON_WATER_POWER_ACTIVE`; `GAME_F_IF_WELL_1..3` are `0x68..0x6a`,
  and `GAME_F_IF_WELL_4` is `0x96` (other known ids in
  `docs/DEEPSEEK-HANDOFF.md`). Only `GAME_F_IF_WELL_3` was added during run20;
  LIFT and PUSH were already active before entering Cyberspace.
- **Outdoor bridge still blocked (unresolved).** Exited Cyberspace near the
  spawn spill and landed outdoors at `(-163204,-151335,34270)`. Walked the D03
  route north to `(-162560,-145468,34252)`; the player stalled at the bridge
  near-side and a giant obelisk remained visible ahead. The bridge
  `InterpActor 05e79970 (-162582,-144830,34364)` and obelisk
  `(-162525,-144061,34302)` therefore appear not to have changed, despite the
  Cyberspace golden gate being open. It is unresolved whether the gate
  sequence needs its cutscene/interp to finish, whether remote `01ed8e60`
  requires another step, or whether there is additional progression beyond the
  gate. (Outdoor tree/bridge listeners were traced previously: `D00:3bfc20f6`
  / remote `01ed8e60` → `SeqAct_Interp 912e7728` on bridge `05e79970`, destroying
  obelisk `cb4e7115`.)
- **Trail beyond the open Cyberspace gate is blocked.** Re-entered Cyberspace
  from the outdoor well, confirmed the golden gate was still open, and walked
  through it. The path stalls at rocks around `(10864,7283,-52)` to
  `(10886,7301,-54)`: `go_to` oscillates, and jumping/strafe attempts cannot
  climb the trail gap. Nearby `SK_CharacterBlockingVolume` actors were not
  found at the stall point; local colliders are static rock meshes
  (`3c4a2ead`, `1511420e`, `6d5a072b`, `bce58f9a`, `62a1b366`, `a38aa733`).
  The player remained at `(10884.20,7300.51,-53.99)` at shutdown.
- **Save result corrected.** The pause-ring save action at 17:31 local changed
  `TH1_SaveGame0/savegame.txt` at 17:31:31 (10528 used bytes, prior save 10512);
  `check_save` reports **`OK (campaign, 10528 used bytes)`**. The harness
  reported `Save Game did not produce a verified campaign save write` because
  its confirmation-screen matcher still saw the dialog after the write — a
  false negative. Final snapshot
  `toohuman-ch2-w0211-gate-open-20261225` holds this valid save
  (`3fcf6dbc64232dedc50ff25ed3e4ef08e7a0ad8de05f533cc4ba90ab296a49f9`),
  checkpoint map `w02_11_Tree_Forest_pers`, 39 flags, health 1303, plus
  `out.log`, logs and `player-state-at-close.json`. **Cold reload of this save
  is untested**; it was written while in Cyberspace, so expect a `w02_11`
  checkpoint spawn and possible loss of the Cyberspace-only `IF_WELL_3`
  runtime flag.
- **Telemetry.** `cells` remained `[]` with build
  `iceforest-thunks-20261224b`. Static diagnosis:
  `port/src/playtest_state.cpp:288-295` rejects categories whose `num > 256`;
  live category 5 has `num=2118` and is skipped, and the loop stops at category
  10 before category 11 (`num=2`). No code fix was applied.
- **Shutdown.** Killed game pid `4013687` with SIGTERM after per-user request
  (after the save was written); playtest runner and FIFO keeper exited. No
  game/playtest/Xvfb processes remain. Snapshot layout was normalized to match
  the other profile snapshots (profile files at the snapshot root).

## December 27 — Offline campaign and tooling review

Runs 27 and 28 loaded the run 26 stair snapshot with 1,321 health near
`(-156550,-152650,34212)`. Both that snapshot and the run 23 north save
passed the native campaign checker. The upper platform position at the end
of run 28 was reached after its last campaign write.

- Run 20 recorded 21,160 steps, including 13,207 seven-poll stick probes
  at magnitude 24,000, and about 28 GB of PNGs. The quickstart now selects
  milestone captures. Movement calibrates once per leg and recalibrates
  on drift or reduced progress. The synthetic 1,500-unit walk took 19
  commands versus 75 on the previous client. Serializing the full run 20
  route from scratch took 15.3 ms per update here. Caching the encoded
  steps and publishing atomically took 0.8 ms (median of seven writes).
- The new tracking command follows an actor by pointer and stops on an
  observed HP drop. Offline replay of the last ten samples around each
  of run 23's four drops reproduced the target bearings within 0.22°.
  Neither damage switch changed during those events.
- Rebuilt and staged `port/out/iceforest-20261227`. The call at
  `0x824D6DD0` came through slot +0x4C of `0x82148030`. Its five instructions
  end with a tail branch to `0x829E3DA8`. Checked generated code and the
  linked symbol. The synthetic guest test exercises the expanded cell scan.
- Checked 58 recorded frames against the new confirmation matcher. Three
  SAVE GAME dialogs matched and two SAVE & QUIT dialogs were rejected.
  Live validation of the new build, inputs and save flow is pending.
  See [the handoff](docs/DEEPSEEK-HANDOFF.md) for the next run.

## December 27 — Campaign toolkit and documentation

Commit `d02673b` brings eight tools together in [campaign.py](tools/campaign.py).
The [guide](docs/CAMPAIGN-TOOLS.md) covers the full session workflow. The
runner records decision delays and development pose requests separately.
Adjacent legs reuse steering calibration. New profile copies omit inherited
logs, reducing the stair copy from 356 MB to 2.1 MB with both save files
byte-identical.

The offline suite passed 117 tests including the native checkers. The
three-leg simulation used seven controller inputs instead of fifteen.
Run 28 contained 3,463 actions and three large jumps. A two-second legacy
cap removed 5,421 seconds of recorded delays. Live route completion and
elapsed-time improvements remain unverified.

The [directory entry](.recomp.json) now identifies the USA executable.
The board had displayed the earlier `w02_07` save digest as a game hash.
Keep checkpoint hashes in the handoff and leave the executable check in
the README. The [directory specification](https://recomp.fyi/spec) defines
`playable` as requiring a full playthrough. Keep `in-progress` until then.

## December 27–28 — Ice Forest completion (run 30)

Run 30 started from the run 26 stair save with the staged December 27 build
and completed the Ice Forest encounter without navigation teleports.

- **Platform phases.** Destroying each elevated platform tier lowered Hod
  through `28930 → 27484 → 26038 → 24592 → 23146`. The lower-floor HP-1577
  barrier cells at `z51025` (`0x44687800`, `0x44686800`) had to be destroyed
  to open the blocked corridor gates.
- **Final fight.** After the shaft descent and barrier route, run 30 cleared
  the landing and five ground-floor escorts, including the elevated
  `0x821060c8`. Hod then fought on the ground with 23,146 HP. Close-range
  `face_toward` + repeated `fire(polls=30)` bursts were far more effective
  than long-range shots (141–423 HP per burst); melee landed 94 HP. Hod
  jumped away after sustained windows, so the working method was a dynamic
  `go_to` chase to under 220 units, `face_toward`, repeated close bursts, and
  re-facing after misses or relocation. `campaign.py combat --execute` landed
  one hit but stopped with `approach_blocked` near its stop distance.
- **Completion and save.** Hod disappeared after the last burst, then the game
  played the post-boss cutscene and transitioned to `w00_03_AesirC3Shrine_pers`
  at 1,340 HP. The transition autosaved during the cutscene: 11,448 used bytes,
  SHA-256 `75225f11d57e4090508c306f1e51f6e7a2c790b407e44e70f08646fa84a9fc67`,
  native `check_save` OK. `checkpoint --store` preserved it at
  `~/.local/share/kilo/toohuman-ch2-iceforest-clear-20261228/campaign-20261228-082045-11acd242`.
- **Cold reload.** A separate `resume --latest` copy reached ready only after
  setting `TOOHUMAN_BOOT_TIMEOUT=90` (default 30 seconds expired during first
  Vulkan pipeline compilation). From the title, `start` then `a` on Continue
  Campaign resumed at the shrine with 1,340 HP and
  `GAME_F_ICE_FOREST_DONE`; screenshot `/tmp/kilo/ch2-run31b/run/frame-0008.png`.
  Run 31b verified the shrine reload.
- **Tooling evidence.** Run 30 closed cleanly with `summary.json` status
  `complete`, `guest_faults: 0` and `unregistered_calls: {}`. The expanded
  `cells` telemetry returned live destructible records and guided the barrier
  and platform clear. Run 30's actions and diagnostics remain under
  `/tmp/kilo/ch2-run30`. No source or tooling files changed for this run.

## January 1 — World Serpent Well Control Room checkpoint 1 (run 33)

Run 33 used the staged December 27 build and continued from the cleared Ice
Forest snapshot through Aesir and the World Serpent to the Well Control Room
checkpoint.

- **Checkpoint.** Reached `w03_04_c3_wellcontrolroom_pers` at
  `(12021.1, 21023.6, -2712.8)`, health `1340/1340`, 42 game flags.
  `checkpoint_flags` includes `CHK_WORLD_SERPENT_1` in addition to Hall of
  Heroes 1–3 and Ice Forest 1–4. Map flags include `GAME_F_WS_WELL_1`;
  `GAME_F_GOING_TO_W03` was set earlier in the Aesir C3 shrine, and Push is
  active.
- **Save.** Manual Save Game passed native `check_save` with
  `OK (campaign, 11520 used bytes)`. The campaign save is 14,336 bytes, SHA-256
  `b84b1efa1b6dea36bb8071ea33d66eb73e3a25f9b782e9c7a27a21349aa92a29`.
  `checkpoint --store` preserved it at
  `~/.local/share/kilo/toohuman-ch2-worldserpent-wellcontrol-20270101/campaign-20270101-062041-b5abf70b`.
  Cold reload of this snapshot has not been tested.
- **Route.** Walked around the Aesir C3 shrine tree to the north indentation
  to trigger `GAME_F_GOING_TO_W03`, then took the east exit corridor to
  `w00_02_AesirLobby_pers`, the lift to Aesir Junction Room, north through the
  junction and Aesir-logo elevator alcove, across the bridge, through the
  Airport approach cutscene, and arrived at `w03_02_c3_entrancewell_pers`.
  Used the well at `(-3792,-3456,-720)` into Cyberspace and solved Push at the
  rune pad `(20760,9616)` facing the boulder `(21021,10100)` (LB recenter,
  then hold RT for 90 polls). Returned through the bright passage, followed
  Thor north through the walkway collapse (landing near `(-3952,1708)`),
  crossed `entrancewell` and transitioned around `x~8500` into
  `w03_03_c3_turbinebarracks_pers`. Crossed the spinning floor, cleared the
  upper y13k chamber (10 × `0x820f5640` + 2 × `0x82103798`), descended the
  long path, and entered the lower reinforcement trigger at `(10891,16176)`.
  Cleared all three spawned squads (17 × `0x820f5640` + 2 × `0x82103798`;
  three distant `0x820f8150`/`0x820f96d0` left behind). The west gate opened;
  walked the checkpoint corridor north through the open final door into the
  exit volume near `(12050,21100)` and transitioned to the Well Control Room.
- **Observation.** The orange spider actor `0x82196c70` (HP `492/592`) follows
  the player, takes no tracked damage and shows an A prompt; left alive. Its
  identity is not confirmed.
- **Sequence softlock and workaround.** Discovered December 28: saving and
  closing at the Turbine lower checkpoint after clearing only the visible
  lower wave, then reloading later, spawned at checkpoint `(11434,16109)` in
  `w03_03_c3_turbinebarracks_pers`. The lower wave reset active
  (17 × `0x820f5640` + 2 × `0x82103798`), but clearing it did not open the
  west gate near `x~11065`. The trigger volume centered `(10891,16176)` was
  unreachable behind that gate, leaving later reinforcement squads and the
  exit monitor inactive and the final exit door closed; hostiles telemetry
  showed zero after clears. Workaround: reloaded the earlier verified Ice
  Forest snapshot and replayed Aesir and the World Serpent, entering the
  `(10891,16176)` trigger before clearing the lower wave. Do not save/reload
  at the Turbine lower checkpoint mid-encounter until this is fixed. Marked as
  a game/sequence-state bug, not root-caused in recomp code.
- **Tooling observation.** Autopilot `save` reported `action_failed` after
  `check_save` timed out at 15 seconds, although the save file had been
  written; a manual `check_save` returned `OK`. The check timeout needs a
  bump or retry. No source or tooling files changed for this run.

## January 1, 2027 — World Serpent second well and route tooling

- Run 33 continued through the entrance and Turbine Barracks again, reaching
  `w03_04_wellcontrolroom_pers`. The manifest now registers the 12-byte
  adjustor thunk at `0x823E3620` reported with LR `0x829E3BC8`. The staged
  `ws-lift-20270101` binary contains the symbol. The entrance call still
  needs a live retest (AN-20).
- Run 34 loaded the later phase-two snapshot with health lock active. The
  upper-room manual save passed native verification at step 78. The second
  well flag appeared at step 571 and Walk on Water at step 698. The run
  closed after 3,657 steps with zero guest faults or unregistered calls.
  See the [handoff](docs/DEEPSEEK-HANDOFF.md) for the pending reload.
- The December 28 tools added pointer targeting, transient combat outcomes,
  close-range fire fallback, optional Ruiner and session build discovery.
  Automated routes now accept bounded intermediate crossings like manual
  routes. Knockback can invalidate a crossing. The destination still
  requires arrival within tolerance.
