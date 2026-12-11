#include "ue5.hpp"
#include "names.hpp"
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstring>

namespace aion2radar {

bool Ue5World::init(const GameProcess& gp, const MemReader& rd, const Config& cfg, std::string& err) {
    gp_ = gp;
    if (cfg.ue5.GWorld == 0) {
        // 未配置偏移：用 UE5 引擎特征码自动扫描 GWorld（扫描只读，安全）
        uint64_t found = scanForGWorld(rd, gp);
        if (!found) {
            err = "GWorld offset not set in offsets.json and signature scan failed; run Dumper-7 and fill ue5.GWorld";
            return false;
        }
        gWorldAddr_ = found;
        manualOffsets_ = false;
    } else {
        gWorldAddr_ = gp.base + cfg.ue5.GWorld;
        manualOffsets_ = true;
    }
    if (cfg.ue5.GNames) {
        gNamesAddr_ = gp.base + cfg.ue5.GNames;
    } else {
        err = "GNames offset required in offsets.json (run Dumper-7)";
        return false;
    }
    return true;
}

uint64_t Ue5World::gWorld() const { return gWorldAddr_; }
uint64_t Ue5World::gNames() const { return gNamesAddr_; }

// ---------------- GWorld 特征扫描 ----------------
// 思路（无符号静态兜底）：GWorld 全局变量常被引擎主循环函数以
//   mov rax, [rip + GWorld]   → 48 8B 05 xx xx xx xx
// 的形式引用。扫描 .text 区所有 `48 8B 05`，对每个 RIP 目标验证：
// 读出的指针是可读地址且 UWorld->PersistentLevel 也能读通 → 判定命中。
uint64_t Ue5World::scanForGWorld(const MemReader& rd, const GameProcess& gp) {
    // 分块读 .text（0x1000 对齐，最大前 64MB）
    const uint64_t TEXT_MAX = 64ull * 1024 * 1024;
    const size_t CHUNK = 0x100000;
    std::vector<uint8_t> buf(CHUNK);
    for (uint64_t off = 0; off < TEXT_MAX; off += CHUNK - 16) {
        if (!rd.readRaw(gp.base + off, buf.data(), buf.size())) break;
        for (size_t i = 0; i + 7 < buf.size(); ++i) {
            if (buf[i] == 0x48 && buf[i+1] == 0x8B && buf[i+2] == 0x05) {
                int32_t rel = 0;
                std::memcpy(&rel, &buf[i+3], sizeof(rel));   // 免严格别名 UB
                uint64_t target = gp.base + off + i + 7 + (uint64_t)(int64_t)rel;
                // 验证：[target] 是指针，且 *[target]+0x30 处能读到指针
                uint64_t world = 0;
                if (rd.readPtr(target, world)) {
                    uint64_t level = 0;
                    if (rd.readPtr(world + 0x30, level)) {
                        // 再验证 level+0xA0 的 Actors 指针可读
                        uint64_t actors = 0;
                        if (rd.readPtr(level + 0xA0, actors)) {
                            return target;
                        }
                    }
                }
            }
        }
    }
    return 0;
}

// ---------------- 实体遍历 ----------------

static bool nameContainsAny(const std::string& name, const std::vector<std::string>& kws) {
    for (auto& k : kws) {
        if (!k.empty() && name.find(k) != std::string::npos) return true;
    }
    return false;
}

static EntType typeForRule(const std::string& rule) {
    if (rule == "player_enemy" || rule == "player_friendly") {
        return rule == "player_enemy" ? EntType::PlayerEnemy : EntType::PlayerFriendly;
    }
    if (rule == "player_self") return EntType::PlayerSelf;
    if (rule == "monster") return EntType::Monster;
    if (rule == "npc") return EntType::Npc;
    if (rule == "gather") return EntType::Gather;
    if (rule == "portal") return EntType::Portal;
    if (rule == "loot") return EntType::Loot;
    return EntType::Unknown;
}

std::vector<Entity> Ue5World::entities(const MemReader& rd, const StructOffsets& so,
                                       const EntitiesConfig& ec, std::string* err) {
    std::vector<Entity> out;
    uint64_t world = 0;
    if (!rd.readPtr(gWorldAddr_, world)) { if (err) *err = "GWorld unreadable";
     return out; }

    // UWorld->PersistentLevel
    uint64_t level = 0;
    if (!rd.readPtr(world + so.UWorld_PersistentLevel, level)) {
        if (err) *err = "PersistentLevel unreadable (structs.UWorld.PersistentLevel wrong?)";
            return out;
    }
    // ULevel->Actors (TArray)
    uint64_t actorsArr = level + so.Level_Actors;
    uint64_t arrData = 0, arrNum = 0;
    if (!rd.readPtr(actorsArr, arrData)) { if (err) *err = "Actors data unreadable";
     return out; }
    if (!rd.read(actorsArr + 8, arrNum)) { if (err) *err = "Actors num unreadable";
     return out; }
    uint32_t count = (uint32_t)arrNum;
    if (count == 0 || count > 0x20000) { if (err) *err = "Actors count out of range: " + std::to_string(count); return out; }

    // 本地玩家 pawn（用于距离/朝向基准）
    uint64_t localPawn = 0;
    if (rd.readPtr(world + so.UWorld_OwningGameInstance, localPawn) ) {
        // UGameInstance->LocalPlayers (TArray<ULocalPlayer*>)
        uint64_t lpArr = localPawn + so.GameInstance_LocalPlayers;
        uint64_t lpData = 0;
        if (rd.readPtr(lpArr, lpData)) {
            uint64_t lp = 0;
            if (rd.readPtr(lpData, lp)) {
                if (rd.readPtr(lp + so.LocalPlayer_PlayerController, lp)) {
                    uint64_t pc = lp;
                    if (pc) rd.readPtr(pc + so.PlayerController_Pawn, localPawn);
                }
            }
        }
    }

    Vec3 me;
    if (localPawn) {
        uint64_t root = 0;
        if (rd.readPtr(localPawn + so.Actor_RootComponent, root))
            rd.readTranslation(root + so.SceneComponent_ComponentToWorld, me);
    }

    for (uint32_t i = 0; i < count; ++i) {
        uint64_t actor = 0;
        if (!rd.readPtr(arrData + (uint64_t)i * 8, actor) || !actor) continue;

        // 根组件必须有（无根组件的 actor 无世界坐标）
        uint64_t root = 0;
        if (!rd.readPtr(actor + so.Actor_RootComponent, root) || !root) continue;

        // FName → 字符串（按类型规则预筛，省一次坐标读）
        std::string name;
        if (!rd.readFName(actor + so.Actor_NamePrivate, name) || name.empty()) continue;
        if (name.rfind("None", 0) == 0) continue;

        EntType type = EntType::Unknown;
        bool matched = false;
        for (auto& rule : ec.rules) {
            if (nameContainsAny(name, rule.nameMatches)) { type = typeForRule(rule.type); matched = true; break; }
        }
        if (!matched) continue;   // 只显示规则内实体，避免海量装饰 actor

    Vec3 pos;
        if (!rd.readTranslation(root + so.SceneComponent_ComponentToWorld, pos)) {
            rd.readTranslation(root + so.SceneComponent_RelativeLocation, pos);  // 退路
        }

        Entity e;
        e.actor = actor;
        e.name = std::move(name);
        e.type = type;
        e.world = pos;
        // 相对玩家坐标（米）——雷达绘制用（玩家居中）
        double dx = pos.x - me.x, dy = pos.y - me.y, dz = pos.z - me.z;
        e.rel.x = dx / 100.0;
        e.rel.y = dy / 100.0;
        e.rel.z = dz / 100.0;
        // UE 单位 1 uu = 1cm → 米
        e.distM = std::sqrt(dx*dx + dy*dy + dz*dz) / 100.0;
        e.heading = std::atan2(dy, dx);
        if (e.distM >= ec.distMinM && e.distM <= ec.distMaxM) out.push_back(std::move(e));
    }
    if (err) err->clear();
    return out;
}

} // namespace aion2radar
