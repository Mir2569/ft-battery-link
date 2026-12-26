// FT Battery Link - OpenVR 状態ファイル厳格 JSON パーサーおよび TTL 評価器 (C++17)
//
// 外部ライブラリ非依存で RFC 8259 準拠のオブジェクト全体・トークン終端・UTF-8 妥当性・
// 重複キー拒否・整数境界を検証する。少しでも破損・構文違反があれば valid = false とし、
// ドライバー側で安全に非接続 (connected = false) として扱う。

#pragma once

#include <cstddef>
#include <cstdint>
#include <fstream>
#include <istream>
#include <limits>
#include <optional>
#include <set>
#include <sstream>
#include <string>
#include <string_view>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

namespace ftbatterylink {

inline constexpr int64_t kSupportedSchemaVersion = 1;
inline constexpr int64_t kDefaultTtlSeconds = 75;
inline constexpr int64_t kMaxFutureSkewMs = 60000;
inline constexpr size_t kMaxStateFileBytes = 16384;

struct BatteryStateFile {
    std::string status;                 // "ok" | "unset" | "expired" | "stopped"
    std::optional<int> soc;             // 0..100 または nullopt
    int64_t updated_at_epoch_ms = 0;    // UTC エポックミリ秒
    int64_t ttl_seconds = kDefaultTtlSeconds;
    bool valid = false;
};

struct EffectiveBatteryState {
    bool connected = false;
    float battery_fraction = 0.0f;
    int soc_percent = -1;
};

inline bool IsValidUtf8(std::string_view sv) noexcept {
    const auto* bytes = reinterpret_cast<const unsigned char*>(sv.data());
    const size_t n = sv.size();
    size_t i = 0;
    while (i < n) {
        const unsigned char c = bytes[i];
        if (c <= 0x7F) {
            ++i;
        } else if (c >= 0xC2 && c <= 0xDF) {
            if (i + 1 >= n || (bytes[i + 1] & 0xC0) != 0x80) {
                return false;
            }
            i += 2;
        } else if (c >= 0xE0 && c <= 0xEF) {
            if (i + 2 >= n || (bytes[i + 1] & 0xC0) != 0x80 || (bytes[i + 2] & 0xC0) != 0x80) {
                return false;
            }
            if (c == 0xE0 && bytes[i + 1] < 0xA0) {
                return false;  // 冗長符号化
            }
            if (c == 0xED && bytes[i + 1] >= 0xA0) {
                return false;  // UTF-16 サロゲート領域
            }
            i += 3;
        } else if (c >= 0xF0 && c <= 0xF4) {
            if (i + 3 >= n || (bytes[i + 1] & 0xC0) != 0x80 ||
                (bytes[i + 2] & 0xC0) != 0x80 || (bytes[i + 3] & 0xC0) != 0x80) {
                return false;
            }
            if (c == 0xF0 && bytes[i + 1] < 0x90) {
                return false;
            }
            if (c == 0xF4 && bytes[i + 1] >= 0x90) {
                return false;
            }
            i += 4;
        } else {
            return false;
        }
    }
    return true;
}

class StrictJsonReader {
public:
    explicit StrictJsonReader(std::string_view src) noexcept : src_(src) {}

    void SkipWs() noexcept {
        while (pos_ < src_.size()) {
            const char c = src_[pos_];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
                ++pos_;
            } else {
                break;
            }
        }
    }

    bool AtEnd() const noexcept { return pos_ == src_.size(); }

    bool Peek(char& out) const noexcept {
        if (pos_ >= src_.size()) {
            return false;
        }
        out = src_[pos_];
        return true;
    }

    bool Consume(char expected) noexcept {
        if (pos_ < src_.size() && src_[pos_] == expected) {
            ++pos_;
            return true;
        }
        return false;
    }

    bool ConsumeLiteral(std::string_view lit) noexcept {
        if (src_.substr(pos_, lit.size()) == lit) {
            pos_ += lit.size();
            return true;
        }
        return false;
    }

