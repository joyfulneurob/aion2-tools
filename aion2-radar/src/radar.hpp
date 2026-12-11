#pragma once
// 雷达渲染窗口：Win32 GDI（无外部依赖，免杀面最小）。
// 自绘：玩家居中、实体点/标签、距离环、旋转模式（rotate_with_player）。

#include "common.hpp"
#include "process.hpp"

#include <windows.h>
#include <string>
#include <vector>

namespace aion2radar {

struct RadarStats {
    uint64_t entitiesShown = 0;
    uint64_t entitiesTotal = 0;
    std::string diag;       // 本轮诊断
    double fps = 0;
};

class RadarWindow {
public:
    bool create(const RadarConfig& cfg, HINSTANCE hInst);
    int run();   // 消息循环，返回退出码

    void setEntities(std::vector<Entity> ents) ;  // 供主线程投递（内部加锁）
    void setStats(const RadarStats& s);

private:
    static LRESULT CALLBACK wndProc(HWND, UINT, WPARAM, LPARAM);
    void paint(HDC dc);
    void onWheel(int delta);

    HWND hwnd_ = nullptr;
    RadarConfig cfg_;
    std::vector<Entity> ents_;
    RadarStats stats_;
    HANDLE mutex_ = nullptr;      // SRWLOCK 即可，但 MinGW 兼容性用 CRITICAL_SECTION
    void* cs_ = nullptr;          // CRITICAL_SECTION*（避免头里 include windows 太乱）
};

} // namespace aion2radar
