#include "common.hpp"
#include "json.hpp"
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <cmath>

namespace aion2radar {

static std::string slurp(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("config not found: " + path);
    std::ostringstream ss; ss << f.rdbuf();
    return ss.str();
}

static std::vector<double> numArray(const nlohmann::json& j, std::vector<double> def = {}) {
    std::vector<double> out = def;
    if (j.is_array()) { out.clear(); for (auto& v : j.items()) if (v.is_number()) out.push_back(v.as_number()); }
    return out;
}

Config Config::load(const std::string& path) {
    nlohmann::json j = nlohmann::json::parse(slurp(path));
    Config c;

    auto& proc = j.at("process");
    c.process.executable = proc.value("executable", c.process.executable);
    c.process.scanRetryMs = proc.value("scan_retry_ms", 3000u);

    auto& ue5 = j.at("ue5");
    c.ue5.GWorld  = ue5.value("GWorld", 0);
    c.ue5.GEngine = ue5.value("GEngine", 0);
    c.ue5.GNames  = ue5.value("GNames", 0);
    c.ue5.GObjects = ue5.value("GObjects", 0);

    auto& st = j.at("structs");
    auto g = [&st](const char* group, const char* key, uint64_t def) -> uint64_t {
        if (!st.is_object()) return def;
        auto it = st.find(group);
        if (it == st.end() || !it->second.is_object()) return def;
        auto k = it->second.find(key);
        if (k == it->second.end() || !k->second.is_number()) return def;
        return (uint64_t)k->second.as_uint();
    };
    c.structs.UWorld_PersistentLevel        = g("UWorld", "PersistentLevel", 0x30);
    c.structs.UWorld_OwningGameInstance     = g("UWorld", "OwningGameInstance", 0x1B0);
    c.structs.GameInstance_LocalPlayers     = g("UGameInstance", "LocalPlayers", 0x38);
    c.structs.LocalPlayer_PlayerController  = g("ULocalPlayer", "PlayerController", 0x30);
    c.structs.PlayerController_Pawn         = g("APlayerController", "Pawn", 0x33A0);
    c.structs.Level_Actors                  = g("ULevel", "Actors", 0xA0);
    c.structs.Actor_RootComponent           = g("AActor", "RootComponent", 0x1F8);
    c.structs.Actor_NamePrivate             = g("AActor", "NamePrivate", 0x18);
    c.structs.SceneComponent_RelativeLocation = g("USceneComponent", "RelativeLocation", 0x140);
    c.structs.SceneComponent_ComponentToWorld  = g("USceneComponent", "ComponentToWorld", 0x1E0);

    auto& ents = j.at("entities");
    c.entities.distMinM = ents.value("distance_min_m", 1.0);
    c.entities.distMaxM = ents.value("distance_max_m", 300.0);
    if (ents.contains("classes") && ents["classes"].is_object()) {
        for (auto it = ents["classes"].begin(); it != ents["classes"].end(); ++it) {
            EntityClassRule r;
            r.type = it->first;
            for (auto& kw : it->second.items()) {   // Array 元素
                if (kw.is_string()) r.nameMatches.push_back(kw.as_string());
            }
            c.entities.rules.push_back(std::move(r));
        }
    }

    auto& rad = j.at("radar");
    c.radar.refreshMs = rad.value("refresh_ms", 100u);
    c.radar.rangeM = rad.value("range_m", 120.0);
    c.radar.rangeSteps = numArray(rad["range_steps"], {40, 80, 120, 200, 300});
    c.radar.zoomFactor = rad.value("zoom_wheel_factor", 1.15);
    c.radar.windowW = rad.value("window_w", 480u);
    c.radar.windowH = rad.value("window_h", 480u);
    c.radar.alwaysOnTop = rad.value("always_on_top", true);
    c.radar.rotateWithPlayer = rad.value("rotate_with_player", true);

    if (j.contains("structs") && j["structs"].contains("FNamePool")) {
        auto& fp = j["structs"]["FNamePool"];
        c.fnpool.entryStride = fp.value("entry_stride", 2u);
        c.fnpool.blockShift  = fp.value("handle_block_shift", 16u);
        c.fnpool.blocksOff   = fp.value("blocks", 16u);
    }

    c.logFile = j.value("logging", nlohmann::json::object()).value("file", "radar.log");
    return c;
}

} // namespace aion2radar
