#pragma once
// UE5 世界视图：GWorld → PersistentLevel → Actors 全量遍历（只读）。
// 兼容两种偏移来源：offsets.json 手填（Dumper-7 产出）与特征码自动扫描兜底。

#include "common.hpp"
#include "process.hpp"
#include "memory.hpp"
#include <string>

namespace aion2radar {

class Ue5World {
public:
    // 初始化：定位 GWorld/GNames。失败时 err 给出需要跑 Dumper-7 的提示。
    bool init(const GameProcess& gp, const MemReader& rd, const Config& cfg, std::string& err);

    uint64_t gWorld() const;
    uint64_t gNames() const;

    // 全量实体提取（PersistentLevel->Actors 数组遍历 + FName 解析 + FTransform 坐标）
    // err 为空表示成功；非空为诊断信息（框架继续跑，只是本轮没实体）
    std::vector<Entity> entities(const MemReader& rd, const StructOffsets& so,
                                 const EntitiesConfig& ec, std::string* err = nullptr);

    // 在 .text 扫描 mov rax,[rip+GWorld] 引用并验证（无偏移时的兜底）
    static uint64_t scanForGWorld(const MemReader& rd, const GameProcess& gp);

    bool manualOffsets() const { return manualOffsets_; }

private:
    GameProcess gp_{};
    uint64_t gWorldAddr_ = 0;
    uint64_t gNamesAddr_ = 0;
    bool manualOffsets_ = false;
};

} // namespace aion2radar
