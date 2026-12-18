# FT Battery Bridge (working title)

[日本語](README.md) | English

An unofficial personal app for Windows 10/11 x64 that shows the NareFace (NareTra) battery level and firmware version, integrated with the official XSOverlay WebSocket API. The official product name is still undecided.

> Unofficial app. Not endorsed or supported by NareMotion, XSOverlay, or Valve.

> [!IMPORTANT]
> Windows 10/11 x64 only. macOS / Linux are not supported (uses Windows-only APIs such as tray residency and the HKCU Run key). The EXE needs no Python; running from source requires Python 3.12.

## Screenshots (Reference)

| Overview (Dark) | Settings (Light) |
| --- | --- |
| ![Overview tab (Dark theme)](docs/images/screenshot-en-dark.png) | ![Settings tab (Light theme)](docs/images/screenshot-en-light-settings.png) |

> Note: Reference screenshots rendered with synthetic sample data (no real device IPs or personal settings).

## Features

- Auto-discovery: extracts only the host from the camera URL in `LastOpenedFaceCamera` inside Baballonia's settings file `LocalSettings.json` (standard location `%APPDATA%\ProjectBabble\ApplicationData`). JSON files up to 1 MiB are parsed locally. Full settings and credentials are never stored. Video is never read. Hosts resolving outside the LAN, URLs with credentials, and device paths are rejected
- Manual target: LAN IP or hostname (takes priority over auto-discovery; loopback is rejected as a target)
- MDNS settings name: shows `window.__MDNS` from the device page (missing marker vs empty name are distinguished). Short names (e.g. `nareface`) get `.local` appended exactly once for the standard mDNS form; names already ending in `.local` are not double-appended. Resolution result and IP-match status are shown separately (failure/mismatch is never concluded as "device gone")
- Verified IP: the IP where battery retrieval succeeded is remembered locally only (`%APPDATA%\FTBatteryBridge\state.json`), and used as an automatic fallback when discovery returns no target. A settings button opens the device's root page (`/` only; `/ota` is never used)
- Post-FW settings-name notice: when the firmware version changed and the settings name was empty or changed, a recovery notice is sent once
- Battery: reads only the first 256 bytes of the device root page `/`, extracting `window.__SOC` (integer validated 0–100) and `window.__VER` independently; battery still shown when the version marker is missing
  - If the fixed URL is absent from the first 256 bytes, the bridge also recognizes a complete integer battery assignment (0–100) paired with a valid `window.__MDNS` assignment (including an empty string). No firmware version is required.
  - If the battery digits end at byte 256, the app skips that reading for display and notifications because more digits may follow.
- Continuous sampling: fetch every 30s, display refresh every 15s, data expires after 75s (polling, display updates, and expiry continue regardless of XSOverlay state; only notifications pause while XSOverlay is stopped)
- Threshold notifications: silent notification once per stage at 20/10/5%, re-enabled at 25% or above; paused while XSOverlay is stopped, resumed on restart. `SendNotification` attaches the original app icon (`useBase64Icon`, falling back safely to no icon if loading fails)
- Firmware check: current version, verified latest version, verified date, manual check, optional check every 24h (default OFF). Only source-verified entries are treated as latest; otherwise "Cannot verify"
- JA/EN GUI: system-following/dark/light theme switching, large color-coded battery percentage & custom threshold-marked battery gauge, connection/XSOverlay/wrist-display status, last update, Overview/Settings tabs with enlarged active tab header, FW fields, threshold editing, connection/notification tests, settings save, diagnostics, and original face+battery window/tray/EXE icons
- Local HTTP compat (optional, default OFF): when enabled, serves only the already-fetched battery integer (`0`–`100`) or `null` (when unset, expired, or switching targets) on `127.0.0.1:42137` `GET /ft`, and serves the original app icon PNG on `GET /icon.png` (accessing `/icon.png` never triggers device fetches/notifications or alters `HTTP_ACTIVE` state). Never includes IP, settings, firmware version, or credentials. Does not add a wrist entry on its own
- Tray resident, single-instance guard, optional auto-start (default OFF)

## Important held item

- **Adding "FT" to the existing wrist battery list is held.** The official XSOverlay WebSocket API has no command to add a custom battery entry (developer docs checked; only read-only `RequestDeviceInformation`). A local patch would require Valve's prior written consent under the Steam Subscriber Agreement, so no patch is applied. A separate panel or notifications alone are not treated as fulfilling the spec. Inquiry drafts (Japanese/English) are prepared and not sent.

