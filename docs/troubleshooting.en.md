# Troubleshooting

[README](../README.en.md) | [日本語](troubleshooting.md)

## Installation and startup

- If import fails, choose **No** to exit. Check the old JSON files and write permissions at the new location, then restart. If you choose **Yes** and save new data, those files will take priority on retry.
- If setup or uninstall asks you to close the app, choose **Quit** from the system tray (including any portable copy) and click **OK**.
- After moving a portable copy, run it from its new folder, enable auto-start and save. The checkbox reflects the Run entry for this EXE. Check Windows Startup Apps separately.

## Connection and notifications

- Shows "Connection failed" → mistyped target, a host resolving outside the LAN, or device powered off / unreachable. Check the device IP / Baballonia settings (manual target takes priority over auto-discovery)
- Auto-discovery does not work → Baballonia not installed, or `LastOpenedFaceCamera` is empty. Open the Face Camera in Baballonia once, or set `device_host` manually
- Battery shows "-" / data expired → device powered off or network failure. The app never concludes "device gone"; it recovers automatically on successful communication
- "Name resolution: failed" → OS name-resolution support is environment-dependent; a failure does not mean the device is gone. A manual IP target connects directly
- No notifications → notifications are paused while XSOverlay is stopped; they resume automatically when XSOverlay starts
- FW shows "Cannot verify (...)" → no source-verified information exists (no official machine-readable latest-version source confirmed), or the verification entry is stale/unrecognized. This is correct behavior per spec; unverified versions are never treated as latest
- "Local HTTP: port conflict" → another process (such as a legacy HTTP service) is using `127.0.0.1:42137`. Stop that process and click Save settings again (normal battery polling and notifications continue)

## Settings and diagnostics

- To reset settings, quit the app and rename `%APPDATA%\FTBatteryLink\settings.json` to a backup name before restarting. Both editions share this file.
- Before sharing diagnostic text in issues etc., check that it contains no personal IPs, emails, personal paths, or credentials
