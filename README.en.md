# FT Battery Link

[日本語](README.md) | English

Check the battery level and firmware version of your NareFace (NareTra) with FT Battery Link.

- **Wrist display** — Look for **FT** in the battery list on your XSOverlay wrist panel.
- **Low battery alerts** — Choose when XSOverlay alerts you. The defaults are 20%, 10% and 5%.
- **Firmware** — Check the installed version and open the update guide.

**To show FT on your wrist**, leave SteamVR driver registration enabled during setup. For the portable edition, [register the driver once](docs/features.en.md#wrist-display). In **Settings → Options**, select **Show battery level on the XSOverlay wrist panel** (on by default) and click **Save settings** if you changed it.

When you switch devices or automatic detection selects a different host, the app stops reporting a percentage to SteamVR until it obtains a new reading.

**Windows 10/11 x64 only.** Neither edition requires Python. This independent project is not endorsed or supported by NareMotion, XSOverlay, or Valve.

[Features and settings](docs/features.en.md) · [Project layout and build](docs/structure.en.md) · [Troubleshooting](docs/troubleshooting.en.md) · [Official NareFace online manual](https://angry-omelet-2c9.notion.site/3d60cdbfcda6801f9644c2cf1063e44e)

## Screenshots (Reference)

| Overview (Dark) | Settings (Light) |
| --- | --- |
| ![Overview tab (Dark theme)](docs/images/screenshot-en-dark.png) | ![Settings tab (Light theme)](docs/images/screenshot-en-light-settings.png) |

> Note: Reference screenshots rendered with synthetic sample data (no real device IPs or personal settings).

## Setup

Download either the **Installer edition (recommended)** or the **Portable edition** from [Releases](https://github.com/Mir2569/ft-battery-link/releases) to install and run the app.

### Installer edition (recommended)

1. Run `FT-Battery-Link-Setup.exe`, choose a language and review the notice and MIT License.
2. Choose a destination (default `%LocalAppData%\Programs\FT Battery Link`) and options. On first install, the Start menu shortcut and SteamVR virtual battery driver registration are on. The desktop shortcut and auto-start are off.
3. Review your selections and click **Install**. On the final screen, choose whether to launch the app (on by default) and click **Finish**. If SteamVR or XSOverlay was already running during installation, restart both once so the wrist battery list picks up the driver.

**Uninstall** — In Windows Settings → Apps, find **FT Battery Link** and select **Uninstall**. The bundled SteamVR virtual battery driver registration and local state file are also removed automatically. Keep the settings and remembered device address if you still use the portable edition.

Setup checks the OpenVR configuration to locate SteamVR, including installations on other drives. If driver registration or removal fails, open Command Prompt in SteamVR’s `bin\win64` folder and run the command shown in the warning.

> If setup or uninstall detects a running copy, choose **Quit** from its system tray menu, then click **OK** to continue. Closing the window usually leaves the app running.

### Portable edition

- **Start** — Extract all of `FT-Battery-Link-Portable.zip` into a dedicated folder and run `ft-battery-link.exe`. Keep the bundled folders alongside the EXE.
- **Wrist display (optional)** — To show FT in XSOverlay's wrist battery list with the portable edition, register the bundled driver once using SteamVR's `vrpathreg.exe`: `vrpathreg.exe adddriver "<extracted folder>\driver\ftbatterylink"`, then restart SteamVR and XSOverlay.
- **Move** — Turn off auto-start, click **Save settings** and quit. If you registered the SteamVR driver, run `vrpathreg.exe removedriver "<old folder>\driver\ftbatterylink"` before moving the folder, then re-register it and enable auto-start again at the new path if needed.
- **Remove** — Disable auto-start, save, and quit. If you registered the SteamVR driver, run `vrpathreg.exe removedriver "<extracted folder>\driver\ftbatterylink"` before deleting the folder. To clear shared data, delete `settings.json` and `state.json` in `%APPDATA%\FTBatteryLink` and `openvr_battery_state.json` in `%LOCALAPPDATA%\FTBatteryLink` only if no other copy needs them.

### First run & initial setup

Both editions share settings. Only one copy can be registered for auto-start. Launching the app again while it is hidden in the tray restores the existing window to the foreground.

By default, the app discovers the device target from Baballonia's settings. If detection fails, enter the device's LAN IP address or hostname in **Settings → Manual host** and click **Save settings**. Clear the field and save to resume automatic detection.

<details>
<summary>Optional SHA-256 verification</summary>

Run this command in PowerShell in the download folder. Compare the Hash column with the SHA-256 value copied from the same file under **Assets** on GitHub Releases. For the portable edition, use `FT-Battery-Link-Portable.zip`. Do not run the file if the values differ.

```powershell
Get-FileHash .\FT-Battery-Link-Setup.exe -Algorithm SHA256
```

</details>

[Changelog](CHANGELOG.md) · [Privacy](docs/privacy.md#privacy-policy) · [API investigation (Japanese)](docs/investigation.md) · [Third-party licenses](docs/third_party_licenses.md#third-party-licenses) · [MIT License](LICENSE)
