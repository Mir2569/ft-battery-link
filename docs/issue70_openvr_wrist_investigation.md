# Issue #70 技術調査・最小 PoC 報告書：XSOverlay 非改変での手首電池一覧への FT 残量表示

確認日: 2026-12-18  
対象 Issue: [#70](https://github.com/Mir2569/ft-battery-link/issues/70)（関連: [#25](https://github.com/Mir2569/ft-battery-link/issues/25), [#35](https://github.com/Mir2569/ft-battery-link/issues/35)）  
対象環境: Windows 10/11 x64

---

## 1. 結論・採否判定

| 方式 | 判定 | 要旨 |
| --- | --- | --- |
| **方式 A: SteamVR (OpenVR) 仮想デバイスドライバー** | **採用候補（要実機検証）** | 一次資料上は成立見込みあり。SteamVR 標準のバッテリープロパティとアイコン機構で、ユーザーの XSOverlay テーマを妨げずに手首一覧へ表示できる可能性が高い。ただし **VRChat FBT への影響** と **XSOverlay の非追跡デバイス表示条件・名称表示** は実機確認が必須。 |
| **方式 B: XSOverlay 公式 UI Theme（Theme Script）＋ 既存ローカル HTTP** | **有力な代替候補（要実機検証）** | 調査で判明した公式機能。XSOverlay 本体を改変せず、SteamVR ドライバーも不要で **VRChat FBT への影響がゼロ**。既存ローカル HTTP（`127.0.0.1:42137/ft`, `/icon.png`）をそのまま流用し「FT」名称と独自アイコンを確実に出せる。ただし UI Theme 機能対応版 XSOverlay が前提で、他カスタムテーマと排他。 |
| **方式 C: XSOverlay 公式 WebSocket API による直接追加** | **見送り（不成立）** | `RequestDeviceInformation` / `UpdateDeviceInformation` は読み取り専用であり、電池一覧へ追加する公式コマンドが存在しない。 |
| **方式 D: 独立オーバーレイ / 低残量通知のみ / 本体ローカルパッチ** | **見送り（要件外・規約不可）** | 独立パネル・通知のみは Issue #70 の完了条件を満たさない。本体パッチは Steam Subscriber Agreement (§2.G, §4.B) に抵触するため不可。 |

> [!IMPORTANT]
> 本報告書および PoC 時点では **実機（SteamVR / XSOverlay / VRChat / VIVE Ultimate Tracker）での動作確認は未実施** です（Issue #70 の権限範囲に従い、実機へのドライバー登録・SteamVR 設定変更は行っていません）。そのため **成功扱いにはせず「採用候補（要実機検証）」** と判定します。

---

## 2. 一次資料に基づく技術調査結果（事実と推測・未確認点の区別）

一次資料はすべて GitHub API / HTTP により原文を直接取得して確認しました。

- OpenVR SDK ヘッダ: `ValveSoftware/openvr` `headers/openvr_driver.h`
- OpenVR ドライバー仕様: `ValveSoftware/openvr` `docs/Driver_API_Documentation.md`
- OpenVR 公式サンプル: `ValveSoftware/openvr` `samples/drivers/drivers/simpletrackers/`
- OpenVR SDK ライセンス: `ValveSoftware/openvr` `LICENSE`
- XSOverlay 公式ドキュメント: `https://xsoverlay.vercel.app/` 配下の `Developer/websocket-api/commands/system`, `getting-started/wrist-overlay`, `settings/wrist`, `Developer/themes`, `settings/theme`

### 2.1 OpenVR バッテリー関連プロパティ

- **確認済みの事実（`openvr_driver.h:449-465`, `3529-3548`）**:
  - `Prop_DeviceIsWireless_Bool = 1010`: 無線機器フラグ（`bool`）。
  - `Prop_DeviceIsCharging_Bool = 1011`: 充電中フラグ（`bool`）。NareFace は充電状態を取得できないため `false` 固定。
  - `Prop_DeviceBatteryPercentage_Float = 1012`: 残量（`float`、`0.0f` = 空、`1.0f` = 満充電）。
  - `Prop_DeviceProvidesBatteryStatus_Bool = 1026`: バッテリー残量報告対応フラグ（`bool`）。
  - `CVRPropertyHelpers::EraseProperty(...)`: 未取得・失効・終了時に `Prop_DeviceBatteryPercentage_Float` を消去可能。

### 2.2 デバイスクラスと位置追跡を行わない仮想デバイスの可否

- **確認済みの事実（`openvr_driver.h:315-338, 477, 492, 3018-3082`, `Driver_API_Documentation.md:2551-2555`）**:
  - `ETrackedDeviceClass`: `HMD (1)`, `Controller (2)`, `GenericTracker (3)`, `TrackingReference (4)`, `DisplayRedirect (5)`。
  - `Prop_NeverTracked_Bool = 1038`: 原文コメント `Used for devices that will never have a valid pose by design`。公式ドキュメントでも「実際に追跡されないデバイスでは、ステータスウィンドウのアイコン点滅を避けるために `true` を設定する」と明記されている。
  - `Prop_IgnoreMotionForStandby_Bool = 1053`: スタンバイ判定へ影響させないためのプロパティ。
  - `Prop_ControllerRoleHint_Int32 = TrackedControllerRole_OptOut (3)`: 左右手コントローラー割当からオプトアウトする指定。
  - `DriverPose_t`: `deviceIsConnected`（接続/切断）と `poseIsValid`（姿勢有効/無効）を独立して制御できる。
- **未確認点（実機検証が必要）**:
  - `Prop_NeverTracked_Bool = true` かつ `poseIsValid = false`, `deviceIsConnected = true` のデバイスを XSOverlay が手首電池一覧に表示するか（`poseIsValid = true` の静的姿勢が必要かどうか）。PoC ドライバーでは `default.vrsettings` の `pose_is_valid`（既定 `false`）で両方を切替検証できるようにしている。

### 2.3 XSOverlay 側の表示対象条件・名称「FT」・独自アイコンの表示可否

- **確認済みの事実**:
  - `Developer/websocket-api/commands/system` の `UpdateDeviceInformation` 応答仕様:
    - `classification`: `0 Unknown, 1 HMD, 2 Controller, 3 Tracker, 4 Base Station`（`DisplayRedirect (5)` に相当する分類は記載なし）。
    - `hasBattery: boolean`, `battery: number (0–100)`, `iconUrl: string | null (PNG path on the UI port, 42071 by default)`, `name: string`, `label: string`, `friendlyName: string`, `connection: number (SteamVR EDeviceActivityLevel)`。
  - `getting-started/wrist-overlay` 原文: `Battery levels of your connected controllers, trackers, and headset (when it has a battery).`
  - `Developer/themes` 原文: `Headset, controller and tracker icons come from SteamVR and are drawn with a CSS mask on .device-icon::before.`
  - `Driver_API_Documentation.md:256-300, 486-500`: ドライバーの `resources/driver.vrresources` および `Prop_NamedIconPathDeviceReady_String` 等で 32x32 / 64x64 (`@2x`) の自作 PNG アイコンを指定可能。
- **推測・未確認点（実機検証が必要）**:
  - **推測**: SteamVR の `Prop_NamedIconPathDeviceReady_String` に「FT」モチーフの透過背景・白シルエット 32x32 / 64x64 PNG を指定すれば、XSOverlay が `.device-icon::before` の CSS mask としてそのまま描画し、手首一覧上で「FT」と視覚的に識別できる可能性が高い。
  - **未確認点**:
    1. `label` / `friendlyName` / `name` が OpenVR のどのプロパティ（`Prop_ModelNumber_String` 等）から生成されるか、および手首の通常表示で文字ラベルが出るか（アイコン＋％表示のみか、ホバー時に名称が出るか）。
    2. `TrackedDeviceClass_TrackingReference (4)` に `hasBattery = true` を設定した場合に XSOverlay が表示するか（一次資料の文面からは表示されない可能性が高い）。

### 2.4 VRChat の FBT・キャリブレーション・既存物理トラッカーとの共存

- **確認済みの事実（OpenVR 側の緩和機構）**:
  - `driver.vrdrivermanifest` の `"prefersUpperDeviceIndices": true`（`Driver_API_Documentation.md:234-235`）: 上位のデバイスインデックスに割り当て、アクティブなロール割当の優先度を下げる。
  - `default.vrsettings` の `"loadPriority": -10`: SteamVR 標準（`0`）や実機トラッカードライバーより後にロードされる。
  - `Prop_NeverTracked_Bool = true` + `poseIsValid = false` + `TrackedControllerRole_OptOut (3)`。
- **未確認点（実機検証が必須・最大のリスク要因）**:
  - VRChat の内部 FBT トラッカー列挙ロジックは非公開。`TrackedDeviceClass_GenericTracker` で `poseIsValid = false` のデバイスを VRChat が完全に無視するか、それとも FBT キャリブレーション対象やトラッカー台数カウントに含めてしまうか（あるいは SteamVR の「トラッカー管理」でロールを「無効 (Disabled)」にすれば完全に回避できるか）は **実機（既存の VIVE Ultimate Tracker 共存環境）で必ず検証する必要がある**。

### 2.5 SteamVR 起動時の安定性・導入・更新・完全撤去

- **確認済みの事実（`Driver_API_Documentation.md:204-252, 456-484, 1481-1489, 3650-3674`）**:
  - `driver.vrdrivermanifest`:
    - `name` はルートフォルダ名および `driver_<name>.dll` と一致必須。
    - `"alwaysActivate": true` により他社 HMD 利用時でもドライバーをロード。
    - `"hmd_presence": []` を空配列とし、`VR_IsHmdPresent()` を誤反応させない。
  - 複数ドライバー共存条件（`Driver_API_Documentation.md:1485`）: HMD と別ドライバーから `TrackedDeviceAdded` を成功させるには `steamvr.vrsettings` の `"steamvr": { "activateMultipleDrivers": true }` が必要。
  - セーフモード対策（`Driver_API_Documentation.md:464-468`）: `default.vrsettings` の `"blocked_by_safe_mode": false` を維持する（ドキュメント原文どおり、サードパーティ製ドライバーは `false` にしてクラッシュ時に SteamVR セーフモードで自動ブロックされるようにする）。
  - 再起動時の重複防止（`Driver_API_Documentation.md:1484`）: 同一の `Prop_SerialNumber_String`（固定値 `"FTBATLINK-NAREFACE-01"`）を使用することで、重複登録は OpenVR 側で拒否される。
  - 導入: `vrpathreg.exe adddriver "<driver_dir>"`（`%LOCALAPPDATA%\openvr\openvrpaths.vrpath` に登録）。
  - 無効化: SteamVR 設定 → スタートアップ／シャットダウン → アドオン管理で OFF（または `steamvr.vrsettings` の `driver_ftbatterylink.enable = false`）。
  - 更新: SteamVR 終了後に DLL 差し替え（起動中は `vrserver.exe` が DLL をロックするため）。
  - 完全撤去: SteamVR 終了 → `vrpathreg.exe removedriver "<driver_dir>"` → ドライバーフォルダ削除。

### 2.6 OpenVR SDK のライセンスと配布条件

- **確認済みの事実（`ValveSoftware/openvr/LICENSE` 原文直接取得）**:
  - **BSD 3-Clause License**（`Copyright (c) 2015, Valve Corporation`）。
  - ソース・バイナリ形式ともに改変・再配布可。
  - 必須条件: (1) ソース配布時の著作権表示・条件・免責維持、(2) バイナリ配布時の付属文書（例: `licenses/openvr/LICENSE` および `docs/third_party_licenses.md`）への著作権表示・条件・免責の同梱、(3) 書面許可なく Valve の名称を宣伝・推奨に使わないこと。
  - 本リポジトリの MIT ライセンスおよび現行の第三者ライセンス同梱運用と完全に整合する。

### 2.7 代替案の発見：XSOverlay 公式 UI Themes + Theme Scripts

- **確認済みの事実（`xsoverlay.vercel.app/Developer/themes`, `settings/theme` 原文直接取得）**:
  - XSOverlay には本体ファイルを改変せずに UI をカスタマイズできる公式機能 **UI Themes**（配置先: `%USERPROFILE%\AppData\LocalLow\Xiexe\XSOverlay\Themes\<ThemeName>\`）と **Theme Scripts**（`theme.json` の `"script"` で ES モジュール `export function mount(ctx)` を実行、`Allow Theme Scripts` は既定 ON）が存在する。
  - `ctx.surface === "wrist"` を判定して手首オーバーレイのみに介入し、アンマウント時にクリーンアップ関数で元に戻せる。
- **未確認点（実機検証が必要）**:
  - 現行の安定版 XSOverlay に UI Themes / Theme Scripts が含まれているか（バージョン依存）。
  - テーマスクリプトから `http://127.0.0.1:42137/ft`・`/icon.png` への `fetch()` が CSP / PNA で許可されるか。
  - 他のカスタム UI Theme とは同時に 1 つしか選択できない（排他制約）。

---

## 3. 実現方式の比較と推奨案

| 評価軸 | 方式 A: OpenVR 仮想デバイスドライバー | 方式 B: XSOverlay 公式 UI Theme + ローカル HTTP | 方式 C: XSOverlay WebSocket API |
| --- | --- | --- | --- |
| XSOverlay 本体非改変・Steam 規約適合 | 適合（OpenVR 公式 Driver API） | 適合（XSOverlay 公式 UI Themes） | 適合（ただし機能なし） |
| 手首電池一覧への表示 | 見込み高（要実機確認） | 見込み高（要実機確認） | 不可（読み取り専用） |
| 「FT」名称・独自アイコン | アイコンは CSS mask 経由で見込み高、名称表示は要実機確認 | 名称・アイコンとも確実に制御可能 | 不可 |
| VRChat FBT・既存トラッカー共存 | **要実機検証**（`GenericTracker` の干渉リスクあり） | **影響ゼロ**（OpenVR デバイスを増やさない） | 影響ゼロ |
| 他 XSOverlay UI テーマとの共存 | **共存可能** | 排他（1 テーマのみ選択可） | － |
| SteamVR 設定変更・クラッシュ影響 | `activateMultipleDrivers` 必要・DLL 安定性管理が必要 | **不要・影響ゼロ** | 不要 |
| 導入・更新・完全撤去の容易さ | 中（`vrpathreg`・SteamVR 再起動が必要） | 高（テーマフォルダ配置/削除のみ） | － |
| ビルド・配布コスト | 高（C++ x64 DLL + OpenVR SDK ライセンス同梱） | 低（JS/JSON のみ、既存ローカル HTTP 再利用） | － |

### 推奨案

1. **第一検証対象（本 Issue 主目的）**: **方式 A（OpenVR 仮想デバイスドライバー）** の最小 PoC を実機で段階検証し、VRChat FBT・既存 VIVE Ultimate Tracker に悪影響がないか、および XSOverlay 上で「FT」と識別可能かを判定する。
2. **フォールバック／併用候補**: もし実機検証で方式 A に「VRChat FBT への干渉（手動で毎回トラッカー無効化が必要になる等）」や「XSOverlay が `Prop_NeverTracked_Bool` デバイスを一覧に出さない／FT 識別できない」といった阻害要因が見つかった場合は、**方式 B（XSOverlay 公式 UI Theme + Theme Script ＋ 既存ローカル HTTP）** の実機検証へ切り替えることを推奨する。

---

## 4. 最小 PoC の設計と検証結果

隔離ディレクトリ [`poc/openvr_driver/`](../poc/openvr_driver/) に最小 PoC を配置しました（既存の `src/ft_battery_link/` や配布ビルドには一切変更を加えていません）。

### 4.1 既存残量取得処理の再利用（追加通信ゼロ）

- 既存の `BatteryMonitor.tick()` が返す `BatterySnapshot` をそのまま [`poc/openvr_driver/bridge_poc.py`](../poc/openvr_driver/bridge_poc.py) の `OpenVRBatteryStateBridge.publish_snapshot()` に渡す設計とし、**機器への追加通信は一切発生しません**。
- IPC にはポート競合やファイアウォール干渉がない **アトミック置換ローカル JSON 状態ファイル**（既定 `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json`）を採用しました。
- 状態区別仕様:
  - **0% / 100% / 通常更新**: `status: "ok"`, `soc: 0..100` → ドライバー側で `deviceIsConnected = true`, `Prop_DeviceProvidesBatteryStatus_Bool = true`, `Prop_DeviceBatteryPercentage_Float = soc / 100.0f`（`0.0f` / `1.0f`）。
  - **一時取得失敗（失効前）**: `BatterySnapshot` が保持している前回値と `last_success` 経過時間を使い、実際の最終成功時刻を `updated_at_epoch_ms` に記録（75 秒超過でドライバー側でも自動失効）。
  - **未取得 (`unset`) / 失効 (`expired`) / 接続先切替**: `status: "unset" | "expired"`, `soc: null` → `deviceIsConnected = false`, `Prop_DeviceProvidesBatteryStatus_Bool = false`, `EraseProperty(Prop_DeviceBatteryPercentage_Float)`。
  - **正常終了時**: `mark_stopped()` で `status: "stopped"`, `soc: null` を書き出し即座に非接続化。
  - **異常終了時（強制終了等）**: `updated_at_epoch_ms + ttl_seconds (75s)` 超過でドライバー側が自動的に非接続化。

### 4.2 自動検証結果・未実行検証の報告

- **実行済み・合格**:
  - `tests/test_openvr_poc.py`（12 ケース合格）: 既存 `BatteryMonitor` 再利用時の追加フェッチ 0 回、0%/100%/更新/未取得/一時失敗保持/失効/切替/正常終了/異常終了 TTL 超過/破損 JSON・範囲外値・未来時刻拒否、マニフェスト整合性、32x32 & 64x64 (`@2x`) 自作 PNG 生成。
  - `poc/openvr_driver/bridge_poc.py --demo`: 合成データによる全 6 状態の遷移を確認。
  - 既存テストスイート `pytest tests -q`: 既存機能へのデグレードなし。
  - `python -m py_compile` および `git diff --check`: 異常なし。
  - `openvr_driver.h` 原文との C++ インターフェースシグネチャ机上照合: `IServerTrackedDeviceProvider`, `ITrackedDeviceServerDriver`, `IVRSettings`, `IVRServerDriverHost` 一致確認済み。
- **未実行の検証と理由**:
  - **C++ ドライバー DLL（`driver_ftbatterylink.dll`）のコンパイル・リンク**: 本環境には MSVC 14.44 はあるものの Windows 10/11 SDK（UCRT ヘッダ `crtdbg.h` 等）が未導入であり、既存環境へのインストールは規約上禁止のため未実行（Visual Studio Installer で Windows SDK を追加した開発環境、または GitHub Actions `windows-latest` ランナーでビルド可能）。
  - **実機（SteamVR / XSOverlay / VRChat / VIVE Ultimate Tracker）での動作確認**: ユーザー事前確認前のドライバー登録・SteamVR 設定変更は禁止のため未実行。

---

## 5. 実機検証手順と完全撤去・復旧手順

> [!CAUTION]
> 以下は **ユーザーの許可を得た後に手動で実施する検証手順** です。実施前に `C:\Program Files (x86)\Steam\config\steamvr.vrsettings` と `%LOCALAPPDATA%\openvr\openvrpaths.vrpath` のバックアップを必ず取得してください。

### 5.1 事前準備（ビルドとパッケージ配置）

1. Windows 10/11 SDK が入った環境で `poc/openvr_driver/README.md` の手順に従い `driver_ftbatterylink.dll` (x64) をビルドし、`driver_package\bin\win64\driver_ftbatterylink.dll` に配置する。
2. `python poc/openvr_driver/generate_poc_icons.py` を実行し、`driver_package\resources\icons\` に 6 枚の自作 PNG（32x32 / 64x64 `@2x`）を生成する。
3. `driver_package` フォルダを任意の検証用パス（例: `C:\Temp\ftbatterylink` — **フォルダ名は必ず `ftbatterylink`**）へコピーする。

### 5.2 ドライバー登録と合成データでの段階検証

1. SteamVR を終了した状態でバックアップを取得する。
2. 登録:
   ```powershell
   & "C:\Program Files (x86)\Steam\steamapps\common\SteamVR\bin\win64\vrpathreg.exe" adddriver "C:\Temp\ftbatterylink"
   ```
3. `steamvr.vrsettings` の `"steamvr"` セクションに `"activateMultipleDrivers": true` があるか確認する（なければ検証用に追記）。
4. 合成状態ファイルを生成する（実機 NareFace とは通信しない）:
   ```powershell
   # 例: 85% の合成 JSON を %LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json へ書き出す
   ```
5. SteamVR を起動し、以下の **5 段階を別々に判定** する:

| 段階 | 確認項目 | 合格基準 |
| --- | --- | --- |
| **Stage 1: SteamVR 認識** | SteamVR ステータスウィンドウ・アドオン管理・Web コンソールログ | セーフモードに入らずロードされ、アイコンが点滅しない。`ftbatterylink: Virtual battery device activated.` が出力される。 |
| **Stage 2: XSOverlay 機器一覧** | `RequestDeviceInformation`（または XSOverlay 内部一覧） | 対象デバイスが `hasBattery: true`, `battery: 85` として列挙される。未取得/失効/終了時は一覧から消えるか非接続になる。 |
| **Stage 3: HMD 内表示・更新** | HMD 内の手首電池一覧で目視確認 | (a)「FT」アイコンまたは名称で他デバイスと区別できる、(b) 合成値 100% → 42% → 0% が追従する、(c) 失効・終了時に古い値が残らない。 |
| **Stage 4: VRChat FBT・実トラッカー共存** | 既存の VIVE Ultimate Tracker を接続した状態で VRChat を起動・FBT キャリブレーション実施 | (a) 実トラッカーの台数・ロール（腰・足等）がずれない、(b) FBT キャリブレーション画面に不要な仮想トラッカー球が出ない／干渉しない。干渉する場合は `device_class` 変更や SteamVR トラッカーロール「無効」での挙動を記録する。 |
| **Stage 5: 再起動・重複確認** | SteamVR 再起動・PC 再起動を 2 回実施 | FT デバイスが重複登録されず常に 1 台のみ。FT Battery Link 未起動時でも SteamVR が正常起動する。 |

### 5.3 無効化・完全撤去・復旧手順

- **一時無効化**: SteamVR 設定 → スタートアップ／シャットダウン → アドオン管理で `ftbatterylink` を OFF にして SteamVR を再起動。
- **完全撤去**:
  1. SteamVR と XSOverlay を完全に終了する。
  2. ドライバー登録を解除する:
     ```powershell
     & "C:\Program Files (x86)\Steam\steamapps\common\SteamVR\bin\win64\vrpathreg.exe" removedriver "C:\Temp\ftbatterylink"
     & "C:\Program Files (x86)\Steam\steamapps\common\SteamVR\bin\win64\vrpathreg.exe" show
     ```
  3. `C:\Temp\ftbatterylink` と `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json` を削除する。
  4. 検証用に `steamvr.vrsettings` を変更した場合は、手順 1 のバックアップから復元する。
  5. SteamVR を起動し、既存の HMD・コントローラー・VIVE Ultimate Tracker が元どおり動作することを確認する。

---

## 6. 既存機能への影響評価

- **互換ローカル HTTP（`127.0.0.1:42137`, `/ft`, `/icon.png`）**: 影響なし。状態ブリッジは `BatterySnapshot` を読み取るのみで、ポート・CORS・`HTTP_ACTIVE` 判定に一切関与しない。
- **XSOverlay WebSocket 通知（`ws://localhost:42070`）**: 影響なし。既存の 20/10/5% 無音通知・25% 再有効化・アイコン付与はそのまま維持される。
- **機器アクセス**: 影響なし。既存の LAN 内 `GET /` 先頭 256 バイト（30 秒周期）のみを使用し、追加通信や `/ota` アクセスは一切増えない。
- **既存設定・状態ファイル（`%APPDATA%\FTBatteryLink\settings.json`, `state.json`）**: 影響なし。OpenVR 状態ファイルは `%LOCALAPPDATA%\FTBatteryLink\openvr_battery_state.json` に分離する。

---

## 7. GUI・README の改善案（誤解防止のための日英設定名・説明案）

現行および過去案（ローカル HTTP 提供）では、「ローカル HTTP を ON にするだけで通常の XSOverlay 手首電池一覧に FT が出る」と一般ユーザーが誤解しやすい問題があります。実機検証で手首表示が正式採用されるまでの間、および採用後の切り替えを見据え、以下のように役割を明確化することを提案します。

### 7.1 GUI 設定名・説明文の提案（`i18n.py` 向け）

| キー | 日本語案 | English 案 |
| --- | --- | --- |
| `wrist_hold`（状態表示） | `手首の電池一覧: 未対応（検証中・単体では追加されません）` | `Wrist battery list: not supported yet (under investigation)` |
| `local_http_enable`（チェックボックス） | `ローカルHTTPで残量を公開（外部連携向け・既定OFF）` | `Expose battery via local HTTP (for external tools, default OFF)` |
| `local_http_hint`（設定欄の補足テキスト・新設推奨） | `同一PC上の対応ツール向けに 127.0.0.1:42137 で残量とアイコンを返します。この設定だけでは通常のXSOverlayの手首電池一覧にFTは追加されません。` | `Serves battery and icon on 127.0.0.1:42137 for compatible local tools. Enabling this alone does not add FT to the standard XSOverlay wrist battery list.` |
| `local_http_waiting` | `ローカルHTTP: 待機中（連携先からの読み取りなし）` | `Local HTTP: listening (no reader connected)` |
| `local_http_active` | `ローカルHTTP: 読み取り中（外部ツールから参照あり）` | `Local HTTP: active (read by local tool)` |

### 7.2 README / `docs/features*.md` の改善案

- **日本語（README.md / docs/features.md 向け）**:
  - 冒頭説明: 「NareFace（ナレトラ）の電池残量とファームウェア版を表示し、残量が少なくなると XSOverlay で通知します。通常の XSOverlay の手首電池一覧への追加には現在対応していません（SteamVR 連携による対応を検証中）。」
  - ローカル HTTP 節の見出し: 「ローカル HTTP での残量公開（外部連携向け・任意・既定 OFF）」
  - 明記する注意書き: 「この機能をオンにしても、通常の XSOverlay の手首電池一覧には FT は表示されません。`http://127.0.0.1:42137/ft` および `/icon.png` を読み取る対応ツール（自作ウィジェットや検証用クライアント等）を同一 PC 上で使う場合のみ有効にしてください。」
- **English（README.en.md / docs/features.en.md 向け）**:
  - Lead: "FT Battery Link shows the battery level and firmware version of your NareFace (NareTra) and sends low-battery notifications through XSOverlay. Adding FT to the standard XSOverlay wrist battery list is not supported yet (SteamVR integration is under investigation)."
  - Section heading: "Local HTTP battery endpoint (for external tools, optional, default OFF)"
  - Clarification note: "Turning this on alone does not add FT to the standard XSOverlay wrist battery list. Enable it only if you run a compatible local tool on the same PC that reads `http://127.0.0.1:42137/ft` and `/icon.png`."

---

## 8. 本番実装に向けた残課題

1. **実機検証（最優先）**: 方式 A（OpenVR 仮想ドライバー）で Stage 1〜5 を実機確認し、特に VRChat FBT 干渉の有無と XSOverlay 上での「FT」識別性を判定する。
2. **代替方式 B の評価**: 方式 A に FBT 干渉や表示不可がある場合は、XSOverlay 公式 UI Theme（Theme Script）方式の実機検証を行う。
3. **CI での C++ ビルド体制**: 方式 A を採用する場合、GitHub Actions（`windows-latest`）で `driver_ftbatterylink.dll` をビルドし、OpenVR SDK の `LICENSE`（BSD 3-Clause）を `licenses/openvr/LICENSE` と `docs/third_party_licenses.md` へ同梱する。
4. **インストーラー・アンインストーラー統合**: 方式 A 採用時、Inno Setup（`scripts/setup.iss`）および GUI から安全に `vrpathreg adddriver / removedriver` を呼び出す設計（SteamVR 起動中チェック・`activateMultipleDrivers` の非破壊案内・ポータブル版の撤去手順）。
5. **状態ファイル以外の IPC 検討**: 実機でディスク I/O や遅延が気になる場合、Windows 名前付き共有メモリ（`Local\FTBatteryLinkBatteryV1`）への移行を検討する（スキーマはそのまま維持可能）。
