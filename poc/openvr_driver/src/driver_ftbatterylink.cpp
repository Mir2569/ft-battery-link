// FT Battery Link - OpenVR 仮想バッテリーデバイス最小 PoC ドライバー (Windows x64)
//
// 目的:
//   FT Battery Link 本体が取得済みの NareFace バッテリー残量（ローカル JSON 状態ファイル）
//   を読み取り、OpenVR 仮想デバイスとして SteamVR / XSOverlay へ提供する最小 PoC。
//   本ドライバー自身は LAN 通信・機器アクセス・/ota アクセスを一切行わない。
//
// 安全設計:
//   - 例外を vrserver プロセスへ絶対に漏らさない（全処理で捕捉）。
//   - 状態ファイル不在・破損・未取得・失効・アプリ終了時は deviceIsConnected = false とする。
//   - Prop_IgnoreMotionForStandby_Bool = true / TrackedControllerRole_OptOut を設定し、
//     位置追跡・スタンバイ・左右コントローラー割当を妨げない。

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#endif

#include <openvr_driver.h>

#include "state_json_parser.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>

namespace {

constexpr const char* kDriverSection = "driver_ftbatterylink";
constexpr const char* kDeviceSerial = "FTBATLINK-NAREFACE-01";
constexpr const char* kDeviceModel = "FT";
constexpr const char* kDeviceManufacturer = "FT Battery Link (Unofficial)";
constexpr const char* kTrackingSystemName = "ftbatterylink";

using ftbatterylink::BatteryStateFile;
using ftbatterylink::EffectiveBatteryState;
using ftbatterylink::EvaluateBatteryState;
using ftbatterylink::ReadStateFileWide;
using ftbatterylink::Utf8ToWide;

int64_t NowEpochMs() noexcept {
    using namespace std::chrono;
    return duration_cast<milliseconds>(system_clock::now().time_since_epoch()).count();
}

int64_t NowSteadyMs() noexcept {
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

void LogDriver(const char* msg) noexcept {
    try {
        if (vr::VRDriverLog() != nullptr && msg != nullptr) {
            vr::VRDriverLog()->Log(msg);
        }
    } catch (...) {
    }
}

std::wstring DefaultStateFilePathWide() {
    wchar_t* raw = nullptr;
    size_t len = 0;
    if (_wdupenv_s(&raw, &len, L"LOCALAPPDATA") == 0 && raw != nullptr) {
        std::unique_ptr<wchar_t, decltype(&std::free)> guard(raw, &std::free);
        if (guard.get()[0] != L'\0') {
            return std::wstring(guard.get()) + L"\\FTBatteryLink\\openvr_battery_state.json";
        }
    }
    return L"openvr_battery_state.json";
}

vr::ETrackedDeviceClass ParseDeviceClass(const std::string& name) noexcept {
    if (name == "controller") {
        return vr::TrackedDeviceClass_Controller;
    }
    if (name == "tracking_reference") {
        return vr::TrackedDeviceClass_TrackingReference;
    }
    if (name == "display_redirect") {
        return vr::TrackedDeviceClass_DisplayRedirect;
    }
    return vr::TrackedDeviceClass_GenericTracker;
}

class FtBatteryDeviceDriver final : public vr::ITrackedDeviceServerDriver {
public:
    FtBatteryDeviceDriver(
        std::wstring state_file_path,
        vr::ETrackedDeviceClass device_class,
        bool report_pose_valid,
        double hidden_y_meters,
        int64_t default_ttl_seconds)
        : state_file_path_(std::move(state_file_path)),
          device_class_(device_class),
          report_pose_valid_(report_pose_valid),
          hidden_y_meters_(hidden_y_meters),
          default_ttl_seconds_(default_ttl_seconds) {}

    vr::EVRInitError Activate(uint32_t unObjectId) override {
        object_id_ = unObjectId;
        prop_container_ = vr::VRProperties()->TrackedDeviceToPropertyContainer(object_id_);

        auto* props = vr::VRProperties();
        props->SetStringProperty(prop_container_, vr::Prop_TrackingSystemName_String, kTrackingSystemName);
        props->SetStringProperty(prop_container_, vr::Prop_ModelNumber_String, kDeviceModel);
        props->SetStringProperty(prop_container_, vr::Prop_SerialNumber_String, kDeviceSerial);
        props->SetStringProperty(
            prop_container_,
            vr::Prop_RenderModelName_String,
            "{ftbatterylink}/rendermodels/ftbatterylink_ft");
        props->SetStringProperty(prop_container_, vr::Prop_RegisteredDeviceType_String, "ftbatterylink/FT");
        props->SetStringProperty(prop_container_, vr::Prop_ControllerType_String, "ftbatterylink_battery");
        props->SetStringProperty(
            prop_container_,
            vr::Prop_InputProfilePath_String,
            "{ftbatterylink}/input/ftbatterylink_profile.json");
        props->SetStringProperty(prop_container_, vr::Prop_ManufacturerName_String, kDeviceManufacturer);
        props->SetStringProperty(prop_container_, vr::Prop_ResourceRoot_String, kTrackingSystemName);

        // 左右の手コントローラー割り当てから完全に除外する（IsRoleAllowedAsHand == false）
        props->SetInt32Property(prop_container_, vr::Prop_ControllerRoleHint_Int32, vr::TrackedControllerRole_OptOut);
        props->SetInt32Property(prop_container_, vr::Prop_ControllerHandSelectionPriority_Int32, -10000);

        // Prop_NeverTracked_Bool を有効にすると XSOverlay の機器一覧から除外されるため設定しない
        props->SetBoolProperty(prop_container_, vr::Prop_IgnoreMotionForStandby_Bool, true);

        // バッテリー関連の初期プロパティ（未取得状態から開始）
        props->SetBoolProperty(prop_container_, vr::Prop_DeviceIsWireless_Bool, true);
        props->SetBoolProperty(prop_container_, vr::Prop_DeviceIsCharging_Bool, false);
        props->SetBoolProperty(prop_container_, vr::Prop_DeviceProvidesBatteryStatus_Bool, false);
        props->EraseProperty(prop_container_, vr::Prop_DeviceBatteryPercentage_Float);

        // SteamVR / XSOverlay 向けアイコン（32x32 / @2x 64x64 PNG）
        props->SetStringProperty(prop_container_, vr::Prop_NamedIconPathDeviceOff_String, "{ftbatterylink}/icons/ft_off.png");
        props->SetStringProperty(prop_container_, vr::Prop_NamedIconPathDeviceSearching_String, "{ftbatterylink}/icons/ft_ready.png");
        props->SetStringProperty(prop_container_, vr::Prop_NamedIconPathDeviceSearchingAlert_String, "{ftbatterylink}/icons/ft_alert.png");
        props->SetStringProperty(prop_container_, vr::Prop_NamedIconPathDeviceReady_String, "{ftbatterylink}/icons/ft_ready.png");
        props->SetStringProperty(prop_container_, vr::Prop_NamedIconPathDeviceReadyAlert_String, "{ftbatterylink}/icons/ft_alert.png");
        props->SetStringProperty(prop_container_, vr::Prop_NamedIconPathDeviceNotReady_String, "{ftbatterylink}/icons/ft_off.png");
        props->SetStringProperty(prop_container_, vr::Prop_NamedIconPathDeviceStandby_String, "{ftbatterylink}/icons/ft_off.png");
        props->SetStringProperty(prop_container_, vr::Prop_NamedIconPathDeviceAlertLow_String, "{ftbatterylink}/icons/ft_alert.png");

        active_ = true;
        has_pushed_initial_ = false;
        PollAndUpdate(true);
        LogDriver("ftbatterylink: Virtual battery device activated.\n");
        return vr::VRInitError_None;
    }

    void Deactivate() override {
        active_ = false;
        object_id_ = vr::k_unTrackedDeviceIndexInvalid;
        prop_container_ = vr::k_ulInvalidPropertyContainer;
        LogDriver("ftbatterylink: Virtual battery device deactivated.\n");
    }

    void EnterStandby() override {}

    void* GetComponent(const char* /*pchComponentNameAndVersion*/) override {
        return nullptr;
    }

    void DebugRequest(const char* /*pchRequest*/, char* pchResponseBuffer, uint32_t unResponseBufferSize) override {
        if (pchResponseBuffer != nullptr && unResponseBufferSize > 0) {
            pchResponseBuffer[0] = '\0';
        }
    }

    vr::DriverPose_t GetPose() override {
        return BuildPose(last_state_.connected);
    }

    void PollAndUpdate(bool force_push = false) noexcept {
        if (!active_ || object_id_ == vr::k_unTrackedDeviceIndexInvalid) {
            return;
        }
        try {
            const BatteryStateFile parsed = ReadStateFileWide(state_file_path_, default_ttl_seconds_);
            const EffectiveBatteryState next = EvaluateBatteryState(parsed, NowEpochMs());

            const bool changed = !has_pushed_initial_ ||
                                 next.connected != last_state_.connected ||
                                 next.soc_percent != last_state_.soc_percent;
            if (!force_push && !changed) {
                return;
            }

            auto* props = vr::VRProperties();
            if (next.connected) {
                props->SetBoolProperty(prop_container_, vr::Prop_DeviceProvidesBatteryStatus_Bool, true);
                props->SetFloatProperty(prop_container_, vr::Prop_DeviceBatteryPercentage_Float, next.battery_fraction);
            } else {
                props->SetBoolProperty(prop_container_, vr::Prop_DeviceProvidesBatteryStatus_Bool, false);
                props->EraseProperty(prop_container_, vr::Prop_DeviceBatteryPercentage_Float);
            }

            const vr::DriverPose_t pose = BuildPose(next.connected);
            vr::VRServerDriverHost()->TrackedDevicePoseUpdated(object_id_, pose, sizeof(vr::DriverPose_t));

            last_state_ = next;
            has_pushed_initial_ = true;
            char logbuf[192];
            std::snprintf(
                logbuf,
                sizeof(logbuf),
                "ftbatterylink: state updated (id=%u, connected=%d, soc=%d, pose_valid=%d)\n",
                object_id_,
                next.connected ? 1 : 0,
                next.soc_percent,
                (next.connected && report_pose_valid_) ? 1 : 0);
            LogDriver(logbuf);
        } catch (...) {
        }
    }

private:
    vr::DriverPose_t BuildPose(bool connected) const noexcept {
        vr::DriverPose_t pose{};
        pose.qWorldFromDriverRotation = {1.0, 0.0, 0.0, 0.0};
        pose.qDriverFromHeadRotation = {1.0, 0.0, 0.0, 0.0};
        pose.qRotation = {1.0, 0.0, 0.0, 0.0};
        // プレイエリア床中央 (0, 0, 0) への出現を防ぐため、座標を地下遠方へ退避する
        pose.vecPosition[0] = 0.0;
        pose.vecPosition[1] = hidden_y_meters_;
        pose.vecPosition[2] = 0.0;
        pose.deviceIsConnected = connected;
        if (connected && report_pose_valid_) {
            pose.poseIsValid = true;
            pose.result = vr::TrackingResult_Running_OK;
        } else {
            pose.poseIsValid = false;
            pose.result = connected ? vr::TrackingResult_Running_OutOfRange : vr::TrackingResult_Uninitialized;
        }
        return pose;
    }

    std::wstring state_file_path_;
    vr::ETrackedDeviceClass device_class_ = vr::TrackedDeviceClass_Controller;
    bool report_pose_valid_ = true;
    double hidden_y_meters_ = -1000.0;
    int64_t default_ttl_seconds_ = 75;
    uint32_t object_id_ = vr::k_unTrackedDeviceIndexInvalid;
    vr::PropertyContainerHandle_t prop_container_ = vr::k_ulInvalidPropertyContainer;
    bool active_ = false;
    bool has_pushed_initial_ = false;
    EffectiveBatteryState last_state_{};
};

class FtBatteryServerProvider final : public vr::IServerTrackedDeviceProvider {
public:
    vr::EVRInitError Init(vr::IVRDriverContext* pDriverContext) override {
        VR_INIT_SERVER_DRIVER_CONTEXT(pDriverContext);

        std::string device_class_name = "controller";
        bool pose_is_valid = true;
        double hidden_y_meters = -1000.0;
        std::wstring state_file_path;
        bool has_invalid_custom_path = false;
        int32_t poll_interval_ms = 1000;
        int32_t default_ttl_seconds = 75;
        int32_t register_delay_ms = 3000;

        try {
            vr::EVRSettingsError err = vr::VRSettingsError_None;
            char buf[4096] = {};
            vr::VRSettings()->GetString(kDriverSection, "device_class", buf, sizeof(buf), &err);
            buf[sizeof(buf) - 1] = '\0';
            if (err == vr::VRSettingsError_None && buf[0] != '\0') {
                device_class_name = buf;
            }

            err = vr::VRSettingsError_None;
            const bool cfg_pose = vr::VRSettings()->GetBool(kDriverSection, "pose_is_valid", &err);
            if (err == vr::VRSettingsError_None) {
                pose_is_valid = cfg_pose;
            }

            err = vr::VRSettingsError_None;
            const float cfg_hidden_y = vr::VRSettings()->GetFloat(kDriverSection, "hidden_y_meters", &err);
            if (err == vr::VRSettingsError_None) {
                hidden_y_meters = static_cast<double>(cfg_hidden_y);
            }

            err = vr::VRSettingsError_None;
            std::memset(buf, 0, sizeof(buf));
            vr::VRSettings()->GetString(kDriverSection, "state_file_path", buf, sizeof(buf), &err);
            buf[sizeof(buf) - 1] = '\0';
            if (err == vr::VRSettingsError_None) {
                const size_t raw_len = std::strlen(buf);
                bool has_embedded_nul = false;
                for (size_t i = raw_len + 1; i < sizeof(buf); ++i) {
                    if (buf[i] != '\0') {
                        has_embedded_nul = true;
                        break;
                    }
                }
                if (raw_len >= sizeof(buf) - 1 || has_embedded_nul) {
                    state_file_path.clear();
                    has_invalid_custom_path = true;
                    LogDriver("ftbatterylink: truncated or malformed state_file_path setting ignored.\n");
                } else if (raw_len > 0 && !Utf8ToWide(std::string_view(buf, raw_len), state_file_path)) {
                    state_file_path.clear();
                    has_invalid_custom_path = true;
                    LogDriver("ftbatterylink: invalid UTF-8 state_file_path setting ignored.\n");
                }
            } else if (err != vr::VRSettingsError_UnsetSettingHasNoDefault) {
                state_file_path.clear();
                has_invalid_custom_path = true;
                LogDriver("ftbatterylink: failed to read state_file_path setting; staying disconnected.\n");
            }

            err = vr::VRSettingsError_None;
            const int32_t cfg_poll = vr::VRSettings()->GetInt32(kDriverSection, "poll_interval_ms", &err);
            if (err == vr::VRSettingsError_None && cfg_poll >= 100 && cfg_poll <= 10000) {
                poll_interval_ms = cfg_poll;
            }

            err = vr::VRSettingsError_None;
            const int32_t cfg_ttl = vr::VRSettings()->GetInt32(kDriverSection, "default_ttl_seconds", &err);
            if (err == vr::VRSettingsError_None && cfg_ttl >= 5 && cfg_ttl <= 3600) {
                default_ttl_seconds = cfg_ttl;
            }

            err = vr::VRSettingsError_None;
            const int32_t cfg_delay = vr::VRSettings()->GetInt32(kDriverSection, "register_delay_ms", &err);
            if (err == vr::VRSettingsError_None && cfg_delay >= 0 && cfg_delay <= 15000) {
                register_delay_ms = cfg_delay;
            }
        } catch (...) {
        }

        if (state_file_path.empty() && !has_invalid_custom_path) {
            state_file_path = DefaultStateFilePathWide();
        }
        poll_interval_ms_ = poll_interval_ms;
        register_delay_ms_ = register_delay_ms;
        init_time_ms_ = NowSteadyMs();
        device_registered_ = false;
        device_class_ = ParseDeviceClass(device_class_name);

        device_ = std::make_unique<FtBatteryDeviceDriver>(
            state_file_path,
            device_class_,
            pose_is_valid,
            hidden_y_meters,
            static_cast<int64_t>(default_ttl_seconds));

        // VRChat 等の FBT キャリブレーションへ混入しないよう、GenericTracker 時はロールを Disabled に固定する
        if (device_class_ == vr::TrackedDeviceClass_GenericTracker) {
            try {
                const std::string device_path =
                    std::string("/devices/") + kTrackingSystemName + "/" + kDeviceSerial;
                vr::VRSettings()->SetString("trackers", device_path.c_str(), "TrackerRole_Disabled");
            } catch (...) {
            }
        }

        if (register_delay_ms_ <= 0) {
            TryRegisterDevice();
        }
        last_poll_ms_ = NowSteadyMs();
        return vr::VRInitError_None;
    }

    void Cleanup() override {
        device_.reset();
        device_registered_ = false;
        VR_CLEANUP_SERVER_DRIVER_CONTEXT();
    }

    const char* const* GetInterfaceVersions() override {
        return vr::k_InterfaceVersions;
    }

    void RunFrame() override {
        if (!device_) {
            return;
        }
        const int64_t now_ms = NowSteadyMs();
        if (!device_registered_) {
            // Virtual Desktop 等の左右コントローラーより後の ID になり、かつ ID < 16 を維持するタイミングで登録する
            int occupied = 0;
            try {
                vr::TrackedDevicePose_t poses[16]{};
                vr::VRServerDriverHost()->GetRawTrackedDevicePoses(0.0f, poses, 16);
                for (int i = 1; i < 16; ++i) {
                    if (poses[i].bDeviceIsConnected) {
                        ++occupied;
                    }
                }
            } catch (...) {
            }
            if (now_ms - init_time_ms_ >= register_delay_ms_ || occupied >= 12) {
                TryRegisterDevice();
            }
            return;
        }
        if (now_ms - last_poll_ms_ >= poll_interval_ms_) {
            last_poll_ms_ = now_ms;
            device_->PollAndUpdate(false);
        }
    }

    bool ShouldBlockStandbyMode() override {
        return false;
    }

    void EnterStandby() override {}
    void LeaveStandby() override {}

private:
    void TryRegisterDevice() noexcept {
        if (device_registered_ || !device_) {
            return;
        }
        try {
            const bool added = vr::VRServerDriverHost()->TrackedDeviceAdded(
                kDeviceSerial, device_class_, device_.get());
            if (!added) {
                LogDriver("ftbatterylink: TrackedDeviceAdded returned false (check activateMultipleDrivers).\n");
                device_.reset();
                return;
            }
            device_registered_ = true;
        } catch (...) {
        }
    }

    std::unique_ptr<FtBatteryDeviceDriver> device_;
    vr::ETrackedDeviceClass device_class_ = vr::TrackedDeviceClass_Controller;
    int64_t poll_interval_ms_ = 1000;
    int64_t register_delay_ms_ = 3000;
    int64_t init_time_ms_ = 0;
    int64_t last_poll_ms_ = 0;
    bool device_registered_ = false;
};

FtBatteryServerProvider g_server_provider;

}  // namespace

extern "C" __declspec(dllexport) void* HmdDriverFactory(const char* pInterfaceName, int* pReturnCode) {
    if (pInterfaceName != nullptr && std::strcmp(vr::IServerTrackedDeviceProvider_Version, pInterfaceName) == 0) {
        return &g_server_provider;
    }
    if (pReturnCode != nullptr) {
        *pReturnCode = vr::VRInitError_Init_InterfaceNotFound;
    }
    return nullptr;
}