    bool ParseString(std::string& out) {
        out.clear();
        if (!Consume('"')) {
            return false;
        }
        while (pos_ < src_.size()) {
            const unsigned char uch = static_cast<unsigned char>(src_[pos_++]);
            if (uch == '"') {
                return true;
            }
            if (uch < 0x20) {
                // RFC 8259: 未エスケープ制御文字は不正
                return false;
            }
            if (uch != '\\') {
                out.push_back(static_cast<char>(uch));
                continue;
            }
            if (pos_ >= src_.size()) {
                return false;
            }
            const char esc = src_[pos_++];
            switch (esc) {
                case '"': out.push_back('"'); break;
                case '\\': out.push_back('\\'); break;
                case '/': out.push_back('/'); break;
                case 'b': out.push_back('\b'); break;
                case 'f': out.push_back('\f'); break;
                case 'n': out.push_back('\n'); break;
                case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u': {
                    uint32_t cp = 0;
                    if (!ParseHex4(cp)) {
                        return false;
                    }
                    // サロゲートペアの処理
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (!ConsumeLiteral("\\u")) {
                            return false;
                        }
                        uint32_t low = 0;
                        if (!ParseHex4(low) || low < 0xDC00 || low > 0xDFFF) {
                            return false;
                        }
                        cp = 0x10000 + (((cp - 0xD800) << 10) | (low - 0xDC00));
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        return false;
                    }
                    AppendUtf8(out, cp);
                    break;
                }
                default:
                    return false;
            }
        }
        return false;
    }

    // 小数・指数・先頭ゼロ・余剰トークンを一切許さない厳格な JSON 整数読み取り
    bool ParseStrictInt64(int64_t& out) noexcept {
        if (pos_ >= src_.size()) {
            return false;
        }
        bool neg = false;
        if (src_[pos_] == '-') {
            neg = true;
            ++pos_;
        }
        if (pos_ >= src_.size() || src_[pos_] < '0' || src_[pos_] > '9') {
            return false;
        }
        if (src_[pos_] == '0') {
            ++pos_;
            if (pos_ < src_.size() && src_[pos_] >= '0' && src_[pos_] <= '9') {
                return false;  // 先頭ゼロ (01 など) は JSON 仕様違反
            }
            if (pos_ < src_.size() && (src_[pos_] == '.' || src_[pos_] == 'e' || src_[pos_] == 'E')) {
                return false;
            }
            out = 0;
            return true;
        }

        uint64_t acc = 0;
        const uint64_t limit = neg
            ? (static_cast<uint64_t>((std::numeric_limits<int64_t>::max)()) + 1ULL)
            : static_cast<uint64_t>((std::numeric_limits<int64_t>::max)());

        while (pos_ < src_.size() && src_[pos_] >= '0' && src_[pos_] <= '9') {
            const uint64_t digit = static_cast<uint64_t>(src_[pos_] - '0');
            if (acc > (limit - digit) / 10ULL) {
                return false;  // int64_t オーバーフロー
            }
            acc = acc * 10ULL + digit;
            ++pos_;
        }
        if (pos_ < src_.size() && (src_[pos_] == '.' || src_[pos_] == 'e' || src_[pos_] == 'E')) {
            return false;  // 整数フィールドでの小数・指数表記を拒否
        }
        if (neg) {
            if (acc == limit) {
                out = (std::numeric_limits<int64_t>::min)();
            } else {
                out = -static_cast<int64_t>(acc);
            }
        } else {
            out = static_cast<int64_t>(acc);
        }
        return true;
    }

    // 未知の将来拡張キー向けに、RFC 8259 構文および重複キーを再帰検証してスキップする
    bool SkipValidJsonValue(int depth = 0) {
        if (depth > 16) {
            return false;
        }
        SkipWs();
        char c = '\0';
        if (!Peek(c)) {
            return false;
        }
        if (c == '"') {
            std::string dummy;
            return ParseString(dummy);
        }
        if (c == 't') {
            return ConsumeLiteral("true");
        }
        if (c == 'f') {
            return ConsumeLiteral("false");
        }
        if (c == 'n') {
            return ConsumeLiteral("null");
        }
        if (c == '-' || (c >= '0' && c <= '9')) {
            return SkipStrictJsonNumber();
        }
        if (c == '[') {
            ++pos_;
            SkipWs();
            if (Consume(']')) {
                return true;
            }
            while (true) {
                if (!SkipValidJsonValue(depth + 1)) {
                    return false;
                }
                SkipWs();
                if (Consume(']')) {
                    return true;
                }
                if (!Consume(',')) {
                    return false;
                }
                SkipWs();
                char next_ch = '\0';
                if (!Peek(next_ch) || next_ch == ']') {
                    return false;  // 末尾カンマ拒否
                }
            }
        }
        if (c == '{') {
            ++pos_;
            SkipWs();
            if (Consume('}')) {
                return true;
            }
            std::set<std::string> nested_keys;
            while (true) {
                std::string k;
                if (!ParseString(k)) {
                    return false;
                }
                if (!nested_keys.insert(k).second) {
                    return false;
                }
                SkipWs();
                if (!Consume(':')) {
                    return false;
                }
                if (!SkipValidJsonValue(depth + 1)) {
                    return false;
                }
                SkipWs();
                if (Consume('}')) {
                    return true;
                }
                if (!Consume(',')) {
                    return false;
                }
                SkipWs();
                char next_ch = '\0';
                if (!Peek(next_ch) || next_ch != '"') {
                    return false;
                }
            }
        }
        return false;
    }

