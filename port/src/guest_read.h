#pragma once

#include <rex/runtime.h>
#include <rex/system/xmemory.h>

// Diagnostic reads follow guest pointers which can be stale during a reload.
// Require one readable committed region covering the entire requested range.
// QueryRegionInfo counts whole pages, including the first page's leading bytes.
inline bool ReadableGameRange(uint8_t* base, uint32_t address, uint32_t bytes) {
  if (!bytes || bytes > 0x70000000 || address < 0x10000 ||
      address > 0x70000000 - bytes || (address & 3)) {
    return false;
  }
  auto* runtime = rex::Runtime::instance();
  auto* memory = runtime ? runtime->memory() : nullptr;
  if (!memory || memory->virtual_membase() != base) {
    return false;
  }
  auto* heap = memory->LookupHeap(address);
  rex::memory::HeapAllocationInfo region{};
  return heap && heap->QueryRegionInfo(address, &region) &&
         (region.state & rex::memory::kMemoryAllocationCommit) &&
         (region.protect & rex::memory::kMemoryProtectRead) &&
         (address % heap->page_size()) + bytes <= region.region_size;
}
