# Troubleshooting

[README](../README.en.md) | [日本語](troubleshooting.md)

## Installation and startup

- If setup or uninstall asks you to close the app, choose **Quit** from the system tray (including any portable copy) and click **OK**.
- After moving a portable copy, run it from its new folder, enable auto-start and save. The checkbox reflects the Run entry for this EXE. Check Windows Startup Apps separately.

## Connection and notifications

- Shows "Connection failed" → mistyped target, a host resolving outside the LAN, or device powered off / unreachable. Check the device IP / Baballonia settings (manual target takes priority over auto-discovery)
- Auto-discovery does not work → Baballonia not installed, or `LastOpenedFaceCamera` is empty. Open the Face Camera in Baballonia once, or set `device_host` manually
- Battery shows "--%" / data expired → device powered off or network failure. The app never concludes "device gone"; it recovers automatically on successful communication
- "Name resolution: failed" → OS name-resolution support is environment-dependent; a failure does not mean the device is gone. A manual IP target connects directly
- No notifications → notifications are paused while XSOverlay is stopped; they resume automatically when XSOverlay starts
- If the firmware version shows `-`, the device version is unavailable. Battery readings can still appear. If a link fails to open, check your default browser.

## FT is missing from the wrist battery list

1. Keep FT Battery Link running. Check that it shows **Connected** and a percentage. If it shows `--%`, check the device connection first.
2. Open **Settings → Options**. Select **Show battery level on the XSOverlay wrist panel** and click **Save settings**. Sharing with other tools can stay off.
3. If you see **SteamVR driver not registered**, install SteamVR first, then run setup with **Register SteamVR virtual battery driver** selected. For a portable copy, follow the [driver registration steps](features.en.md#portable-driver-registration).
4. Restart FT Battery Link, SteamVR and XSOverlay after registration. Check that `ftbatterylink` is enabled in SteamVR under **Settings → Startup / Shutdown → Manage Add-ons**. A registered driver may still be disabled or point to a folder you moved.

## Sharing with other tools cannot start

If the port is in use, check which app is using `127.0.0.1:42137`. Once the port is free, click **Save settings** again. This only affects external tools. Battery monitoring, wrist display and alerts continue.

## Settings and diagnostics

- To reset settings, quit the app and rename `%APPDATA%\FTBatteryLink\settings.json` to a backup name before restarting. Both editions share this file.
- Before sharing diagnostic text in issues etc., check that it contains no personal IPs, emails, personal paths, or credentials
