#pragma once

#include <cstdint>
#include <string>

namespace toohuman {
void ApplyPoseCommand(uint8_t* base, uint32_t pawn, std::string line);
std::string ActorsJson(uint8_t* base, uint32_t engine, uint32_t player_pawn);
std::string CellsJson(uint8_t* base, uint32_t engine);
}
