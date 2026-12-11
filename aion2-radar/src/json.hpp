#pragma once
// json.hpp —— 单头文件 JSON 解析（足够读 offsets.json 即可，无外部依赖）。
// 来源思路：nlohmann::json 兼容子集（object/array/string/number/bool/null + at/value/find/contains）。
// 实现：递归下降 + 引用计数节点。约 500 行，MIT。

#ifndef AION2RADAR_JSON_HPP
#define AION2RADAR_JSON_HPP

#include <string>
#include <vector>
#include <map>
#include <memory>
#include <cstdint>
#include <stdexcept>
#include <cmath>
#include <cctype>
#include <type_traits>
#include <sstream>

namespace nlohmann {

class json {
public:
    enum class Type { Null, Bool, Number, String, Array, Object };

private:
    struct Node {
        Type type = Type::Null;
        bool b = false;
        double num = 0;
        std::string str;
        std::vector<json> arr;
        std::map<std::string, json> obj;
    };
    std::shared_ptr<Node> n_ = std::make_shared<Node>();

    static void skipWs(const std::string& s, size_t& i) {
        while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n' || s[i] == '\r')) ++i;
    }

    static bool parseValue(const std::string& s, size_t& i, json& out) {
        skipWs(s, i);
        if (i >= s.size()) return false;
        char c = s[i];
        if (c == '{') {
            ++i; out = json(Type::Object);
            skipWs(s, i);
            if (i < s.size() && s[i] == '}') { ++i; return true; }
            for (;;) {
                json k;
                if (!parseValue(s, i, k) || !k.is_string()) return false;
                skipWs(s, i);
                if (i >= s.size() || s[i] != ':') return false;
                ++i;
                json v;
                if (!parseValue(s, i, v)) return false;
                out.n_->obj[k.n_->str] = v;
                skipWs(s, i);
                if (i < s.size() && s[i] == ',') { ++i; continue; }
                if (i < s.size() && s[i] == '}') { ++i; return true; }
                return false;
            }
        }
        if (c == '[') {
            ++i; out = json(Type::Array);
            skipWs(s, i);
            if (i < s.size() && s[i] == ']') { ++i; return true; }
            for (;;) {
                json v;
                if (!parseValue(s, i, v)) return false;
                out.n_->arr.push_back(v);
                skipWs(s, i);
                if (i < s.size() && s[i] == ',') { ++i; continue; }
                if (i < s.size() && s[i] == ']') { ++i; return true; }
                return false;
            }
        }
        if (c == '"') {
            ++i; out = json(Type::String);
            std::ostringstream ss;
            while (i < s.size() && s[i] != '"') {
                if (s[i] == '\\' && i + 1 < s.size()) {
                    ++i;
                    switch (s[i]) {
                        case 'n': ss << '\n'; break;
                        case 't': ss << '\t'; break;
                        case 'r': ss << '\r'; break;
                        case 'b': ss << '\b'; break;
                        case 'f': ss << '\f'; break;
                        case '/': ss << '/';  break;
                        case '"': ss << '"';  break;
                        case '\\': ss << '\\'; break;
                        case 'u': {
                            if (i + 4 >= s.size()) return false;
                            unsigned cp = 0;
                            for (int k = 1; k <= 4; ++k) {
                                char h = s[i + k];
                                cp <<= 4;
                                if (h >= '0' && h <= '9') cp |= (unsigned)(h - '0');
                                else if (h >= 'a' && h <= 'f') cp |= (unsigned)(h - 'a' + 10);
                                else if (h >= 'A' && h <= 'F') cp |= (unsigned)(h - 'A' + 10);
                                else return false;
                            }
                            i += 4;
                            // 简化 UTF-8 编码（BMP 内）
                            if (cp < 0x80) ss << (char)cp;
                            else if (cp < 0x800) { ss << (char)(0xC0 | (cp >> 6)) << (char)(0x80 | (cp & 0x3F)); }
                            else { ss << (char)(0xE0 | (cp >> 12)) << (char)(0x80 | ((cp >> 6) & 0x3F)) << (char)(0x80 | (cp & 0x3F)); }
                            break;
                        }
                        default: return false;
                    }
                    ++i;
                } else {
                    ss << s[i++];
                }
            }
            if (i >= s.size()) return false;
            ++i;  // closing quote
            out.n_->str = ss.str();
            return true;
        }
        if (c == 't') { if (s.compare(i, 4, "true") == 0) { i += 4; out = json(true); return true; } return false; }
        if (c == 'f') { if (s.compare(i, 5, "false") == 0) { i += 5; out = json(false); return true; } return false; }
        if (c == 'n') { if (s.compare(i, 4, "null") == 0) { i += 4; out = json(); return true; } return false; }
        // number
        {
            size_t start = i;
            if (s[i] == '-' || s[i] == '+') ++i;
            bool digits = false;
            while (i < s.size() && (isdigit((unsigned char)s[i]) || s[i] == '.' || s[i] == 'e' || s[i] == 'E' || s[i] == '-' || s[i] == '+')) {
                if (isdigit((unsigned char)s[i])) digits = true;
                ++i;
            }
            if (!digits) return false;
            double d = 0;
            try { d = std::stod(s.substr(start, i - start)); } catch (...) { return false; }
            out = json(d);
            return true;
        }
    }

public:
    json() = default;
    json(Type t) { n_->type = t; }
    json(bool b) { n_->type = Type::Bool; n_->b = b; }
    json(double d) { n_->type = Type::Number; n_->num = d; }
    json(int i) { n_->type = Type::Number; n_->num = i; }
    json(uint64_t u) { n_->type = Type::Number; n_->num = (double)u; }
    json(const char* s) { n_->type = Type::String; n_->str = s; }
    json(const std::string& s) { n_->type = Type::String; n_->str = s; }

