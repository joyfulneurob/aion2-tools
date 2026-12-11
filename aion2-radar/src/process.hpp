#pragma once
// 进程定位：Toolhelp32 快照找主模块句柄。只 open PROCESS_VM_READ | PROCESS_QUERY_INFORMATION。

#include "common.hpp"
#include <string>
#include <cstdint>

#include <windows.h>

namespace aion2radar {

struct GameProcess {
    DWORD pid = 0;
    uint64_t base = 0;       // 主模块基址
    uint64_t size = 0;       // 主模块大小
    std::string exe;         // 完整路径

    bool valid() const { return pid != 0 && base != 0; }
};

class ProcessFinder {
public:
    // exeName 不区分大小写比较文件名（不含路径）
    // retryMs=0 时只扫一次；>0 时循环直到找到（主线程调用会阻塞）
    static GameProcess find(const std::string& exeName, uint32_t retryMs = 0);
};

// 打开只读句柄（RAII）
class ReadOnlyHandle {
public:
    explicit ReadOnlyHandle(DWORD pid);
    ~ReadOnlyHandle();
    ReadOnlyHandle(const ReadOnlyHandle&) = delete;
    ReadOnlyHandle& operator=(const ReadOnlyHandle&) = delete;

    HANDLE get() const { return h_; }
    bool ok() const { return h_ != nullptr; }
private:
    HANDLE h_ = nullptr;
};

} // namespace aion2radar
