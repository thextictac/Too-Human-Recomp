#include "toohuman_pch.h"
#include "guest_read.h"
#include "playtest_state.h"

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

#include <fmt/format.h>

DECLARE_REX_FUNC(sub_82A45CF0);
DECLARE_REX_FUNC(sub_825DFDB8);

namespace {

// Retail XEX layout. The local-controller array and both damage switches are
// the ones used by the game's godmode/godmodeoff handlers at 8249A698/8249A750.
constexpr uint32_t kGameEngine = 0x833332e0;
constexpr uint32_t kLocalControllers = 0x334;
constexpr uint32_t kLocalControllerCount = 0x338;
constexpr uint32_t kControllerPawn = 0x7b0;
constexpr uint32_t kBalderControllerVTable = 0x821f1e08;
constexpr uint32_t kBalderPawnVTable = 0x821ed530;
constexpr uint32_t kPosition = 0x26c;
constexpr uint32_t kYaw = 0x288;  // FRotator yaw, 65536 units per turn
// Both rotation copies can restore the previous heading on the next update.
constexpr uint32_t kYawCopy = 0x294;
constexpr uint32_t kDesiredYaw = 0x2a0;
constexpr uint32_t kHealth = 0x840;
constexpr uint32_t kMaxHealth = 0x880;
constexpr uint32_t kCanTakeDamage = 0x884;
constexpr uint32_t kSecondaryDamageSwitch = 0xc64;
constexpr uint32_t kCharacterData = 0x17d0;
constexpr uint32_t kCheckpointMap = 0x48;
constexpr uint32_t kStoryFlags = 0x210;
constexpr uint32_t kCheckpointFlags = 0x248;
constexpr uint32_t kFlagRegistry = 0x83384c78;

struct NamedFlag {
  uint32_t id;
  std::string_view name;
};

using FlagGroup = std::vector<NamedFlag>;

uint32_t LocalPawn(uint8_t* base) {
  const auto engine = REX_LOAD_U32(kGameEngine);
  if (!ReadableGameRange(base, engine, kLocalControllerCount + 4) ||
      REX_LOAD_U32(engine + kLocalControllerCount) != 1) {
    return 0;
  }
  const auto controllers = REX_LOAD_U32(engine + kLocalControllers);
  if (!ReadableGameRange(base, controllers, 4)) {
    return 0;
  }
  const auto controller = REX_LOAD_U32(controllers);
  if (!ReadableGameRange(base, controller, kControllerPawn + 4) ||
      REX_LOAD_U32(controller) != kBalderControllerVTable) {
    return 0;
  }
  const auto pawn = REX_LOAD_U32(controller + kControllerPawn);
  if (!ReadableGameRange(base, pawn, kCharacterData + 4) ||
      REX_LOAD_U32(pawn) != kBalderPawnVTable) {
    return 0;
  }
  return pawn;
}

std::string CheckpointMap(uint8_t* base, uint32_t character) {
  if (!character) {
    return {};
  }
  const auto name = REX_LOAD_U32(character + kCheckpointMap);
  const auto length = REX_LOAD_U32(character + kCheckpointMap + 4);
  if (length < 2 || length > 96 || !ReadableGameRange(base, name, length * 2) ||
      REX_LOAD_U16(name + (length - 1) * 2) != 0) {
    return {};
  }
  std::string result;
  result.reserve(length - 1);
  for (uint32_t i = 0; i + 1 < length; ++i) {
    const auto c = REX_LOAD_U16(name + i * 2);
    if (!(c >= 'a' && c <= 'z') && !(c >= 'A' && c <= 'Z') &&
        !(c >= '0' && c <= '9') && c != '_' && c != '-') {
      return {};
    }
    result.push_back(static_cast<char>(c));
  }
  return result;
}

std::string_view ImageName(const uint8_t* base, uint32_t address) {
  constexpr uint32_t kImageTextStart = 0x82330000;
  if (address < 0x82000000 || address > kImageTextStart - 96) {
    return {};
  }
  const auto name = std::string_view(reinterpret_cast<const char*>(base + address), 96);
  const auto end = name.find('\0');
  if (end == name.npos) {
    return {};
  }
  return name.substr(0, end);
}

void LoadFlagNames(uint8_t* base, FlagGroup& game, FlagGroup& checkpoints) {
  // Native lookups walk a list of descriptor records with category, name and
  // bit index. Only use canonical names from the read-only image strings.
  auto entry = REX_LOAD_U32(kFlagRegistry);
  for (size_t i = 0; entry >= 0x83319000 && entry <= 0x8345ffec && (entry & 3) == 0 && i < 1024; ++i) {
    const auto category = ImageName(base, REX_LOAD_U32(entry + 8));
    const auto name = ImageName(base, REX_LOAD_U32(entry + 12));
    const auto id = REX_LOAD_U32(entry + 16);
    if (category == "GameFlag" && name.starts_with("GAME_F_") && id != 0) {
      game.push_back({id, name});
    } else if (category == "CheckPointFlag" && name.starts_with("CHK_")) {
      checkpoints.push_back({id, name});
    }
    entry = REX_LOAD_U32(entry);
  }
}

void DumpBlock(uint8_t* base, std::ofstream& f, std::string_view tag, uint32_t addr, uint32_t len) {
  if (!ReadableGameRange(base, addr, len)) {
    return;
  }
  f << tag << " @ " << fmt::format("{:08x}", addr) << "\n";
  for (uint32_t i = 0; i < len; i += 4) {
    f << fmt::format("{:08x} {:08x}\n", addr + i, REX_LOAD_U32(addr + i));
  }
}

// Resolve one candidate pointer-array into compact actor lines (vtable,
// position, health) so enemy actors can be identified from a live dump.
void DumpActorList(uint8_t* base, std::ofstream& f, std::string_view tag, uint32_t list_addr, uint32_t count) {
  if (!count || count > 256 || !ReadableGameRange(base, list_addr, count * 4)) {
    return;
  }
  f << "LIST " << tag << " @ " << fmt::format("{:08x}", list_addr) << "\n";
  for (uint32_t i = 0; i < count; ++i) {
    const auto ptr = REX_LOAD_U32(list_addr + i * 4);
    if (!ReadableGameRange(base, ptr, kMaxHealth + 4)) {
      continue;
    }
    const auto vt = REX_LOAD_U32(ptr);
    const auto fx = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition));
    const auto fy = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition + 4));
    const auto fz = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition + 8));
    const auto hp = REX_LOAD_U32(ptr + kHealth);
    const auto maxhp = REX_LOAD_U32(ptr + kMaxHealth);
    f << "ACTOR " << tag << "[" << i << "] ptr=" << fmt::format("{:08x}", ptr)
      << " vt=" << fmt::format("{:08x}", vt)
      << " pos=(" << fmt::format("{:.1f},{:.1f},{:.1f}", fx, fy, fz) << ")"
      << " hp=" << hp << " max=" << maxhp << "\n";
  }
}