private:
    static int HexVal(char c) noexcept {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return 10 + (c - 'a');
        if (c >= 'A' && c <= 'F') return 10 + (c - 'A');
        return -1;
    }

    bool ParseHex4(uint32_t& out) noexcept {
        if (pos_ + 4 > src_.size()) {
            return false;
        }
        uint32_t v = 0;
        for (int i = 0; i < 4; ++i) {
            const int d = HexVal(src_[pos_ + i]);
            if (d < 0) {
                return false;
            }
            v = (v << 4) | static_cast<uint32_t>(d);
        }
        pos_ += 4;
        out = v;
        return true;
    }

    static void AppendUtf8(std::string& out, uint32_t cp) {
        if (cp <= 0x7F) {
            out.push_back(static_cast<char>(cp));
        } else if (cp <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp <= 0xFFFF) {
            out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        }
    }

    bool SkipStrictJsonNumber() noexcept {
        if (pos_ < src_.size() && src_[pos_] == '-') {
            ++pos_;
        }
        if (pos_ >= src_.size() || src_[pos_] < '0' || src_[pos_] > '9') {
            return false;
        }
        if (src_[pos_] == '0') {
            ++pos_;
            if (pos_ < src_.size() && src_[pos_] >= '0' && src_[pos_] <= '9') {
                return false;
            }
        } else {
            while (pos_ < src_.size() && src_[pos_] >= '0' && src_[pos_] <= '9') {
                ++pos_;
            }
        }
        if (pos_ < src_.size() && src_[pos_] == '.') {
            ++pos_;
            if (pos_ >= src_.size() || src_[pos_] < '0' || src_[pos_] > '9') {
                return false;
            }
            while (pos_ < src_.size() && src_[pos_] >= '0' && src_[pos_] <= '9') {
                ++pos_;
            }
        }
        if (pos_ < src_.size() && (src_[pos_] == 'e' || src_[pos_] == 'E')) {
            ++pos_;
            if (pos_ < src_.size() && (src_[pos_] == '+' || src_[pos_] == '-')) {
                ++pos_;
            }
            if (pos_ >= src_.size() || src_[pos_] < '0' || src_[pos_] > '9') {
                return false;
            }
            while (pos_ < src_.size() && src_[pos_] >= '0' && src_[pos_] <= '9') {
                ++pos_;
            }
        }
        return true;
    }

    std::string_view src_;
    size_t pos_ = 0;
};

