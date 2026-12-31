# image-downloader 開発・保守引き継ぎ書

基準は 2026-12-31 の main、`07e00bf`。対象はリポジトリで追跡しているコード、テスト、文書、コミット履歴。レビューの優先度は各記録の評価を引き継いだ。外部の課題管理、導入先の承認状況、リリース実績は別途確認を要する。

**最初に確認するのは、強制終了後に何が残るか。** 画像の保存、URL ごとの進捗、実行全体の履歴、認証セッションはそれぞれ異なる時点で確定する。履歴が見つからないときは、再取得を始める前に出力先、実行 ID、進捗、残っているプロセスを確認する。次の改修候補は下記の P1 3件。

## 初日に読む順序

1. [ルート README](../../../README.md) で起動方法と設定の置き場所を確認し、[v3 索引](../README.md) から現行仕様を引く。公開ベータ版は `0.0.0.1b0`、ローカルプラグイン API は v3、設定は `config_version: 2`。旧プロトタイプ `0.3.0` からの入替えは版番号が下がる。
2. [アーキテクチャ](architecture.md) の図を見ながら、下表の起動から保存までを追う。フックの順序・回数・並行性は [実行ライフサイクル](../explanation/execution-lifecycle.md)、引数・戻り値・例外は [リファレンス](../README.md) で確認する。
3. [12月のレビュー対応表](../../investigations/ai-review-followup-2026-12-20/README.md) の第2節と第7節を読み、次節以降の変更と照合する。10月の計画、調査時点の行番号、旧版の例を転記する際は現行のシンボルとテストを確認する。
4. [検証手順](testing.md) に沿って担当領域のテストを実行する。公開 API の変更では [公開契約一覧](../reference/api-contract-inventory.md)、[シグネチャ](../reference/api-signatures.md)、挙動テストも同じ変更に含める。

## コードを追うときの分岐点

下表のパスは [src/image_downloader](../../../src/image_downloader/) 起点。変更時には、成功経路に加え、キャンセルや再試行をまたいで何が確定するかを確認する。

