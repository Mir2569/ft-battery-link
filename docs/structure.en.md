# Project layout and build

[README](../README.en.md) | [日本語](structure.md)

## Project layout

- `src/ft_battery_link/__main__.py`: application entrypoint (single-instance guard, engine/notifier/GUI/OpenVR battery bridge/local HTTP wiring)
- `src/ft_battery_link/config.py`: settings save/load (`%APPDATA%\FTBatteryLink`; no secrets)
- `discovery.py`: extracts only the host from Baballonia's `LocalSettings.json` (`LastOpenedFaceCamera`)
- `mdns.py`: MDNS settings-name resolution (appends `.local` exactly once; never double-appends)
- `state.py`: verified last IP remembered locally only (`state.json`; never sent externally)
- `fetch.py`: reads only the first 256 bytes of `GET /` from LAN devices; rejects redirects, loopback, other devices
- `soc.py`: independent extraction/validation of `window.__SOC` / `__VER` / `__MDNS` (single source of truth)
- `version.py`: version parsing and comparison utilities. The GUI does not check for firmware updates
- `engine.py`: sampling (30s fetch, 75s expiry) and target selection (manual first, verified-IP fallback)
- `notify.py`: threshold state machine; one-time notice for empty/changed settings name after FW update
- `xsoverlay.py`: official XSOverlay WebSocket (notifications only; wrist battery list is served via the bundled OpenVR virtual driver)
- `openvr_bridge.py`: atomic local JSON state bridge (`%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`, zero extra device traffic) and `vrpathreg.exe` registration helpers for the bundled SteamVR (OpenVR) virtual battery driver
- `local_http.py`: loopback-only local HTTP server for external local tools (optional, default OFF, `127.0.0.1:42137/ft` for integer SOC or `null`, `127.0.0.1:42137/icon.png` for the app icon PNG)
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
