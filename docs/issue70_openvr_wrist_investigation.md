# Issue #70 技術調査・設計報告書：XSOverlay 非改変での手首電池一覧への FT 残量表示

確認日: 2026-12-18<br>
対象 Issue: [#70](https://github.com/Mir2569/ft-battery-link/issues/70)（関連: [#25](https://github.com/Mir2569/ft-battery-link/issues/25), [#35](https://github.com/Mir2569/ft-battery-link/issues/35)）<br>
対象環境: Windows 10/11 x64

---

## 1. 結論・採否判定

| 方式 | 判定 | 要旨 |
| --- | --- | --- |
| **方式 A: SteamVR (OpenVR) 仮想バッテリードライバー** | **採用（本体・配布ビルド統合）** | OpenVR 公式 Driver API（BSD 3-Clause）の標準バッテリープロパティと独自ステータスアイコンを用い、XSOverlay 本体を一切改変せず他の UI テーマとも競合しない形で手首の電池一覧へ FT の残量と「FT」アイコンを提供する。 |
| **方式 B: XSOverlay 公式 UI Theme（Theme Script）＋ 既存ローカル HTTP** | **代替案（不採用）** | XSOverlay 公式の UI Themes 機能を使うため本体非改変だが、同時に 1 つのカスタムテーマしか選択できない排他制約があり、一般ユーザーの既存テーマ設定と競合するため標準方式としては見送り。 |
| **方式 C: XSOverlay 公式 WebSocket API による直接追加** | **不成立** | `RequestDeviceInformation` / `UpdateDeviceInformation` は読み取り専用であり、手首の電池一覧へカスタム機器を追加する公式コマンドが存在しない。 |
| **方式 D: 独立オーバーレイ / 低残量通知のみ / 本体ローカルパッチ** | **要件外・規約不可** | 独立パネル・通知のみは既存手首一覧への表示要件を満たさない。本体パッチは Steam Subscriber Agreement (§2.G, §4.B) に抵触するため不可。 |

---

## 2. 一次資料に基づく技術調査結果

一次資料はすべて公式リポジトリおよび公式開発者ドキュメントの原文から確認しました。

- OpenVR SDK ヘッダ: `ValveSoftware/openvr` (`v2.18.4`) `headers/openvr_driver.h`
- OpenVR ドライバー仕様: `ValveSoftware/openvr` `docs/Driver_API_Documentation.md`
- OpenVR 公式サンプル: `ValveSoftware/openvr` `samples/drivers/drivers/simpletrackers/`
- OpenVR SDK ライセンス: `ValveSoftware/openvr` `LICENSE`
- XSOverlay 公式ドキュメント: `https://xsoverlay.vercel.app/` 配下の `Developer/websocket-api/commands/system`, `getting-started/wrist-overlay`, `settings/wrist`, `Developer/themes`, `settings/theme`

### 2.1 OpenVR バッテリー関連プロパティ

`openvr_driver.h` における定義:

- `Prop_DeviceIsWireless_Bool = 1010`: 無線機器フラグ（`bool`）。
- `Prop_DeviceIsCharging_Bool = 1011`: 充電中フラグ（`bool`）。機器側から充電状態は取得しないため `false` 固定。
- `Prop_DeviceBatteryPercentage_Float = 1012`: 残量（`float`、`0.0f` = 0%、`1.0f` = 100%）。
- `Prop_DeviceProvidesBatteryStatus_Bool = 1026`: バッテリー残量報告対応フラグ（`bool`）。
- `CVRPropertyHelpers::EraseProperty(...)`: 未取得・失効・終了時に `Prop_DeviceBatteryPercentage_Float` を消去可能。

### 2.2 XSOverlay の手首電池一覧における表示条件・独自アイコン

- `Developer/websocket-api/commands/system` の `UpdateDeviceInformation` 仕様:
  - `classification`: `0 Unknown, 1 HMD, 2 Controller, 3 Tracker, 4 Base Station`。
  - `hasBattery: boolean`, `battery: number (0–100)`, `iconUrl: string | null`, `connection: number (SteamVR EDeviceActivityLevel)`。
- `getting-started/wrist-overlay` 原文: `Battery levels of your connected controllers, trackers, and headset (when it has a battery).`
- `Developer/themes` 原文: `Headset, controller and tracker icons come from SteamVR and are drawn with a CSS mask on .device-icon::before.`
- `Driver_API_Documentation.md`: ドライバーの `resources/driver.vrresources` および `Prop_NamedIconPathDeviceReady_String` 等で 32x32 / 64x64 (`@2x`) の PNG アイコンを指定でき、XSOverlay は SteamVR から取得したアイコンを `.device-icon::before` の CSS mask として描画する。
- 列挙および絞り込み条件の整理:
  - 手首 UI の描画対象は `classification` が `1 (HMD)`, `2 (Controller)`, `3 (Tracker)` かつ `hasBattery: true` の接続中デバイス（`TrackingReference (4)` は手首一覧の描画対象外）。
  - `driver.vrdrivermanifest` で `prefersUpperDeviceIndices: true`（デバイス ID 16 以降への割当）や `Prop_NeverTracked_Bool = true` を設定すると XSOverlay の手首対象から外れるため、通常範囲（`id < 16`）かつ `Prop_NeverTracked_Bool` 未設定で登録する必要がある。

### 2.3 VR 空間への不要な 3D 描画防止・VRChat FBT および既存機器との共存設計

位置追跡を持たないバッテリー表示専用の仮想デバイスを VRChat や物理コントローラー・物理トラッカーと安全に共存させるため、以下の設計を採用しました。

1. **`TrackedDeviceClass_Controller (2)` ＋ 手割当オプトアウト**:
   - `TrackedDeviceClass_GenericTracker (3)` として登録した場合、FBT キャリブレーション時に SteamVR の `TrackerRole_Disabled` を参照せず全 `GenericTracker` を走査するアプリケーション（VRChat 等）でキャリブレーション対象に含まれるリスクがある。
   - そのためデバイスクラスを `TrackedDeviceClass_Controller` とし、`Prop_ControllerRoleHint_Int32 = TrackedControllerRole_OptOut (3)` および `Prop_ControllerHandSelectionPriority_Int32 = -10000` を設定する。OpenVR 仕様上 `OptOut` ロールは左右の手コントローラー自動割当から除外されるため、既存の左右コントローラーを奪わず、かつ FBT トラッカーとしても検出されない。
2. **面積ゼロの不可視レンダーモデル同梱**:
   - `Prop_RenderModelName_String` に指定したモデルが存在しない場合、SteamVR は標準の 3D メッシュ（`generic_tracker.obj` / 標準コントローラーモデル）へフォールバック描画する。
   - これを防ぐため、`generate_poc_icons.py` で有効な面積ゼロの `.obj` / `.mtl` / 完全透明 `.tga`（`{ftbatterylink}/rendermodels/ftbatterylink_ft`）をパッケージ内へ生成・同梱する。
3. **プレイエリア外への座標退避**:
   - `poseIsValid = false` のままでは `vrserver` 内部の変換行列が原点 `(0, 0, 0)`（プレイエリア床中央）に留まるため、`poseIsValid = true` としたうえで座標をプレイエリア外の地下遠方（`y = -1000.0m`）に固定し、`Prop_IgnoreMotionForStandby_Bool = true` でスタンバイ判定への影響も抑止する。
4. **手首一覧での表示順制御（左右コントローラーの分断防止）**:
   - XSOverlay の手首一覧は `(classification, アクティブ LeftHand 優先, device id 昇順)` で並ぶため、左右の物理コントローラーより先に仮想コントローラーが登録されると `[HMD] → [左] → [FT] → [右]` のように左右コントローラーの間に入ることがある。
   - `default.vrsettings` の `loadPriority: -100` に加え、起動後の初回デバイス追加に短い待機（既定 `register_delay_ms: 3000`、ただし `id < 16` を維持するため既存接続台数が上限に近づいた場合は即時登録）を設けることで、`[HMD] → [左コントローラー] → [右コントローラー] → [FT] → [トラッカー群]` の順で並ぶように制御する。

### 2.4 SteamVR 起動時の安定性・導入・完全撤去

- `driver.vrdrivermanifest`:
  - `name: "ftbatterylink"`（フォルダ名および `driver_ftbatterylink.dll` と一致）。
  - `"alwaysActivate": true` により HMD ドライバーの種類に依存せず有効化。
  - `"hmd_presence": []` により HMD 存在判定へ影響させない。
- セーフモード整合: `default.vrsettings` の `"blocked_by_safe_mode": false` を維持し、SteamVR セーフモード時は標準規約どおり一時無効化可能とする。
- 重複防止: 固定シリアル番号 `"FTBATLINK-NAREFACE-01"` により重複登録を防止する。
- 導入・撤去:
  - インストーラー版（`scripts/setup.iss`）: セットアップのオプション（既定 ON）で `vrpathreg.exe adddriver "{app}\driver\ftbatterylink"` を実行し、アンインストール時（`usUninstall`）に `vrpathreg.exe removedriver` と `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json` の削除を自動実行する。
  - ポータブル版: `vrpathreg.exe adddriver / removedriver` で手動登録・解除でき、フォルダ削除のみでクリーンに撤去できる。

### 2.5 OpenVR SDK のライセンスと配布条件

- **BSD 3-Clause License**（`Copyright (c) 2015, Valve Corporation`、`ValveSoftware/openvr` `v2.18.4`）。
- バイナリ配布時は `licenses/openvr/LICENSE` および `docs/third_party_licenses.md` に著作権表示・条文・免責条項を収録し、Valve の名称を推奨・宣伝表現に使用しない（本リポジトリの MIT ライセンスおよび第三者ライセンス運用と整合）。

---

## 3. アプリ統合アーキテクチャ（追加通信ゼロ）

- **状態ブリッジ（[`src/ft_battery_link/openvr_bridge.py`](../src/ft_battery_link/openvr_bridge.py)）**:
  - 既存の `BatteryMonitor`（30 秒周期・`GET /` 先頭 256 バイトのみ）が生成した `BatterySnapshot` をそのままアトミック置換ローカル JSON ファイル（`%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`）へ書き出す。**機器への追加通信や `/ota` アクセスは一切発生しない**。
  - JSON には `schema_version`、`status`、`soc`（`0`〜`100` または `null`）、`updated_at_epoch_ms`、`ttl_seconds`（既定 75 秒）のみを含め、IP アドレス・ホスト名・設定・FW 版・認証情報は書き出さない。
- **状態遷移の厳密な区別**:
  - `0%` / `100%` / 通常更新: `status: "ok"`, `soc: 0..100` → ドライバー側で `deviceIsConnected = true`, `Prop_DeviceProvidesBatteryStatus_Bool = true`, `Prop_DeviceBatteryPercentage_Float = soc / 100.0f`（`0.0f`〜`1.0f`）。
  - 一時通信失敗（失効前）: 前回成功時刻からの経過時間を反映した `updated_at_epoch_ms` で前回残量を保持し、75 秒を超過した時点でドライバー側でも自動失効。
  - 未取得 (`unset`) / 失効 (`expired`) / 設定 OFF / アプリ正常終了 (`stopped`): `soc: null` → ドライバー側で `deviceIsConnected = false`, `Prop_DeviceProvidesBatteryStatus_Bool = false`, `EraseProperty(Prop_DeviceBatteryPercentage_Float)` とし、古い残量が手首に残らないようにする。
  - アプリ異常終了時: `updated_at_epoch_ms + ttl_seconds` 超過により、ドライバー側が自動的に非接続状態へ遷移する。

---

## 4. 既存機能への影響

- **XSOverlay WebSocket 通知（`ws://localhost:42070`）**: 影響なし。既存の 20/10/5% 無音通知・25% 再有効化・オリジナルアイコン付与をそのまま維持。
- **ローカル HTTP（`127.0.0.1:42137`, `/ft`, `/icon.png`）**: 影響なし。外部ツール連携用（任意・既定 OFF）として独立維持し、GUI と文書で「単体では通常の XSOverlay 手首電池一覧に FT を追加しない」ことを明記。
- **機器アクセス・設定保存**: 影響なし。`%APPDATA%\FTBatteryLink\settings.json` に `openvr_driver_enabled`（`bool`、既定 `True`）を追加し、既存の全設定と互換性を保つ。
