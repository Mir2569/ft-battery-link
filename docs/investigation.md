# 一次資料調査報告

確認日: 2026-12-17（すべて WebFetch によるページ本文の直接取得。検索要約のみで許可と判断していない）

## 機器ページの識別条件 / Device page detection

従来のURLがない場合、残量と設定名の両方で代入の区切りを確認する。値の直後にはセミコロンまたは `</script>` が必要。空の設定名は許容し、名前解決は識別条件に含めない。これは形式の判定であり機器認証ではない。

Without the legacy URL, both battery and mDNS assignments must end with a semicolon or `</script>`. The name may be empty. Detection does not require DNS resolution or authenticate the device.

## 1. XSOverlay 公式 WebSocket API

根拠URL: https://xsoverlay.vercel.app/Developer/websocket-api/overview

- 原文: "XSOverlay runs a WebSocket server that apps can use to send notifications, read device and overlay state, change settings, and drive the overlay."
- 接続: `ws://localhost:42070/?client=<app名>`（ローカルのみ、clientクエリのみ）
- メッセージ構造（messages ページ原文）: "jsonData is a string containing JSON, not a nested object."

### 通知 API（commands/notifications ページ）

SendNotification の jsonData 全フィールド（原文表より）: title, content, timeout, height, opacity, volume, audioPath, icon, useBase64Icon, sourceApp, type。すべて optional。
- 無音通知: audioPath 原文 "Empty is silent." → 空文字で無音（本アプリは使用）
- notificationID は資料に記載なし（IDによる置き換えの仕組みは確認できない）

### 電池一覧へのカスタム追加

- commands/system ページ: `RequestDeviceInformation` の応答 `UpdateDeviceInformation` に電池情報。原文: "An array of tracked devices. Devices without a battery, such as a wired headset, are listed with `hasBattery` set to `false`." フィールド: battery(0–100), hasBattery, charging, timeEstimate ほか。**読み取り専用**。
- commands/settings ページ: 電池表示を有効化/カスタム追加する internalName は記載なし。
- events ページ: DeviceInformation 購読は読み取りのみ。カスタム電池登録イベントなし。
- **判断**: 公式 WebSocket API で手首の既存電池一覧に FT と残量を追加する手段は存在しない。
- 独立パネルや通知だけでは仕様上の達成扱いにしない。

### 保留判定（XSOverlay WebSocket API / 本体パッチ経路）

ローカルパッチ経路は §2（Steam規約）により許可不明→**XSOverlay 本体の改変・パッチ配布は不採用（保留維持）**。残量と現在のFW版は機器から読み取り、通知にはXSOverlayの公式APIを使用する。最新版の入手先は公式Discordを案内する。

> **追補（Issue #70）**: XSOverlay 本体を一切改変せず、SteamVR（OpenVR）公式の `IServerTrackedDeviceProvider` / `ITrackedDeviceServerDriver`（BSD 3-Clause License）を用いた同梱仮想バッテリードライバー（`ftbatterylink`）経由で手首の電池一覧へ残量を提供する方式を別途調査・採用した（詳細: [Issue #70 技術調査](issue70_openvr_wrist_investigation.md)）。

### 問い合わせ文（作成のみ・未送信）

日本語:
> XSOverlay 開発者様。非公式アプリで、手首の電池一覧（既存の SteamVR 追跡機器の電池表示）に、LAN内の別機器（NareFace Face Camera）の電池残量を項目として追加することは可能ですか？ 開発者資料では RequestDeviceInformation は読み取り専用と読めます。追加可能であれば、正しいコマンド・フィールド、既存機器との共存方法、必要であれば許可条件をご教示ください。

English:
> XSOverlay developers: is it possible for an unofficial app to add a battery entry for a separate LAN device (NareFace Face Camera) to the existing wrist battery list (currently SteamVR tracked devices)? The developer docs appear to make RequestDeviceInformation read-only. If adding entries is possible, please share the correct command/fields, how custom entries coexist with existing devices, and any required permission conditions.

## 2. Steam Subscriber Agreement

根拠URL: https://store.steampowered.com/subscriber_agreement/

- §2.G（原文）: "reverse engineer, derive source code from, modify, disassemble, decompile" … "copy, photocopy, reproduce, publish, distribute, translate" … "create derivative works based on, or remove any proprietary notices or labels" … "without the prior consent, in writing, of Valve"
- §4.B（原文）: "tamper with the execution of Steam or Content and Services unless otherwise authorized by Valve" … "mods, hacks, or any other unauthorized third-party software"
- **判断**: XSOverlay（Steam購入アプリ）のファイル改変・パッチ配布は Valve の書面同意なしにはできない。ローカルパッチ経路は保留。書面同意なしで適用・配布することは明確に制限されている。
- 未確認点: Valveへの同意申請手順・XSOverlay個別の許可の有無は調査未実施（申請は行わない）。