## Project layout

- `src/ft_battery_bridge/config.py`: settings save/load (`%APPDATA%\FTBatteryBridge`; no secrets)
- `discovery.py`: extracts only the host from Baballonia's `LocalSettings.json` (`LastOpenedFaceCamera`)
- `mdns.py`: MDNS settings-name resolution (appends `.local` exactly once; never double-appends)
- `state.py`: verified last IP remembered locally only (`state.json`; never sent externally)
- `fetch.py`: reads only the first 256 bytes of `GET /` from LAN devices; rejects redirects, loopback, other devices
- `soc.py`: independent extraction/validation of `window.__SOC` / `__VER` / `__MDNS` (single source of truth)
- `version.py`: version parsing and comparison (single source of truth)
- `engine.py`: sampling (30s fetch, 75s expiry) and target selection (manual first, verified-IP fallback)
- `notify.py`: threshold state machine; one-time notice for empty/changed settings name after FW update
- `fw.py`: FW check via source-verified registry (empty registry shows "Cannot verify")
- `xsoverlay.py`: official XSOverlay WebSocket (notifications only; wrist-list addition held)
- `local_http.py`: loopback-only local HTTP server for compat display (optional, default OFF, `127.0.0.1:42137/ft` for integer SOC or `null`, `127.0.0.1:42137/icon.png` for the app icon PNG)
- `gui.py`: JA/EN GUI (system/dark/light themes, custom battery gauge, tabbed layout), optional tray residency, device settings button
- `icons.py`: original icon renderer (generic face+battery multi-size ICO/PNG app icon and dynamic battery tray icon)
- `assets/`: original application icon assets (`app_icon.ico` / `app_icon.png`)
- `i18n.py`: JA/EN string table (public docs contain no local work info)
- `single_instance.py`: single-instance guard (Windows named mutex)
- `auto_start.py`: optional auto-start (touches HKCU Run only when the user explicitly enables it)
- `patch_guard.py`: backup / hash-verified restore / unknown-version stop foundation (patching itself held; applies nothing to the current environment)

## Installation

1. Run `FT-Battery-Bridge-Setup.exe` (recommended). Review the unofficial app notice and MIT License, then choose a folder (default `%LocalAppData%\Programs\FT Battery Bridge`).
2. Choose shortcuts and auto-start. The Start menu shortcut and launch after setup default to ON. Desktop shortcut and auto-start default to OFF.
3. Settings are created at `%APPDATA%\FTBatteryBridge\settings.json` when you first click Save settings on the Settings tab
4. If auto-discovery fails, enter a LAN IP or hostname under Manual host on the Settings tab and save. Clear it to resume discovery
5. Use the top-right language button to switch between Japanese and English. Enter comma-separated integer thresholds from 0 to 99. The reactivation level automatically adjusts above the highest threshold
6. Close to hide to the tray. Use the tray menu to restore or quit. Closing exits if the tray is unavailable. Auto-start registration requires the EXE

**Portable option** — Extract all of `FT-Battery-Bridge-Portable.zip` to its final folder and run `ft-battery-bridge.exe`. Turn off auto-start and save before moving. After moving, enable it again and save. Both editions share settings and only one EXE can be registered at a time. The checkbox reflects the current EXE's Run entry, even if Windows has disabled it in Startup Apps.

<details>
<summary>Optional SHA256 verification</summary>

Before running, compare the PowerShell result below with the matching filename in `SHA256SUMS.txt`. Substitute the ZIP name for the portable edition. Stop if they differ.

```powershell
Get-FileHash .\FT-Battery-Bridge-Setup.exe -Algorithm SHA256
```

</details>

Run `ft-battery-bridge.exe --preview` to inspect the GUI with device and XSOverlay connections and settings saves disabled. Close the window to exit preview.

### Local HTTP compatibility setup & disabling (optional, default OFF)

Intended for environments that already have a compatible display client reading `http://127.0.0.1:42137/ft` and `http://127.0.0.1:42137/icon.png`. By itself, this feature does not add an entry to XSOverlay's wrist battery list and never modifies XSOverlay files or ships/applies unofficial patches.

