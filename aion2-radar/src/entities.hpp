#pragma once
// 实体分类器：FName 关键词 → EntType + 颜色/显示名（渲染层使用）

#include "common.hpp"
#include <windows.h>   // COLORREF / RGB
#include <string>

namespace aion2radar {

inline const char* typeLabel(EntType t) {
    switch (t) {
        case EntType::PlayerEnemy:    return "ENEMY";
        case EntType::PlayerFriendly: return "ALLY";
        case EntType::PlayerSelf:     return "SELF";
        case EntType::Monster:        return "MOB";
        case EntType::Npc:            return "NPC";
        case EntType::Gather:         return "GATHER";
        case EntType::Portal:         return "PORTAL";
        case EntType::Loot:           return "LOOT";
        default:                      return "?";
    }
}

// 0x00BBGGRR
inline COLORREF typeColor(EntType t) {
    switch (t) {
        case EntType::PlayerEnemy:    return RGB(255, 60, 60);
        case EntType::PlayerFriendly: return RGB(60, 200, 255);
        case EntType::PlayerSelf:     return RGB(255, 255, 255);
        case EntType::Monster:        return RGB(255, 170, 0);
        case EntType::Npc:            return RGB(170, 170, 255);
        case EntType::Gather:         return RGB(60, 255, 60);
        case EntType::Portal:         return RGB(255, 0, 255);
        case EntType::Loot:           return RGB(255, 255, 0);
        default:                      return RGB(160, 160, 160);
    }
}

} // namespace aion2radar
