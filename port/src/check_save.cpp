// Offline verifier for the retail 0x42 save container. Use the SDK's tool
// loader to read MyDigest from the user's own XEX. No guest entry point runs.
#include <algorithm>
#include <array>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <vector>

#include <openssl/sha.h>
#include <rex/kernel/init.h>
#include <rex/runtime.h>
#include <rex/system/kernel_state.h>
#include <rex/system/user_module.h>

namespace {
using Prefix = std::array<uint8_t, 32>;

bool CheckSave(const char* path, const Prefix& prefix) {
  auto fail = [path](const char* reason) {
    std::fprintf(stderr, "%s - %s\n", path, reason);
    return false;
  };
  std::ifstream file(path, std::ios::binary | std::ios::ate);
  if (!file) return fail("cannot open file");
  const auto size = file.tellg();
  if (size < 0x30 || size > 16 * 1024 * 1024) return fail("unexpected file size");
  std::vector<uint8_t> data(prefix.size() + size);
  std::copy(prefix.begin(), prefix.end(), data.begin());
  auto* save = data.data() + prefix.size();
  if (!file.seekg(0).read(reinterpret_cast<char*>(save), size)) return fail("short read");
  auto word = [save](size_t offset) {
    return rex::memory::load_and_swap<uint32_t>(save + offset);
  };
  if (word(0) != 0x12345678 || word(4) != 0x30 || word(8) != 0x54483100 || word(12) != 0x42) {
    return fail("unsupported TH1 header");
  }
  const auto used = word(0x24);
  if (used < 0x48 || used > size) return fail("invalid used size");
  if (word(0x28) != 1 && word(0x28) != 3) return fail("unsupported save type");

  // 0x828CDFC0 / 0x828CE0D0 replace the hash field with 0x2A and 19 zeros
  // before hashing exactly the used bytes. The trailing allocation is padding.
  std::array<uint8_t, SHA_DIGEST_LENGTH> stored{}, computed{};
  std::copy_n(save + 0x10, stored.size(), stored.begin());
  std::fill_n(save + 0x10, stored.size(), 0);
  save[0x10] = 0x2a;
  if (!SHA1(data.data(), prefix.size() + used, computed.data())) return fail("SHA-1 failed");
  if (computed != stored) return fail("digest mismatch");
  std::printf("%s - OK (%s, %u used bytes)\n", path,
              word(0x28) == 3 ? "campaign" : "profile", used);
  return true;
}
}  // namespace

int main(int argc, char** argv) {
  if (argc < 3) {
    std::fprintf(stderr, "Usage: %s <extracted directory> <savegame.txt> [...]\n", argv[0]);
    return 2;
  }
  rex::Runtime runtime(std::filesystem::absolute(argv[1]).string());
  if (runtime.Setup({.kernel_init = rex::kernel::InitializeKernel, .tool_mode = true}) ||
      runtime.LoadXexImage("game:\\default.xex")) {
    std::fprintf(stderr, "Cannot read default.xex from %s\n", argv[1]);
    return 2;
  }
  auto module = runtime.kernel_state()->GetExecutableModule();
  uint32_t address = 0, length = 0;
  Prefix prefix;
  if (!module || module->title_id() != 0x4D5307DE ||
      module->GetSection("MyDigest", &address, &length) || length != prefix.size() ||
      address != 0x833A0080) {
    std::fprintf(stderr, "Expected the Too Human USA retail MyDigest resource\n");
    return 2;
  }
  std::copy_n(runtime.memory()->TranslateVirtual<uint8_t*>(address), length, prefix.begin());
  bool ok = true;
  for (int i = 2; i < argc; ++i) {
    if (!CheckSave(argv[i], prefix)) ok = false;
  }
  return ok ? 0 : 1;
}