- **Enable / migrate from a legacy bridge**: Stop any legacy bridge using `127.0.0.1:42137` first, then turn ON "Local HTTP compat" on the Settings tab and click Save settings
- **If Baballonia uses a non-standard settings path**: Set `baballonia_settings_path` in `settings.json` to the custom `LocalSettings.json` path (default `%APPDATA%\ProjectBabble\ApplicationData\LocalSettings.json`), or enter the target in the Manual host field on the Settings tab
- **Disable**: Turn OFF the checkbox on the Settings tab and click Save settings to stop listening and release port `42137` immediately (also released on exit)
- **Status meanings**:
  - `waiting for reads`: listening, no recent `GET /ft` read yet
  - `recent read (verify HMD display separately)`: indicates a successful `GET /ft` response only, distinct from verifying actual HMD rendering
  - `port conflict`: another process already holds port `42137`; normal battery polling and WebSocket notifications continue unaffected

## Update / Recovery / Removal

- Installed edition — Quit from the tray and run the new setup to reuse your folder and settings. To remove, use Windows Settings → Apps → FT Battery Bridge → Uninstall. Shortcuts and this EXE's auto-start entry are removed. Choose whether to delete shared settings and device history.
- Portable update — Quit and replace the entire extracted folder with the new ZIP contents.
- Recovery: delete `settings.json` to restart with defaults
- Portable removal — Disable auto-start, save, quit and delete the extracted folder. Keep `%APPDATA%\FTBatteryBridge` if another copy uses it.

## Troubleshooting

- Shows "Connection failed" → mistyped target, a host resolving outside the LAN, or device powered off / unreachable. Check the device IP / Baballonia settings (manual target takes priority over auto-discovery)
- Auto-discovery does not work → Baballonia not installed, or `LastOpenedFaceCamera` is empty. Open the Face Camera in Baballonia once, or set `device_host` manually
- Battery shows "-" / data expired → device powered off or network failure. The app never concludes "device gone"; it recovers automatically on successful communication
- "Name resolution: failed" → OS name-resolution support is environment-dependent; a failure does not mean the device is gone. A manual IP target connects directly
- No notifications → notifications are paused while XSOverlay is stopped; they resume automatically when XSOverlay starts
- FW shows "Cannot verify (...)" → no source-verified information exists (no official machine-readable latest-version source confirmed), or the verification entry is stale/unrecognized. This is correct behavior per spec; unverified versions are never treated as latest
- "Local HTTP: port conflict" → another process (such as a legacy bridge) is using `127.0.0.1:42137`. Stop that process and click Save settings again (normal battery polling and notifications continue)
- Corrupted settings → delete `settings.json` to restart with defaults
- Before sharing diagnostic text in issues etc., check that it contains no personal IPs, emails, personal paths, or credentials

## Development / Build

```
python -m venv .venv
.venv\Scripts\activate      # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest tests -q
# Add Inno Setup 6.4+ (6.x) ISCC.exe to PATH or use --portable-only for ZIP only
python scripts/build.py   # dist/: Setup EXE, Portable ZIP, SHA256SUMS.txt
```

## Privacy

No usage statistics. Only the local Baballonia settings file `LocalSettings.json` (reading `LastOpenedFaceCamera` only), the first 256 bytes of `GET /` on the LAN device, and the local XSOverlay WebSocket are accessed. No video, full settings, or credentials are fetched or stored. Only when Local HTTP compat is explicitly enabled can other apps or permitted local display browser contexts on the same PC read the numeric battery value (`0`–`100` or `null`) from `http://127.0.0.1:42137/ft` and the app icon PNG from `http://127.0.0.1:42137/icon.png`; external site `Origin`s (`https://` or non-local `http://`), invalid `Host`/paths, and device IPs, settings, or firmware versions are never exposed. See [docs/privacy.md](docs/privacy.md#privacy-policy).

## Investigation / Licenses

- Terms/API investigation: [docs/investigation.md](docs/investigation.md) (confirmation date, URLs, quotes, reasoning, unconfirmed points)
- Third-party licenses: [docs/third_party_licenses.md](docs/third_party_licenses.md)
- This app's code: MIT (LICENSE)

## Unmeasured

Connection to a real NareFace device, coexistence with the HMD, long-run load and video impact, EXE runtime on a Python-less PC, and uninstall were not measured. Only isolated synthetic-data tests were run.