// TArray at engine+0x12c. Slots after Num can still point at valid pawns.
uint32_t ActorSlots(uint8_t* base, uint32_t engine) {
  const auto size = REX_LOAD_U32(engine + 0x130);
  const auto capacity = REX_LOAD_U32(engine + 0x134);
  if (size > capacity || capacity > 0x7fffffff) {
    return 0;
  }
  return std::min<uint32_t>(size, 256);
}

}  // namespace

std::string toohuman::ActorsJson(uint8_t* base, uint32_t engine, uint32_t player_pawn) {
  if (!ReadableGameRange(base, engine, 0x138)) {
    return "[]";
  }
  const auto list = REX_LOAD_U32(engine + 0x12c);
  const auto slots = ActorSlots(base, engine);
  if (!slots || !ReadableGameRange(base, list, slots * 4)) {
    return "[]";
  }
  std::string out = "[";
  int count = 0;
  for (uint32_t i = 0; i < slots && count < 64; ++i) {
    const auto ptr = REX_LOAD_U32(list + i * 4);
    if (!ReadableGameRange(base, ptr, kCanTakeDamage + 4)) {
      continue;
    }
    const auto vt = REX_LOAD_U32(ptr);
    if (vt < 0x82000000 || vt >= 0x82330000) {
      continue;
    }
    const auto fx = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition));
    const auto fy = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition + 4));
    const auto fz = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition + 8));
    const auto hp = std::bit_cast<int32_t>(REX_LOAD_U32(ptr + kHealth));
    const auto maxhp = std::bit_cast<int32_t>(REX_LOAD_U32(ptr + kMaxHealth));
    // Real pawns have a finite in-world position and a sane health pair; the
    // list also holds non-pawn objects whose +0x840 is unrelated data.
    if (!std::isfinite(fx) || !std::isfinite(fy) || !std::isfinite(fz) ||
        std::fabs(fx) > 1e7f || std::fabs(fy) > 1e7f || std::fabs(fz) > 1e7f) {
      continue;
    }
    if (maxhp <= 0 || maxhp > 0x100000 || hp < 0 || hp > maxhp) {
      continue;
    }
    if (count > 0) {
      out += ",";
    }
    const auto secondary = ReadableGameRange(base, ptr, kSecondaryDamageSwitch + 4)
                               ? std::to_string(REX_LOAD_U32(ptr + kSecondaryDamageSwitch))
                               : "null";
    out += fmt::format("{{\"x\":{},\"y\":{},\"z\":{},\"hp\":{},\"max\":{},\"vt\":{},"
                       "\"player\":{},\"ptr\":{},\"damage_884\":{},\"damage_c64\":{}}}",
                       fx, fy, fz, hp, maxhp, vt, ptr == player_pawn, ptr,
                       REX_LOAD_U32(ptr + kCanTakeDamage), secondary);
    ++count;
  }
  out += "]";
  return out;
}

