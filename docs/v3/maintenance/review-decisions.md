# レビュー後に現行仕様を維持した理由と見直し条件

[引き継ぎ書](handover.md) で扱う12件について、[2026-12-20 のレビュー再評価](../../investigations/ai-review-followup-2026-12-20/README.md) と現行実装を照合した。最初の9件は第5節の維持推奨、最後の3件は第3・7節の個別判断に基づく。再評価後の画像検証機能も変更時の確認対象に含める。[反証した別の3件](testing.md#review-assumptions) は検証手順にまとめている。

各項目の「変更時」には、判断を見直す際の確認案と、現在の挙動を検査するテストへのリンクを記載した。OS の強制終了や実運用での性能については、対象環境での追加検証が必要になる。

## 取得・実行・終了

<a id="image-limits"></a>

### 巨大画像と複数フレームの上限

**判断と前提**　正常な巨大画像やアニメーションを最後まで取得する用途を優先した。`media.max_image_pixels` と `media.worker_timeout_seconds` の既定はともに `null`。画素数の検査はフレーム単位であり、全フレームの合計画素数やプロセスの総メモリを制限する機能はない。処理時間上限を指定した場合は、期限を超えたワーカーを回収できる。[入力検査の仕様](../reference/configuration.md#image-input-validation)・[既定値](../../../src/image_downloader/configuration/models.py#L140)・[画像処理](../../../src/image_downloader/media/image_processor.py)

**変更時**　巨大画像の取得失敗を許容できるか、1フレームの画素数、フレーム数、処理時間のどれを制限するかを先に決める。原形式保存・変換・保存後の照合で同じ画像を試し、拒否理由と次の画像の処理を確認する。ワーカーの並列数からメモリ上限を推定しない。[変換時の資源管理](synchronous-image-transforms.md)・[フレーム別画素数](../../../tests/v3/application/test_image_validation.py#L247)・[時間超過後の回復](../../../tests/v3/application/test_image_worker_recovery.py#L68)

<a id="plugin-execution"></a>

### プラグインを強制中断できる実行方式の既定化

**判断と前提**　既存の v3 プラグインが前提にするプロセス内の状態や呼出し方法を保つため、既定は `in_process`。同期フックが戻らない場合に備え、通常の CLI の `workflow` と `download` で `supervised` を選べる。Python API や他のコマンドへ同じ停止保証を広げるには別途対応が要る。[監視付き実行の仕様](../reference/runtime-behavior.md#supervised-plugin-execution)・[互換性と性能の調査](../../investigations/plugin-supervision-2026-12-19/README.md)・[実行方式の設定](../../../src/image_downloader/configuration/models.py#L554)

**変更時**　親が確定通知を受けた成果物と Cookie 差分を引き継ぐ。保存直後に通知が途切れるとファイルだけが残り、再試行で `existing_file` が適用される。`rename` では追加のファイルが生じ得る。子を再生成したときはプラグインのメモリ状態や接続を失い、強制終了時の cleanup も保証できない。既存プラグインを両方式で実行し、監視付きでは確定通知の前後で停止させ、次の URL へ復帰できるか検査する。[親の処理](../../../src/image_downloader/application/supervised.py)・[確定後の再試行](../../../tests/v3/application/test_supervised_cli.py#L342)・[未通知の保存](../../../tests/v3/application/test_supervised_cli.py#L354)

<a id="windows-close"></a>

### Windows コンソール閉鎖時の専用処理

**判断と前提**　OS が終了処理を待てる時間には限りがあるため、専用ハンドラーの追加を見送り、終了前に保存機会を増やした。既定の `on_exit` は終了時に保存する。`operation_boundary` は通常の CLI の workflow・download で、確定した永続セッションの差分を更新確認や対象 URL の操作境界でも保存する。両実行方式に適用し、一時セッションと未確定の差分は対象外。[レビュー第5節の判断](../../investigations/ai-review-followup-2026-12-20/README.md)・[保存仕様](../reference/runtime-behavior.md#auth-session-checkpoints)・[終了処理の OS 分岐](../../../src/image_downloader/_termination.py#L67)

**変更時**　[workflow](../../../src/image_downloader/commands/workflow.py#L228) と [download](../../../src/image_downloader/commands/download.py#L60) の対象範囲、並行 CLI の Cookie 差分マージ、保存失敗時の再試行を維持する。親の強制終了後の子の回収と最終履歴保存は別の P1。Windows で閉鎖前後の残存プロセス・履歴・次回読めるセッションを個別に確認する。[強制終了と保存境界](../../../tests/v3/application/test_auth_session_checkpoints.py#L141)・[並行保存と再試行](../../../tests/v3/application/test_auth_session_checkpoints.py#L204)

<a id="service-close"></a>

### ライブラリの close() が実行中の操作を待つ理由

**判断と前提**　実行中の操作が共有資源を使い終えるまで待つことが公開 API の契約。操作を止めるには呼出し側が操作タスクをキャンセルする。`close()` を同時に呼ぶと同じ終了タスクを待ち、完了後は何度呼んでも後始末を繰り返さない。[所有権とキャンセル](../reference/library-api.md#caller-outcomes-ownership-and-cancellation)・[DownloadService.close](../../../src/image_downloader/application/service.py#L212)

**変更時**　Cookie 保存、HTTP ゲートウェイ、画像ワーカー、プラグイン登録、ログの終了順序を確認する。待機側をキャンセルしても開始済みの終了処理は回収する。終了失敗が重なればキャンセルより終了失敗を優先し、ロガーの通常例外は診断に留める。強制停止や期限を導入する場合は既存の呼出し側への影響を評価する。[操作の完了待ち](../../../tests/v3/application/test_service_shutdown.py#L232)・[同時終了とキャンセル](../../../tests/v3/application/test_service_shutdown.py#L83)・[ログ終了失敗](../../../tests/v3/application/test_service_shutdown.py#L262)

## 状態管理と復旧

<a id="update-vs-workflow"></a>

### 更新確認と取得完了を別々に管理する理由

**判断と前提**　[UpdateState](../../../src/image_downloader/storage/state.py#L37) の `updates.json` は更新確認時点の一覧を保持する。[WorkflowState](../../../src/image_downloader/storage/workflow.py) の `workflow.json` は取得対象ごとの完了・未完了・取消を保持する。workflow でも更新一覧を更新するが、一覧を確認した時点では取得に失敗する URL もある。[更新確認の仕様](../reference/runtime-behavior.md#runtime-update-state)・[取得状態の仕様](../reference/runtime-behavior.md#workflow-state)

**変更時**　[対象選択](../../../src/image_downloader/application/workflow.py#L211) と [取得後の確定](../../../src/image_downloader/application/workflow.py#L327) を分ける。更新確認だけを実行した後も初回取得ができ、部分失敗の次回は未完了分が選ばれ、一覧から消えて再掲載された URL も必要に応じて取得できることを調べる。更新一覧を完了の初期値にすると未取得 URL が漏れる。[確認後の初回取得・失敗・再掲載](../../../tests/v3/application/test_workflow.py#L28)・[部分失敗](../../../tests/v3/application/test_workflow.py#L108)

<a id="state-recovery"></a>

### 破損した状態・履歴を自動修復しない理由

**判断と前提**　合意した対応範囲は [復旧手順の文書化](../how-to/faq.md#workflow-state-recovery) まで。ファイルの不在は空の状態として扱えるが、読取り失敗や未知のスキーマには復旧可能な情報が残り得る。現在の完了状態から過去の実行履歴は再構成できない。[状態の読取りと検証](../../../src/image_downloader/storage/workflow.py#L95)・[履歴ストア](../../../src/image_downloader/storage/workflow_history.py)

**変更時**　実行を止め、原本を保全し、別のデータルートでバックアップを検証してから復元する。再作成すると完了情報や履歴が失われ、再取得が起こり得る。例外処理や移行を変える際は、破損・将来版を空データで上書きせず、処理開始前にエラーを返す経路を確認する。[破損状態の保全](../../../tests/v3/application/test_workflow.py#L146)・[不正履歴の保全](../../../tests/v3/application/test_workflow_history.py#L165)

<a id="workflow-storage"></a>

### workflow.json の保存方式を維持する理由

**判断と前提**　更新時に文書全体を読み、検証して書き換えるため、件数に応じて負荷が増える。レビュー時点では実運用の支障を確認できず、元の件数別測定値も再測定していないため、保存方式の変更を見送った。[再評価の第5・7.3節](../../investigations/ai-review-followup-2026-12-20/README.md)・[読取り](../../../src/image_downloader/storage/workflow.py#L95)・[原子的な置換](../../../src/image_downloader/storage/workflow.py#L213)

**変更時**　実際のフィード数・URL 数・更新頻度で、ロック待ち、検証、書込みの時間を分けて測る。保存方式を変える場合は既存スキーマからの移行、並行更新の保全、読取り時の無変更、workflow ロックから履歴ロックの順序を確認する。[ロックの設計](architecture.md)・[読取り時の排他](../../../tests/v3/storage_output/test_state_reading.py#L74)・[別プロセスからの更新](../../../tests/v3/application/test_workflow.py#L266)

## ログ・プラグイン・認証

<a id="host-logging"></a>

### ライブラリ利用時の標準 logging の伝播

**判断と前提**　組み込み先が管理するルートロガーとハンドラーの設定を尊重する。通常 CLI は HTTPX の INFO 以下を抑制する。ライブラリでは本体が自身の出力用に伏字処理をしても、ホスト側に元のレコードが届き得る。[ログ仕様](../reference/logging.md#diagnostic-logging-api)・[CLI のフィルター](../../../src/image_downloader/bootstrap.py#L97)・[プラグインのログ収集](../../../src/image_downloader/observability/logging.py#L221)

**変更時**　プラグインに秘密値を記録させず、ホスト側でレベルと出力先フィルターを設定する。ログ収集を変更したら CLI 終了後のフィルター解除、組込み先の設定の維持、URL のクエリなどがどの出力先に届くかを確認する。[HTTPX の抑制と解除](../../../tests/v3/observability/test_plugin_logging.py#L27)・[ルートロガーの維持](../../../tests/v3/observability/test_plugin_logging.py#L114)

<a id="plugin-isolation"></a>

### プラグインを OS 権限で隔離する提案

**判断と前提**　運用者が信頼した Python コードを導入する前提で、署名・承認は導入対象を確認し、監視付き実行は期限超過時に子を回収する。同じ OS ユーザーで実行するコードは保管庫や他のプラグインが使う秘密にアクセスし得る。隔離には OS 権限と資格情報の受渡しを含む再設計が必要になる。[保管庫の保護範囲](../reference/credential-vault.md#保存暗号化)・[監視付き実行](../reference/runtime-behavior.md#supervised-plugin-execution)・[ソース読込み](../../../src/image_downloader/plugins/source_loader.py)・[子プロセス管理](../../../src/image_downloader/application/supervised_process.py)

**変更時**　導入の承認、フック内の API 制約、実行ユーザーのファイル・通信権限を個別に確認する。隔離を導入するなら、信頼しないコードのロード前から適用し、保管庫や他プラグインのファイルを直接読めないことを別途検査する。既存試験で確認するのは [未信頼プラグインの選択](../../../tests/v3/plugins/test_plugin_v3.py#L496) と [ワーカー再生成時の承認](../../../tests/v3/application/test_supervised_cli.py#L307) まで。

<a id="auth-retries"></a>

### 認証フック失敗後の同一操作内の再試行

**判断と前提**　ログインやトークン更新がサーバーで完了した後に応答を失う場合がある。同じ操作を共有する要求がすぐに認証をやり直すと、副作用を重複させ得る。そのため [認証操作の失敗](../../../src/image_downloader/transport/auth.py#L314) を操作内で保持し、通信層の再送や [workflow の URL 単位の再試行](../../../src/image_downloader/application/workflow_retry.py#L24) で回復を図る。単独取得の同一操作中には回復できない場合が残る。[レビュー第3.1節](../../investigations/ai-review-followup-2026-12-20/README.md)・[認証と Cookie の流れ](../explanation/authentication-and-cookie-flow.md)

**変更時**　一時障害が運用上頻発する場合に P2 として再検討する。再実行可能なエラー、上限、並行待機中の共有規則を定義してから失敗の保持を変える。非冪等要求の再送許可、世代の古い応答、確定済みセッションの引継ぎを確認する。[同一操作での失敗共有と次の操作での回復](../../../tests/v3/transport/test_auth_retry_boundaries.py#L69)・[並行更新の共有](../../../tests/v3/transport/test_auth_session.py#L319)

<a id="manifest-capabilities"></a>

### manifest の capabilities を権限制御に使わない理由

**判断と前提**　現行 API は表示用の文字列リストとして受理する。共通語彙の策定は未決である。発行者が署名した文字列に対し、利用側で共通の権限を割り当てる契約はない。[パッケージ仕様](../reference/plugin-package.md#plugin-manifest)・[型検査](../../../src/image_downloader/plugins/plugin_manifest.py#L348)・[未決事項 DOC-EXT-004](open-documentation-todos.md)

**変更時**　既存の任意文字列や空リストから権限を推定しない。共通語彙を導入するときは未知語と旧 manifest の扱いを定める。権限を強制するなら、利用者の承認と実行時の検査箇所も定義し、拒否動作の試験を追加する。[テンプレートの表示](../../../tests/v3/plugins/test_host_check_template.py#L56)・[manifest と公開仕様の照合](../../../tests/v3/distribution/test_documentation_reference_contracts.py#L227)

## 保守性

<a id="module-boundaries"></a>

### 行数だけを理由にしたモジュール分割

**判断と前提**　定義や公開窓口をまとめる役割では行数や依存先が増えやすく、行数だけでは変更理由の違いが分からない。関連機能の改修時に、独立して変わる処理を切り出せるか評価する。[設計レビュー](class-design-review-2026-10-24.md#改善を急がなくてよい箇所)・[公開範囲と内部構造](architecture.md)・[公開契約台帳](../reference/api-contract-inventory.md)

**変更時**　例えば [設定モデル](../../../src/image_downloader/configuration/models.py) や [プラグイン実行処理](../../../src/image_downloader/plugins/runtime.py) を分割するときは、公開ファサードの import 経路、引数・既定値、依存方向を先に確認する。構造整理と仕様変更を分け、公開契約とモジュール間の依存を検査する。[公開名とシグネチャ](../../../tests/v3/distribution/test_public_api_and_docs.py#L208)・[モジュールの依存規則](../../../tests/v3/distribution/test_module_boundaries.py)
