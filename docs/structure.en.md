# Project layout and build

[README](../README.en.md) | [日本語](structure.md)

## Project layout

- `src/ft_battery_link/__main__.py`: application entrypoint (single-instance guard, engine/notifier/GUI/local HTTP wiring)
- `src/ft_battery_link/config.py`: settings save/load (`%APPDATA%\FTBatteryLink`; no secrets)
- `discovery.py`: extracts only the host from Baballonia's `LocalSettings.json` (`LastOpenedFaceCamera`)
- `mdns.py`: MDNS settings-name resolution (appends `.local` exactly once; never double-appends)
- `state.py`: verified last IP remembered locally only (`state.json`; never sent externally)
- `fetch.py`: reads only the first 256 bytes of `GET /` from LAN devices; rejects redirects, loopback, other devices
- `soc.py`: independent extraction/validation of `window.__SOC` / `__VER` / `__MDNS` (single source of truth)
- `version.py`: version parsing and comparison (single source of truth)
- `engine.py`: sampling (30s fetch, 75s expiry) and target selection (manual first, verified-IP fallback)
- `notify.py`: threshold state machine; one-time notice for empty/changed settings name after FW update
- `fw.py`: FW check via source-verified registry (empty registry shows "Cannot verify")
- `data/fw_registry.json`: bundled FW verification registry (source-verified entries only; empty when unverified)
- `xsoverlay.py`: official XSOverlay WebSocket (notifications only; wrist-list addition held)
- `local_http.py`: loopback-only local HTTP server for compat display (optional, default OFF, `127.0.0.1:42137/ft` for integer SOC or `null`, `127.0.0.1:42137/icon.png` for the app icon PNG)
- `gui.py`: JA/EN GUI (system/dark/light themes, custom battery gauge, tabbed layout), optional tray residency, device settings button
- `icons.py`: original icon renderer (generic face+battery multi-size ICO/PNG app icon and dynamic battery tray icon)
- `assets/`: original application icon assets (`app_icon.ico` / `app_icon.png`)
- `i18n.py`: JA/EN string table (public docs contain no local work info)
- `single_instance.py`: single-instance guard and existing-window activation signal (Windows named mutex / named event)
- `auto_start.py`: checks the current EXE and `--minimized` option against HKCU Run and manages registration on save.
- `patch_guard.py`: backup / hash-verified restore / unknown-version stop foundation (patching itself held; applies nothing to the current environment)
- `run.py` / `ft-battery-link.spec` / `scripts/generate_icons.py`: PyInstaller EXE launcher, build spec (disables bytecode emission and loads external `lib/pystray`), and icon generator script

## Development / Build

Use Python 3.12 on Windows x64. The [build script](../scripts/build.py) packages the portable ZIP and passes its contents to [Inno Setup](../scripts/setup.iss).

```
python -m venv .venv
.venv\Scripts\activate      # PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest tests -q
# Add Inno Setup 6.4+ (6.x) ISCC.exe to PATH or use --portable-only for ZIP only
python scripts/build.py   # dist/: Setup EXE, Portable ZIP, SHA256SUMS.txt
```

## Unmeasured

Connection to a real NareFace device, coexistence with the HMD, long-run load and video impact, EXE runtime on a Python-less PC, and uninstall were not measured.