std::string toohuman::CellsJson(uint8_t* base, uint32_t engine) {
  // ATH1DestructableObj actors (energy cells) keep resource health at +0x790
  // instead of the pawn layout. They live in the world object manager's
  // category arrays (engine+0x54 -> mgr+0x30+cat*0x18), not in the pawn-only
  // engine+0x12c TArray. Log them separately so hostiles() never targets them.
  constexpr std::array<uint32_t, 8> kVtables = {
      0x82152488,  // ATH1DestructableObj
      0x82151f80,  // loot subclass
      0x82152948,  // physics subclass
      0x821532b0,
      0x82152df0,
      0x82170d28,
      0x821711d0,
      0x82171678,
  };
  constexpr uint32_t kResourceHealth = 0x790;
  constexpr uint32_t kMask774 = 0x774;
  std::string out = "[";
  int count = 0;
  uint32_t seen[32] = {};
  auto emit = [&](uint32_t ptr) {
    for (int i = 0; i < count; ++i) {
      if (seen[i] == ptr) {
        return;
      }
    }
    // hp840 is the last field read, beyond the resource health and mask.
    if (count >= 32 || !ReadableGameRange(base, ptr, kHealth + 4)) {
      return;
    }
    const auto vt = REX_LOAD_U32(ptr);
    bool known = false;
    for (const auto candidate : kVtables) {
      known = known || vt == candidate;
    }
    if (!known) {
      return;
    }
    const auto fx = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition));
    const auto fy = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition + 4));
    const auto fz = std::bit_cast<float>(REX_LOAD_U32(ptr + kPosition + 8));
    if (!std::isfinite(fx) || !std::isfinite(fy) || !std::isfinite(fz) ||
        std::fabs(fx) > 1e7f || std::fabs(fy) > 1e7f || std::fabs(fz) > 1e7f) {
      return;
    }
    const auto hp = std::bit_cast<int32_t>(REX_LOAD_U32(ptr + kResourceHealth));
    if (hp < -100 || hp > 1000000) {
      return;
    }
    if (count > 0) {
      out += ",";
    }
    seen[count] = ptr;
    ++count;
    out += fmt::format("{{\"x\":{},\"y\":{},\"z\":{},\"hp\":{},\"vt\":{},\"ptr\":{},"
                       "\"mask\":{},\"hp840\":{}}}",
                       fx, fy, fz, hp, vt, ptr,
                       REX_LOAD_U32(ptr + kMask774),
                       REX_LOAD_U32(ptr + kHealth));
  };
  auto scan = [&](uint32_t data, uint32_t num) {
    // Category pools can hold thousands of entries (the live category 5 pool
    // had 2118); only the handful matching kVtables are emitted, so cap at a
    // sane upper bound instead of rejecting large pools outright.
    if (!num || num > 8192 || !ReadableGameRange(base, data, num * 4)) {
      return;
    }
    for (uint32_t i = 0; i < num && count < 32; ++i) {
      emit(REX_LOAD_U32(data + i * 4));
    }
  };
  if (!ReadableGameRange(base, engine, 0x140)) {
    return "[]";
  }
  const auto manager = REX_LOAD_U32(engine + 0x54);
  if (ReadableGameRange(base, manager, 0x3d0)) {
    // Visit the observed cell category before generic pools can fill the
    // 32-entry budget with loot. All headers lie within the checked manager.
    auto scan_category = [&](uint32_t category) {
      const auto entry = manager + 0x30 + category * 0x18;
      scan(REX_LOAD_U32(entry), REX_LOAD_U32(entry + 4));
    };
    scan_category(11);
    for (uint32_t category = 0; category < 11 && count < 32; ++category) {
      scan_category(category);
    }
    scan(REX_LOAD_U32(manager + 0x3c0), REX_LOAD_U32(manager + 0x3c4));
  }
  scan(REX_LOAD_U32(engine + 0x12c), ActorSlots(base, engine));
  out += "]";
  return out;
}