## 3. NareMotion / Baballonia / NareFace

### NareMotion 公式サイト

根拠URL: https://www.naremotion.com/ （2026-12-17 WebFetch）

- 掲載製品名: "NARE FACIAL TRACKER" / "NARE TRACKER LR"。サイト内に "NareFace"・"Baballonia" の語は確認できなかった。
- 原文: "Firmware updates and news are announced on Discord first."
- 公式Discord招待: https://discord.gg/yKf9C8JRHh
- FW更新手順動画: https://www.youtube.com/watch?v=OuNxaEXJcgg
- 商標・利用条件・著作権の明示文はページ内で確認できなかった。
- **最新版FWを機械可読で公開する公式API・公開ページは確認できない**（Discord先行告知のみ）。
- **判断**: [公式更新ガイド](https://angry-omelet-2c9.notion.site/3fb0cdbfcda680a7bbe3ecabc8a1f2ea) が配布先として案内する[公式Discord](https://discord.gg/yKf9C8JRHh)とガイドへのリンクを表示する。記載例の版番号から最新版を推定しない。

### Baballonia（Project-Babble/Baballonia）

根拠URL: https://github.com/Project-Babble/Baballonia （gh api / WebFetch、2026-12-17）

- ライセンス: リポジトリ `LICENSE` の原文は "Babble Software Distribution License 1.0, Version 1.0, January 2025"、"Copyright 2025 PARADIGM REALITY ENHANCEMENT LABS LLC"。GitHub の license 検出は SPDX "NOASSERTION"（ custom ライセンス）。
- 原文（§10(a)(5)）: "You may not re-license or dual-license the Work or Derivative Works to allow commercial use. Any attempt to do so is null and void." — 非商業制限のあるカスタムライセンス。
- 本リポジトリは Baballonia のコード・ファイルの同梱や転用を一切行わない。
- 検出経路の一次資料: リポジトリ内の `src/Baballonia/LocalSettings.json`（https://raw.githubusercontent.com/Project-Babble/Baballonia/main/src/Baballonia/LocalSettings.json）に `LastOpenedFaceCamera`（文字列。リポジトリ同梱サンプル値は空文字）が存在。OSCAddress "127.0.0.1"、OSCInPort 8889、OSCOutPort 8888、FaceCamera{Camera:2}。認証情報類のキーはなし。
- Baballonia に HTTP `/face` エンドポイントの documentation は確認できなかった。
- **判断**: 設定ファイル `LocalSettings.json` の `LastOpenedFaceCamera`（カメラURL "http://<host>/face" 形式）からホストのみ抽出する方式が一次資料裏付けのある主経路。2026-12-17 に実装済み（`discovery.py`）。一次資料未確認の HTTP `/face` JSON 要求は廃止した。LAN外解決されるホスト・認証情報入りURL・Windowsデバイスパスは検出結果として拒否する。

### NareMotion への問い合わせ文（作成のみ・未送信）

日本語:
> NareMotion 担当様。非公式の電池表示アプリを開発しています。(1) NareFace（Face Camera）の firmware の最新バージョンを公式に確認できる方法（公開ページ・API）は存在しますか。(2) 機器の HTTP 端点（電池・版情報の読み取り可能URL形式）の公式documentationはありますか。(3) 非公式アプリによる LAN 内読み取りについて許諾条件があればご教示ください。

English:
> NareMotion team: we are developing an unofficial battery-display app. (1) Is there an official public page or API to verify the latest firmware version for NareFace (Face Camera)? (2) Is there official documentation for the device's HTTP endpoints (readable battery/version URLs)? (3) Any permission conditions for unofficial apps reading over LAN?

## 4. PyInstaller 再配布条件

根拠URL: https://pyinstaller.org/en/stable/license.html （2026-12-17 WebFetch）

- 原文: "PyInstaller is distributed under a dual-licensing scheme using both the GPL 2.0 License"
- 原文: "You may use PyInstaller to bundle commercial applications out of your source code."
- 原文: "The executable bundles generated by PyInstaller from your source code can be shipped with whatever license you want"
- **判断**: 生成 EXE は自作コード（MIT）で配布可能。PyInstaller のビルドツール本体は開発・ビルド時のみ使用するが、生成 EXE には PyInstaller のブートローダー（GPL 例外条項付き）が含まれるため、両配布版の `licenses/pyinstaller/` にライセンス本文を収録する。

## 取得失敗記録

- https://xsoverlay.vercel.app/Developer/ （索引ページ）: 取得一時失敗（分類器障害）。拡張/プラグ公式資料の有無は未確認。websocket-api 配下の overview/messages/notifications/system/settings/events は取得済み。
- https://store.steampowered.com/subscriber_agreement/ : 成功（原文引用上記）
