#include "process.hpp"
#include <tlhelp32.h>
#include <cstring>
#include <thread>
#include <chrono>
#include <algorithm>

namespace aion2radar {

static bool ieq(const std::string& a, const std::string& b) {
    if (a.size() != b.size()) return false;
    for (size_t i = 0; i < a.size(); ++i) {
        if (tolower((unsigned char)a[i]) != tolower((unsigned char)b[i])) return false;
    }
    return true;
}

static GameProcess scanOnce(const std::string& exeName) {
    GameProcess out;
    // 第一步：进程快照（pid=0 全进程）找 pid
    DWORD pid = 0;
    {
        HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if (snap == INVALID_HANDLE_VALUE) return out;
        PROCESSENTRY32W pe{}; pe.dwSize = sizeof(pe);
        if (Process32FirstW(snap, &pe)) {
            do {
                char name[256];
                WideCharToMultiByte(CP_UTF8, 0, pe.szExeFile, -1, name, sizeof(name), nullptr, nullptr);
                if (ieq(name, exeName)) { pid = pe.th32ProcessID; break; }
            } while (Process32NextW(snap, &pe));
        }
        CloseHandle(snap);
    }
    if (!pid) return out;

    // 第二步：按 pid 建模块快照（SNAPMODULE 必须带目标 pid，pid=0 只含自身进程）
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid);
    if (snap == INVALID_HANDLE_VALUE) return out;
    MODULEENTRY32W me{}; me.dwSize = sizeof(me);
    if (Module32FirstW(snap, &me)) {
        do {
            char mname[256];
            WideCharToMultiByte(CP_UTF8, 0, me.szModule, -1, mname, sizeof(mname), nullptr, nullptr);
            // 主模块 = 名字与 exe 同名的第一个模块（模块表按加载序，主 exe 永远第一）
            if (me.th32ProcessID == pid && ieq(mname, exeName)) {
                out.pid = pid;
                out.base = (uint64_t)me.modBaseAddr;
                out.size = (uint64_t)me.modBaseSize;
                char path[MAX_PATH];
                WideCharToMultiByte(CP_UTF8, 0, me.szExePath, -1, path, sizeof(path), nullptr, nullptr);
                out.exe = path;
                break;
            }
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    return out;
}

GameProcess ProcessFinder::find(const std::string& exeName, uint32_t retryMs) {
    for (;;) {
        GameProcess gp = scanOnce(exeName);
        if (gp.valid()) return gp;
        if (retryMs == 0) return gp;
        std::this_thread::sleep_for(std::chrono::milliseconds(retryMs));
    }
}

ReadOnlyHandle::ReadOnlyHandle(DWORD pid) {
    h_ = OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, FALSE, pid);
}

ReadOnlyHandle::~ReadOnlyHandle() {
    if (h_) CloseHandle(h_);
}

} // namespace aion2radar