void toohuman::ApplyPoseCommand(uint8_t* base, uint32_t pawn, std::string line) {
  for (auto& ch : line) {
    if (ch == ',') {
      ch = ' ';
    }
  }
  std::istringstream ss(line);
  ss >> std::ws;
  const bool turn_only = ss.peek() == 'f';
  float x{}, y{}, z{};
  if (turn_only) {
    std::string command;
    if (!(ss >> command) || command != "face") return;
  } else if (!(ss >> x >> y >> z) || !std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z)) {
    return;
  }
  ss >> std::ws;
  const bool set_yaw = turn_only || !ss.eof();
  double degrees{};
  if (set_yaw) {
    if (!(ss >> degrees) || !std::isfinite(degrees)) return;
    ss >> std::ws;
    if (!ss.eof()) return;
  }
  if (!turn_only) {
    REX_STORE_U32(pawn + kPosition, std::bit_cast<uint32_t>(x));
    REX_STORE_U32(pawn + kPosition + 4, std::bit_cast<uint32_t>(y));
    REX_STORE_U32(pawn + kPosition + 8, std::bit_cast<uint32_t>(z));
  }
  if (set_yaw) {
    const auto units = std::lround(std::remainder(degrees, 360.0) * (65536.0 / 360.0));
    const auto yaw = static_cast<uint32_t>(units) & 0xffff;
    REX_STORE_U32(pawn + kYawCopy, yaw);
    REX_STORE_U32(pawn + kDesiredYaw, yaw);
  }
}

namespace {

// One-shot structure dump used to locate the actor/pawn list for enemy
// telemetry. Writes <state>.dump; enabled only via TOOHUMAN_PLAYTEST_DUMP=1.
void DumpDiagnostics(uint8_t* base, const std::filesystem::path& state_path) {
  auto path = state_path;
  path += ".dump";
  std::ofstream f(path.string(), std::ios::binary);
  if (!f) {
    return;
  }
  const auto engine = REX_LOAD_U32(kGameEngine);
  if (!ReadableGameRange(base, engine, 0x800)) {
    f << "engine invalid: " << fmt::format("{:08x}", engine) << "\n";
    return;
  }
  DumpBlock(base, f, "ENGINE", engine, 0x800);
  for (uint32_t off = 0; off < 0x400; off += 4) {
    const auto p = REX_LOAD_U32(engine + off);
    DumpBlock(base, f, fmt::format("ENG+{:x}", off), p, 0x200);
  }
  const auto controllers = REX_LOAD_U32(engine + kLocalControllers);
  const auto count = REX_LOAD_U32(engine + kLocalControllerCount);
  if (count && count <= 8 && ReadableGameRange(base, controllers, count * 4)) {
    DumpBlock(base, f, "CONTROLLERS", controllers, count * 4);
    for (uint32_t i = 0; i < count; ++i) {
      const auto ctrl = REX_LOAD_U32(controllers + i * 4);
      if (ReadableGameRange(base, ctrl, 0xA00)) {
        DumpBlock(base, f, fmt::format("CTRL[{}]", i), ctrl, 0xA00);
        const auto pawn = REX_LOAD_U32(ctrl + kControllerPawn);
        DumpBlock(base, f, fmt::format("PAWN[{}]", i), pawn, 0x1900);
      }
    }
  }
  DumpActorList(base, f, "ENG88", REX_LOAD_U32(engine + 0x88), 128);
  DumpActorList(base, f, "ENG174", REX_LOAD_U32(engine + 0x174), 128);
  DumpActorList(base, f, "ENG12c", REX_LOAD_U32(engine + 0x12c), ActorSlots(base, engine));
  DumpActorList(base, f, "ENG15c", REX_LOAD_U32(engine + 0x15c), 64);
}

std::string ActiveFlags(uint8_t* base, uint32_t character, uint32_t offset, const FlagGroup& names) {
  if (!character || names.empty()) {
    return "null";
  }
  const auto words = REX_LOAD_U32(character + offset);
  const auto count = REX_LOAD_U32(character + offset + 4);
  if (count == 0 || count > 32 || !ReadableGameRange(base, words, count * 4)) {
    return "null";
  }
  std::array<uint32_t, 32> values{};
  for (uint32_t index = 0; index < count; ++index) {
    values[index] = REX_LOAD_U32(words + index * 4);
  }
  std::string json = "[";
  for (const auto& flag : names) {
    if (flag.id / 32 < count && (values[flag.id / 32] & (1u << (flag.id % 32))) &&
        flag.name.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_") ==
            std::string_view::npos) {
      if (json.size() > 1) {
        json += ',';
      }
      json += fmt::format("\"{}\"", flag.name);
    }
  }
  json += ']';
  return json;
}

class PlaytestState {
 public:
  PlaytestState() {
    const char* path = std::getenv("TOOHUMAN_PLAYTEST_STATE_FILE");
    if (path && *path) {
      output_ = path;
      pending_ = output_;
      pending_ += ".next";
      const char* flag = std::getenv("TOOHUMAN_PLAYTEST_LOCK_HEALTH");
      lock_health_ = flag && std::string_view(flag) == "1";
    }
  }

