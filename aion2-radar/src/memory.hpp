#pragma once
// 只读内存访问封装。全项目唯一的进程内存出入口：仅 ReadProcessMemory。

#include "common.hpp"
#include "process.hpp"

#include <windows.h>
#include <string>

namespace aion2radar {

class MemReader {
public:
    explicit MemReader(ReadOnlyHandle& h) : h_(h) {}

    template <typename T>
    bool read(uint64_t addr, T& out) const {
        return readRaw(addr, &out, sizeof(T));
    }

    bool readRaw(uint64_t addr, void* buf, size_t len) const {
        if (!h_.ok() || !addr) return false;
        SIZE_T got = 0;
        if (!ReadProcessMemory(h_.get(), (LPCVOID)addr, buf, len, &got)) return false;
        return got == len;
    }

    // 指针解引用：读出指针并判空
    bool readPtr(uint64_t addr, uint64_t& out) const {
        if (!read(addr, out)) return false;
        return out != 0;
    }

    // 指针链：base + [o1] + o2 + ... 最终读出目标地址（返回最终地址，不解引用）
    bool walkChain(uint64_t base, const std::vector<uint64_t>& offsets, uint64_t& finalAddr) const {
        uint64_t cur = base;
        for (size_t i = 0; i < offsets.size(); ++i) {
            cur += offsets[i];
            if (i + 1 < offsets.size()) {           // 中间节点是指针
                if (!readPtr(cur, cur)) return false;
            }
        }
        finalAddr = cur;
        return true;
    }

    // UE5 FTransform（ComponentToWorld）：FQuat(16B float xyz + w pad) + Vec3(24B) + Vec3 scale(24B)
    // 平移在 0x20..0x38（相对 FTransform 起点）
    bool readTranslation(uint64_t transformAddr, Vec3& out) const;

    // UE5 FName：两字段（ComparisonIndex/Number），按 FNamePool 编码还原字符串
    bool readFName(uint64_t nameAddr, std::string& out) const;

    void setNamesBase(uint64_t gNames) { gNames_ = gNames; }
    void setFNamePool(const FNamePoolConfig& p) {
        blockShift_ = p.blockShift; entryStride_ = p.entryStride;
        blocksOff_ = p.blocksOff; headerLenShift_ = p.headerLenShift;
    }

private:
    ReadOnlyHandle& h_;
    uint64_t gNames_ = 0;
    uint32_t blockShift_ = 16;   // handle >> 16 → block index
    uint32_t entryStride_ = 2;
    uint32_t blocksOff_ = 16;    // FNamePool::Blocks 数组偏移（按 0x10 对齐的经典布局）
    uint32_t headerLenShift_ = 2;
};

} // namespace aion2radar
