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
- Shows "Wrist display: SteamVR driver not registered" → install with the setup option **Register SteamVR virtual battery driver** enabled on a PC with SteamVR installed. If you installed SteamVR afterwards or use the portable edition, run `vrpathreg.exe adddriver "<install or extracted folder>\driver\ftbatterylink"` using SteamVR's `vrpathreg.exe`
- FT does not appear in XSOverlay's wrist battery list → (1) confirm FT Battery Link shows **Connected** with a valid reading (when unset, expired, or closed, FT disconnects so stale values are never shown), (2) confirm **SteamVR virtual battery link** is enabled on the Settings tab, and (3) restart SteamVR and XSOverlay once after driver registration and check SteamVR Settings → Startup / Shutdown → Manage Add-ons to ensure `ftbatterylink` is enabled
- "Local HTTP: port conflict" → another process is using `127.0.0.1:42137`. Stop that process and click Save settings again (normal battery polling, notifications, and SteamVR wrist link continue)

## Settings and diagnostics

- To reset settings, quit the app and rename `%APPDATA%\FTBatteryLink\settings.json` to a backup name before restarting. Both editions share this file.
- Before sharing diagnostic text in issues etc., check that it contains no personal IPs, emails, personal paths, or credentials