  void IncomingDamage(uint8_t* base, uint32_t receiver) {
    if (output_.empty()) {
      return;
    }
    std::lock_guard lock(mutex_);
    if (image_supported_ && receiver && receiver == LocalPawn(base)) {
      ++damage_events_;
      Protect(base, receiver);
    }
  }

  void Update(uint8_t* base) {
    if (output_.empty()) {
      return;
    }
    std::lock_guard lock(mutex_);
    // Refuse the offsets if the loaded image doesn't carry the expected
    // godmode handler and Baldur health getter.
    image_supported_ = REX_LOAD_U32(0x83255f40) == 0x8249a698 &&
                       REX_LOAD_U32(0x823e72f8) == 0x80630840;
    if (!image_supported_) {
      if (sequence_ == 0) {
        Publish("{\"status\":\"unsupported_image\"}\n");
      }
      return;
    }

    if (std::getenv("TOOHUMAN_PLAYTEST_DUMP") != nullptr && (dump_counter_++ % 120) == 0) {
      DumpDiagnostics(base, output_);
    }

    const auto pawn = LocalPawn(base);
    if (pawn) {
      MaybeTeleport(base, pawn);
    }
    const int health = pawn ? std::bit_cast<int32_t>(REX_LOAD_U32(pawn + kHealth)) : 0;
    const int max_health = pawn ? std::bit_cast<int32_t>(REX_LOAD_U32(pawn + kMaxHealth)) : 0;
    const bool protected_player = pawn && Protect(base, pawn);

    const auto now = std::chrono::steady_clock::now();
    if (now < next_sample_ && pawn == last_pawn_) {
      return;
    }
    next_sample_ = now + std::chrono::milliseconds(200);
    last_pawn_ = pawn;
    if (!pawn) {
      Publish(fmt::format("{{\"version\":1,\"sequence\":{},\"status\":\"no_player\"}}\n",
                          sequence_ + 1));
      return;
    }
    const auto x = std::bit_cast<float>(REX_LOAD_U32(pawn + kPosition));
    const auto y = std::bit_cast<float>(REX_LOAD_U32(pawn + kPosition + 4));
    const auto z = std::bit_cast<float>(REX_LOAD_U32(pawn + kPosition + 8));
    const auto position = (std::isfinite(x) && std::isfinite(y) && std::isfinite(z))
                              ? fmt::format("[{},{},{}]", x, y, z)
                              : "null";
    if (game_flags_.empty()) {
      LoadFlagNames(base, game_flags_, checkpoint_flags_);
    }
    auto character = REX_LOAD_U32(pawn + kCharacterData);
    if (!ReadableGameRange(base, character, kCheckpointFlags + 8)) {
      character = 0;
    }
    const auto map = CheckpointMap(base, character);
    const auto yaw = (REX_LOAD_U32(pawn + kYaw) & 0xffff) * (360.0 / 65536);
    const auto actors = toohuman::ActorsJson(base, REX_LOAD_U32(kGameEngine), pawn);
    const auto cells = toohuman::CellsJson(base, REX_LOAD_U32(kGameEngine));
    Publish(fmt::format("{{\"version\":1,\"sequence\":{},\"status\":\"{}\","
                        "\"pawn\":{},\"position\":{},\"yaw_deg\":{},\"health\":{},\"max_health\":{},"
                        "\"damage_events\":{},\"game_flags\":{},\"checkpoint_flags\":{},"
                        "\"checkpoint_map\":{},\"health_lock_active\":{},\"actors\":{},\"cells\":{}}}\n",
                        sequence_ + 1, health <= 0 && max_health > 0 ? "dead" : "playing",
                        pawn, position, yaw, health, max_health,
                        damage_events_, ActiveFlags(base, character, kStoryFlags, game_flags_),
                        ActiveFlags(base, character, kCheckpointFlags, checkpoint_flags_),
                        map.empty() ? "null" : fmt::format("\"{}\"", map), protected_player,
                        actors, cells));
  }

