# クラス間依存・責務分離のレビュー（2026-10-24）

## 結論と対象

現行コードには改善余地がある。優先するのは、プラグイン呼出し境界の統一、出力確定処理の責務整理、通常取得とworkflowの操作境界の重複解消である。

既存の層分離・所有権管理・終了処理は機能しており、全面的な再設計を勧めるものではない。以下は保守性・変更波及・検証負担の指摘であり、それぞれが実行時の不具合を再現したという意味ではない。前回の成果物検証・checkpoint追加案とは分け、既存機能の構造を評価した。

対象は本体 `src/image_downloader`。前回の一覧と同じ278クラスを含む。コード変更は行わず、このレビュー文書のみ追加した。

## 確認した事実

- ASTで128モジュールを解析。`TYPE_CHECKING`内を除き、関数内の遅延importも含めた内部importの辺は625本。解析対象の実行時importグラフに循環は見つからなかった。動的に組み立てられるimportまで完全に証明するものではない。
- `tests/v3/distribution/test_module_boundaries.py`：6件成功。
- `tests/v3/plugins/test_plugin_operation_boundary.py -k 'shared_boundary or shared_invocation_boundary'`：3件成功、22件対象外。
- 全テストの再実行、負荷試験、障害再現は実施していない。

| 対象 | クラス定義の行数 | メソッド数 | 観点 |
| --- | ---: | ---: | --- |
| `PluginInvoker` | 446 | 31 | 呼出し制御と多数の戻り値検証を同居 |
| `_WorkflowExecution` | 347 | 10 | 周回状態・取得・ログ・台帳を集中管理 |
| `DownloadLogger` | 311 | 23 | ログ統括としての集約。大きさだけで問題とは判断しない |
| `PluginRuntime` | 298 | 22 | loader・selectorなどへのファサードとしての集約 |
| `DownloadExecutor` | 289 | 8 | 準備と操作全体を組み立てる実行器 |
| `ImageExecutor` | 285 | 8 | 保存transactionとworkflow固有の結果管理が混在 |
| `AdditionalFiles` | 275 | 15 | callback契約検証・取得・一時保存・保存・結果記録を兼任 |
| `ArtifactPipeline` | 242 | 12 | 加工順序とplugin設定・実行基盤の詳細を同居 |

行数にはコメント・空行を含み、メソッド数には内部メソッドも含む。複雑度の厳密な数値ではない。importの数もクラス間結合度そのものではない。構築役である`RuntimeComposer`の依存が多いことは、その責務に沿っている。

## 1. 付随ファイルのプラグイン呼出し境界が独立している

**改善優先度：高。**

