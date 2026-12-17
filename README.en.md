# FT Battery Bridge (working title)

[日本語](README.md) | English

An unofficial personal app for Windows 10/11 x64 that shows the NareFace (NareTra) battery level and firmware version, integrated with the official XSOverlay WebSocket API. The official product name is still undecided.

> Unofficial app. Not endorsed or supported by NareMotion, XSOverlay, or Valve.

## Features

- Auto-discovery: extracts only the host from the camera URL in `LastOpenedFaceCamera` inside Baballonia's settings file `LocalSettings.json` (standard location `%APPDATA%\ProjectBabble\ApplicationData`). Full settings, video, and credentials are never read. Hosts resolving outside the LAN, URLs with credentials, and device paths are rejected
- Manual target: LAN IP or hostname (takes priority over auto-discovery; loopback is rejected as a target)
- MDNS settings name: shows `window.__MDNS` from the device page (missing marker vs empty name are distinguished). Short names observed on the real device (e.g. `nareface`) get `.local` appended exactly once for the standard mDNS form; names already ending in `.local` are not double-appended. Resolution result and IP-match status are shown separately (failure/mismatch is never concluded as "device gone")
- Verified IP: the IP where battery retrieval succeeded is remembered locally only (`%APPDATA%\FTBatteryBridge\state.json`), and used as an automatic fallback when discovery or name resolution fails. A settings button opens the device's root page (`/` only; `/ota` is never used)
- Post-FW settings-name notice: when the firmware version changed and the settings name was empty or changed, a recovery notice is sent once
- Battery: reads only the first 256 bytes of the device root page `/`, extracting `window.__SOC` (integer validated 0–100) and `window.__VER` independently; battery still shown when the version marker is missing
- While XSOverlay runs: fetch every 30s, display refresh every 15s, data expires after 75s
- Threshold notifications: silent notification once per stage at 20/10/5%, re-enabled at 25% or above; paused while XSOverlay is stopped, resumed on restart
- Firmware check: current version, verified latest version, verified date, manual check, optional check every 24h (default OFF). Only source-verified entries are treated as latest; otherwise "Cannot verify"
- JA/EN GUI: battery bar, connection/XSOverlay/wrist-display status, last update, FW fields, threshold editing, connection/notification tests, settings save, diagnostics
- Tray resident, single-instance guard, optional auto-start (default OFF)

## Important held item

- **Adding "FT" to the existing wrist battery list is held.** The official XSOverlay WebSocket API has no command to add a custom battery entry (developer docs checked; only read-only `RequestDeviceInformation`). A local patch would require Valve's prior written consent under the Steam Subscriber Agreement, so no patch is applied. A separate panel or notifications alone are not treated as fulfilling the spec. Inquiry drafts (Japanese/English) are prepared and not sent.

## Installation

1. Obtain `ft-battery-bridge.zip` and `SHA256SUMS.txt`; verify the SHA256
2. Extract and run `ft-battery-bridge.exe` (no Python required)
3. Settings are created at `%APPDATA%\FTBatteryBridge\settings.json` on first run
4. If auto-discovery fails, set `device_host` to a LAN IP/hostname

## Update / Recovery / Removal

- Update: verify and extract the new ZIP, replacing the old EXE
- Recovery: delete `settings.json` to restart with defaults
- Removal: delete the EXE and `%APPDATA%\FTBatteryBridge`; if auto-start was enabled, turn it OFF in the app first (removes the `FTBatteryBridge` value under the HKCU Run key)

## Development / Build

```
python -m venv .venv
pip install -r requirements-dev.txt
python -m pytest tests -q
python scripts/build.py   # dist/: EXE, ZIP, SHA256SUMS.txt
```

## Privacy

No usage statistics. Only the first bytes of the LAN device's `/` and the local XSOverlay WebSocket are accessed. No video, full settings, or credentials are fetched or stored. See docs/privacy.md.

## Investigation / Licenses

- Terms/API investigation: docs/investigation.md (confirmation date, URLs, quotes, reasoning, unconfirmed points)
- Third-party licenses: docs/third_party_licenses.md
- This app's code: MIT (LICENSE)

## Unmeasured

Connection to a real NareFace device, coexistence with the HMD, long-run load and video impact, EXE runtime on a Python-less PC, and uninstall were not measured. Only isolated synthetic-data tests were run.
