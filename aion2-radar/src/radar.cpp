#include "radar.hpp"
#include "entities.hpp"

#include <windows.h>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <sstream>
#include <chrono>

#ifndef WM_MOUSEWHEEL
#define WM_MOUSEWHEEL 0x020A
#endif

namespace aion2radar {

struct CsGuard {
    CRITICAL_SECTION& cs;
    CsGuard(CRITICAL_SECTION& c) : cs(c) { EnterCriticalSection(&cs); }
    ~CsGuard() { LeaveCriticalSection(&cs); }
};

bool RadarWindow::create(const RadarConfig& cfg, HINSTANCE hInst) {
    cfg_ = cfg;
    cs_ = new CRITICAL_SECTION;
    InitializeCriticalSection((CRITICAL_SECTION*)cs_);
    mutex_ = (HANDLE)cs_;

    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.style = CS_HREDRAW | CS_VREDRAW;
    wc.lpfnWndProc = &RadarWindow::wndProc;
    wc.hInstance = hInst;
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
    wc.lpszClassName = L"Aion2RadarWnd";
    RegisterClassExW(&wc);

    DWORD exStyle = cfg.alwaysOnTop ? WS_EX_TOPMOST | WS_EX_TOOLWINDOW : WS_EX_TOOLWINDOW;
    RECT r{0, 0, (LONG)cfg.windowW, (LONG)cfg.windowH};
    AdjustWindowRectEx(&r, WS_POPUP | WS_VISIBLE, FALSE, exStyle);
    hwnd_ = CreateWindowExW(exStyle, L"Aion2RadarWnd", L"AION2 Radar",
                            WS_POPUP | WS_VISIBLE,
                            120, 120, r.right - r.left, r.bottom - r.top,
                            nullptr, nullptr, hInst, this);
    if (!hwnd_) return false;
    if (cfg.alwaysOnTop) SetWindowPos(hwnd_, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE);
    return true;
}

void RadarWindow::setEntities(std::vector<Entity> ents) {
    CsGuard g(*(CRITICAL_SECTION*)cs_);
    ents_ = std::move(ents);
}

void RadarWindow::setStats(const RadarStats& s) {
    CsGuard g(*(CRITICAL_SECTION*)cs_);
    stats_ = s;
}

void RadarWindow::onWheel(int delta) {
    double cur = cfg_.rangeM;
    if (delta > 0) cur *= cfg_.zoomFactor;
    else cur /= cfg_.zoomFactor;
    if (cur < 10) cur = 10;
    if (cur > 1000) cur = 1000;
    cfg_.rangeM = cur;
}

LRESULT CALLBACK RadarWindow::wndProc(HWND h, UINT msg, WPARAM w, LPARAM l) {
    if (msg == WM_NCCREATE) {
        auto cs = (CREATESTRUCTW*)l;
        SetWindowLongPtrW(h, GWLP_USERDATA, (LONG_PTR)cs->lpCreateParams);
        return DefWindowProcW(h, msg, w, l);
    }
    auto self = (RadarWindow*)GetWindowLongPtrW(h, GWLP_USERDATA);
    if (!self) return DefWindowProcW(h, msg, w, l);

    switch (msg) {
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
        case WM_MOUSEWHEEL:
            self->onWheel(GET_WHEEL_DELTA_WPARAM(w));
            return 0;
        case WM_PAINT: {
            PAINTSTRUCT ps;
            HDC dc = BeginPaint(h, &ps);
            self->paint(dc);
            EndPaint(h, &ps);
            return 0;
        }
        case WM_ERASEBKGND:
            return 1;   // 减闪烁
        default:
            return DefWindowProcW(h, msg, w, l);
    }
}

int RadarWindow::run() {
    // 30fps 重绘定时器
    SetTimer(hwnd_, 1, 33, nullptr);
    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0)) {
        if (msg.message == WM_TIMER && msg.wParam == 1) {
            InvalidateRect(hwnd_, nullptr, FALSE);
        } else {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    KillTimer(hwnd_, 1);
    return (int)msg.wParam;
}

void RadarWindow::paint(HDC dc) {
    RECT rc;
    GetClientRect(hwnd_, &rc);
    int W = rc.right, H = rc.bottom;

    // 双缓冲
    HDC mem = CreateCompatibleDC(dc);
    HBITMAP bmp = CreateCompatibleBitmap(dc, W, H);
    HBITMAP old = (HBITMAP)SelectObject(mem, bmp);

    // 背景
    HBRUSH bg = CreateSolidBrush(RGB(8, 8, 12));
    RECT full{0, 0, W, H};
    FillRect(mem, &full, bg);
    DeleteObject(bg);

    // 帧率圈
    HPEN grid = CreatePen(PS_SOLID, 1, RGB(40, 60, 90));
    HPEN oldPen = (HPEN)SelectObject(mem, grid);

    // 顶部状态栏区域
    RECT top{0, 0, W, 26};
    HBRUSH tb = CreateSolidBrush(RGB(20, 20, 30));
    FillRect(mem, &top, tb);
    DeleteObject(tb);
    SetBkMode(mem, TRANSPARENT);

    // 距离环（1/3 与 2/3）
    int cx = W / 2, cy = (H + 26) / 2;
    int maxR = (W < (H - 26) ? W : (H - 26)) / 2 - 8;
    for (int k = 1; k <= 3; ++k) {
        int r = maxR * k / 3;
        Arc(mem, cx - r, cy - r, cx + r, cy + r, 0, 0, 0, 0);
        // 环上标注距离
        char buf[32];
        snprintf(buf, sizeof(buf), "%.0fm", cfg_.rangeM * k / 3);
        SetTextColor(mem, RGB(90, 120, 160));
        TextOutA(mem, cx - 2, cy - r + 3, buf, (int)strlen(buf));
    }
    // 十字准线（玩家）
    MoveToEx(mem, cx - 6, cy, nullptr); LineTo(mem, cx + 6, cy);
    MoveToEx(mem, cx, cy - 6, nullptr); LineTo(mem, cx, cy + 6);

    // 实体
    std::vector<Entity> local;
    RadarStats st;
    {
        CsGuard g(*(CRITICAL_SECTION*)cs_);
        local = ents_;
        st = stats_;
    }

    double scale = maxR / cfg_.rangeM;   // 米 → 像素
    HFONT font = CreateFontW(13, 0, 0, 0, FW_NORMAL, 0, 0, 0,
                             DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Consolas");
    HFONT oldFont = (HFONT)SelectObject(mem, font);

    for (auto& e : local) {
        // 相对玩家坐标（米）绘制：玩家居中，r = 距离
        double rx = e.rel.x, ry = e.rel.y;
        if (e.distM > cfg_.rangeM) continue;

        int px = cx + (int)(rx * scale);
        int py = cy + (int)(ry * scale);

        COLORREF color = typeColor(e.type);
        HBRUSH b = CreateSolidBrush(color);
        int sz = (e.type == EntType::PlayerEnemy) ? 5 : 3;
        if (e.type == EntType::Gather) sz = 3;
        Ellipse(mem, px - sz, py - sz, px + sz, py + sz);
        DeleteObject(b);

        // 标签：类型 + 名字截断 + 距离
        char label[96];
        const char* tl = typeLabel(e.type);
        std::string nm = e.name.substr(0, 24);
        snprintf(label, sizeof(label), "%s %s %.0fm", tl, nm.c_str(), e.distM);
        SetTextColor(mem, color);
        TextOutA(mem, px + 6, py - 7, label, (int)strlen(label));
    }

    SelectObject(mem, oldFont);
    DeleteObject(font);
    SelectObject(mem, oldPen);
    DeleteObject(grid);

    // 状态栏文本
    SetTextColor(mem, RGB(200, 200, 210));
    std::ostringstream ss;
    ss << "range " << (int)cfg_.rangeM << "m | shown " << local.size()
       << " | fps " << (int)st.fps;
    if (!st.diag.empty()) ss << " | " << st.diag.substr(0, 60);
    std::string s = ss.str();
    TextOutA(mem, 8, 5, s.c_str(), (int)s.size());

    // 提示：滚轮缩放
    SetTextColor(mem, RGB(110, 110, 120));
    const char* hint = "wheel: zoom";
    TextOutA(mem, W - 110, 5, hint, (int)strlen(hint));

    BitBlt(dc, 0, 0, W, H, mem, 0, 0, SRCCOPY);
    SelectObject(mem, old);
    DeleteObject(bmp);
    DeleteDC(mem);
}

} // namespace aion2radar
