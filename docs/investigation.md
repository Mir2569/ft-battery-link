# 一次資料調査報告

確認日: 2026-12-17（すべて WebFetch によるページ本文の直接取得。検索要約のみで許可と判断していない）

## 1. XSOverlay 公式 WebSocket API

根拠URL: https://xsoverlay.vercel.app/Developer/websocket-api/overview

- 原文: "XSOverlay runs a WebSocket server that apps can use to send notifications, read device and overlay state, change settings, and drive the overlay."
- 接続: `ws://localhost:42070/?client=<app名>`（ローカルのみ、clientクエリのみ）
- メッセージ構造（messages ページ原文）: "jsonData is a string containing JSON, not a nested object."

### 通知 API（commands/notifications ページ）

SendNotification の jsonData 全フィールド（原文表より）: title, content, timeout, height, opacity, volume, audioPath, icon, useBase64Icon, sourceApp, type。すべて optional。
- 無音通知: audioPath 原文 "Empty is silent." → 空文字で無音（本アプリは使用）
- notificationID は資料に記載なし（IDによる置き換え机制は確認できない）

### 電池一覧へのカスタム追加

- commands/system ページ: `RequestDeviceInformation` の応答 `UpdateDeviceInformation` に電池情報。原文: "An array of tracked devices. Devices without a battery, such as a wired headset, are listed with `hasBattery` set to `false`." フィールド: battery(0–100), hasBattery, charging, timeEstimate ほか。**読み取り専用**。
- commands/settings ページ: 電池表示を有効化/カスタム追加する internalName は記載なし。
- events ページ: DeviceInformation 購読は読み取りのみ。カスタム電池登録イベントなし。
- **判断**: 公式 WebSocket API で手首の既存電池一覧に FT と残量を追加する手段は存在しない。
- 独立パネルや通知だけでは仕様上の達成扱いにしない（DEVELOPMENT.local.md 仕様）。

### 保留判定

ローカルパッチ経路は §2（Steam規約）により許可不明→**手首表示の実装と公開は保留**。他の工程（残量取得・通知・FW確認・GUI）は公式APIで許可確認済みため継続。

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

（調査実行中 — 結果を反映して確定。未確認のまま断定しない）

## 4. PyInstaller 再配布条件

（license.html の原文引用を取得後に確定）

## 取得失敗記録

- https://xsoverlay.vercel.app/Developer/ （索引ページ）: 取得一時失敗（分類器障害）。拡張/プラグ公式資料の有無は未確認。websocket-api 配下の overview/messages/notifications/system/settings/events は取得済み。
- https://store.steampowered.com/subscriber_agreement/ : 成功（原文引用上記）
