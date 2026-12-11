#pragma once
// AION2-Radar 外部只读 UE5 雷达 —— 公共类型
// 只读：全程仅 ReadProcessMemory，无句柄写入、无注入、无 DLL 加载。

#include <cstdint>
#include <string>
#include <vector>
#include <map>

namespace aion2radar {

// ---------------- 配置 ----------------
struct Ue5Offsets {
    uint64_t GWorld = 0;
    uint64_t GEngine = 0;
    uint64_t GNames = 0;
    uint64_t GObjects = 0;
};

struct StructOffsets {
    // UWorld
    uint64_t UWorld_PersistentLevel = 0x30;
    uint64_t UWorld_OwningGameInstance = 0x1B0;
    // UGameInstance
    uint64_t GameInstance_LocalPlayers = 0x38;
    // ULocalPlayer
    uint64_t LocalPlayer_PlayerController = 0x30;
    // APlayerController
    uint64_t PlayerController_Pawn = 0x33A0;
    // ULevel
    uint64_t Level_Actors = 0xA0;
    // AActor
    uint64_t Actor_RootComponent = 0x1F8;
    uint64_t Actor_NamePrivate = 0x18;
    // USceneComponent
    uint64_t SceneComponent_RelativeLocation = 0x140;
    uint64_t SceneComponent_ComponentToWorld = 0x1E0;
};

struct EntityClassRule {
    std::string type;                       // player_enemy / monster / ...
    std::vector<std::string> nameMatches;   // FName 关键词
};

struct EntitiesConfig {
    std::vector<EntityClassRule> rules;
    double distMinM = 1.0;
    double distMaxM = 300.0;
};

struct RadarConfig {
    uint32_t refreshMs = 100;
    double rangeM = 120;
    std::vector<double> rangeSteps;
    double zoomFactor = 1.15;
    uint32_t windowW = 480;
    uint32_t windowH = 480;
    bool alwaysOnTop = true;
    bool rotateWithPlayer = true;
};

struct ProcessConfig {
    std::string executable = "Aion2.exe";
    uint32_t scanRetryMs = 3000;
};

// FNamePool 布局参数（UE5 FNameEntry：uint16 header，bit0=bIsWide, bit1=bPureAnsi, len 从 bit2 起）
struct FNamePoolConfig {
    uint32_t blockShift = 16;       // FNameEntryHandle.Block = index >> blockShift
    uint32_t entryStride = 2;       // Offset 单位（字节×2 对齐）
    uint32_t blocksOff = 16;        // FNamePool::Blocks 数组偏移
    uint32_t headerLenShift = 2;    // entry header 里长度字段起始位
};

struct Config {
    ProcessConfig process;
    Ue5Offsets ue5;
    StructOffsets structs;
    EntitiesConfig entities;
    RadarConfig radar;
    FNamePoolConfig fnpool;
    std::string logFile = "radar.log";

    static Config load(const std::string& path);
};

// ---------------- 实体 ----------------
struct Vec3 {
    double x = 0, y = 0, z = 0;
};

enum class EntType { PlayerEnemy, PlayerFriendly, PlayerSelf, Monster, Npc, Gather, Portal, Loot, Unknown };

struct Entity {
    uint64_t actor = 0;
    std::string name;      // FName 解析结果
    EntType type = EntType::Unknown;
    Vec3 world;            // ComponentToWorld 平移分量（游戏单位）
    Vec3 rel;              // 相对玩家位置（米）——雷达绘制用
    double distM = 0;      // 米（按 100 uu/m）
    double heading = 0;    // 相对本地的朝向角（弧度）
};

} // namespace aion2radar
