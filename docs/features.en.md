# Features and settings

[README](../README.en.md) | [日本語](features.md)

## Using the app

- Settings are created at `%APPDATA%\FTBatteryLink\settings.json` when you first click Save settings on the Settings tab
- If auto-discovery fails, enter a LAN IP or hostname under Manual host on the Settings tab and save. Clear it to resume discovery
- Use the top-right language button to switch languages.
- Close to hide to the tray. Use the tray menu to restore or quit. Closing exits if the tray is unavailable. Auto-start registration requires the EXE
- When **Auto-start (optional)** is enabled on the Settings tab, you can also enable **Start minimized to system tray on auto-start** (registers HKCU Run with `--minimized` so sign-in starts hidden in the system tray when tray support is available, falling back to showing the window if the tray is unavailable or fails to initialize)

Run `ft-battery-link.exe --preview` to inspect the GUI with device and XSOverlay connections and settings saves disabled. The two firmware buttons still open external sites in your browser. Close the window to exit preview.

## Wrist display

1. Install SteamVR and leave **Register SteamVR virtual battery driver** selected during setup. For the portable edition, follow the registration steps below.
2. In **Settings → Options**, turn on **Show battery level on the XSOverlay wrist panel** and click **Save settings**. It is on by default.
3. Keep FT Battery Link running and check that it shows a battery percentage. Open the XSOverlay wrist panel and look for **FT**. If SteamVR or XSOverlay was running when you registered the driver, restart both first.

**Overview → Device & Network** and **Settings → Options** show the saved setting and driver registration. Check your headset to confirm the result.

| Status | What to do |
| --- | --- |
| On (driver registered) | Look for FT on your wrist. If it is missing, see [Troubleshooting](troubleshooting.en.md). |
| SteamVR driver not registered | The app could not confirm registration. Register the driver, then restart FT Battery Link. |
| Off | Turn on the wrist display and save. Battery alerts work independently. |
| Preview (registration not checked) | Start the app without `--preview` to check registration. |

### Portable driver registration

Open Command Prompt in SteamVR's `bin\win64` folder. Replace `<extracted folder>` with the full path to the extracted app folder.

- Register once with `vrpathreg.exe adddriver "<extracted folder>\driver\ftbatterylink"`.
- Before moving or deleting the app, run `vrpathreg.exe removedriver "<extracted folder>\driver\ftbatterylink"`. Register the new path after moving.

### How the wrist display works

The app shares its latest reading with the bundled SteamVR driver through `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`. The driver makes no extra requests to NareFace. It disconnects the virtual device when no reading is available, the reading expires (75 seconds by default), sharing with SteamVR is disabled, or the app exits normally.

See the [Issue #70 investigation (Japanese)](issue70_openvr_wrist_investigation.md) and [API investigation (Japanese)](investigation.md) for technical details.

## Battery alerts

In **Settings → Connection & Alerts → Battery levels for alerts (%)**, enter whole numbers from 0 to 99 separated by commas, such as `20, 10, 5`. Click **Save settings**. Each level triggers once. If a reading crosses multiple levels, only the lowest one triggers. Alerts reset at 25% by default. The reset level automatically rises above the highest configured alert level if needed.

## Sharing with other tools (optional)

Enable **Share battery level with other tools on this PC** in **Settings → Options** and save only if a local widget or tool needs it. This is off by default. Wrist display and alerts work with it off.

The local HTTP server listens on `127.0.0.1:42137`. `GET /ft` returns the cached percentage (0–100) or `null` if unavailable, expired, or switching devices. `GET /icon.png` returns the app icon without polling the device, triggering alerts, or changing the read status. Responses exclude IP addresses, settings, firmware versions and credentials. Disable sharing and save, or exit the app, to release the port.

**Waiting for a request** means no recent battery reads. **Recent request received** means the app responded to `GET /ft`. If the port is in use, see [Troubleshooting](troubleshooting.en.md).

## Features

- Auto-discovery: extracts only the host from the camera URL in `LastOpenedFaceCamera` inside Baballonia's settings file `LocalSettings.json` (standard location `%APPDATA%\ProjectBabble\ApplicationData`). JSON files up to 1 MiB are parsed locally. Full settings and credentials are never stored. Video is never read. Hosts resolving outside the LAN, URLs with credentials, and device paths are rejected
- **If Baballonia uses a non-standard settings path**: Set `baballonia_settings_path` in `settings.json` to the custom `LocalSettings.json` path (default `%APPDATA%\ProjectBabble\ApplicationData\LocalSettings.json`), or enter the target in the Manual host field on the Settings tab
- Manual target: LAN IP or hostname (takes priority over auto-discovery; loopback is rejected as a target)
- MDNS settings name: shows `window.__MDNS` from the device page (missing marker vs empty name are distinguished). Short names (e.g. `nareface`) get `.local` appended exactly once for the standard mDNS form; names already ending in `.local` are not double-appended. Resolution result and IP-match status are shown separately (failure/mismatch is never concluded as "device gone")
- Verified IP: the IP where battery retrieval succeeded is remembered locally only (`%APPDATA%\FTBatteryLink\state.json`), and used as an automatic fallback when discovery returns no target. **Open device settings page** opens the device's root page (`/` only; `/ota` is never used)
- Post-FW settings-name notice: when the firmware version changed and the settings name was empty or changed, a recovery notice is sent once
- Battery: reads only the first 256 bytes of the device root page `/`, extracting `window.__SOC` (integer validated 0–100) and `window.__VER` independently; battery still shown when the version marker is missing
  - If the fixed URL is absent from the first 256 bytes, the app also recognizes a complete integer battery assignment (0–100) paired with a valid `window.__MDNS` assignment (including an empty string). No firmware version is required.
  - If the battery digits end at byte 256, the app skips that reading for display and notifications because more digits may follow.
- Continuous sampling: fetch every 30s, display refresh every 15s, data expires after 75s (polling, display updates, and expiry continue regardless of XSOverlay state; only notifications pause while XSOverlay is stopped)
- Battery alerts are silent. Alerts pause while XSOverlay is stopped and resume when it restarts. `SendNotification` attaches the original app icon (`useBase64Icon`, falling back safely to no icon if loading fails)
- Firmware shows the version reported by the device. Select **Open official Discord** for the latest release or **Open update guide** for instructions. The app does not check for updates or install firmware.
- JA/EN GUI: system-following/dark/light theme switching, large color-coded battery percentage & custom threshold-marked battery gauge, connection/XSOverlay/wrist-display status, last update, Overview/Settings tabs with enlarged active tab header, FW fields, threshold editing, connection/notification tests, settings save, diagnostics, and original face+battery window/tray/EXE icons
- Tray resident, single-instance guard, optional auto-start (default OFF, with an option to start minimized to the system tray)
