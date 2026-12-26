# Project layout and build

[README](../README.en.md) | [日本語](structure.md)

## Project layout

One battery reading feeds the app, the wrist list and alerts. Wrist readings and low battery alerts reach XSOverlay through separate paths.

```mermaid
flowchart TD
    A["Manual host"] --> D["Select host"]
    B["Baballonia settings"] --> D
    C["Verified IP"] --> D
    D --> E["Read NareFace"] --> F["Check battery, firmware and settings name"]
    F --> G["Window and tray"]
    F --> H["Local state file"] --> I["Bundled OpenVR driver"] --> J["SteamVR"] --> K["XSOverlay wrist list"]
    F --> L["Check battery thresholds"] --> M["Official WebSocket"] --> N["XSOverlay low battery alert"]
```

| Component | Role | Main source files |
|---|---|---|
| Host selection | A manual host takes priority. Otherwise the app checks `LastOpenedFaceCamera` in Baballonia and falls back to the last verified IP if detection fails. | [config.py](../src/ft_battery_link/config.py), [discovery.py](../src/ft_battery_link/discovery.py), [state.py](../src/ft_battery_link/state.py), [engine.py](../src/ft_battery_link/engine.py) |
| Device read | Read only the first 256 bytes of the LAN device’s `GET /` response body without following redirects. Validate battery level, firmware version and settings name separately. | [fetch.py](../src/ft_battery_link/fetch.py), [soc.py](../src/ft_battery_link/soc.py) |
| Reading lifetime | By default, poll every 30 seconds and expire readings older than 75 seconds. Clear the old reading when the host changes. | [engine.py](../src/ft_battery_link/engine.py), [gui.py](../src/ft_battery_link/gui.py) |
| Window and tray | Show battery level and firmware in the window and battery level in the tray. A missing firmware version does not hide the reading. | [gui.py](../src/ft_battery_link/gui.py), [icons.py](../src/ft_battery_link/icons.py) |
| Wrist list | Update `openvr_battery_state.json` without polling the device again. The bundled driver reports the reading to SteamVR. | [openvr_bridge.py](../src/ft_battery_link/openvr_bridge.py), [driver_ftbatterylink.cpp](../poc/openvr_driver/src/driver_ftbatterylink.cpp) |
| Low battery alerts | By default, call `SendNotification` once per level at 20%, 10% and 5%. Re-arm at 25% or higher. | [notify.py](../src/ft_battery_link/notify.py), [gui.py](../src/ft_battery_link/gui.py), [xsoverlay.py](../src/ft_battery_link/xsoverlay.py) |

### Startup, settings and supporting files

- `src/ft_battery_link/__main__.py`: application entrypoint (single-instance guard, engine/notifier/GUI/OpenVR battery bridge wiring)
- `src/ft_battery_link/config.py`: settings save/load (`%APPDATA%\FTBatteryLink`; no secrets)
- `mdns.py`: MDNS settings-name resolution (appends `.local` exactly once; never double-appends)
- `state.py`: verified last IP remembered locally only (`state.json`; never sent externally)
- `version.py`: version parsing and comparison utilities. The GUI does not check for firmware updates
- `notify.py`: one-time notice for empty/changed settings name after FW update
- `openvr_bridge.py`: atomic local JSON state bridge (`%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`, zero extra device traffic) and `vrpathreg.exe` registration helpers for the bundled SteamVR (OpenVR) virtual battery driver
- `gui.py`: JA/EN GUI (system/dark/light themes, custom battery gauge, tabbed layout), optional tray residency, buttons for device settings, the official Discord and the update guide
- `icons.py`: original icon renderer (generic face+battery multi-size ICO/PNG app icon and dynamic battery tray icon)
- `assets/`: original application icon assets (`app_icon.ico` / `app_icon.png`)
- `i18n.py`: JA/EN string table (public docs contain no local work info)
- `single_instance.py`: single-instance guard and existing-window activation signal (Windows named mutex / named event)
- `auto_start.py`: checks the current EXE and `--minimized` option against HKCU Run and manages registration on save.
- `patch_guard.py`: backup / hash-verified restore / unknown-version stop foundation (patching itself held; applies nothing to the current environment)
- `run.py` / `ft-battery-link.spec` / `scripts/generate_icons.py`: PyInstaller EXE launcher, build spec (disables bytecode emission and loads external `lib/pystray`), and icon generator script
- `poc/openvr_driver/`: bundled SteamVR virtual battery driver (`src/driver_ftbatterylink.cpp`, `driver_package/`, and original "FT" icon + invisible render-model generator `generate_poc_icons.py`), compiled and packaged into `driver/ftbatterylink` by `scripts/build.py`

## Development / Build

Use Python 3.12 on Windows x64. The [build script](../scripts/build.py) packages the portable ZIP (also compiling and bundling `driver_ftbatterylink.dll` with MSVC x64 when `--openvr-include` or `OPENVR_INCLUDE_DIR` is supplied) and passes its contents to [Inno Setup](../scripts/setup.iss).

Without the OpenVR headers, the build omits the driver. To use the wrist display, check that the package includes `driver/ftbatterylink/bin/win64/driver_ftbatterylink.dll`.

```
python -m venv .venv
.venv\Scripts\activate      # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest tests -q
# Add Inno Setup 6.4+ (6.x) ISCC.exe to PATH or use --portable-only for ZIP only
# Pass the folder containing OpenVR SDK (v2.18.4) openvr_driver.h via --openvr-include to bundle the SteamVR driver
python scripts/build.py --openvr-include <OPENVR_HEADERS_DIR>   # dist/: Setup EXE, Portable ZIP, SHA256SUMS.txt
```

## Unmeasured

Connection to a real NareFace device, coexistence with the HMD, long-run load and video impact, EXE runtime on a Python-less PC, and uninstall were not measured.
