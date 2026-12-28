// Link the actual generated bodies, without the app or a game image.
#include "toohuman_pch.h"
#include "playtest_state.h"
#include "guest_hooks.h"
#include <rex/system/function_dispatcher.h>

#include <bit>
#include <cstdio>
#include <cstdlib>
#include <cstring>

DECLARE_REX_FUNC(sub_82803CF0);
DECLARE_REX_FUNC(sub_82803A18);
DECLARE_REX_FUNC(sub_8249BF68);
DECLARE_REX_FUNC(sub_824F6BC8);
DECLARE_REX_FUNC(sub_826158C0);

namespace {
void Check(bool ok, const char* message) {
  if (!ok) {
    std::fprintf(stderr, "FAIL - %s\n", message);
    std::exit(1);
  }
}

constexpr uint32_t kCallback = REX_CODE_BASE + 0x100;

void Callback(PPCContext& ctx, uint8_t* base) {
  const auto state = ctx.r3.u32;
  const auto handler = REX_LOAD_U32(state + 0x50);
  Check(get_jmp_buf_map().contains(handler + 16), "missing host setjmp");
  if (ctx.r4.u32 == 0) {
    return;
  }
  if (ctx.r4.u32 == 2) {
    ctx.r4.u32 = kCallback;
    ctx.r5.u32 = 1;
    sub_82803CF0(ctx, base);
    Check(ctx.r3.u32 == 1 && REX_LOAD_U32(state + 0x50) == handler, "nested handler");
    ctx.r3.u32 = state;
  }
  // Exercise the VM error path with no custom error function. It should
  // return status 1 to the nearest protected call and skip the panic/exit.
  ctx.r31.u64 = 0xdeadbeef;
  sub_82803A18(ctx, base);
  Check(false, "script error returned to the failing callback");
}

void CheckProtectedCalls(uint8_t* base) {
  constexpr uint32_t state = 0x10000, sp = 0x30000, lr = 0x83012340;
  REX_STORE_U32(state + 8, 0x10108);
  REX_STORE_U32(0x10100, 4);
  REX_STORE_U32(0x10104, 0x10200);
  REX_STORE_U8(0x10204, 4);
  constexpr char message[] = "synthetic\nerror";
  REX_STORE_U32(0x1020C, sizeof(message) - 1);
  std::memcpy(base + 0x10210, message, sizeof(message));
  REX_LOOKUP_FUNC(base, kCallback) = &Callback;
  for (uint32_t mode : {0, 1, 2, 0}) {
    PPCContext ctx{};
    ctx.r1.u32 = sp;
    ctx.lr = lr;
    ctx.r31.u64 = 0x123456789abcdef0;
    ctx.r3.u32 = state;
    ctx.r4.u32 = kCallback;
    ctx.r5.u32 = mode;
    sub_82803CF0(ctx, base);
    Check(ctx.r3.u32 == (mode != 0), "script status");
    Check(ctx.r1.u32 == sp && ctx.lr == lr && ctx.r31.u64 == 0x123456789abcdef0,
          "stack and nonvolatile registers");
    Check(REX_LOAD_U32(state + 0x50) == 0, "handler chain");
  }
}

void CheckWellRoomDispatch(uint8_t* base) {
  constexpr uint32_t receiver = 0x12000, table = 0x8214B5A8;
  REX_STORE_U32(receiver, table);
  REX_STORE_U32(table + 0x6DC, kCallback);
  REX_LOOKUP_FUNC(base, kCallback) = [](PPCContext& ctx, uint8_t*) {
    Check(ctx.r3.u32 == receiver && ctx.r12.u32 == table &&
          ctx.ctr.u32 == kCallback && ctx.lr == 0x83012340, "well room tail dispatch");
    ctx.r3.u64 = 42;
  };
  PPCContext ctx{};
  ctx.r3.u32 = receiver;
  ctx.lr = 0x83012340;
  sub_824F6BC8(ctx, base);
  Check(ctx.r3.u32 == 42, "well room callback result");
}

void CheckWellTypeQuery(uint8_t* base) {
  // The secondary interface is 8 bytes into a subobject at offset 32.
  constexpr uint32_t object = 0x18000;
  REX_STORE_U32(0x83383240, 1);  // type descriptor already initialized
  PPCContext ctx{};
  ctx.r1.u64 = 0x30000;
  ctx.r3.u64 = object + 32 + 8;
  ctx.r4.u64 = 0x83383244;
  ctx.lr = 0x83012340;
  sub_826158C0(ctx, base);
  Check(ctx.r3.u32 == object && ctx.r1.u32 == 0x30000 && ctx.lr == 0x83012340,
        "well secondary interface receiver");
}

void CheckEquip(rex::Runtime& runtime) {
  auto* base = runtime.memory()->virtual_membase();
  constexpr uint32_t thunk = 0x8249CBA0, table = 0x8214C0D0, method = 0x826E0488;
  constexpr uint32_t receiver = 0x12000, delegate = 0x11000;
  REX_STORE_U32(thunk, 0x81830000);
  REX_STORE_U32(thunk + 4, 0x816C049C);
  REX_STORE_U32(thunk + 8, 0x7D6903A6);
  REX_STORE_U32(thunk + 12, 0x4E800420);
  REX_STORE_U32(receiver, table);
  REX_STORE_U32(table + 0x49C, method);
  REX_STORE_U32(delegate + 0x18, thunk);
  REX_STORE_U32(0x832B9634, 1);  // cached inventory type descriptor
  REX_STORE_U32(table + 0x28, kCallback);
  REX_LOOKUP_FUNC(base, kCallback) = [](PPCContext& ctx, uint8_t*) {
    Check(ctx.r4.u32 == 0x832B9630, "inventory type");
    ctx.r3.u64 = 1;
  };
  static unsigned calls = 0;
  REX_LOOKUP_FUNC(base, method) = [](PPCContext& ctx, uint8_t*) {
    Check(ctx.r3.u32 == receiver && ctx.r12.u32 == table && ctx.r11.u32 == method &&
          ctx.ctr.u32 == method && ctx.lr == 0x8249BF98, "inventory tail dispatch");
    ++calls;
  };
  auto invoke = [&] {
    PPCContext ctx{};
    ctx.r1.u32 = 0x30000;
    ctx.r3.u32 = delegate;
    ctx.r4.u32 = receiver;
    ctx.lr = 0x83012340;
    sub_8249BF68(ctx, base);
    Check(ctx.r1.u32 == 0x30000 && ctx.lr == 0x83012340, "delegate return");
  };
  setenv("TOOHUMAN_EQUIP_PROBE", "off", 1);
  toohuman::InstallEquipProbe(runtime);
  Check(!REX_LOOKUP_FUNC(base, thunk), "probe disabled");
  setenv("TOOHUMAN_EQUIP_PROBE", "trace", 1);
  toohuman::InstallEquipProbe(runtime);
  Check(REX_LOOKUP_FUNC(base, thunk), "trace registration");
  invoke();
  Check(calls == 0, "trace must not dispatch");
  runtime.function_dispatcher()->SetFunction(thunk, nullptr);
  unsetenv("TOOHUMAN_EQUIP_PROBE");
  toohuman::InstallEquipProbe(runtime);
  invoke();
  Check(calls == 1, "known slot");
  REX_STORE_U32(table + 0x49C, 0);
  invoke();
  REX_STORE_U32(table + 0x49C, kCallback);
  invoke();
  REX_STORE_U32(table + 0x49C, method);
  REX_LOOKUP_FUNC(base, method) = nullptr;
  invoke();
  Check(calls == 1, "invalid slots");
}

void CheckActors(rex::memory::Memory* memory) {
  auto* base = memory->virtual_membase();
  const auto engine = memory->SystemHeapAlloc(0x1000);
  const auto list = engine + 0x200;
  const auto pawn = memory->SystemHeapAlloc(0x1000);
  Check(engine && pawn, "fake actors");
  REX_STORE_U32(engine + 0x12c, list);
  REX_STORE_U32(engine + 0x130, 1);
  REX_STORE_U32(engine + 0x134, 2);
  REX_STORE_U32(list, pawn);
  REX_STORE_U32(list + 4, pawn);  // stale pointer in spare capacity
  REX_STORE_U32(pawn, 0x821ed530);
  REX_STORE_U32(pawn + 0x840, 30);
  REX_STORE_U32(pawn + 0x880, 60);
  REX_STORE_U32(pawn + 0x884, 7);
  REX_STORE_U32(pawn + 0xc64, 9);
  auto pose = [&](const char* line) { toohuman::ApplyPoseCommand(base, pawn, line); };
  pose("1,2,3,450");
  Check(REX_LOAD_U32(pawn + 0x26c) == 0x3f800000 && REX_LOAD_U32(pawn + 0x2a0) == 16384,
        "position and wrapped yaw");
  pose("face -90");
  Check(REX_LOAD_U32(pawn + 0x26c) == 0x3f800000 &&
        REX_LOAD_U32(pawn + 0x294) == 49152 && REX_LOAD_U32(pawn + 0x2a0) == 49152,
        "turn in place");
  pose("2 3 4");
  pose("7 8 9 bad");
  pose("7 8 9 180 extra");
  Check(REX_LOAD_U32(pawn + 0x26c) == 0x40000000 && REX_LOAD_U32(pawn + 0x2a0) == 49152,
        "legacy teleport and malformed commands");
  auto actors = [&] { return toohuman::ActorsJson(base, engine, pawn); };
  const auto json = actors();
  Check(json.find("\"player\":true") != std::string::npos &&
        json.find("\"damage_884\":7,\"damage_c64\":9") != std::string::npos &&
        json.find("},{") == std::string::npos, "actor count and damage words");
  REX_STORE_U32(engine + 0x130, 3);
  Check(actors() == "[]", "invalid array size");
  REX_STORE_U32(engine + 0x130, 0);
  Check(actors() == "[]", "empty array");
  REX_STORE_U32(engine + 0x130, 1);
  Check(memory->LookupHeap(pawn)->Protect(pawn, 0x1000, rex::memory::kMemoryProtectNoAccess),
        "protect stale pawn");
  Check(actors() == "[]", "inaccessible actor");
}

void CheckCells(rex::memory::Memory* memory) {
  auto* base = memory->virtual_membase();
  constexpr uint32_t kPoolSlots = 2118;
  const auto engine = memory->SystemHeapAlloc(0x1000);
  const auto manager = memory->SystemHeapAlloc(0x1000);
  const auto pool = memory->SystemHeapAlloc(kPoolSlots * 4);
  const auto category = memory->SystemHeapAlloc(8);
  const auto actor = memory->SystemHeapAlloc(0x1000);
  const auto other = memory->SystemHeapAlloc(0x1000);
  Check(engine && manager && pool && category && actor && other, "fake cells");
  std::memset(base + engine, 0, 0x1000);
  std::memset(base + manager, 0, 0x1000);
  std::memset(base + pool, 0, kPoolSlots * 4);
  REX_STORE_U32(engine + 0x54, manager);
  const auto pool_entry = manager + 0x30 + 5 * 0x18;
  const auto category11 = manager + 0x30 + 11 * 0x18;
  REX_STORE_U32(pool_entry, pool);
  REX_STORE_U32(pool_entry + 4, kPoolSlots);
  REX_STORE_U32(pool + (kPoolSlots - 1) * 4, actor);
  REX_STORE_U32(category11, category);
  REX_STORE_U32(category11 + 4, 2);
  REX_STORE_U32(category, other);
  REX_STORE_U32(category + 4, actor);  // duplicate from category 5
  auto setup = [&](uint32_t ptr, uint32_t vt, float x, float y, float z,
                   uint32_t hp, uint32_t mask, uint32_t hp840) {
    REX_STORE_U32(ptr, vt);
    REX_STORE_U32(ptr + 0x26c, std::bit_cast<uint32_t>(x));
    REX_STORE_U32(ptr + 0x270, std::bit_cast<uint32_t>(y));
    REX_STORE_U32(ptr + 0x274, std::bit_cast<uint32_t>(z));
    REX_STORE_U32(ptr + 0x774, mask);
    REX_STORE_U32(ptr + 0x790, hp);
    REX_STORE_U32(ptr + 0x840, hp840);
  };
  setup(actor, 0x82152488, 1.5f, -2.25f, 3.75f, 42, 1023, 77);
  setup(other, 0x82151f80, -4.5f, 5.25f, 6.5f, 0, 511, 99);
  auto cell = [](float x, float y, float z, uint32_t hp, uint32_t vt,
                 uint32_t ptr, uint32_t mask, uint32_t hp840) {
    char buf[256];
    std::snprintf(buf, sizeof(buf),
                  "{\"x\":%g,\"y\":%g,\"z\":%g,\"hp\":%u,\"vt\":%u,"
                  "\"ptr\":%u,\"mask\":%u,\"hp840\":%u}",
                  static_cast<double>(x), static_cast<double>(y),
                  static_cast<double>(z), hp, vt, ptr, mask, hp840);
    return std::string(buf);
  };
  const auto actor_json =
      "[" + cell(1.5f, -2.25f, 3.75f, 42, 0x82152488, actor, 1023, 77) + "]";
  const auto expected =
      "[" + cell(-4.5f, 5.25f, 6.5f, 0, 0x82151f80, other, 511, 99) + "," +
      cell(1.5f, -2.25f, 3.75f, 42, 0x82152488, actor, 1023, 77) + "]";
  Check(toohuman::CellsJson(base, engine) == expected,
        "sparse cell pool, category 11, dedup and fields");
  REX_STORE_U32(category11 + 4, 100000);
  Check(toohuman::CellsJson(base, engine) == actor_json,
        "reject implausible category count");
  REX_STORE_U32(category11 + 4, 0);
  REX_STORE_U32(pool_entry + 4, 100000);
  Check(toohuman::CellsJson(base, engine) == "[]", "reject implausible pool count");
}
}  // namespace

int main() {
  rex::Runtime runtime(".");
  Check(!runtime.Setup({.tool_mode = true}), "tool runtime");
  auto* memory = runtime.memory();
  using namespace rex::memory;
  Check(runtime.function_dispatcher()->InitializeFunctionTable(
            REX_CODE_BASE, REX_CODE_SIZE, REX_IMAGE_BASE, REX_IMAGE_SIZE, true),
        "test dispatch table");
  for (uint32_t addr : {0x10000u, 0x82140000u, 0x82490000u, 0x832B0000u, 0x83380000u}) {
    auto* heap = memory->LookupHeap(addr);
    Check(heap && heap->AllocFixed(addr, 0x30000, heap->page_size(),
                                  kMemoryAllocationReserve | kMemoryAllocationCommit,
                                  kMemoryProtectRead | kMemoryProtectWrite), "test memory");
  }
  CheckProtectedCalls(memory->virtual_membase());
  CheckWellRoomDispatch(memory->virtual_membase());
  CheckWellTypeQuery(memory->virtual_membase());
  CheckEquip(runtime);
  CheckActors(memory);
  CheckCells(memory);
  std::puts("Protected calls, inventory dispatch and actor/cell telemetry passed");
}