inline BatteryStateFile ParseBatteryStateJson(
    std::string_view content,
    int64_t default_ttl_seconds = kDefaultTtlSeconds) noexcept {
    BatteryStateFile result;
    result.ttl_seconds = default_ttl_seconds;
    try {
        if (content.empty() || content.size() > kMaxStateFileBytes) {
            return result;
        }
        // 先頭 UTF-8 BOM を許容
        if (content.size() >= 3 &&
            static_cast<unsigned char>(content[0]) == 0xEF &&
            static_cast<unsigned char>(content[1]) == 0xBB &&
            static_cast<unsigned char>(content[2]) == 0xBF) {
            content.remove_prefix(3);
            if (content.empty()) {
                return result;
            }
        }
        if (!IsValidUtf8(content)) {
            return result;
        }

        StrictJsonReader reader(content);
        reader.SkipWs();
        if (!reader.Consume('{')) {
            return result;
        }
        reader.SkipWs();
        if (reader.Consume('}')) {
            // 空オブジェクト {} は必須キー不足のため valid = false
            return result;
        }

        std::set<std::string> seen_keys;
        bool has_status = false;
        bool has_soc = false;
        bool has_updated = false;

        while (true) {
            std::string key;
            if (!reader.ParseString(key)) {
                return BatteryStateFile{};
            }
            if (!seen_keys.insert(key).second) {
                // 重複キーは破損または曖昧な入力として拒否
                return BatteryStateFile{};
            }
            reader.SkipWs();
            if (!reader.Consume(':')) {
                return BatteryStateFile{};
            }
            reader.SkipWs();

            if (key == "schema_version") {
                int64_t sv = 0;
                if (!reader.ParseStrictInt64(sv) || sv != kSupportedSchemaVersion) {
                    return BatteryStateFile{};
                }
            } else if (key == "status") {
                if (!reader.ParseString(result.status)) {
                    return BatteryStateFile{};
                }
                has_status = true;
            } else if (key == "soc") {
                if (reader.ConsumeLiteral("null")) {
                    result.soc = std::nullopt;
                } else {
                    int64_t soc_val = 0;
                    if (!reader.ParseStrictInt64(soc_val) || soc_val < 0 || soc_val > 100) {
                        return BatteryStateFile{};
                    }
                    result.soc = static_cast<int>(soc_val);
                }
                has_soc = true;
            } else if (key == "updated_at_epoch_ms") {
                if (!reader.ParseStrictInt64(result.updated_at_epoch_ms) || result.updated_at_epoch_ms < 0) {
                    return BatteryStateFile{};
                }
                has_updated = true;
            } else if (key == "ttl_seconds") {
                int64_t ttl_val = 0;
                if (!reader.ParseStrictInt64(ttl_val) || ttl_val <= 0 ||
                    ttl_val > (std::numeric_limits<int64_t>::max)() / 1000) {
                    return BatteryStateFile{};
                }
                result.ttl_seconds = ttl_val;
            } else {
                if (!reader.SkipValidJsonValue(0)) {
                    return BatteryStateFile{};
                }
            }

            reader.SkipWs();
            if (reader.Consume('}')) {
                break;
            }
            if (!reader.Consume(',')) {
                // 値の直後に無関係な文字 ("soc":42abc など) や末尾 '}' 欠落がある場合はここで失敗
                return BatteryStateFile{};
            }
            reader.SkipWs();
            char next_ch = '\0';
            if (!reader.Peek(next_ch) || next_ch != '"') {
                // 末尾カンマ {"a":1,} などを拒否
                return BatteryStateFile{};
            }
        }

        reader.SkipWs();
        if (!reader.AtEnd()) {
            // ルート '}' の後ろに余剰データがある場合は破損扱いで拒否
            return BatteryStateFile{};
        }
        if (!has_status || !has_soc || !has_updated) {
            return BatteryStateFile{};
        }

        result.valid = true;
        return result;
    } catch (...) {
        return BatteryStateFile{};
    }
}

inline BatteryStateFile ReadStateStream(
    std::istream& ifs,
    int64_t default_ttl_seconds = kDefaultTtlSeconds) noexcept {
    try {
        char buf[kMaxStateFileBytes + 2];
        ifs.read(buf, static_cast<std::streamsize>(sizeof(buf)));
        if (ifs.bad()) {
            return BatteryStateFile{};
        }
        const std::streamsize got = ifs.gcount();
        if (got <= 0 || static_cast<size_t>(got) > kMaxStateFileBytes) {
            return BatteryStateFile{};
        }
        return ParseBatteryStateJson(
            std::string_view(buf, static_cast<size_t>(got)),
            default_ttl_seconds);
    } catch (...) {
        return BatteryStateFile{};
    }
}

