# Troubleshooting

[README](../README.en.md) | [日本語](troubleshooting.md)

## Installation and startup

- If setup or uninstall asks you to close the app, choose **Quit** from the system tray (including any portable copy) and click **OK**.
- After moving a portable copy, run it from its new folder, enable auto-start and save. The checkbox reflects the Run entry for this EXE. Check Windows Startup Apps separately.

## Connection and notifications

- If you see “Connection failed”, check that the tracker is on and connected to the same LAN as your PC. A manual host takes priority over automatic detection. Hosts outside the LAN are blocked.
- If automatic detection fails, open Face Camera in Baballonia once. If you do not use Baballonia or detection still fails, enter the tracker’s IP address or hostname in **Settings → Manual host** and click **Save settings**. Clear the field and save to resume automatic detection.
- Battery shows "--%" / data expired → device powered off or network failure. The app never concludes "device gone"; it recovers automatically on successful communication
- "Name resolution: failed" → OS name-resolution support is environment-dependent; a failure does not mean the device is gone. A manual IP target connects directly
- If alerts are missing in VR, check that XSOverlay and SteamVR are running. Alerts pause while XSOverlay is stopped and resume when it starts. Alerts do not require the wrist display driver.
- If the firmware version shows `-`, the device version is unavailable. Battery readings can still appear. If a link fails to open, check your default browser.

## FT is missing from the wrist battery list

Close the SteamVR dashboard to see the [XSOverlay wrist panel](https://xsoverlay.vercel.app/getting-started/wrist-overlay). If you see time remaining, click the battery widget to switch to percentages.

1. Keep FT Battery Link running. Check that it shows **Connected** and a percentage. If it shows `--%`, check the device connection first.
2. Open **Settings → Options**. Select **Show battery level on the XSOverlay wrist panel** and click **Save settings**.
3. If you see **SteamVR driver not registered** in the installer edition, run setup with **Register SteamVR virtual battery driver** selected. For a portable copy, follow the [driver registration steps](features.en.md#portable-driver-registration).
4. Restart FT Battery Link, SteamVR and XSOverlay after registration. Check that `ftbatterylink` is enabled in SteamVR under **Settings → Startup / Shutdown → Manage Add-ons**. A registered driver may still be disabled or point to a folder you moved.

## Settings and diagnostics

- To reset settings, quit the app and rename `%APPDATA%\FTBatteryLink\settings.json` to a backup name before restarting. Both editions share this file.
- Before sharing diagnostic text in issues etc., check that it contains no personal IPs, emails, personal paths, or credentials
