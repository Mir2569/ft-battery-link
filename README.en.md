# FT Battery Link

[日本語](README.md) | English

FT Battery Link shows the battery level and firmware version of your NareFace (NareTra) and sends low battery notifications through XSOverlay. It does not add a battery to the wrist list.

**Windows 10/11 x64 only.** Neither edition requires Python. This independent project is not endorsed or supported by NareMotion, XSOverlay, or Valve.

[Features and settings](docs/features.en.md) · [Project layout and build](docs/structure.en.md) · [Troubleshooting](docs/troubleshooting.en.md)

## Screenshots (Reference)

| Overview (Dark) | Settings (Light) |
| --- | --- |
| ![Overview tab (Dark theme)](docs/images/screenshot-en-dark.png) | ![Settings tab (Light theme)](docs/images/screenshot-en-light-settings.png) |

> Note: Reference screenshots rendered with synthetic sample data (no real device IPs or personal settings).

## Moving from FT Battery Bridge

- **Previous installer edition** — Quit from the tray, then uninstall FT Battery Bridge in Windows Settings → Apps. Choose **No** when asked to delete data. Setup stops while the previous product is registered.
- **Previous portable edition** — Disable auto-start, save and quit from the tray. Extract the new ZIP into a fresh folder.

The first normal launch validates settings and remembered device data and copies them from `%APPDATA%\FTBatteryBridge` to `%APPDATA%\FTBatteryLink`. Original files and existing destination files stay intact. The start-minimized preference carries over. Enable auto-start in the new installer or settings if desired. The two versions cannot run together.

## Installer edition (recommended)

1. Run `FT-Battery-Link-Setup.exe`, choose a language and review the notice and MIT License.
2. Choose a destination (default `%LocalAppData%\Programs\FT Battery Link`) and options. On first install, the Start menu shortcut is on. The desktop shortcut and auto-start are off.
3. Review your selections and click **Install**. On the final screen, choose whether to launch the app (on by default) and click **Finish**.

**Update** — Run the new setup and keep the existing destination to reuse your settings.

**Uninstall** — In Windows Settings → Apps, find **FT Battery Link** and select **Uninstall**. Keep the settings and remembered device address if you still use the portable edition.

> If setup or uninstall detects a running copy, choose **Quit** from its system tray menu, then click **OK** to continue. Closing the window usually leaves the app running.

## Portable edition

- **Start** — Extract all of `FT-Battery-Link-Portable.zip` into a dedicated folder and run `ft-battery-link.exe`. Keep the bundled folders alongside the EXE.
- **Update** — Quit from the tray and replace the entire folder with the new ZIP contents at the same path.
- **Move** — Turn off auto-start, click **Save settings** and quit. Move the whole folder, then enable auto-start again and save if needed.
- **Remove** — Disable auto-start, save, quit and delete the extracted folder. To clear shared data, delete `settings.json` and `state.json` in `%APPDATA%\FTBatteryLink` only if no other copy needs them.

## First run

Both editions share settings. Only one copy can be registered for auto-start. If detection fails, enter the device's LAN IP address or hostname in **Settings → Manual host** and click **Save settings**. Clear the field and save to resume automatic detection.

<details>
<summary>Optional SHA256 verification</summary>

Before running, compare the PowerShell result below with the matching filename in `SHA256SUMS.txt`. Substitute the ZIP name for the portable edition. Stop if they differ.

```powershell
Get-FileHash .\FT-Battery-Link-Setup.exe -Algorithm SHA256
```

</details>

[Privacy](docs/privacy.md#privacy-policy) · [API investigation](docs/investigation.md) · [Third-party licenses](docs/third_party_licenses.md) · [MIT License](LICENSE)
