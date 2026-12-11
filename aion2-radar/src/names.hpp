#pragma once
// UE5 FNamePool（UE 4.23+ / UE5）只读解析。
// 布局：FNamePool { CurrentBlock(相对), Lock, Blocks[8192] }，每 block 64KB，entry 2 字节对齐。

#include "common.hpp"
#include <string>
#include <cstdint>

namespace aion2radar {

class MemReader;

class NamePool {
public:
    // index → 实体名字符串。失败返回空串。
    // gNames = 模块基址 + offsets.json 的 GNames 偏移
    static std::string entry(uint64_t gNames, uint32_t index, uint32_t entryStride,
                             uint32_t blocksOff, uint32_t blockShift, const MemReader& rd);
};

} // namespace aion2radar