    static json object() { json j; j.n_->type = Type::Object; return j; }
    static json array()  { json j; j.n_->type = Type::Array;  return j; }

    Type type() const { return n_->type; }
    bool is_null() const { return n_->type == Type::Null; }
    bool is_bool() const { return n_->type == Type::Bool; }
    bool is_number() const { return n_->type == Type::Number; }
    bool is_string() const { return n_->type == Type::String; }
    bool is_array() const { return n_->type == Type::Array; }
    bool is_object() const { return n_->type == Type::Object; }

    bool as_bool() const { return n_->b; }
    double as_number() const { return n_->num; }
    uint64_t as_uint() const { return (uint64_t)n_->num; }
    const std::string& as_string() const { return n_->str; }

    // object 访问
    bool contains(const std::string& key) const { return n_->type == Type::Object && n_->obj.count(key); }
    json& operator[](const std::string& key) {
        if (n_->type != Type::Object) { *this = json(Type::Object); }
        return n_->obj[key];
    }
    const json& operator[](const std::string& key) const { return at(key); }
    const json& at(const std::string& key) const {
        static json nullv;
        if (n_->type != Type::Object) { nullv = json(); return nullv; }
        auto it = n_->obj.find(key);
        if (it == n_->obj.end()) { nullv = json(); return nullv; }
        return it->second;
    }
    auto find(const std::string& key) const { return n_->obj.find(key); }
    auto begin() const { return n_->obj.begin(); }
    auto end() const { return n_->obj.end(); }

    // array 访问
    size_t size() const { return n_->type == Type::Array ? n_->arr.size() : (n_->type == Type::Object ? n_->obj.size() : 0); }
    json& operator[](size_t i) {
        if (n_->type != Type::Array) { *this = json(Type::Array); }
        if (n_->arr.size() <= i) n_->arr.resize(i + 1);
        return n_->arr[i];
    }
    const json& at(size_t i) const {
        static json nullv;
        if (n_->type != Type::Array || i >= n_->arr.size()) { nullv = json(); return nullv; }
        return n_->arr[i];
    }
    void push_back(json v) {
        if (n_->type != Type::Array) { *this = json(Type::Array); }
        n_->arr.push_back(std::move(v));
    }
    auto abegin() const { return n_->arr.begin(); }
    auto aend() const { return n_->arr.end(); }
    // 数组元素直接访问（range-for 用）；非数组返回空表
    const std::vector<json>& items() const {
        static const std::vector<json> empty;
        return n_->type == Type::Array ? n_->arr : empty;
    }

    // 值获取（带默认）
    template <typename T>
    T value(const std::string& key, T def) const {
        if (!contains(key)) return def;
        const json& v = at(key);
        if constexpr (std::is_same_v<T, std::string>) { return v.is_string() ? v.as_string() : def; }
        else if constexpr (std::is_same_v<T, bool>) { return v.is_bool() ? v.as_bool() : def; }
        else if constexpr (std::is_integral_v<T>) { return v.is_number() ? (T)v.as_uint() : def; }
        else { return v.is_number() ? (T)v.as_number() : def; }
    }
    // 字符串字面量默认值重载（T 会退化为 const char*，统一返回 std::string）
    std::string value(const std::string& key, const char* def) const {
        if (!contains(key)) return def;
        const json& v = at(key);
        return v.is_string() ? v.as_string() : std::string(def);
    }

    static json parse(const std::string& s) {
        json out;
        size_t i = 0;
        if (!parseValue(s, i, out)) throw std::runtime_error("json parse error");
        return out;
    }
};

} // namespace nlohmann

#endif // AION2RADAR_JSON_HPP
