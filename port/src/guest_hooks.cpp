#include "toohuman_pch.h"

#include <algorithm>
#include <cstdlib>
#include <string>
#include <string_view>

#include <rex/system/function_dispatcher.h>

#include "guest_hooks.h"
#include "guest_read.h"

DECLARE_REX_FUNC(sub_82803A18);
DECLARE_REX_FUNC(sub_82A4F310);

// See the manifest hook at 0x82606628. The SDK also repairs the device
// field during GPU interrupts, but the guest can overwrite it between them.
void TooHumanEventVTable(PPCRegister& r11) {
  r11.u64 = 0x822C3AAC;
}

namespace {

// The VM pushes an error value before 0x82803A18. Only log a bounded string
// when both the stack tag and the object's tag agree (see 0x82807908).
std::string ErrorText(uint8_t* base, uint32_t state) {
  if (!ReadableGameRange(base, state, 12)) {
    return {};
  }
  const uint32_t value = REX_LOAD_U32(state + 8) - 8;
  if (!ReadableGameRange(base, value, 8) || REX_LOAD_U32(value) != 4) {
    return {};
  }
  const uint32_t object = REX_LOAD_U32(value + 4);
  if (!ReadableGameRange(base, object, 16) || REX_LOAD_U8(object + 4) != 4) {
    return {};
  }
  const auto length = std::min<uint32_t>(REX_LOAD_U32(object + 12), 256);
  if (!ReadableGameRange(base, object, 16 + length)) {
    return {};
  }
  std::string message(reinterpret_cast<const char*>(base + object + 16), length);
  for (char& ch : message) {
    if (ch < ' ' || ch > '~') ch = ' ';
  }
  return message;
}

}  // namespace

extern "C" REX_FUNC(sub_82803A18) {
  // Finish all C++ temporaries before the guest can longjmp out of this frame.
  const char* trace = std::getenv("TOOHUMAN_TRACE_SCRIPT_ERRORS");
  if (trace && std::string_view(trace) == "1") {
    REXLOG_WARN("[port-script] error guest_lr=0x{:08X} state=0x{:08X} message={}",
                ctx.lr, ctx.r3.u32, ErrorText(base, ctx.r3.u32));
  }
  __imp__sub_82803A18(ctx, base);
}

// Record the original exit site before atexit callbacks obscure the cause.
extern "C" REX_FUNC(sub_82A4F310) {
  REXLOG_ERROR("[port-exit] code={} guest_lr=0x{:08X} guest_sp=0x{:08X}",
               ctx.r3.s32, ctx.lr, ctx.r1.u32);
  __imp__sub_82A4F310(ctx, base);
}

namespace {
constexpr uint32_t kEquipThunk = 0x8249CBA0;

// The queued delegate at 0x8249BF68 passes the result of the inventory
// interface cast at 0x8249CB38. Only forward verified retail table/slot pairs.
uint32_t InventoryMethod(uint32_t table) {
  switch (table) {
    case 0x8214AA68:
    case 0x8214B008:
      return 0x825D6EF8;  // empty base implementation
    case 0x8214B5A8:
    case 0x8214C0D0:
    case 0x8214C698:
    case 0x8214CC60:
      return 0x826E0488;
    case 0x8223F6D0:
      return 0x82701640;
    default:
      return 0;
  }
}

template <bool dispatch>
void EquipProbe(PPCContext& ctx, uint8_t* base) {
  const auto receiver = ctx.r3.u32;
  const auto table = ReadableGameRange(base, receiver, 4) ? REX_LOAD_U32(receiver) : 0;
  const bool in_image = table >= 0x82000600 && table <= 0x8229CE00 - 0x4A0 && !(table & 3);
  const auto method = in_image ? REX_LOAD_U32(table + 0x49C) : 0;
  const bool valid = method && method == InventoryMethod(table) && REX_LOOKUP_FUNC(base, method);
  REXLOG_INFO("[port-equip] receiver=0x{:08X} table=0x{:08X} slot_49c=0x{:08X} "
              "guest_lr=0x{:08X} action={}", receiver, table, method, ctx.lr,
              !valid ? "rejected" : dispatch ? "dispatch" : "trace");
  if (!dispatch || !valid) return;

  // Same register effects and tail call as the four instructions below.
  ctx.r12.u64 = table;
  ctx.r11.u64 = method;
  ctx.ctr.u64 = method;
  REX_CALL_INDIRECT_FUNC(method);
}
}  // namespace

void toohuman::InstallEquipProbe(rex::Runtime& runtime) {
  const char* option = std::getenv("TOOHUMAN_EQUIP_PROBE");
  const std::string_view mode(option ? option : "dispatch");
  if (mode != "trace" && mode != "dispatch") return;
  auto* base = runtime.memory()->virtual_membase();
  auto* dispatcher = runtime.function_dispatcher();
  if (REX_LOAD_U32(kEquipThunk) != 0x81830000 || REX_LOAD_U32(kEquipThunk + 4) != 0x816C049C ||
      REX_LOAD_U32(kEquipThunk + 8) != 0x7D6903A6 || REX_LOAD_U32(kEquipThunk + 12) != 0x4E800420 ||
      dispatcher->GetFunction(kEquipThunk) ||
      !dispatcher->SetFunction(kEquipThunk, mode == "dispatch" ? EquipProbe<true> : EquipProbe<false>)) {
    REXLOG_WARN("[port-equip] skipped probe, unexpected image or existing registration");
  }
}
