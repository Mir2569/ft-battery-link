# 第三者ライセンス

[README](../README.md) | [English](#third-party-licenses) | 日本語

本アプリの同梱・再配布物とそれぞれのライセンス。アプリ本体コードは MIT（LICENSE）。

## 実行時依存

| package | version | license | 用途 |
|---|---|---|---|
| websockets | 17.4 | BSD-3-Clause | XSOverlay 公式 WebSocket クライアント |
| pystray | 0.19.5 | LGPLv3 | トレイ常駐（両配布版の `lib/pystray` に未変更のソースを同梱） |
| Pillow | 13.0.0 | MIT-CMU | アプリアイコン・トレイアイコン描画 |
| six | 1.17.0 | MIT | `pystray` の実行時依存（EXE に同梱し、`licenses/six/` にライセンス収録） |
| OpenVR SDK (`ValveSoftware/openvr`) | v2.18.4 | BSD-3-Clause | 同梱 SteamVR 仮想バッテリードライバー（`driver_ftbatterylink.dll`）のビルドに使用（`licenses/openvr/LICENSE` に収録） |

ライセンス表記は固定依存（`requirements.txt` / `requirements-dev.txt`）のインストール済みパッケージメタデータ（`importlib.metadata`、2026-12-18 確認）に基づく:
`websockets==17.4` (`BSD-3-Clause`) / `pystray==0.19.5` (`LGPLv3`) / `pillow==13.0.0` (`MIT-CMU`) / `six==1.17.0` (`MIT`) / `pyinstaller==6.22.3` (`GPLv2-or-later with a special exception`)。
Dependabot / Renovate 等で依存バージョンを更新する際は、`importlib.metadata` と同梱ライセンス文書を再確認する。

> 脆弱性メモ（2026-12-27 確認）: `Pillow 13.0.0` には `CVE-2026-137940`（`GHSA-rr9w-vmjp-9cg9`、`ImageMath` の整数除算・剰余処理によるハードウェア例外、修正版未公開）が報告されている。本アプリは自作アイコン描画にのみ Pillow を使用し `ImageMath` を利用しないため影響経路はなく、さらに多層防御として `ft-battery-link.spec` で `PIL.ImageMath` と `PIL._imagingmath` を配布物から除外している。修正版公開後に更新を検討する。

## ライブラリの交換 / Library replacement

インストール先とZIPの LICENSE はアプリ本体用。licenses/ に上記 Python 4 パッケージ・OpenVR SDK・PyInstaller の配布元の条文を収録する。pystray の GPLv3・LGPLv3 は licenses/pystray/ の COPYING・COPYING.LGPL を参照。アプリを終了し、lib/pystray を互換性のある変更版に交換して再起動できる。変更とそのデバッグのためのリバースエンジニアリングを妨げない。

Both editions include the application LICENSE and upstream texts (the 4 Python packages above, OpenVR SDK, and PyInstaller) in licenses/. See licenses/pystray/COPYING and COPYING.LGPL for GPLv3 and LGPLv3. Exit the app, replace lib/pystray with a compatible modified copy and restart. Modification and reverse engineering for debugging such changes are permitted.

## 標準ライブラリ（Python Software Foundation）

tkinter、http.client、socket、ipaddress、hashlib、json、threading、winreg — PSFライセンス。PyInstaller で Python ランタイムを EXE に組み込む。

## ビルドツール

- Inno Setup 6（Jordan Russell / Martijn Laan）: [Inno Setup License](https://jrsoftware.org/files/is/license.txt)（[6.4.3 の原文](https://github.com/jrsoftware/issrc/blob/is-6_4_3/license.txt)）。コンパイラーはビルド時のみ使用し、セットアップ版にインストール・アンインストール用コードが含まれます。バイナリにある著作権表示とウェブサイトのアドレスを保持します。
  - Inno Setup 6 builds the installer. The setup edition includes the installation and removal code with its copyright notices and website addresses intact. The portable ZIP does not include the Inno Setup runtime.
- PyInstaller（`6.22.3`）: `GPLv2-or-later with a special exception`。ビルドツール本体はビルド時のみ使用するが、生成 EXE には PyInstaller のブートローダーが含まれ、両版の `licenses/pyinstaller/` にライセンス本文を収録する。例外条項により、PyInstaller で作成したアプリ本体（MIT）は GPL の対象外として配布可能（原文は `docs/investigation.md` に引用。確認日 2026-12-18）
- pyinstaller-hooks-contrib / altgraph / pefile / pywin32-ctypes: ビルド時のみ。各パッケージ同梱ライセンスに従う
- pytest / Pygments / pluggy 等: 開発時のみ

## 参照する外部アプリ（同梱しない）

- Baballonia: "Babble Software Distribution License 1.0"（Copyright 2025 PARADIGM REALITY ENHANCEMENT LABS LLC、SPDX NOASSERTION、非商業制限あり）。本アプリはコード・ファイル転用せず、ユーザー自身のPC上の設定ファイル `LocalSettings.json` の読み取りのみ（根拠: docs/investigation.md §3）。
- XSOverlay: Steam購入アプリ。改変・パッチは Steam Subscriber Agreement により Valve の書面同意が必要（根拠: docs/investigation.md §2）。本アプリは公式WebSocket APIのみ使用し、改変しない。
- SteamVR: Valve の VR ランタイム（同梱しない）。ユーザー環境の `vrpathreg.exe` で同梱 OpenVR ドライバー（`ftbatterylink`）の登録・解除のみを行う。
- NARE FACIAL TRACKER（ナレトラ）/ NareMotion: 機器・公式サイト。出典URLのみ引用し、資産転用なし。

## 商標・第三者資産

NareMotion・Baballonia・NareFace・XSOverlay・Valve / SteamVR のロゴやファイルは無許諾転用しない。本リポジトリは自作コード・自作アイコン・テキストのみを含む。

---

# Third-Party Licenses

[README](../README.en.md) | [日本語](#第三者ライセンス) | English

Bundled and redistributed components of this application and their respective licenses. The application's own code is MIT (`LICENSE`).

## Runtime dependencies

| package | version | license | Purpose |
|---|---|---|---|
| websockets | 17.4 | BSD-3-Clause | Official XSOverlay WebSocket client |
| pystray | 0.19.5 | LGPLv3 | System tray residency (unmodified source bundled under `lib/pystray` in both editions) |
| Pillow | 13.0.0 | MIT-CMU | App icon and dynamic tray icon rendering |
| six | 1.17.0 | MIT | Runtime dependency of `pystray` (bundled in the EXE; license text included in `licenses/six/`) |
| OpenVR SDK (`ValveSoftware/openvr`) | v2.18.4 | BSD-3-Clause | Used to build the bundled SteamVR virtual battery driver (`driver_ftbatterylink.dll`; license text included in `licenses/openvr/LICENSE`) |

License metadata is verified against installed packages from pinned requirements (`requirements.txt` / `requirements-dev.txt`, checked via `importlib.metadata` on 2026-12-18):
`websockets==17.4` (`BSD-3-Clause`) / `pystray==0.19.5` (`LGPLv3`) / `pillow==13.0.0` (`MIT-CMU`) / `six==1.17.0` (`MIT`) / `pyinstaller==6.22.3` (`GPLv2-or-later with a special exception`).
When updating dependencies via Dependabot or Renovate, re-verify `importlib.metadata` and the bundled license texts.

> Security note (checked 2026-12-27): `Pillow 13.0.0` is affected by `CVE-2026-137940` (`GHSA-rr9w-vmjp-9cg9`, hardware exception on integer division/modulo in `ImageMath`, no patched release published yet). This app uses Pillow only to render its own icons and never uses `ImageMath`; as defense-in-depth, `ft-battery-link.spec` excludes `PIL.ImageMath` and `PIL._imagingmath` from bundled builds. Upgrade once a patched release is published.

## Library replacement

Both editions include the application `LICENSE` and upstream license texts for the 4 Python runtime packages above, OpenVR SDK, and PyInstaller under `licenses/`. See `licenses/pystray/COPYING` and `COPYING.LGPL` for GPLv3 and LGPLv3. Exit the app, replace `lib/pystray` with a compatible modified copy, and restart. Modification and reverse engineering for debugging such changes are permitted.

## Standard Library (Python Software Foundation)

`tkinter`, `http.client`, `socket`, `ipaddress`, `hashlib`, `json`, `threading`, `winreg` — PSF License. PyInstaller bundles the Python runtime into the executable.

## Build tools

- **Inno Setup 6** (Jordan Russell / Martijn Laan): [Inno Setup License](https://jrsoftware.org/files/is/license.txt) ([6.4.3 text](https://github.com/jrsoftware/issrc/blob/is-6_4_3/license.txt)). The compiler is used only at build time; the setup edition includes the installation and removal code with its copyright notices and website addresses intact. The portable ZIP does not include the Inno Setup runtime.
- **PyInstaller** (`6.22.3`): `GPLv2-or-later with a special exception`. The build tool itself is used only at build time, while the generated EXE contains the PyInstaller bootloader whose license text is included under `licenses/pyinstaller/` in both editions. Under its special exception, the MIT-licensed application bundled with PyInstaller may be distributed without becoming subject to GPL (excerpted in `docs/investigation.md`, checked 2026-12-18).
- `pyinstaller-hooks-contrib` / `altgraph` / `pefile` / `pywin32-ctypes`: build time only, governed by their respective bundled licenses.
- `pytest` / `Pygments` / `pluggy`, etc.: development/testing time only.

## External apps referenced (not bundled)

- **Baballonia**: "Babble Software Distribution License 1.0" (Copyright 2025 PARADIGM REALITY ENHANCEMENT LABS LLC, SPDX `NOASSERTION`, non-commercial restrictions). This app never copies Baballonia code or files and only reads the user's local `LocalSettings.json` file (see `docs/investigation.md` §3).
- **XSOverlay**: Purchased on Steam. Modifying or patching it requires Valve's written permission under the Steam Subscriber Agreement (see `docs/investigation.md` §2). This app uses only the official WebSocket API and never modifies XSOverlay.
- **SteamVR**: Valve's VR runtime (not bundled). Only the user's installed `vrpathreg.exe` is invoked during setup/uninstall to register or unregister the bundled OpenVR driver (`ftbatterylink`).
- **NARE FACIAL TRACKER (NareTra) / NareMotion**: Hardware and official site. Only official source URLs are referenced; no third-party assets are copied.

## Trademarks & third-party assets

Logos and files belonging to NareMotion, Baballonia, NareFace, XSOverlay, or Valve / SteamVR are never copied without permission. This repository contains only original code, original icons, and documentation.
