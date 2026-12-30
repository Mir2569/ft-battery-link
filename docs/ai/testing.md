# 隔離と回帰検証

ルートの仮想環境で [CI](../../.github/workflows/ci.yml) と同じ依存関係を使う。以下は PowerShell の例。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -q -rs --tb=short
git diff --check
```

[共通fixture](../../tests/conftest.py)による一時設定領域、通信とレジストリのガードを維持する。時刻や接続先は制御できる偽物に置き換える。競合の再現にはイベントで処理順を固定する。単独実行で成功した場合も、全体実行時の失敗・スキップ理由を記録する。

## 変更別の確認

以下は `tests/` 内の対象。個別確認後に全体を実行する。

| 対象 | 主なテスト | 観測する結果 |
|---|---|---|
| 機器 | `test_fetch.py`、`test_soc.py`、`test_mdns.py`、`test_discovery.py` | LAN外を含む解決結果・転送を拒否。残量0と100は有効。小数、範囲外、別識別子、式、途中で切れた値を拒否。FW欠落でも残量が出る。 |
| 通知 | `test_engine.py`、`test_notify.py`、`test_xsoverlay.py` | 既定の20→10→5%で各1回、同じ値では重複せず25%で再有効化。切断・送信失敗後の復帰と、閾値変更後の判定を確認。 |
| 手首 | `test_openvr_poc.py` | 不正JSON、失効境界、再出力時の取得時刻、停止後の遅延書き込みを確認。C++評価器の実行可否も記録。 |
| 設定・起動 | `test_config.py`、`test_single_instance.py`、`test_regressions.py` | 保存失敗時の表示と実状態、二重起動時の復元、失敗後の再試行を確認。 |

接続先切替（#73）の回帰確認では機器Aの取得成功後、機器Bへの切替と最初の取得失敗を再現する。画面、状態JSON、次の成功時の値を追い、Aの残量がBの新しい値として扱われていないか確認する。

## 画面と翻訳

- `test_icons_and_gui.py` と `test_i18n.py` で日本語・英語、明暗テーマ、標準・200%相当、狭い作業領域を確認する。初期サイズ確定、スクロール、保存ボタンとエラーへの到達、閾値と数字の重なりを調べる。
- 取得失敗中に言語を切り替え、次のUI更新後も保持残量と翻訳が正しいか確認する。最小化起動、トレイからの復元とトレイ初期化失敗も区別する。
- `python run.py --preview` は合成データの確認用。公式リンクは操作でブラウザーが開くため、自動検証では呼び出しを差し替える。登録状態は未確認として扱う。
- 画像は [日英の参考画像](../images/) の該当画面を合成データで撮影し、READMEと同じタブ・言語・テーマか確認する。

## 配布物

[ビルド処理](../../scripts/build.py) と [CI](../../.github/workflows/ci.yml) の引数を照合する。`python scripts/build.py` の成功だけではドライバー同梱を判定できない。ドライバーを含む検証ではCIと同じハッシュを確認したヘッダーのディレクトリを `--openvr-include` に指定する。外部取得が許可されていなければCIの結果と区別して報告する。

1. `test_installer.py` と [セットアップ定義](../../scripts/setup.iss) で日英の案内、登録処理と同梱物を確認する。
2. CI ではセットアップとポータブル ZIP の SHA-256 をビルド直後に記録し、起動・導入・削除の検証後に再計算して一致を確認する。ZIP内のドライバーDLL、マニフェスト、アイコン、OpenVRを含むライセンスと不要ファイルの混入を確認する。
3. 隔離した展開先のEXEを `--preview` で起動し、応答を確認する。実環境のインストールや登録は行わない。

### リリース時の照合

GitHub Releases に添付するのは `FT-Battery-Link-Setup.exe` と `FT-Battery-Link-Portable.zip` のみ。チェックサム一覧は生成・添付しない。以前のビルドで残ったファイルの混入を防ぐため、アップロード時は2つのファイル名を明示する。

各ファイルの `Get-FileHash -Algorithm SHA256` の結果を、同じコミットの配布物を生成した CI 実行の検証ログと比較する。添付後は Assets の SHA-256（API では `digest` の `sha256:` に続く値）とも照合する。公開後に再ダウンロードしたファイルでも確認する。大文字と小文字は区別しない。

### CI の成果物を取得する

通常は main への push でのみ、Windows ジョブの検証後に `ft-battery-link-windows` を7日間保存する。PR、作業ブランチやタグへの push でも検証は実行し、アップロードだけをスキップする。

実機検証用に配布物が必要なときは、GitHub の Actions → ci → Run workflow で対象ブランチを選び、「Windows 配布物を1日間保存」にチェックを入れて実行する。手動実行は main でも既定では保存しない。実行結果の Artifacts からインストーラーとポータブル ZIP の2点を取得し、対象のコミットと両ジョブの結果を確認する。

## 手動確認の依頼

自動検証の範囲を伝え、必要な項目だけ利用者に依頼する。手首表示では、SteamVR へのドライバー登録と、HMD 内での XSOverlay の描画を別々に確認する。XSOverlay と SteamVR の動作中に SteamVR ダッシュボードを閉じ、XSOverlay の手首の電池一覧で「FT」と残量を確認してもらう。通知は別にテスト通知の到達を聞く。確認できた段階だけを報告する。
