// C++ 状態 JSON パーサーの単体テスト用 C ABI エクスポート（OpenVR ヘッダ非依存）
#include "state_json_parser.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

#if defined(_WIN32)
#define FTBL_TEST_EXPORT extern "C" __declspec(dllexport)
#else
#define FTBL_TEST_EXPORT extern "C" __attribute__((visibility("default")))
#endif

FTBL_TEST_EXPORT int ftbl_eval_state_file(
    const char* path_utf8,
    int64_t now_epoch_ms,
    int64_t default_ttl_seconds,
    int32_t* out_soc_percent,
    float* out_battery_fraction) {
    if (out_soc_percent != nullptr) {
        *out_soc_percent = -1;
    }
    if (out_battery_fraction != nullptr) {
        *out_battery_fraction = 0.0f;
    }
    if (path_utf8 == nullptr) {
        return 0;
    }
    const auto parsed = ftbatterylink::ReadStateFile(std::string(path_utf8), default_ttl_seconds);
    const auto eff = ftbatterylink::EvaluateBatteryState(parsed, now_epoch_ms);
    if (out_soc_percent != nullptr) {
        *out_soc_percent = eff.soc_percent;
    }
    if (out_battery_fraction != nullptr) {
        *out_battery_fraction = eff.battery_fraction;
    }
    return eff.connected ? 1 : 0;
}

FTBL_TEST_EXPORT int ftbl_parse_state_json_valid(
    const char* json_bytes,
    size_t json_len,
    int64_t default_ttl_seconds) {
    if (json_bytes == nullptr) {
        return 0;
    }
    const auto parsed = ftbatterylink::ParseBatteryStateJson(
        std::string_view(json_bytes, json_len),
        default_ttl_seconds);
    return parsed.valid ? 1 : 0;
}
