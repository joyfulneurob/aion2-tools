#include "names.hpp"
#include "memory.hpp"

namespace aion2radar {

// UE5 FNamePool 条目解析（只读）：
//   FNamePool 布局: { ..., CurrentBlock/CurrentByteCursor, Lock, Blocks[8192] }
//   每个 block 64KB（0x10000）；FNameEntryHandle = block<<16 | offset/2
//   FNameEntry: { uint16 Header(bIsWide<<15 | bEncoded | len), char data[] }
std::string NamePool::entry(uint64_t gNames, uint32_t index, uint32_t entryStride,
                            uint32_t blocksOff, uint32_t blockShift, const MemReader& rd) {
    if (!gNames) return {};
    uint32_t block = index >> blockShift;
    uint32_t offset = (index & ((1u << blockShift) - 1)) * entryStride;

    uint64_t blockArr = gNames + blocksOff;
    uint64_t blockPtr = 0;
    if (!rd.readPtr(blockArr + (uint64_t)block * sizeof(uint64_t), blockPtr)) return {};

    uint64_t entryAddr = blockPtr + offset;
    uint16_t header = 0;
    if (!rd.read(entryAddr, header)) return {};
    bool wide = (header & 0x1) != 0;          // bit0 = bIsWide（UE4.23+ FNameEntryHeader）
    if (wide) return {};   // 实体名均为 ANSI；宽字符路径保持只读简单，直接放弃

    char buf[512];
    if (!rd.readRaw(entryAddr + 2, buf, sizeof(buf) - 1)) return {};
    buf[sizeof(buf) - 1] = '\0';
    uint32_t len = header >> 2;               // bit1=bPureAnsi, 长度从 bit2 起
    if (len >= sizeof(buf)) len = sizeof(buf) - 1;
    buf[len] = '\0';
    return std::string(buf);
}

} // namespace aion2radar
