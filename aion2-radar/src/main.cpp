// AION2-Radar —— AION 2 外部只读 UE5 雷达
// 架构：主线程 = 消息循环（雷达窗）；工作线程 = 周期性实体提取（只读 RPM）。
// 检测面：全程零写入、零注入、零 DLL 加载 —— 仅 PROCESS_VM_READ 打开进程。

#include "common.hpp"
#include "process.hpp"
#include "memory.hpp"
#include "ue5.hpp"
#include "names.hpp"
#include "entities.hpp"
#include "radar.hpp"

#include <windows.h>
#include <algorithm>
#include <cstdio>
#include <thread>
#include <chrono>
#include <atomic>
#include <fstream>
#include <iostream>

#ifndef WM_MOUSEWHEEL
#define WM_MOUSEWHEEL 0x020A
#endif

using namespace aion2radar;

static std::atomic<bool> g_run{true};

static void logLine(const std::string& file, const std::string& msg) {
    std::ofstream f(file, std::ios::app);
    if (f) f << msg << "\n";
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE, LPWSTR, int) {
    // 1. 配置
    Config cfg;
    try {
        cfg = Config::load("offsets.json");
    } catch (const std::exception& e) {
        MessageBoxA(nullptr, e.what(), "AION2-Radar config", MB_ICONERROR);
        return 1;
    }

    // 2. 找进程（后台等游戏启动）
    std::cout << "[*] waiting for " << cfg.process.executable << " ..." << std::endl;
    GameProcess gp = ProcessFinder::find(cfg.process.executable, cfg.process.scanRetryMs);
    if (!gp.valid()) {
        MessageBoxA(nullptr, "game process not found", "AION2-Radar", MB_ICONERROR);
        return 1;
    }
    logLine(cfg.logFile, "found pid=" + std::to_string(gp.pid) + " base=0x" +
             [&]{ char b[32]; snprintf(b, sizeof(b), "%llX", (unsigned long long)gp.base); return std::string(b); }());

    ReadOnlyHandle ro(gp.pid);
    if (!ro.ok()) {
        MessageBoxA(nullptr, "OpenProcess(VM_READ) failed — run as admin?", "AION2-Radar", MB_ICONERROR);
        return 1;
    }
    MemReader rd(ro);

    // 3. UE5 世界初始化（偏移缺失时特征码兜底）
    Ue5World world;
    std::string werr;
    if (!world.init(gp, rd, cfg, werr)) {
        std::string full = werr + "\n\nSee docs/OFFSETS.md";
        MessageBoxA(nullptr, full.c_str(), "AION2-Radar init", MB_ICONWARNING);
        // 不退出：窗口照常开，等用户补 offsets.json 后重启
    }
    rd.setNamesBase(world.gNames());
    rd.setFNamePool(cfg.fnpool);

    // 4. 雷达窗口（主线程）
    RadarWindow win;
    if (!win.create(cfg.radar, hInst)) {
        MessageBoxA(nullptr, "window create failed", "AION2-Radar", MB_ICONERROR);
        return 1;
    }

    // 5. 工作线程：周期读实体
    std::thread worker([&] {
        auto t0 = std::chrono::steady_clock::now();
        uint64_t frames = 0;
        while (g_run) {
            std::string diag;
            std::vector<Entity> ents = world.entities(rd, cfg.structs, cfg.entities, &diag);
            RadarStats st;
            st.entitiesTotal = ents.size();
            st.diag = diag;
            auto now = std::chrono::steady_clock::now();
            double sec = std::chrono::duration<double>(now - t0).count();
            st.fps = frames / (sec > 0 ? sec : 1);
            frames++;
            // 排序：敌对玩家优先，再按距离
            std::sort(ents.begin(), ents.end(), [](const Entity& a, const Entity& b) {
                if (a.type == EntType::PlayerEnemy && b.type != EntType::PlayerEnemy) return true;
                if (b.type == EntType::PlayerEnemy && a.type != EntType::PlayerEnemy) return false;
                return a.distM < b.distM;
            });
            win.setEntities(std::move(ents));
            win.setStats(st);
            std::this_thread::sleep_for(std::chrono::milliseconds(cfg.radar.refreshMs));
        }
    });

    int rc = win.run();
    g_run = false;
    worker.join();
    logLine(cfg.logFile, "exit rc=" + std::to_string(rc));
    return rc;
}