 private:
  // Development sessions only. Accept x y z [yaw_degrees] or face yaw_degrees.
  // Parse all fields before changing either position or rotation.
  void MaybeTeleport(uint8_t* base, uint32_t pawn) {
    const auto path = output_.parent_path() / "teleport";
    std::error_code error;
    const auto stamp = std::filesystem::last_write_time(path, error);
    if (error) {
      return;
    }
    if (teleport_loaded_ && stamp == last_teleport_time_) {
      return;
    }
    std::ifstream in(path);
    if (!in) {
      return;
    }
    std::string line;
    std::getline(in, line);
    toohuman::ApplyPoseCommand(base, pawn, line);
    last_teleport_time_ = stamp;
    teleport_loaded_ = true;
  }

  bool Protect(uint8_t* base, uint32_t pawn) const {
    if (!lock_health_ || std::bit_cast<int32_t>(REX_LOAD_U32(pawn + kHealth)) <= 0 ||
        REX_LOAD_U32(pawn + kMaxHealth) == 0) {
      return false;
    }
    // Zero disables damage, so apply the native switches without stacking
    // repeated calls to godmode or touching health on a dead pawn.
    if (std::bit_cast<int32_t>(REX_LOAD_U32(pawn + kCanTakeDamage)) > 0) {
      REX_STORE_U32(pawn + kCanTakeDamage, 0);
    }
    if (REX_LOAD_U32(pawn + kSecondaryDamageSwitch) != 0) {
      REX_STORE_U32(pawn + kSecondaryDamageSwitch, 0);
    }
    return true;
  }

  void Publish(std::string_view payload) {
    std::ofstream file(pending_, std::ios::binary | std::ios::trunc);
    file << payload;
    file.close();
    if (file) {
      std::error_code error;
      std::filesystem::rename(pending_, output_, error);
      if (!error) {
        ++sequence_;
      }
    }
  }

  std::filesystem::path output_;
  std::filesystem::path pending_;
  std::mutex mutex_;
  std::chrono::steady_clock::time_point next_sample_{};
  FlagGroup game_flags_;
  FlagGroup checkpoint_flags_;
  uint64_t sequence_ = 0;
  uint64_t damage_events_ = 0;
  uint32_t last_pawn_ = 0;
  bool lock_health_ = false;
  bool image_supported_ = false;
  uint32_t dump_counter_ = 0;
  bool teleport_loaded_ = false;
  std::filesystem::file_time_type last_teleport_time_{};
};

PlaytestState& State() {
  static PlaytestState state;
  return state;
}

}  // namespace

// The game polls this wrapper on its input thread as part of each update. Read
// the active pawn afresh so a campaign reload never leaves a stale address.
extern "C" REX_FUNC(sub_82A45CF0) {
  if (ctx.r3.u32 == 0) {
    State().Update(base);
  }
  __imp__sub_82A45CF0(ctx, base);
}

// Baldur's damage override forwards to the common pawn handler. Recheck the
// local pawn here as well, before other game code can consume damage.
extern "C" REX_FUNC(sub_825DFDB8) {
  State().IncomingDamage(base, ctx.r3.u32);
  __imp__sub_825DFDB8(ctx, base);
}
