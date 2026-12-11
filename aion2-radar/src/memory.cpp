#include "memory.hpp"
#include "names.hpp"
#include <cstring>

namespace aion2radar {

bool MemReader::readTranslation(uint64_t transformAddr, Vec3& out) const {
    // UE5 FTransform 内存布局（x64, 自然对齐）:
    //   +0x00 FQuat Rotation { X, Y, Z, W }  — 4 x float = 0x10
    //   +0x10 对齐填充 (FTransform 含 vector register 对齐要求) → 0x10
    //   +0x20 FVector Translation { X, Y, Z, Pad } — 0x20
    //   +0x40 FVector Scale3D
    // 各版本可能差异；此实现按 Dumper-7 输出的标准布局，异常时由调用方退回 RelativeLocation。
    struct { float x, y, z, pad; } tr{};
    if (!read(transformAddr + 0x20, tr)) return false;
    out.x = tr.x; out.y = tr.y; out.z = tr.z;
    return true;
}

bool MemReader::readFName(uint64_t nameAddr, std::string& out) const {
    uint64_t handle = 0;
    if (!read(nameAddr, handle)) return false;   // FName 的 ComparisonIndex(低32) + Number(高32) 打包
    uint32_t index = (uint32_t)(handle & 0xFFFFFFFF);
    uint32_t number = (uint32_t)(handle >> 32);
    out = NamePool::entry(gNames_, index, entryStride_, blocksOff_, blockShift_, *this);
    if (number > 0) {
        out += "_" + std::to_string(number - 1);   // UE 命名规则：FName_0 起
    }
    return true;
}

} // namespace aion2radar