| 調べる内容 | 最初に開くコード | 読み落としやすい点 |
| --- | --- | --- |
| CLI 起動と設定 | [bootstrap.main](../../../src/image_downloader/bootstrap.py) → [cli.py](../../../src/image_downloader/cli.py) → [commands](../../../src/image_downloader/commands/) と [configuration/layers.py](../../../src/image_downloader/configuration/layers.py) | CLI、開発用 CLI、テストの入口は [pyproject.toml](../../../pyproject.toml) で確認する。通常の設定解決と明示的な移行には別の入口がある。 |
| 組込みと依存関係 | [RuntimeComposer](../../../src/image_downloader/application/composer.py) → [DownloadService](../../../src/image_downloader/application/service.py) → [DownloadExecutor](../../../src/image_downloader/application/download_executor.py) | 依存の組立て、サービスの開閉・排他、個々の試行の寿命を分けて追う。公開範囲は [ライブラリ API](../reference/library-api.md) を参照。`_RuntimeDependencies` は先頭に下線があっても公開対象。 |
| 取得・加工・保存 | [ImageExecutor](../../../src/image_downloader/application/image_executor.py) → [ArtifactPipeline](../../../src/image_downloader/media/artifact_pipeline.py) → [OutputWriter](../../../src/image_downloader/output/output_writer.py) | 保存の commit と同期的な結果登録を終えてからキャンセルを伝播する。イベントとフックはロック解放後。[保存確定テスト](../../../tests/v3/application/test_output_settlement.py) で順序を確認する。 |
| workflow と再試行 | [WorkflowExecutor](../../../src/image_downloader/application/workflow.py) → [ImageLedger](../../../src/image_downloader/application/workflow_retry.py) → [WorkflowFinalizer](../../../src/image_downloader/application/workflow_finalizer.py) | 再試行時の画像同一性判定は保存済みバイトの照合と目的が異なる。比較項目を変えると再取得範囲が変わる。[再試行仕様](../reference/runtime-behavior.md#workflow-retry-rounds) を先に読む。 |
| 認証と通信 | [transport/operation.py](../../../src/image_downloader/transport/operation.py)、[gateway.py](../../../src/image_downloader/transport/gateway.py)、[セッション保存テスト](../../../tests/v3/application/test_auth_session_checkpoints.py) | 認証の再試行境界と、確定済み Cookie 差分がディスクに残る時点を両方追う。[認証と Cookie の流れ](../explanation/authentication-and-cookie-flow.md) を参照。 |
| プラグインの導入と実行 | [manifest](../../../src/image_downloader/plugins/plugin_manifest.py)、[呼出し処理](../../../src/image_downloader/plugins/plugin_invoker.py)、[監視付き実行](../../../src/image_downloader/application/supervised.py) | 導入時の照合、実行時の購読、子プロセスの終了処理は別々に確認する。[パッケージ仕様](../reference/plugin-package.md) と [フック仕様](../reference/plugin-hooks.md) を併読する。 |

## レビュー記録の読み方と対応状況

| 記録 | 確認できる範囲 |
| --- | --- |
| [10月4日の実装レビュー](../../investigations/implementation-review-2026-10-04/report.md) と [翌日の再レビュー](../../investigations/implementation-review-2026-10-05/report.md) | 指摘の再現条件と当時の期待値を調べる入口。日付と対象コミットを添えて指摘番号を引用する。 |
| [品質・セキュリティレビュー](../../investigations/quality-security-review-2026-10-06/report.md) と [10月13日の統合確認](../../investigations/quality-security-review-2026-10-06/qs-remediation-main-verification-2026-10-13.md) | QS-001、002、010、011、012、013、015、016 の8件を `f78b95f` で統合確認。Windows で履歴ファイルを開く際の待機対策は当時の評価で暫定。再発時は [履歴テスト](../../../tests/v3/application/test_workflow_history.py) と同調査の環境差を確認する。 |
| [12月20日の再評価](../../investigations/ai-review-followup-2026-12-20/README.md) | 基準は `4271eea`。第7節に初回13件と追加26件の対応、改修コミット、検証記録がある。当時の関連69件と CI 再実行の成功はこの時点の結果。親の強制終了の再現は再評価の対象外。 |

### 12月のレビューで対応済みとされた範囲

- **画像処理・並行実行**　重複デコード削減、異常終了後のワーカー再生成、任意の処理時間上限、キャンセル時の停止、未使用セマフォの回収。[画像ワーカー回復テスト](../../../tests/v3/application/test_image_worker_recovery.py) が後続画像の処理を確認する。
- **通信・診断**　DNS 解決後の接続先検査、同梱 PSL への統一、ログ入力の上限とマスク改善、`verify` の行読取り上限 64 KiB。[設定モデル](../../../src/image_downloader/configuration/models.py) で `network.destination_policy` の既定値は `unrestricted`。直接接続で `public_only` を選ぶと接続先の制限が有効になる。[接続先テスト](../../../tests/v3/transport/test_destination_policy.py)
- **認証・秘密情報**　Cookie エクスポート形式2、パスフレーズ再確認、上書き防止、保管庫の原子的置換前の権限設定、認証依存の構築時検証。Windows でのエクスポート先の権限は下記 P2 を参照。[資格情報保管庫](../reference/credential-vault.md)
- **終了処理**　通常 CLI は Linux・macOS の SIGTERM／SIGHUP で協調終了する。`storage.auth_session_save_timing` の既定は `on_exit`。`operation_boundary` を選ぶと通常 CLI の workflow・download で確定済みの永続セッション差分を操作境界で保存する。一時セッションは対象外。[設定テンプレート](../../../src/image_downloader/config-template.yaml)

### 再評価後に変わった箇所

差分は `git diff 4271eea..07e00bf -- src tests/v3 docs/v3` で追える。以下の変更を踏まえて古いレビューの再現手順を読む。

| 変更 | 現在の挙動と回帰確認 |
| --- | --- |
| `ad84e51` 通知と追加ファイルの購読統合 | [download_hooks.py](../../../src/image_downloader/application/download_hooks.py) で試行ごとに同期の `download_hooks(context)` を評価する。段階ごとに通知と追加ファイルの順序が変わる。宣言例外やタプル以外の戻り値でその試行の購読が無効になる。通常例外とキャンセルの違いは [通知テスト](../../../tests/v3/application/test_download_notifications.py) で確認する。 |
| `84ce767`、`c5d05c6`、`8ad94d3` サンプルの追加・修正 | [実装サンプル](../../../plugin-implementation-samples/) は各例の設定、セレクター、認証前提を確認する。現行 API への適合はフック仕様と開発用 CLI で検査し、導入の承認は運用者の判断に従う。 |
| `88c4e6c` 保存画像の記録・絞込み・再開 | [記録側](../../../src/image_downloader/application/artifact_recording.py) と [照合側](../../../src/image_downloader/application/artifact_verification.py) を対で読む。[検証計画](artifact-verification-plan.md) の案と照合するときは [CLI 仕様](../reference/cli.md) と [検証テスト](../../../tests/v3/application/test_artifact_verification.py) を優先する。 |
| `07e00bf` 画像検査の入口を復旧 | [ImageProcessor](../../../src/image_downloader/media/image_processor.py) の `inspect` は照合時のデコードにも使う。シグナル処理を触る際は [終了試験](../../../tests/v3/application/test_cli_termination_signals.py) と画像検証を両方実行する。親の強制終了に関する P1 は引き続き確認が必要。 |

## レビュー指摘への反証が成立する条件

[12月20日の再評価](../../investigations/ai-review-followup-2026-12-20/README.md)で反証・部分反証した3件は、次の条件に依存する。該当箇所を変更するときは、各項目のリンク先で実装・仕様・回帰テストを照合する。

- **取得失敗を通知するとき**　`EventBus` は受信者ごとに通常例外を捕捉するため、通知先が失敗しても元の取得例外を再送出できる。キャンセルは伝播させ、保存結果の確定は通知より先に行う。[例外を隔離する範囲](testing.md#review-event-errors)
- **workflow が途中で止まったとき**　既定の逐次ログが書き込めていれば、最終履歴が欠けても実行 ID から URL ごとの処理を追える。予定だけで成功を判断せず、終了イベントの結果を読む。強制終了時は最後の記録が欠け得る。P1 の履歴欠落は引き続き残る。[逐次ログと最終履歴の調べ方](testing.md#review-workflow-progress)
- **検証結果を自動処理するとき**　`verify` の終了コード 5 は確定済みの不一致も含み得る。JSON の内訳も確認する。集計順序を変更すると既存の呼出し側の分岐が変わる。[判定の優先順位と混在時のテスト](testing.md#review-verify-status)

## 残存課題と次の確認

優先度は12月の再評価に従う。右欄は引き継ぎ後に対応完了を判断するための確認案。再現未確認の懸念も含む。

| 優先度・課題 | 現状と着手箇所 | 完了を判断するための確認案 |
| --- | --- | --- |
| P1 親の強制終了 | Windows の監視付き実行には Job Object がある。通常の画像ワーカーや POSIX で親が消失した場合の回収は保証が限定的。[監視処理](../../../src/image_downloader/application/supervised_process.py) と [画像ワーカー](../../../src/image_downloader/media/_image_worker.py) を参照。 | 隔離したテスト用プロセスで通常・監視付き、待機中・処理中を分け、親終了後の子 PID、出力ロック、再起動可否を各 OS で記録する。 |
| P1 workflow の最終履歴欠落 | URL 単位の進捗が残っても [履歴確定](../../../src/image_downloader/application/workflow_recording.py) の前に親が停止し得る。画像照合記録も別に存在する。 | 開始直後、URL 確定後、最終記録中の中断を再現し、次回起動時に未完了を識別でき、完了履歴を重複登録せず、既存履歴を読めることを確認する。 |
| P1 旧設定読込み処理の整理 | [resolution.py](../../../src/image_downloader/configuration/resolution.py) の `_read_layer()` に未知キーを除く旧経路が残る。通常の v2 読込みは未知キーを拒否する。[移行処理](../../../src/image_downloader/configuration/migration.py) は旧形式の処理を利用する。 | 旧関数を直接参照するテストと公開 API を棚卸しする。通常実行の拒否、明示移行の変換、元ファイル保全を [設定テスト](../../../tests/v3/configuration/) で確認する。`legacy_layers.py` と `legacy_normalization.py` の移行用途を維持する。 |
| P2 認証フックと Cookie | 同一操作中の一時的な認証失敗を保持する。Windows では Cookie 書出し先の明示 ACL が未決。 | [再試行境界](../../../tests/v3/transport/test_auth_retry_boundaries.py) で再送回数と副作用を確認する。書出しは ACL 対応先と FAT32・exFAT への持出し要件を分けて判断する。 |
| P2 検証結果と再試行 | 判定不能を優先する終了コードは現行契約。`ImageLedger` はオブジェクトの `id()` に依存する。 | [verify のテスト](../../../tests/v3/cli/test_verify_cli.py) で不一致と判定不能の混在を確認し、画像の再構築・複製を導入する際は再試行と保存結果の対応を検査する。 |

**P3 の保守課題**　[Gateway](../../../src/image_downloader/transport/gateway.py) の `_transport` 両引数併用時の分岐と非公開 API 依存、[OutputAllocator](../../../src/image_downloader/output/output_allocator.py) のロック外参照、[CommandPermissions.fork](../../../src/image_downloader/credentials/permissions.py) のロガーを確認する。workflow には状態全件の読書き、保持期限超過時の整理案内、`record_result` と `revise_result` の重複が残る。ロック外参照についてレビュー時点で競合の再現記録はない。

## レビュー後に現行の動作を維持した理由

[再評価の第5節](../../investigations/ai-review-followup-2026-12-20/README.md) の9件と、第3・7節の関連判断3件を下表に示す。[保守資料の判断記録](review-decisions.md) に前提・実装・仕様・回帰テストをまとめた。再評価の第1.2節で「保留」とした4件は、画像の上限、Windows コンソール閉鎖、ログ伝播、プラグインの権限隔離。

| 変更する箇所 | 判断の理由と変更時に守ること |
| --- | --- |
| [画像の上限](review-decisions.md#image-limits) | 巨大画像も完全に取得できるよう、画素数・処理時間の上限は既定で無制限。上限を導入する際は、従来保存できた画像と多フレーム画像への影響を調べる。 |
| [プラグインの強制中断](review-decisions.md#plugin-execution) | 既存 v3 プラグインとの互換性を優先してプロセス内実行を既定とした。監視付き実行の範囲を広げる際は、保存後の確定通知が届く前に停止した場合の再試行を確認する。 |
| [Windows コンソール閉鎖](review-decisions.md#windows-close) | OS の終了待機時間には限りがある。操作境界で保存できた永続セッション差分までが復旧の目安。未確定の操作と親終了後の子プロセス回収は別に検証する。 |
| [更新確認と取得完了](review-decisions.md#update-vs-workflow) | 更新一覧に載った URL が取得済みとは限らない。`updates.json` から `workflow.json` の完了状態を初期化すると、未取得 URL が次回の対象から漏れ得る。 |
| [サービスの終了](review-decisions.md#service-close) | `close()` は操作の完了を待つ公開契約。中断は操作タスクをキャンセルする。同時終了時にも Cookie 保存と後始末を一度だけ行い、例外の優先順位を保つ。 |
| [ログ伝播](review-decisions.md#host-logging) | 組み込み先のログ設定を尊重する。CLI の HTTPX 抑制とは別に、ホスト側で伏字処理前のレコードが届く経路とフィルターを確認する。 |
| [プラグインの権限隔離](review-decisions.md#plugin-isolation) | 信頼したコードを同じ OS ユーザーで動かす。監視付き実行でも保管庫へのアクセスは隔離されない。隔離を保証するには OS 権限と秘密の受渡しを再設計する。 |
| [状態・履歴の破損](review-decisions.md#state-recovery) | 原本保全を優先し、復旧手順の文書化までを合意範囲とした。自動で空の状態を書き戻さず、原本を退避し、別のデータルートでバックアップを検証する。[復旧手順](../how-to/faq.md#workflow-state-recovery) |
| [workflow の保存方式](review-decisions.md#workflow-storage) | 実運用での性能問題を確認できるまで全件更新を維持する。変更前に実際の件数で計測し、原子的な置換と workflow → 履歴のロック順序を保つ。 |
| [認証フックの再試行](review-decisions.md#auth-retries) | ログインやトークン更新の重複を避けるため、同じ操作内で失敗を保持する。P2 の再検討時は、安全に再実行できる失敗と回数を定義する。 |
| [manifest の capabilities](review-decisions.md#manifest-capabilities) | 表示用の申告値であり、権限を付与しない。共通語彙の策定と実行時の権限制御は別々に判断する。 |
| [大きなモジュールの分割](review-decisions.md#module-boundaries) | 行数だけでは責務の違いを判断できない。関連機能の変更時に分割の効果を評価し、公開名・シグネチャ・依存方向を検査する。 |

## 環境を受け取るときの注意

- **設定と実データ**　`--config` 省略時は OS 固定のユーザー設定を読む。最初に `image-downloader config path`、`image-downloader config explain --json`、`image-downloader doctor --json` でパス・値の由来・プロファイルを確認する。取得などの変更操作は設定ファイルを自動作成し得る。動作確認には専用の設定と絶対パスのデータ・プラグインルートを使う。[設定移行](../how-to/configuration-v2-migration.md)
- **信頼と秘密情報**　プラグインは Python コードとして実行される。strict はカタログの固定値との一致を検査する。発行者の承認、失効時の連絡先、鍵配布の責任者を運用側で確認する。引き渡すソースからローカル設定、Cookie、鍵、プロファイル、実行ログを除外する。[安全な運用](../how-to/operate-securely.md)
- **保存画像の移設と障害調査**　出力ルートの `image-verification/<実行ID>/` も移す。単独取得は JSON の `artifact_run_id`、workflow は履歴の実行 ID を使う。`verify artifacts` は実行別の台帳を使い、`verify workflow` は取得履歴・章ログも調べる。再開には同じ実行 ID・出力先・条件・プロファイルを使う。検査済み画像を編集したら `--resume` を外す。[画像検証の指定と再開](../reference/cli.md#保存画像の内容照合)
- **画像検証の自動判定**　`verify artifacts --json` では、絞り込みで対象が0件でも終了コード0になり得る。1件以上の検査が必要なら、`execution.result.artifacts.summary` の `no_matches` が0で `checked` が1以上か確認する。台帳にないファイルを `--file` で指定すると5、台帳にある画像がディスクから消えていれば1。判定不能と不一致が混在すると5を優先する。[判定例と集計が空の場合](testing.md#review-verify-status)
- **引き継ぎ先で決める事項**　[未決事項台帳](open-documentation-todos.md) の DOC-EXT-001・002 は実動デモと信頼する鍵・プラグインの選定。例示の `example.test` はテスト用。003～005 は互換期間、`capabilities` の語彙、ブラウザー Cookie の対応環境。GENERIC-HTML-001・002 は画像属性の保持とリンク抽出。各担当の決定と検証結果を台帳に反映する。

## 変更を受け入れる前の確認

リポジトリ直下で Python 3.11～3.14 の仮想環境を使う。Windows PowerShell の例。最初に文書契約を単独で実行すると、過去に記録された import 順序依存の疑いを切り分けられる。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,parser,pqc]"
python -m pip check
python -m pytest -q tests/v3/distribution/test_documentation_reference_contracts.py
python -m pytest -q tests/v3/application/test_download_notifications.py tests/v3/application/test_artifact_verification.py tests/v3/application/test_image_worker_recovery.py tests/v3/application/test_cli_termination_signals.py
python -m ruff check .
python -m mypy src/image_downloader
python -m pytest -q --cov=image_downloader
```

**終了処理を変更した場合**　Windows では上の `test_cli_termination_signals.py` が全件スキップされる。Linux・macOS で下記を実行し、画像ワーカーの処理中断と認証セッション保存中のシグナル処理を含めてスキップ理由を確認する。

```sh
python -m pytest -q -rs tests/v3/application/test_cli_termination_signals.py tests/v3/application/test_auth_session_checkpoints.py
```

Windows では [操作境界の保存試験](../../../tests/v3/application/test_auth_session_checkpoints.py#L141) と [監視付き実行の中断試験](../../../tests/v3/application/test_supervised_cli.py#L400) を実行する。コンソール閉鎖と親プロセスの強制終了は個別に再現し、子 PID、出力ロック、履歴、次回読めるセッションを記録する。[Windows での確認条件](review-decisions.md#windows-close)

[CI 定義](../../../.github/workflows/quality.yml) は Windows・Linux・macOS × Python 4版と、3 OS の配布物検査を持つ。カバレッジの下限は 75%。障害調査時は対象 SHA、OS、Python、試行番号と JUnit・カバレッジを保存する。過去の成功記録を今回の結果と取り違えないよう、引き継ぎ後の変更には確認したコミットと実行結果を添える。

公開前は [リリース手順](release.md) に従い、wheel・sdist のビルドと `python tools/release_smoke.py`、strict での導入・失効・削除、移行手順を確認する。ライセンス、第三者への帰属表示、脆弱性の非公開報告窓口は公開前の確認事項。配布対象は検証した成果物に限定する。