#if defined(_WIN32)
inline bool Utf8ToWide(std::string_view utf8, std::wstring& out) noexcept {
    out.clear();
    try {
        if (utf8.empty() || utf8.data() == nullptr) {
            return false;
        }
        if (utf8.size() > static_cast<size_t>((std::numeric_limits<int>::max)())) {
            return false;
        }
        if (utf8.find('\0') != std::string_view::npos) {
            return false;
        }
        if (!IsValidUtf8(utf8)) {
            return false;
        }
        const int src_len = static_cast<int>(utf8.size());
        const int needed = ::MultiByteToWideChar(
            CP_UTF8, MB_ERR_INVALID_CHARS, utf8.data(), src_len, nullptr, 0);
        if (needed <= 0) {
            return false;
        }
        std::wstring wide(static_cast<size_t>(needed), L'\0');
        const int written = ::MultiByteToWideChar(
            CP_UTF8, MB_ERR_INVALID_CHARS, utf8.data(), src_len, wide.data(), needed);
        if (written != needed || wide.empty() || wide.find(L'\0') != std::wstring::npos) {
            return false;
        }
        out = std::move(wide);
        return true;
    } catch (...) {
        out.clear();
        return false;
    }
}

inline BatteryStateFile ReadStateFileWide(
    const std::wstring& path,
    int64_t default_ttl_seconds = kDefaultTtlSeconds) noexcept {
    try {
        if (path.empty() || path.find(L'\0') != std::wstring::npos) {
            return BatteryStateFile{};
        }
        std::ifstream ifs(path.c_str(), std::ios::in | std::ios::binary);
        if (!ifs.is_open()) {
            return BatteryStateFile{};
        }
        return ReadStateStream(ifs, default_ttl_seconds);
    } catch (...) {
        return BatteryStateFile{};
    }
}
#endif

inline BatteryStateFile ReadStateFile(
    const std::string& path_utf8,
    int64_t default_ttl_seconds = kDefaultTtlSeconds) noexcept {
    try {
        if (path_utf8.empty() || path_utf8.find('\0') != std::string::npos) {
            return BatteryStateFile{};
        }
#if defined(_WIN32)
        std::wstring wide_path;
        if (!Utf8ToWide(path_utf8, wide_path)) {
            return BatteryStateFile{};
        }
        return ReadStateFileWide(wide_path, default_ttl_seconds);
#else
        std::ifstream ifs(path_utf8, std::ios::in | std::ios::binary);
        if (!ifs.is_open()) {
            return BatteryStateFile{};
        }
        return ReadStateStream(ifs, default_ttl_seconds);
#endif
    } catch (...) {
        return BatteryStateFile{};
    }
}

inline EffectiveBatteryState EvaluateBatteryState(
    const BatteryStateFile& file,
    int64_t now_epoch_ms) noexcept {
    EffectiveBatteryState eff;
    if (!file.valid) {
        return eff;
    }
    if (file.status != "ok" || !file.soc.has_value()) {
        return eff;
    }
    if (*file.soc < 0 || *file.soc > 100) {
        return eff;
    }
    // 差分とミリ秒換算で符号付き整数の範囲を超えないようにする。
    if (now_epoch_ms < 0 || file.updated_at_epoch_ms < 0 || file.ttl_seconds <= 0 ||
        file.ttl_seconds > (std::numeric_limits<int64_t>::max)() / 1000) {
        return eff;
    }
    const int64_t age_ms = now_epoch_ms - file.updated_at_epoch_ms;
    if (age_ms < -kMaxFutureSkewMs || age_ms > file.ttl_seconds * 1000) {
        return eff;
    }
    eff.connected = true;
    eff.soc_percent = *file.soc;
    eff.battery_fraction = static_cast<float>(*file.soc) / 100.0f;
    return eff;
}

}  // namespace ftbatterylink
