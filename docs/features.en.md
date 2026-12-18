# Features and settings

[README](../README.en.md) | [日本語](features.md)

## Using the app

- Unless imported from the previous app, settings are created at `%APPDATA%\FTBatteryLink\settings.json` when you first click Save settings on the Settings tab
- If auto-discovery fails, enter a LAN IP or hostname under Manual host on the Settings tab and save. Clear it to resume discovery
- Use the top-right language button to switch between Japanese and English. Enter comma-separated integer thresholds from 0 to 99. The reactivation level automatically adjusts above the highest threshold
- Close to hide to the tray. Use the tray menu to restore or quit. Closing exits if the tray is unavailable. Auto-start registration requires the EXE
- When **Auto-start (optional)** is enabled on the Settings tab, you can also enable **Start minimized to system tray on auto-start** (registers HKCU Run with `--minimized` so sign-in starts hidden in the system tray when tray support is available, falling back to showing the window if the tray is unavailable or fails to initialize)

Run `ft-battery-link.exe --preview` to inspect the GUI with device and XSOverlay connections and settings saves disabled. Close the window to exit preview.

## Features

- Auto-discovery: extracts only the host from the camera URL in `LastOpenedFaceCamera` inside Baballonia's settings file `LocalSettings.json` (standard location `%APPDATA%\ProjectBabble\ApplicationData`). JSON files up to 1 MiB are parsed locally. Full settings and credentials are never stored. Video is never read. Hosts resolving outside the LAN, URLs with credentials, and device paths are rejected
- Manual target: LAN IP or hostname (takes priority over auto-discovery; loopback is rejected as a target)
- MDNS settings name: shows `window.__MDNS` from the device page (missing marker vs empty name are distinguished). Short names (e.g. `nareface`) get `.local` appended exactly once for the standard mDNS form; names already ending in `.local` are not double-appended. Resolution result and IP-match status are shown separately (failure/mismatch is never concluded as "device gone")
- Verified IP: the IP where battery retrieval succeeded is remembered locally only (`%APPDATA%\FTBatteryLink\state.json`), and used as an automatic fallback when discovery returns no target. A settings button opens the device's root page (`/` only; `/ota` is never used)
- Post-FW settings-name notice: when the firmware version changed and the settings name was empty or changed, a recovery notice is sent once
- Battery: reads only the first 256 bytes of the device root page `/`, extracting `window.__SOC` (integer validated 0–100) and `window.__VER` independently; battery still shown when the version marker is missing
  - If the fixed URL is absent from the first 256 bytes, the app also recognizes a complete integer battery assignment (0–100) paired with a valid `window.__MDNS` assignment (including an empty string). No firmware version is required.
  - If the battery digits end at byte 256, the app skips that reading for display and notifications because more digits may follow.
- Continuous sampling: fetch every 30s, display refresh every 15s, data expires after 75s (polling, display updates, and expiry continue regardless of XSOverlay state; only notifications pause while XSOverlay is stopped)
- Threshold notifications: silent notification once per stage at 20/10/5%, re-enabled at 25% or above; paused while XSOverlay is stopped, resumed on restart. `SendNotification` attaches the original app icon (`useBase64Icon`, falling back safely to no icon if loading fails)
- Firmware check: current version, verified latest version, verified date, manual check, optional check every 24h (default OFF). Only source-verified entries are treated as latest; otherwise "Cannot verify"
  - Switching languages immediately updates all three firmware labels, even before the first check. Pending results appear in the newly selected language.
- JA/EN GUI: system-following/dark/light theme switching, large color-coded battery percentage & custom threshold-marked battery gauge, connection/XSOverlay/wrist-display status, last update, Overview/Settings tabs with enlarged active tab header, FW fields, threshold editing, connection/notification tests, settings save, diagnostics, and original face+battery window/tray/EXE icons
- Local HTTP compat (optional, default OFF): when enabled, serves only the already-fetched battery integer (`0`–`100`) or `null` (when unset, expired, or switching targets) on `127.0.0.1:42137` `GET /ft`, and serves the original app icon PNG on `GET /icon.png` (accessing `/icon.png` never triggers device fetches/notifications or alters `HTTP_ACTIVE` state). Never includes IP, settings, firmware version, or credentials. Does not add a wrist entry on its own
- Tray resident, single-instance guard, optional auto-start (default OFF, with an option to start minimized to the system tray)

## Local HTTP compatibility setup & disabling (optional, default OFF)

Intended for environments that already have a compatible display client reading `http://127.0.0.1:42137/ft` and `http://127.0.0.1:42137/icon.png`. By itself, this feature does not add an entry to XSOverlay's wrist battery list and never modifies XSOverlay files or ships/applies unofficial patches.

- **Enable / migrate from a legacy HTTP service**: Stop any legacy HTTP service using `127.0.0.1:42137` first, then turn ON "Local HTTP compat" on the Settings tab and click Save settings
- **If Baballonia uses a non-standard settings path**: Set `baballonia_settings_path` in `settings.json` to the custom `LocalSettings.json` path (default `%APPDATA%\ProjectBabble\ApplicationData\LocalSettings.json`), or enter the target in the Manual host field on the Settings tab
- **Disable**: Turn OFF the checkbox on the Settings tab and click Save settings to stop listening and release port `42137` immediately (also released on exit)
- **Status meanings**:
  - `waiting for reads`: listening, no recent `GET /ft` read yet
  - `recent read (verify HMD display separately)`: indicates a successful `GET /ft` response only, distinct from verifying actual HMD rendering
  - `port conflict`: another process already holds port `42137`; normal battery polling and WebSocket notifications continue unaffected

## Wrist display limitations

FT Battery Link uses XSOverlay notifications. It does not add entries to the wrist battery list or modify XSOverlay. See the [API investigation](investigation.md) for details.