根拠：[`PluginInvoker`](../../../src/image_downloader/plugins/plugin_invoker.py#L43)は「callback例外変換・戻り値検証・フックログ」を所有する。一方、[`AdditionalFiles.initialize()`](../../../src/image_downloader/application/additional_files.py#L79)、[`callback()`](../../../src/image_downloader/application/additional_files.py#L167)、[`run()`](../../../src/image_downloader/application/additional_files.py#L188)は、callable判定、同期／非同期判定、戻り値検証、例外処理を独自実装している。

このため、プラグイン契約を変更したときに、通常フックと付随ファイルフックの両方を修正・確認する必要がある。主な問題は同じコードの量よりも、外部実装との境界を複数の所有者が持つことである。

**改善案：** 付随ファイル用の型付き呼出しアダプターをplugins層に置くか、既存`PluginInvoker`へ入口を追加する。`AdditionalFiles`にはフック時点、取得、一時保管、結果記録の調整を残す。275行のクラスを機械的に分割する必要はない。

`PluginInvoker`も446行あるため、戻り値の純粋な検証関数を別モジュールへ抽出すると、呼出し制御が読みやすくなる。検証ごとの新クラスは不要。

**維持する動作：** 付随ファイルの通常失敗は画像処理全体を失敗させず、`AdditionalFileOutcome`へ記録する。キャンセル・重大例外の扱いも維持する。既存Invokerの「失敗を送出する」経路へ移しただけで、任意機能の失敗を必須処理の失敗に変えてはいけない。

**確認項目：** 無効な同期宣言、不正なawaitable／戻り値、受信・保存callback失敗、キャンセル、ログに本文や秘密値を出さないこと。

## 2. 画像と付随ファイルが保存transactionを別々に所有する

**改善優先度：高。**

根拠：[`ImageExecutor._save()`](../../../src/image_downloader/application/image_executor.py#L299)と[`AdditionalFiles.write()`](../../../src/image_downloader/application/additional_files.py#L271)は、出力lock、directory refresh、allocation、原子的書込み、commit／abortをそれぞれ組み立てる。

画像側は`_settle_allocation()`で確定待ちを回収し、`_commit_image_allocation()`でキャンセル時の保存済み結果も台帳へ反映する。付随ファイル側は別の制御でcommit／abortとcallbackを行う。違い自体が直ちに不具合という意味ではないが、同じ出力基盤の整合性を2か所で維持している。

2026-11-24追記：上記はレビュー時点の構造である。両helperは保存境界の共通化により削除され、現在は[OutputWriter](../../../src/image_downloader/output/output_writer.py)が確定と結果登録を担当する。

**改善案：** `OutputWriter`等の内部境界へ「予約済み出力への書込みと確定・中止」を集約する。命名・割当ては既存`OutputAllocator`、安全なI/Oは既存`FileSystem`、画像イベントや付随ファイルcallbackは各実行器に残す。必要なら保存結果を小さな`SaveReceipt`で返す。

最初からlock取得まで万能なwriterに吸収するより、transactionの所有者を一つに定めて段階的に移す方がよい。

**維持する動作：** 保存確定後にキャンセルされても、呼出し元が確定結果を把握できること。単なる戻り値ではキャンセル時に渡せないため、完了記録の契約も設計する。画像側の台帳更新、一度だけのcommit／abort、既存ファイル方針、付随ファイルのskip時の既存内容読取りを維持する。履歴保存のキャンセル優先順位まで同一ルールに統合しない。

**確認項目：** write／commit待機中のキャンセル、書込み失敗、重大例外、rename／skip／error、並列衝突。

## 3. 基本の画像取得がworkflowの具象台帳を知っている

**改善優先度：中〜高。**

根拠：[`DownloadContext`](../../../src/image_downloader/application/download_context.py#L19)は`ImageLedger | None`を持つ。[`ImageExecutor.execute()`](../../../src/image_downloader/application/image_executor.py#L209)は保持結果の取得、試行開始、結果記録を直接行い、[`_is_fatal_image_error()`](../../../src/image_downloader/application/image_executor.py#L174)や例外伝播も台帳の有無で変わる。`AdditionalFiles`も同じ台帳を知る。

結果として、取得・保存の基礎処理を変更するときにも、workflowの再試行・部分結果公開を理解する必要がある。逆にworkflow台帳の実装変更が画像実行器へ波及する。

**改善案：** 「保持済み結果の参照・試行開始・確定結果記録」を小さな内部Protocolとして定義し、`ImageLedger`をその実装にする。予期しないエラーの伝播方針は別の明示的な内部オプションへ移し、「台帳があるから停止する」という暗黙の条件を減らす。

このProtocolはプラグイン公開APIへ増設する必要はない。単純な結果記録だけならcallbackでもよい。記録失敗を隔離する一般EventBusへ流すと保存確定結果が失われる可能性があるため、必須の結果記録と任意の監視通知は分ける。

**維持する動作：** 再試行時の成功保持、未処理判定、予期しない例外の停止、fail-fastで既に保存した画像の部分結果、保存直後のキャンセル。

## 4. 通常取得とworkflowで操作開始・終了処理が重複する

**改善優先度：高。**

根拠：[`DownloadService.download()`](../../../src/image_downloader/application/service.py#L84)と[`_WorkflowExecution.download()`](../../../src/image_downloader/application/workflow.py#L312)は、`OperationDiagnosticsScope`、通知flush、`BEFORE_DOWNLOAD`／`AFTER_DOWNLOAD`をそれぞれ組み立てる。更新確認でも[`DownloadService.check_updates()`](../../../src/image_downloader/application/service.py#L106)と[`_WorkflowExecution.check()`](../../../src/image_downloader/application/workflow.py#L175)に同種の重複がある。

通知やログの終了規則を変更したとき、通常実行とworkflow内実行の一方だけに適用される余地がある。すでに終了失敗・キャンセルの細かな契約があるため、ここは揃える価値が高い。

**改善案：** application層の内部helper／context managerとして、操作単位のイベントと診断の共通境界を抽出する。サービスの操作lockはサービスに残す。workflowは共通境界と内部executorを直接利用し、公開サービスを再呼出ししない。再呼出しすると操作lockの再入問題につながる。

**維持する動作：** workflowの`defer_download()`による通知集約、主例外の優先、`reported`による重複報告防止、Pythonログhandlerの解除、開始・終了イベントの回数と順序。`AFTER_DOWNLOAD`とscope終了の前後関係まで確認する。

**確認項目：** 通常取得とworkflowで、成功・部分失敗・認証失敗・キャンセル時のイベント列、通知件数、handler残留が既存どおりであること。

## 5. 加工pipelineがプラグイン実行基盤へ深く依存する

**改善優先度：中。**

根拠：[`ArtifactPipeline`](../../../src/image_downloader/media/artifact_pipeline.py#L53)は`PluginRuntime`、`PluginRecord`、設定override、`PluginInvoker`を受け取る。[`process()`](../../../src/image_downloader/media/artifact_pipeline.py#L111)で画像ごとに実効plugin設定と安全化済みapp設定を取り出し、processor用contextやInvokerも構築する。一方、[`OperationProcessorChain`](../../../src/image_downloader/media/processor_chain.py#L30)は既に操作単位でprocessor設定とinstanceを準備している。

media層にプラグイン連携があること自体は妥当だが、「準備済み加工を順序どおり適用する責務」と「plugin runtimeから設定・契約を解決する責務」が混ざっている。そのため、加工順序だけのテストにもruntime詳細が入りやすい。

**改善案：** 操作準備時に、実効設定・安全化済みapp設定・manifest／catalog・呼出し窓口をまとめた内部bindingを渡す。既存`PreparedProcessor`を活用し、pipelineが直接runtimeへ問い合わせる箇所を減らす。画像固有の`TransformContext`生成、加工順序、検証はpipelineに残す。

**維持する動作：** plugin／processorへの通信メタデータの参照権限とredaction、processorの排他lock、ORIGINALと形式変換の優先順位、加工後の最終検証。設定解決の移動は性能改善と断定せず、責務分離として扱う。

## 6. WorkflowFinalizerの引数が実行器の内部構造に依存する

**改善優先度：中。**

根拠：[`WorkflowFinalizer.finish()`](../../../src/image_downloader/application/workflow_finalizer.py#L27)は`_WorkflowExecution`を受け取り、`result()`、`feed_plugin_id`、`started_at`、`log`を利用する。型importは`TYPE_CHECKING`内なので実行時importの循環はないが、内部実行器の構造への結合は残る。

また、Finalizerが[`WorkflowRuntime`](../../../src/image_downloader/application/workflow_runtime.py#L21)全体を受け取る一方、利用するのは設定と出力rootである。plannerとexecutorも必要な依存集合が異なる。さらに`workflow_recording`は保存時に具体的な`WorkflowHistoryStore`を構築する。

**改善案：** Finalizerへ必要な結果・plugin ID・開始時刻・ログwriterを明示的に渡す。引数が読みづらければ内部の小さな確定用DTOにまとめる。依存は設定／root／保存操作に絞り、構築地点でhistory保存境界を渡せる形を検討する。

`WorkflowRuntime`を各属性ごとに細かなProtocolへ分割する必要はない。まずFinalizerの入力境界を狭める方が変更範囲と効果を確認しやすい。

**維持する動作：** 主例外・キャンセルの優先、履歴と進捗の独立保存、終了処理後の履歴修正、部分結果の公開。Finalizerの責務をCLI側へ戻さない。

## 7. 再利用方針がデータ型の等価比較へ暗黙に結び付く

**改善優先度：中。比較条件の変更は別仕様として扱う。**

根拠：[`ImageLedger.can_retain()`](../../../src/image_downloader/application/workflow_retry.py#L63)は`outcome.image == image`を使う。[`ImageResource`](../../../src/image_downloader/models.py#L285)に比較対象フィールドを追加すると、再利用・再取得の条件も自動的に変わる。DTOとworkflow方針の結合である。

**改善案：** 現行の比較をそのまま維持する、目的の明確な関数へ切り出す。判断理由を出す要件があれば`ImageReuseDecision`を導入する。直ちに複雑なpolicyクラスを作る必要はない。

関数へ移すだけでは暗黙の結合は解消しきれないため、フィールド追加時の比較参加方針と、全フィールドを対象にした挙動テストも必要になる。完全に明示的な比較へ変える場合も、既存全フィールドを保持する。

この制限と維持方針は[既存アーキテクチャ文書](architecture.md#workflow-image-comparison-maintenance)にも明記されている。保存情報・metadataを比較から外す、URL変化を無視する等の変更を、責務整理に混ぜない。

## 改善を急がなくてよい箇所

- `RuntimeComposer`の多依存：依存構築が目的なので妥当。
- `DownloadService`の操作lockと終了処理：公開境界の責務としてまとまっている。
- `PluginRuntime`／`DownloadLogger`の窓口集約：行数だけでクラスを分けず、変更理由が分かれる内部処理から検討する。
- 不変リクエストDTO・Protocol・例外の多さ：278という件数だけで過剰設計とは判断しない。
- HTTP再試行、認証更新、画像要求回復、workflow再試行：再実行の単位が異なるため、同一ループへ統合しない。
- ファイル保存と履歴保存の終了・キャンセル規則：既存契約の違いを保ち、共通の終了基盤を活用する。
- 安全なパス検証・原子的書込み・OS別lock：構造整理を理由にアルゴリズムを作り直さない。

## 推奨する実施順序

1. 現行のプラグイン・保存・操作境界の挙動を既存テストで確認し、足りない分岐だけ検証を補う。
2. 付随ファイルの呼出し境界を統一する（指摘1）。
3. 通常取得とworkflowのイベント・診断境界を共通化する（指摘4）。
4. 保存transactionの所有者を整理し、結果記録とworkflow台帳の境界を明示する（指摘2・3）。
5. pipelineへ準備済みbindingを渡し、Finalizerの入力・依存を狭める（指摘5・6）。
6. 再利用判定の意図を関数・テストで明示する（指摘7）。

段階ごとに公開API、CLIのJSON・終了コード、保存形式、再試行条件を維持して確認する。全面的な抽象化やクラス増設を先行させず、一つの責務の所有者を明確にする単位で変更する。
