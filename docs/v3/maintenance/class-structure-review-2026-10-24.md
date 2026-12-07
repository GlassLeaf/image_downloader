# 現行クラス構成と追加実装案（2026-10-24）

## 調査範囲

`src/image_downloader/**/*.py` の class 定義278件を対象とする。再exportは重複計上しない。テスト、旧版、配布プラグイン例は本体の件数に含めない。静的な構造・実装レビューであり、全テストの再実行による動作保証ではない。アプリケーションコードの変更は行っていない。

## 構成

```mermaid
flowchart TD
  CLI[CLI / CommandHandler] --> S[DownloadService]
  C[RuntimeComposer] --> S
  S --> D[DownloadExecutor]
  S --> I[InspectionExecutor]
  S --> U[UpdateExecutor]
  S --> W[WorkflowExecutor / WorkflowPlanner]
  W --> D
  W --> F[WorkflowFinalizer]
  D --> SO[SiteOperationFactory / PluginRuntime]
  D --> CH[ChapterExecutor]
  CH --> IM[ImageExecutor]
  IM --> HTTP[OperationRequestGateway / RequestGateway]
  IM --> AP[ArtifactPipeline / ImageProcessor]
  IM --> O[OutputAllocator / FileSystem]
```

これは主な呼出し・利用関係であり、継承図ではない。大部分は継承ではなく合成とProtocolによる構成。

## 層別件数

| 層 | 定義数 |
| --- | ---: |
| application | 34 |
| commands | 27 |
| configuration | 26 |
| credentials | 1 |
| media | 4 |
| observability | 18 |
| output | 4 |
| plugins | 25 |
| storage | 34 |
| transport | 6 |
| パッケージ直下 | 99 |

## 全クラス一覧

名前の先頭が `_` の型は原則内部補助。ただし `_RuntimeDependencies` は文書化された公開DTO。公開APIかどうかは公開ファサードとAPI文書を確認する。`ports.ImageProcessor` は拡張契約、`media.image_processor.ImageProcessor` はPillow実装であり別の型。

### `application/additional_files.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_FileTarget](../../../src/image_downloader/application/additional_files.py#L40) | データ型 | 付随ファイルのIDと保存先の対応 |
| [AdditionalFiles](../../../src/image_downloader/application/additional_files.py#L45) | 処理・内部補助 | フックに応じた付随ファイルの取得・保存・結果通知 |

### `application/chapter_executor.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ChapterExecutor](../../../src/image_downloader/application/chapter_executor.py#L25) | 処理・内部補助 | 章と画像の並列実行を制限し、章の報告を確定 |

### `application/composer.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [RuntimeComposer](../../../src/image_downloader/application/composer.py#L34) | 処理・内部補助 | 設定からサービスと実行基盤の依存関係を構築 |

### `application/construction.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_Cleanup](../../../src/image_downloader/application/construction.py#L25) | データ型 | 構築途中のリソースと終了方法 |
| [_ConstructionGuard](../../../src/image_downloader/application/construction.py#L73) | 処理・内部補助 | 構築失敗時の後始末と所有権の移譲 |

### `application/dependencies.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_RuntimeDependencies](../../../src/image_downloader/application/dependencies.py#L23) | データ型 | サービスが所有する実行基盤をまとめる依存DTO。名前に反して文書化された公開DTO |

### `application/download_context.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [DownloadContext](../../../src/image_downloader/application/download_context.py#L19) | データ型 | 1回のダウンロードで各章が共有する準備済み依存 |

### `application/download_executor.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [DownloadExecutor](../../../src/image_downloader/application/download_executor.py#L52) | 処理・内部補助 | サイト操作・manifest・加工チェーンを準備してダウンロード全体を実行 |

### `application/image_executor.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_ImageJobError](../../../src/image_downloader/application/image_executor.py#L95) | 例外 | 画像処理の段階と原因を保持する内部例外 |
| [ImageOperationError](../../../src/image_downloader/application/image_executor.py#L155) | 例外 | 報告済みの予期しない画像エラーをworkflowへ伝播 |
| [ImageExecutor](../../../src/image_downloader/application/image_executor.py#L189) | 処理・内部補助 | 画像1件の取得・加工・保存と結果記録 |

### `application/inspection.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [InspectionExecutor](../../../src/image_downloader/application/inspection.py#L24) | 処理・内部補助 | 画像本体を取得せずmanifestと任意の画像要求を検査 |

### `application/log_verification.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_LogParser](../../../src/image_downloader/application/log_verification.py#L39) | 処理・内部補助 | 既存の章ログ・デバッグログを解析して異常を分類 |

### `application/requests.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [DownloadRequest](../../../src/image_downloader/application/requests.py#L48) | データ型 | download操作の入力 |
| [InspectRequest](../../../src/image_downloader/application/requests.py#L67) | データ型 | inspect操作の入力 |
| [UpdateCheckRequest](../../../src/image_downloader/application/requests.py#L85) | データ型 | 更新確認操作の入力 |
| [WorkflowPlanRequest](../../../src/image_downloader/application/requests.py#L102) | データ型 | workflow計画操作の入力 |
| [WorkflowRequest](../../../src/image_downloader/application/requests.py#L122) | データ型 | workflow実行・再試行の入力 |

### `application/service.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [DownloadService](../../../src/image_downloader/application/service.py#L27) | 処理・内部補助 | 公開操作の入口。操作間の排他と所有リソースの終了を管理 |

### `application/shutdown.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_Closable](../../../src/image_downloader/application/shutdown.py#L18) | Protocol | 終了可能なリソースの契約 |

### `application/site_operation.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_OperationDownloadPolicy](../../../src/image_downloader/application/site_operation.py#L30) | データ型 | 選択プラグイン操作の実効並列数 |
| [_PluginRequests](../../../src/image_downloader/application/site_operation.py#L54) | 処理・内部補助 | プラグインに公開する機能を限定した通信窓口 |
| [SiteOperation](../../../src/image_downloader/application/site_operation.py#L67) | データ型 | 選択プラグイン・コンテキスト・認証付き通信をまとめる操作DTO |
| [SiteSelection](../../../src/image_downloader/application/site_operation.py#L79) | データ型 | 操作への移譲前のプラグイン所有権を管理 |
| [SiteOperationFactory](../../../src/image_downloader/application/site_operation.py#L93) | 処理・内部補助 | プラグイン選択・操作準備・manifest正規化・後始末 |

### `application/update_executor.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [UpdateExecutor](../../../src/image_downloader/application/update_executor.py#L27) | 処理・内部補助 | 更新snapshotの取得と前回状態との差分検出 |

### `application/workflow.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_WorkflowExecution](../../../src/image_downloader/application/workflow.py#L45) | 処理・内部補助 | 1回のworkflowの状態・周回・ダウンロード・再試行を管理 |
| [WorkflowExecutor](../../../src/image_downloader/application/workflow.py#L440) | 処理・内部補助 | 明示的な実行基盤を用いてworkflowを起動 |

### `application/workflow_finalizer.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [WorkflowFinalizer](../../../src/image_downloader/application/workflow_finalizer.py#L23) | 処理・内部補助 | 履歴・進捗・部分結果を確定し、例外やキャンセルへ結果を添付 |

### `application/workflow_plan.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [WorkflowPlanner](../../../src/image_downloader/application/workflow_plan.py#L83) | 処理・内部補助 | 取得候補・差分・選択理由を計画としてプレビュー |

### `application/workflow_retry.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ImageLedger](../../../src/image_downloader/application/workflow_retry.py#L39) | 処理・内部補助 | 1回のworkflow呼出し内の画像結果を保持し、変更のない確定結果を再利用 |

### `application/workflow_runtime.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [WorkflowRuntime](../../../src/image_downloader/application/workflow_runtime.py#L21) | データ型 | 公開サービスに依存せずworkflowが利用する機能を集約 |

### `application/workflow_state.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [WorkflowStateService](../../../src/image_downloader/application/workflow_state.py#L15) | 処理・内部補助 | 実行基盤を起動せずworkflow状態・履歴の参照と整理を提供 |

### `commands/config.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ConfigCommandHandler](../../../src/image_downloader/commands/config.py#L29) | 処理・内部補助 | 設定の表示・作成・説明をCLIから実行 |

### `commands/cookie.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [CookieCommandHandler](../../../src/image_downloader/commands/cookie.py#L21) | 処理・内部補助 | Cookieの保存・入出力・ブラウザー取込みをCLIから実行 |

### `commands/doctor.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [DoctorCommandHandler](../../../src/image_downloader/commands/doctor.py#L27) | 処理・内部補助 | 設定・パス・プラグインの診断をCLIから実行 |

### `commands/download.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [DownloadCommandHandler](../../../src/image_downloader/commands/download.py#L26) | 処理・内部補助 | 通常取得と関連オプションをCLIから実行 |

### `commands/inspect.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [InspectCommandHandler](../../../src/image_downloader/commands/inspect.py#L20) | 処理・内部補助 | manifest・画像要求の検査をCLIから実行 |

### `commands/options.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [OptionDefinition](../../../src/image_downloader/commands/options.py#L12) | データ型 | CLIオプションの型・既定値・対象コマンドなどの宣言 |

### `commands/outcome.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PhaseResult](../../../src/image_downloader/commands/outcome.py#L22) | データ型 | コマンド処理段階の状態・終了コード・結果・失敗 |
| [CommandOutcome](../../../src/image_downloader/commands/outcome.py#L43) | 処理・内部補助 | 主処理と終了処理の結果を統合し表示用payloadと終了コードを生成 |

### `commands/parser.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_CliArgumentParser](../../../src/image_downloader/commands/parser.py#L25) | 処理・内部補助 | 構文解析エラーをアプリケーションの引数診断へ統一 |

### `commands/plugin.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PluginCommandHandler](../../../src/image_downloader/commands/plugin.py#L27) | 処理・内部補助 | プラグインの一覧・導入・信頼・失効・削除をCLIから実行 |

### `commands/prepared.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ConfigurationArguments](../../../src/image_downloader/commands/prepared.py#L17) | データ型 | 設定選択の共通CLI入力 |
| [SiteArguments](../../../src/image_downloader/commands/prepared.py#L29) | データ型 | サイト選択の共通CLI入力 |
| [DownloadOutputArguments](../../../src/image_downloader/commands/prepared.py#L36) | データ型 | 出力設定の共通CLI入力 |
| [DownloadArguments](../../../src/image_downloader/commands/prepared.py#L46) | データ型 | download固有CLI入力 |
| [InspectArguments](../../../src/image_downloader/commands/prepared.py#L55) | データ型 | inspect固有CLI入力 |
| [WorkflowArguments](../../../src/image_downloader/commands/prepared.py#L62) | データ型 | workflow固有CLI入力 |
| [DoctorArguments](../../../src/image_downloader/commands/prepared.py#L73) | データ型 | doctor固有CLI入力 |
| [ConfigArguments](../../../src/image_downloader/commands/prepared.py#L82) | データ型 | config固有CLI入力 |
| [PluginArguments](../../../src/image_downloader/commands/prepared.py#L91) | データ型 | plugin固有CLI入力 |
| [CookieArguments](../../../src/image_downloader/commands/prepared.py#L98) | データ型 | cookie固有CLI入力 |
| [StateArguments](../../../src/image_downloader/commands/prepared.py#L104) | データ型 | state固有CLI入力 |
| [VerifyArguments](../../../src/image_downloader/commands/prepared.py#L112) | データ型 | verify固有CLI入力 |
| [PreparedCommand](../../../src/image_downloader/commands/prepared.py#L164) | データ型 | 解析・検証済みコマンドと不変の引数 |
| [CommandHandler](../../../src/image_downloader/commands/prepared.py#L177) | Protocol | コマンドハンドラーの実行契約 |

### `commands/state.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [StateCommandHandler](../../../src/image_downloader/commands/state.py#L37) | 処理・内部補助 | workflow状態・履歴の照会と整理をCLIから実行 |

### `commands/verify.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [VerifyCommandHandler](../../../src/image_downloader/commands/verify.py#L18) | 処理・内部補助 | ログ・workflow成果物の検証をCLIから実行 |

### `commands/workflow.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [WorkflowCommandHandler](../../../src/image_downloader/commands/workflow.py#L185) | 処理・内部補助 | workflowの計画・実行と表示をCLIから実行 |

### `configuration/layers.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ConfigurationLayer](../../../src/image_downloader/configuration/layers.py#L34) | データ型 | 設定候補レイヤーの役割・場所・状態 |
| [ResolvedApplicationConfig](../../../src/image_downloader/configuration/layers.py#L43) | データ型 | 解決済み設定とレイヤー・値の由来 |

### `configuration/models.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [StrictModel](../../../src/image_downloader/configuration/models.py#L42) | 設定・検証モデル | 未知キーを拒否する設定モデルの基底 |
| [Profile](../../../src/image_downloader/configuration/models.py#L46) | 設定・検証モデル | プロファイル設定 |
| [Output](../../../src/image_downloader/configuration/models.py#L57) | 設定・検証モデル | 出力名・形式・既存ファイル方針・出力lock設定 |
| [Media](../../../src/image_downloader/configuration/models.py#L90) | 設定・検証モデル | 画像検証・MIME・画素数上限設定 |
| [ConsoleLogging](../../../src/image_downloader/configuration/models.py#L97) | 設定・検証モデル | コンソールログ設定 |
| [Logging](../../../src/image_downloader/configuration/models.py#L101) | 設定・検証モデル | ログと安全に表示可能なURL要素の設定 |
| [Network](../../../src/image_downloader/configuration/models.py#L122) | 設定・検証モデル | HTTPの並列数・timeout・retry・pool・応答容量の設定 |
| [Email](../../../src/image_downloader/configuration/models.py#L159) | 設定・検証モデル | SMTP接続・宛先・資格情報参照設定 |
| [Notification](../../../src/image_downloader/configuration/models.py#L190) | 設定・検証モデル | 通知経路・イベント・配送方式設定 |
| [PluginDownloadPolicy](../../../src/image_downloader/configuration/models.py#L217) | 設定・検証モデル | プラグイン単位の通信・章・画像並列数と開始順序 |
| [PluginSettings](../../../src/image_downloader/configuration/models.py#L226) | 設定・検証モデル | 個別プラグインの有効化・設定・秘密情報参照 |
| [Security](../../../src/image_downloader/configuration/models.py#L247) | 設定・検証モデル | プラグイン検証方針 |
| [Storage](../../../src/image_downloader/configuration/models.py#L251) | 設定・検証モデル | プロファイルデータの絶対ルート設定 |
| [Plugins](../../../src/image_downloader/configuration/models.py#L264) | 設定・検証モデル | プラグイン格納先の絶対ルート設定 |
| [ImageProcessors](../../../src/image_downloader/configuration/models.py#L277) | 設定・検証モデル | 画像プロセッサー順序と通信メタデータ参照権限 |
| [GenericHtmlFallback](../../../src/image_downloader/configuration/models.py#L303) | 設定・検証モデル | 汎用HTML fallback設定 |
| [Fallback](../../../src/image_downloader/configuration/models.py#L307) | 設定・検証モデル | fallback全体設定 |
| [Download](../../../src/image_downloader/configuration/models.py#L311) | 設定・検証モデル | 章・画像の並列数と画像エラー継続方針 |
| [WorkflowLogging](../../../src/image_downloader/configuration/models.py#L318) | 設定・検証モデル | workflow進捗ログ設定 |
| [WorkflowHistory](../../../src/image_downloader/configuration/models.py#L322) | 設定・検証モデル | workflow履歴の保存期間と容量設定 |
| [AppConfig](../../../src/image_downloader/configuration/models.py#L327) | 設定・検証モデル | アプリケーション全設定のルートモデル |

### `configuration/normalization.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_YamlLineBreak](../../../src/image_downloader/configuration/normalization.py#L23) | Protocol | YAML改行情報の契約 |
| [_ValueShape](../../../src/image_downloader/configuration/normalization.py#L29) | データ型 | 未知キー削除に必要な設定型の構造 |
| [_LayerCleanup](../../../src/image_downloader/configuration/normalization.py#L39) | データ型 | 元ファイル確認済みの設定削除計画 |

### `credentials/plugin_secrets.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [RuntimeSecrets](../../../src/image_downloader/credentials/plugin_secrets.py#L13) | 処理・内部補助 | プラグインに許可された秘密情報の参照を解決 |

### `diagnostics.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [Diagnostic](../../../src/image_downloader/diagnostics.py#L22) | データ型 | 利用者向け診断の本文と補足情報 |

### `exceptions.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ImageFailureContext](../../../src/image_downloader/exceptions.py#L21) | データ型 | 報告済み画像エラーの段階・通信・保存先情報 |
| [ImageDownloaderError](../../../src/image_downloader/exceptions.py#L32) | 例外 | 想定内のアプリケーション例外の基底 |
| [ConfigurationError](../../../src/image_downloader/exceptions.py#L41) | 例外 | 設定エラー |
| [ArgumentError](../../../src/image_downloader/exceptions.py#L46) | 例外 | 設定解決前のCLI引数エラー |
| [WorkflowRetryTimeoutError](../../../src/image_downloader/exceptions.py#L53) | 例外 | workflow再試行の期限超過 |
| [PluginError](../../../src/image_downloader/exceptions.py#L58) | 例外 | プラグインエラー |
| [UpdateCheckUnsupportedError](../../../src/image_downloader/exceptions.py#L63) | 例外 | 更新確認を提供できないプラグイン |
| [UnsupportedSiteFeatureError](../../../src/image_downloader/exceptions.py#L70) | 例外 | v3契約外のサイト機能 |
| [AuthenticationError](../../../src/image_downloader/exceptions.py#L77) | 例外 | 認証エラー |
| [SecretNotFoundError](../../../src/image_downloader/exceptions.py#L82) | 例外 | 秘密情報が存在しないエラー |
| [RequestError](../../../src/image_downloader/exceptions.py#L87) | 例外 | HTTP要求失敗の基底 |
| [HttpTransportError](../../../src/image_downloader/exceptions.py#L94) | 例外 | HTTP transportの失敗 |
| [HttpStatusError](../../../src/image_downloader/exceptions.py#L99) | 例外 | HTTP statusによる失敗 |
| [RedirectPolicyError](../../../src/image_downloader/exceptions.py#L109) | 例外 | redirect方針違反 |
| [ResponseSizeLimitError](../../../src/image_downloader/exceptions.py#L130) | 例外 | HTTP応答の容量超過 |
| [ImageProcessingError](../../../src/image_downloader/exceptions.py#L148) | 例外 | 取得済み画像の加工失敗の基底 |
| [ImageDecodeError](../../../src/image_downloader/exceptions.py#L155) | 例外 | 画像decode失敗 |
| [UnsupportedImageFormatError](../../../src/image_downloader/exceptions.py#L160) | 例外 | 未対応画像形式 |
| [ImageContentTypeError](../../../src/image_downloader/exceptions.py#L169) | 例外 | 不正な画像Content-Type |
| [ImageMimeMismatchError](../../../src/image_downloader/exceptions.py#L174) | 例外 | MIMEと画像内容の不一致 |
| [ImageDimensionLimitError](../../../src/image_downloader/exceptions.py#L179) | 例外 | 画像画素数の上限超過 |
| [ImageWorkerError](../../../src/image_downloader/exceptions.py#L184) | 例外 | 画像ワーカープロセスの失敗 |
| [ImageProcessorClosedError](../../../src/image_downloader/exceptions.py#L189) | 例外 | 終了済み画像processorの利用 |
| [PathLengthDiagnostic](../../../src/image_downloader/exceptions.py#L194) | 列挙型 | パス長診断の種別 |
| [StorageError](../../../src/image_downloader/exceptions.py#L200) | 例外 | 保存関連エラーの基底 |
| [WorkflowPlanLogError](../../../src/image_downloader/exceptions.py#L206) | 例外 | workflow計画ログの保存失敗 |
| [OutputAllocationError](../../../src/image_downloader/exceptions.py#L211) | 例外 | 出力先割当ての失敗 |
| [ExistingFileConflictError](../../../src/image_downloader/exceptions.py#L216) | 例外 | 既存ファイルを保護するerror方針による衝突 |
| [UpdateStateError](../../../src/image_downloader/exceptions.py#L228) | 例外 | 更新状態の読取り・schemaエラー |
| [StorageSafetyError](../../../src/image_downloader/exceptions.py#L233) | 例外 | 管理ルート逸脱などの安全性違反 |
| [InterProcessLockError](../../../src/image_downloader/exceptions.py#L240) | 例外 | プロセス間lockの安全な取得・解放の失敗 |
| [WorkflowExecutionError](../../../src/image_downloader/exceptions.py#L247) | 例外 | 部分結果と原因を保持するworkflow停止例外 |
| [WorkflowPlanError](../../../src/image_downloader/exceptions.py#L259) | 例外 | 部分計画と原因を保持する計画失敗 |
| [WorkflowCancelledError](../../../src/image_downloader/exceptions.py#L271) | 例外 | 結果を保持するworkflowキャンセル |
| [WorkflowPlanCancelledError](../../../src/image_downloader/exceptions.py#L279) | 例外 | 部分計画を保持する計画キャンセル |
| [ErrorCatalogEntry](../../../src/image_downloader/exceptions.py#L295) | データ型 | 公開例外のコード・理由・属性の契約 |
| [ErrorInfo](../../../src/image_downloader/exceptions.py#L359) | データ型 | イベントと機械出力で共有する安全なエラー情報 |

### `media/artifact_pipeline.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ArtifactPipeline](../../../src/image_downloader/media/artifact_pipeline.py#L53) | 処理・内部補助 | サイト加工→入力検証→形式変換→プロセッサー→最終検証の順序を管理 |

### `media/image_processor.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ImageProcessor](../../../src/image_downloader/media/image_processor.py#L46) | 処理・内部補助 | Pillowによる検査・変換をサービス所有の常駐ワーカープロセスで実行 |

### `media/processor_chain.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PreparedProcessor](../../../src/image_downloader/media/processor_chain.py#L21) | データ型 | 構築済みプロセッサーと設定・実行lock |
| [OperationProcessorChain](../../../src/image_downloader/media/processor_chain.py#L30) | 処理・内部補助 | ダウンロード単位のプロセッサー生成・検証・終了 |

### `models.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [RequestSpec](../../../src/image_downloader/models.py#L43) | データ型 | HTTP要求の仕様 |
| [RequestResponse](../../../src/image_downloader/models.py#L66) | データ型 | HTTP応答のURL・status・headers・本文 |
| [ImageFetchRequest](../../../src/image_downloader/models.py#L77) | データ型 | 解決済み画像要求と加工用プラグインデータ |
| [ImageRequestResolutionStatus](../../../src/image_downloader/models.py#L94) | 列挙型 | 画像要求検査の状態列挙 |
| [ImageRequestResolutionFailure](../../../src/image_downloader/models.py#L103) | データ型 | 画像要求解決失敗の診断DTO |
| [ImageRequestResolution](../../../src/image_downloader/models.py#L119) | データ型 | 画像1件の要求解決・プレビュー結果 |
| [TransportCookie](../../../src/image_downloader/models.py#L181) | データ型 | 送信されたCookieの名前と値 |
| [TransportHeader](../../../src/image_downloader/models.py#L193) | データ型 | 準備されたHTTPヘッダー |
| [EffectiveRequestPreview](../../../src/image_downloader/models.py#L205) | データ型 | 送信直前のHTTP要求プレビュー |
| [TransportRequestMetadata](../../../src/image_downloader/models.py#L228) | データ型 | 実際に送信したHTTP要求の情報 |
| [ImageTransportMetadata](../../../src/image_downloader/models.py#L245) | データ型 | 画像取得時の初回・最終要求と応答のメタデータ |
| [ImageSaveOptions](../../../src/image_downloader/models.py#L273) | データ型 | 画像保存形式とエンコード設定 |
| [ImageResource](../../../src/image_downloader/models.py#L285) | データ型 | 画像locator・ID・取得条件・加工情報・保存指定 |
| [Chapter](../../../src/image_downloader/models.py#L308) | データ型 | 章情報と画像一覧 |
| [DownloadManifest](../../../src/image_downloader/models.py#L323) | データ型 | 作品情報と章一覧の取得計画 |
| [ManifestInspectionResult](../../../src/image_downloader/models.py#L345) | データ型 | manifestと任意の画像要求検査結果 |
| [ImageArtifact](../../../src/image_downloader/models.py#L376) | データ型 | 画像バイト列・MIME・拡張子・加工履歴 |
| [FailureKind](../../../src/image_downloader/models.py#L395) | 列挙型 | 画像失敗段階の列挙 |
| [ImageFailure](../../../src/image_downloader/models.py#L402) | データ型 | 画像1件の分類済み失敗 |
| [ImageOutcomeKind](../../../src/image_downloader/models.py#L414) | 列挙型 | 画像の保存・skip・失敗の結果種別 |
| [ImageOutcome](../../../src/image_downloader/models.py#L421) | データ型 | 画像1件の最終結果と保存先・失敗 |
| [ChapterResult](../../../src/image_downloader/models.py#L429) | データ型 | 章と画像結果の組 |
| [DownloadResult](../../../src/image_downloader/models.py#L438) | データ型 | ダウンロード全体の章結果・保存・skip・失敗・付随ファイル |
| [UpdateCandidate](../../../src/image_downloader/models.py#L472) | データ型 | 更新候補のURL・ID・revision |
| [UpdateChangeKind](../../../src/image_downloader/models.py#L478) | 列挙型 | 追加・変更・削除の差分種別 |
| [UpdateChange](../../../src/image_downloader/models.py#L485) | データ型 | 更新差分1件 |
| [UpdateSnapshot](../../../src/image_downloader/models.py#L493) | データ型 | 更新候補全体と確認時刻 |
| [UpdateResult](../../../src/image_downloader/models.py#L503) | データ型 | 更新確認操作の差分結果 |
| [WorkflowImageResult](../../../src/image_downloader/models.py#L514) | データ型 | workflow内の画像結果・保持・試行状態 |
| [WorkflowAttemptResult](../../../src/image_downloader/models.py#L525) | データ型 | workflow内の取得試行結果 |
| [WorkflowRoundResult](../../../src/image_downloader/models.py#L537) | データ型 | workflow周回ごとの更新確認・選択・停止結果 |
| [WorkflowItemResult](../../../src/image_downloader/models.py#L552) | データ型 | workflow対象URLごとの結果と試行履歴 |
| [WorkflowPlanItem](../../../src/image_downloader/models.py#L566) | データ型 | workflow計画の候補と選択理由 |
| [WorkflowPlanResult](../../../src/image_downloader/models.py#L576) | データ型 | workflow計画全体の結果 |
| [WorkflowLogResult](../../../src/image_downloader/models.py#L597) | データ型 | workflowログの出力先・保存成否 |
| [WorkflowResult](../../../src/image_downloader/models.py#L613) | データ型 | workflow全体の取得・周回・停止・履歴結果 |
| [WorkflowRunRecord](../../../src/image_downloader/models.py#L642) | データ型 | 永続化されたworkflow実行の記録 |
| [WorkflowStateItem](../../../src/image_downloader/models.py#L657) | データ型 | workflow候補と完了状態 |
| [WorkflowStateView](../../../src/image_downloader/models.py#L663) | データ型 | workflow状態と最新履歴の参照結果 |
| [WorkflowPruneResult](../../../src/image_downloader/models.py#L676) | データ型 | 履歴整理の削除対象と容量結果 |
| [AdditionalFileHookPoint](../../../src/image_downloader/models.py#L688) | 列挙型 | 付随ファイル処理のフック時点 |
| [AdditionalFileSpec](../../../src/image_downloader/models.py#L699) | データ型 | 付随ファイルのID・相対パス・取得要求またはデータ |
| [AdditionalFileHookContext](../../../src/image_downloader/models.py#L707) | データ型 | 付随ファイルフックに渡す現在の処理情報 |
| [AdditionalFileReceiveResult](../../../src/image_downloader/models.py#L723) | データ型 | 付随ファイルの受信結果 |
| [AdditionalFileSaveResult](../../../src/image_downloader/models.py#L733) | データ型 | 付随ファイルの保存結果 |
| [AdditionalFileOutcome](../../../src/image_downloader/models.py#L744) | データ型 | 付随ファイル処理の段階・状態・診断結果 |

### `observability/chapter_reporter.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ChapterReporter](../../../src/image_downloader/observability/chapter_reporter.py#L23) | 処理・内部補助 | 画像の完了順を調整して章の結果とログを集計・確定 |

### `observability/events.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [EventName](../../../src/image_downloader/observability/events.py#L21) | 列挙型 | 処理・失敗・通知イベント名の列挙 |
| [EventPayload](../../../src/image_downloader/observability/events.py#L82) | データ型 | 安全化されたイベントデータ |
| [EventBus](../../../src/image_downloader/observability/events.py#L104) | 処理・内部補助 | イベントの購読・発火と監視側失敗の処理 |

### `observability/log_sinks.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [LogRecord](../../../src/image_downloader/observability/log_sinks.py#L20) | データ型 | ログ本文・章・補足データ |
| [ChapterFailureRecord](../../../src/image_downloader/observability/log_sinks.py#L31) | データ型 | 章の分類済み画像失敗 |
| [LogSink](../../../src/image_downloader/observability/log_sinks.py#L47) | 処理・内部補助 | ログ出力先の基底 |
| [ChapterFileSink](../../../src/image_downloader/observability/log_sinks.py#L55) | 処理・内部補助 | 章ログのファイル出力 |
| [DebugFileSink](../../../src/image_downloader/observability/log_sinks.py#L82) | 処理・内部補助 | 詳細デバッグログのファイル出力 |
| [ConsoleSink](../../../src/image_downloader/observability/log_sinks.py#L93) | 処理・内部補助 | コンソールへのログ出力 |

### `observability/logging.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_CapturedPythonLogHandler](../../../src/image_downloader/observability/logging.py#L95) | 処理・内部補助 | 標準loggingの記録をアプリ側へ収集 |
| [DownloadLogger](../../../src/image_downloader/observability/logging.py#L126) | 処理・内部補助 | 機密情報を安全化し、章ログ・debug・Pythonログを統括 |

### `observability/notification_delivery.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_PartialRecipientRefusalError](../../../src/image_downloader/observability/notification_delivery.py#L77) | 例外 | SMTP宛先の一部拒否を表現する内部例外 |
| [NotificationSender](../../../src/image_downloader/observability/notification_delivery.py#L92) | Protocol | 通知配送の契約 |
| [DesktopNotificationSender](../../../src/image_downloader/observability/notification_delivery.py#L110) | 処理・内部補助 | デスクトップ通知の配送 |
| [EmailNotificationSender](../../../src/image_downloader/observability/notification_delivery.py#L121) | 処理・内部補助 | メール通知の配送 |

### `observability/notifications.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [NotificationService](../../../src/image_downloader/observability/notifications.py#L42) | 処理・内部補助 | 対象イベントを集約し操作終了時に通知 |

### `observability/scope.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [OperationDiagnosticsScope](../../../src/image_downloader/observability/scope.py#L13) | 処理・内部補助 | 操作ごとの診断確定・通知flush・Pythonログhandler解除 |

### `output/output_allocator.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [OutputFormatContext](../../../src/image_downloader/output/output_allocator.py#L28) | データ型 | 出力パス展開用の不変な作品・章・画像情報 |
| [OutputAllocation](../../../src/image_downloader/output/output_allocator.py#L65) | データ型 | 予約済み出力パスのcommit・abort管理 |
| [OutputAllocator](../../../src/image_downloader/output/output_allocator.py#L98) | 処理・内部補助 | 命名規則・衝突・既存ファイル方針に沿って保存先を割当て |

### `output/output_lock.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [OutputDirectoryLocks](../../../src/image_downloader/output/output_lock.py#L16) | 処理・内部補助 | 出力先のlockパス生成と非同期の排他区間 |

### `plugins/builtin.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_ImageParser](../../../src/image_downloader/plugins/builtin.py#L59) | 処理・内部補助 | HTMLから画像・見出しなどを抽出する内部parser |
| [GenericHtmlPlugin](../../../src/image_downloader/plugins/builtin.py#L112) | 処理・内部補助 | 通常の公開HTMLギャラリーを扱う組込みfallbackサイトプラグイン |

### `plugins/format_values.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PluginFormatValueParticipant](../../../src/image_downloader/plugins/format_values.py#L16) | データ型 | 出力名用の値を提供するプラグインと関連設定 |

### `plugins/html_encoding.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_MetaEncodingParser](../../../src/image_downloader/plugins/html_encoding.py#L32) | 処理・内部補助 | HTML meta宣言から文字コードを検出 |

### `plugins/lifecycle.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PluginDiagnostic](../../../src/image_downloader/plugins/lifecycle.py#L39) | データ型 | プラグイン検出・ロードの診断 |
| [_RecordSourceBinding](../../../src/image_downloader/plugins/lifecycle.py#L47) | 処理・内部補助 | 検証済みソースhashの内部関連付け |
| [PluginRecord](../../../src/image_downloader/plugins/lifecycle.py#L54) | データ型 | 検証済みプラグインの不変メタデータ |
| [DiscoveredPlugin](../../../src/image_downloader/plugins/lifecycle.py#L96) | データ型 | 発見されたプラグイン候補 |
| [PluginDiscoveryResult](../../../src/image_downloader/plugins/lifecycle.py#L103) | データ型 | 検出候補と診断の集合 |
| [PluginDiscovery](../../../src/image_downloader/plugins/lifecycle.py#L108) | 処理・内部補助 | ディレクトリからmanifestを発見 |
| [PluginVerificationResult](../../../src/image_downloader/plugins/lifecycle.py#L165) | データ型 | 検証済みrecord・catalog・診断の集合 |
| [PluginManifestVerifier](../../../src/image_downloader/plugins/lifecycle.py#L171) | 処理・内部補助 | strict・warn・offの信頼方針を適用 |
| [PluginRegistry](../../../src/image_downloader/plugins/lifecycle.py#L234) | 処理・内部補助 | 検証済みrecordの読取り専用一覧と検索 |
| [_LoadedPlugin](../../../src/image_downloader/plugins/lifecycle.py#L256) | データ型 | ロード済みclassと隔離namespaceの対応 |
| [PluginClassLoader](../../../src/image_downloader/plugins/lifecycle.py#L261) | 処理・内部補助 | クラスのimport・生成・namespace解放を所有 |

### `plugins/management.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PluginUninstallResult](../../../src/image_downloader/plugins/management.py#L33) | データ型 | プラグイン削除時のディレクトリ・catalog削除結果 |

### `plugins/plugin_catalog.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PluginCatalog](../../../src/image_downloader/plugins/plugin_catalog.py#L50) | 処理・内部補助 | 信頼catalogの読込み・検索・更新・削除 |

### `plugins/plugin_invoker.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PluginInvoker](../../../src/image_downloader/plugins/plugin_invoker.py#L43) | 処理・内部補助 | プラグインcallbackの呼出し・戻り値検証・例外変換・ログ |

### `plugins/plugin_manifest.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PluginManifest](../../../src/image_downloader/plugins/plugin_manifest.py#L79) | データ型 | manifest本文・署名・digest・格納先 |
| [CatalogEntry](../../../src/image_downloader/plugins/plugin_manifest.py#L95) | データ型 | 信頼catalogのID・署名鍵・版・失効・選択優先度 |

### `plugins/runtime.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [PluginSelector](../../../src/image_downloader/plugins/runtime.py#L70) | 処理・内部補助 | 有効化状態と優先度からサイトプラグインを選択 |
| [PluginRuntime](../../../src/image_downloader/plugins/runtime.py#L137) | 処理・内部補助 | 設定・検証済みrecord・loader・selectorを統括 |

### `plugins/source_loader.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_SourceContext](../../../src/image_downloader/plugins/source_loader.py#L23) | データ型 | ソース読取り時のルート・hash検証 |
| [_SourceLoader](../../../src/image_downloader/plugins/source_loader.py#L69) | 処理・内部補助 | 検証した同一ソースバイト列をcompile |
| [_NamespaceFinder](../../../src/image_downloader/plugins/source_loader.py#L82) | 処理・内部補助 | プラグインnamespace内の相対importを仲介 |

### `ports.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [RequestPort](../../../src/image_downloader/ports.py#L28) | Protocol | プラグインが利用するHTTP通信の契約 |
| [SecretProvider](../../../src/image_downloader/ports.py#L33) | Protocol | 秘密情報取得の契約 |
| [PluginExecutionContext](../../../src/image_downloader/ports.py#L37) | 処理・内部補助 | サイトプラグインに渡す設定・要求・秘密情報の限定コンテキスト |
| [PluginFormatContext](../../../src/image_downloader/ports.py#L83) | 処理・内部補助 | 出力名の値提供用コンテキスト |
| [TransformContext](../../../src/image_downloader/ports.py#L152) | 処理・内部補助 | ネットワーク・秘密情報取得機能を持たない画像加工用コンテキスト |
| [AuthFlow](../../../src/image_downloader/ports.py#L256) | Protocol | 認証適用・認証失敗検出・更新の契約 |
| [OriginScopedAuthFlow](../../../src/image_downloader/ports.py#L263) | Protocol | 認証情報送信先originを追加指定する任意契約 |
| [OutputFormatValueProvider](../../../src/image_downloader/ports.py#L270) | Protocol | 安定した出力名の値を返す任意契約 |
| [SitePlugin](../../../src/image_downloader/ports.py#L277) | Protocol | サイト検出・manifest解析・画像要求・加工などの基本契約 |
| [ConfigurableSitePlugin](../../../src/image_downloader/ports.py#L293) | Protocol | 設定に応じたサイト選択の任意契約 |
| [UpdateProvider](../../../src/image_downloader/ports.py#L307) | Protocol | 更新snapshotを返す任意契約 |
| [AdditionalFileProvider](../../../src/image_downloader/ports.py#L312) | Protocol | 付随ファイル一覧とフック時点の提供契約 |
| [AdditionalFileReceiver](../../../src/image_downloader/ports.py#L323) | Protocol | 付随ファイル受信結果callbackの契約 |
| [AdditionalFileSaveObserver](../../../src/image_downloader/ports.py#L330) | Protocol | 付随ファイル保存結果callbackの契約 |
| [ImageProcessor](../../../src/image_downloader/ports.py#L337) | Protocol | 画像プロセッサープラグインの検証・加工契約 |

### `storage/_path_limits.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_ComponentLimit](../../../src/image_downloader/storage/_path_limits.py#L17) | データ型 | OS別のパス要素長計測と短縮 |

### `storage/cookies.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [CookieStore](../../../src/image_downloader/storage/cookies.py#L29) | 処理・内部補助 | Cookieを暗号化保存し、鍵をOS keyringに管理。入出力・差分永続化も担当 |

### `storage/filesystem.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [FileSystem](../../../src/image_downloader/storage/filesystem.py#L48) | 処理・内部補助 | 管理ルート内の安全なパス・読取り・原子的な書込み |

### `storage/interprocess_lock.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_LockOpenError](../../../src/image_downloader/storage/interprocess_lock.py#L25) | 例外 | 共有違反と再試行判断用の内部例外 |
| [_LockBackend](../../../src/image_downloader/storage/interprocess_lock.py#L180) | Protocol | OS別lock操作の契約 |
| [_FcntlModule](../../../src/image_downloader/storage/interprocess_lock.py#L186) | Protocol | POSIX flockモジュールの型契約 |
| [_MsvcrtModule](../../../src/image_downloader/storage/interprocess_lock.py#L194) | Protocol | Windows lockingモジュールの型契約 |
| [_WindowsLockBackend](../../../src/image_downloader/storage/interprocess_lock.py#L201) | 処理・内部補助 | Windows用lock実装 |
| [_PosixLockBackend](../../../src/image_downloader/storage/interprocess_lock.py#L221) | 処理・内部補助 | POSIX用lock実装 |
| [InterProcessFileLock](../../../src/image_downloader/storage/interprocess_lock.py#L239) | 処理・内部補助 | 両OSでtimeout付きのプロセス間ファイル排他を提供 |

### `storage/reading.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [VerificationFileChangedError](../../../src/image_downloader/storage/reading.py#L16) | 例外 | 検証中に対象ファイルが消失・変化したことを示す例外 |

### `storage/state.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_SourceSnapshot](../../../src/image_downloader/storage/state.py#L25) | データ型 | source単位の確認時刻と更新記録 |
| [_StateDocument](../../../src/image_downloader/storage/state.py#L31) | データ型 | source別状態と旧形式記録の内部文書 |
| [UpdateState](../../../src/image_downloader/storage/state.py#L36) | 処理・内部補助 | plugin・sourceごとの更新snapshot比較と原子的永続化 |

### `storage/transactions.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [TaskSettlement](../../../src/image_downloader/storage/transactions.py#L14) | データ型 | タスクの値・失敗・待機側キャンセルを分離して返す結果 |

### `storage/workflow.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [WorkflowFeedSnapshot](../../../src/image_downloader/storage/workflow.py#L25) | データ型 | 読取り専用のfeed状態snapshot |
| [WorkflowState](../../../src/image_downloader/storage/workflow.py#L32) | 処理・内部補助 | feed選択・完了状態の保存とworkflow/feed単位の排他 |

### `storage/workflow_history.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [WorkflowHistoryStore](../../../src/image_downloader/storage/workflow_history.py#L102) | 処理・内部補助 | workflow実行履歴の保存・修正・可視記録参照・期限容量による整理 |

### `storage/workflow_history_schema.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [SummaryModel](../../../src/image_downloader/storage/workflow_history_schema.py#L11) | 設定・検証モデル | 履歴要約モデルの基底 |
| [ErrorSummary](../../../src/image_downloader/storage/workflow_history_schema.py#L15) | 設定・検証モデル | エラー要約 |
| [FailureGroup](../../../src/image_downloader/storage/workflow_history_schema.py#L25) | 設定・検証モデル | 同種失敗の集約 |
| [AdditionalFileSummary](../../../src/image_downloader/storage/workflow_history_schema.py#L34) | 設定・検証モデル | 付随ファイル処理の要約 |
| [AttemptSummary](../../../src/image_downloader/storage/workflow_history_schema.py#L56) | 設定・検証モデル | 取得試行の要約 |
| [ItemSummary](../../../src/image_downloader/storage/workflow_history_schema.py#L67) | 設定・検証モデル | 対象URLごとの要約 |
| [Counts](../../../src/image_downloader/storage/workflow_history_schema.py#L80) | 設定・検証モデル | 成功・部分成功・失敗・未処理件数 |
| [FinalCounts](../../../src/image_downloader/storage/workflow_history_schema.py#L87) | 処理・内部補助 | 削除件数を加えた最終集計 |
| [ChangeSummary](../../../src/image_downloader/storage/workflow_history_schema.py#L91) | 設定・検証モデル | 更新差分の要約 |
| [RoundSummary](../../../src/image_downloader/storage/workflow_history_schema.py#L98) | 設定・検証モデル | 周回ごとの要約 |
| [VerificationFile](../../../src/image_downloader/storage/workflow_history_schema.py#L113) | 設定・検証モデル | 検証対象ファイルのパスと結果種別 |
| [VerificationRound](../../../src/image_downloader/storage/workflow_history_schema.py#L118) | 設定・検証モデル | 周回ごとの選択確定情報 |
| [VerificationItem](../../../src/image_downloader/storage/workflow_history_schema.py#L124) | 設定・検証モデル | 対象URLの期待画像数と成果物証跡 |
| [VerificationEvidence](../../../src/image_downloader/storage/workflow_history_schema.py#L134) | 設定・検証モデル | workflow検証証跡全体 |
| [HistoryDetails](../../../src/image_downloader/storage/workflow_history_schema.py#L140) | 設定・検証モデル | 永続化する履歴詳細のschema |

### `storage/workflow_logging.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [WorkflowLogWriter](../../../src/image_downloader/storage/workflow_logging.py#L68) | 処理・内部補助 | workflowの計画・進捗をJSONLとテキストへ記録。resumeはログ追記用 |

### `transport/gateway.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [RequestGateway](../../../src/image_downloader/transport/gateway.py#L45) | 処理・内部補助 | HTTP pool・Cookie・timeout・再試行・通信並列数・間隔・応答容量・redirect検証 |

### `transport/image_requests.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [ImageRequestTransport](../../../src/image_downloader/transport/image_requests.py#L14) | Protocol | 回復callbackと通信追跡を受け取る画像取得transportの契約 |

### `transport/metadata.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [_GatewayLogFields](../../../src/image_downloader/transport/metadata.py#L28) | データ型 | 通信ログの型付き補足項目 |
| [_TransportTrace](../../../src/image_downloader/transport/metadata.py#L110) | データ型 | 実通信の初回要求・最終要求・応答を記録 |
| [ImageFetchResult](../../../src/image_downloader/transport/metadata.py#L135) | データ型 | 画像HTTP応答と通信メタデータの組 |

### `transport/operation.py`

| クラス | 種別 | 役割・目的 |
| --- | --- | --- |
| [OperationRequestGateway](../../../src/image_downloader/transport/operation.py#L42) | 処理・内部補助 | プラグイン操作単位の認証適用・認証更新・画像要求回復・preview |

## 配布プラグイン・現行サンプルのクラス

以下は本体278件の外側にある拡張実装。vendorとlegacyは除外する。

| クラス | 場所 | 役割・目的 |
| --- | --- | --- |
| ArtifactHistoryProcessor | [plugin-sources/artifact-history-processor/artifact_history_processor.py](../../../plugin-sources/artifact-history-processor/artifact_history_processor.py#L11) | 加工履歴を使うプロセッサー例 |
| ChapteredCatalogPlugin | [plugin-sources/chaptered-catalog/chaptered_catalog.py](../../../plugin-sources/chaptered-catalog/chaptered_catalog.py#L56) | 複数章を持つカタログの取得 |
| _CsrfFlow | [plugin-sources/csrf-login-gallery/csrf_login_gallery.py](../../../plugin-sources/csrf-login-gallery/csrf_login_gallery.py#L24) | CSRFトークンを利用するログイン認証フロー |
| CsrfLoginGalleryPlugin | [plugin-sources/csrf-login-gallery/csrf_login_gallery.py](../../../plugin-sources/csrf-login-gallery/csrf_login_gallery.py#L58) | CSRFログインを必要とするギャラリー |
| CursorApiGalleryPlugin | [plugin-sources/cursor-api-gallery/cursor_api_gallery.py](../../../plugin-sources/cursor-api-gallery/cursor_api_gallery.py#L39) | cursorによるAPIページング |
| GenericCssSelector | [plugin-sources/generic-css-selector/plugin.py](../../../plugin-sources/generic-css-selector/plugin.py#L25) | CSSセレクター設定による汎用サイト解析 |
| _OAuthFlow | [plugin-sources/oauth-media-api/oauth_media_api.py](../../../plugin-sources/oauth-media-api/oauth_media_api.py#L40) | OAuthによる認証適用・更新 |
| OAuthMediaApiPlugin | [plugin-sources/oauth-media-api/oauth_media_api.py](../../../plugin-sources/oauth-media-api/oauth_media_api.py#L67) | OAuthが必要なメディアAPI |
| _ListingParser | [plugin-sources/paginated-catalog/plugin.py](../../../plugin-sources/paginated-catalog/plugin.py#L29) | 一覧ページのHTML解析 |
| _ParsedChapter | [plugin-sources/paginated-catalog/plugin.py](../../../plugin-sources/paginated-catalog/plugin.py#L60) | 解析済み章情報 |
| _DetailParser | [plugin-sources/paginated-catalog/plugin.py](../../../plugin-sources/paginated-catalog/plugin.py#L66) | 詳細ページのHTML解析 |
| PaginatedCatalogSitePlugin | [plugin-sources/paginated-catalog/plugin.py](../../../plugin-sources/paginated-catalog/plugin.py#L108) | 複数ページの一覧をたどるカタログ取得 |
| PublicGalleryPlugin | [plugin-sources/public-gallery/public_gallery.py](../../../plugin-sources/public-gallery/public_gallery.py#L23) | 認証不要のギャラリー取得 |
| ResizeProcessor | [plugin-sources/resize-processor/resize_processor.py](../../../plugin-sources/resize-processor/resize_processor.py#L13) | 画像のリサイズ加工 |
| SignedCdnGalleryPlugin | [plugin-sources/signed-cdn-gallery/signed_cdn_gallery.py](../../../plugin-sources/signed-cdn-gallery/signed_cdn_gallery.py#L39) | 署名付きCDN URLを利用する取得 |
| GalleryPlugin | [examples/plugin-v3-additional-files/plugin.py](../../../examples/plugin-v3-additional-files/plugin.py#L22) | 付随ファイルの取得・保存フック例 |
| MetadataBridgeProcessor | [examples/plugin-v3-metadata-bridge/processor-plugin/metadata_bridge_processor.py](../../../examples/plugin-v3-metadata-bridge/processor-plugin/metadata_bridge_processor.py#L11) | サイトから渡されたメタデータを利用する加工例 |
| MetadataBridgeGalleryPlugin | [examples/plugin-v3-metadata-bridge/site-plugin/metadata_bridge_gallery.py](../../../examples/plugin-v3-metadata-bridge/site-plugin/metadata_bridge_gallery.py#L72) | 画像要求から加工へメタデータを渡すサイト例 |
| SamplePlugin | [examples/plugin-v3-template/sample_plugin.py](../../../examples/plugin-v3-template/sample_plugin.py#L19) | v3サイトプラグインの最小テンプレート |

## クラスを持たない重要機能

- 設定ファイルの読込み・レイヤー解決・パス解決は関数として実装されている。
- プラグインのinstall/trust/revoke/uninstall、署名・ファイルツリー検証も関数を利用している。
- `application.concurrency.bounded()` が並列処理数とタスク回収を制御する。
- ログ検証・workflow成果物検証、検証証跡作成は主に関数で実装されている。
- privacyのURL・ログ・機密情報の安全化も関数中心である。
- 関数で十分な処理にクラスを追加する必要はない。

## 追加実装案

以下は静的レビューから導いた拡張案であり、現行仕様違反と確認した不具合一覧ではない。既存機能を活用し、必要な要件に応じて導入する。

### 1. ArtifactIntegrityService / ArtifactFingerprint（優先度：高）

現状：`application/workflow_verification.py` の `_files()` は、安全な読取り・存在・空ファイルなどを確認するが、保存時の画像hashとの照合や画像decodeの再検証はしない。`ImageLedger` の結果保持も保存済み成果物の内容を再検証しない。

目的：保存後の改変・破損・欠落を検出し、検証または再取得判断に使う。

- `ArtifactFingerprint`：相対パス、最終保存バイト列のSHA-256、サイズ、schema版。
- `ArtifactIntegrityService.record()`：最終加工結果の保存成功後に証跡を記録する。
- `ArtifactIntegrityService.verify()`：既存の安全な読取りを使ってhash・サイズを照合し、必要なら既存ImageProcessorでdecode確認する。
- `verify workflow` と履歴の `VerificationFile` / `VerificationEvidence` に統合する。旧履歴は証跡なしとして判定し、破損扱いしない。
- skipした既存ファイルは、取得元に対する正しさが未確認のまま成功証跡を捏造しない。
- 検証例：空でない破損、別画像への差替え、検証中の変更、証跡なしの旧履歴。

### 2. DownloadCheckpointStore / WorkflowResumeService（優先度：中〜高）

現状：`WorkflowState` は候補の完了状態を永続化する。一方、`ImageLedger` は1回のworkflow呼出し内のメモリ上の台帳であり、プロセスを再起動した後に画像単位で同じ確定結果を復元する契約はない。`WorkflowLogWriter.resume()` はログの再開である。

目的：長い取得の中断後に、完了済み画像を検証して残りだけを実行する。

- `DownloadCheckpointStore`：plugin ID/版、作品・章・画像の安定ID、処理条件、成果物の証跡、結果を原子的に保存する。
- `WorkflowResumeService.resume(run_id)`：checkpointと現在のmanifest・設定を照合し、再利用可能な結果だけImageLedgerへ復元する。
- `WorkflowHistoryStore` は閲覧・監査用途のまま活用し、checkpointの頻繁な更新を履歴保存と分ける。
- 期限付きURL・Cookie・認証情報をそのまま復元しない。現在のプラグインから画像要求を再解決する。
- 検証例：途中強制終了、加工設定やプラグイン版の変更、成果物削除、同一画像IDの重複。

### 3. ImageReusePolicy / ImageReuseDecision（優先度：中）

現状：`ImageLedger.can_retain()` はImageResourceの全体等価比較と失敗の再試行可否で判定する。画像本体、manifest/chapter、processor設定など全加工入力の一致は保証しない。保守文書でも比較条件の変更は独立した仕様変更としている。

目的：再利用判定の理由と前提条件を明示し、後から機能を追加しても判定条件を追跡できるようにする。

- `ImageReusePolicy.evaluate(previous, current, context)` → `ImageReuseDecision(reuse, reasons)`。
- 第1段階は現行の全フィールド比較・曖昧なIDの扱い・再試行可否をそのまま移す。
- 第2段階で加工設定fingerprintや明示的revision/hashを検討する。URL変化だけを安易に無視しない。
- これは同一性判定・保守性の改善であり、通信しないまま画像本体の無変更を保証するものではない。

### 4. ResourceBudget（優先度：大容量・大量並列時）

現状：RequestGatewayは1応答のbyte数と通信並列数を制限するが、本文をbytearrayに蓄積してbytesへ変換する。RequestResponseとImageArtifactはbytesを保持し、画像検査・加工は1ワーカープロセスを使う。全処理段階を通したメモリ予約はない。

目的：通信済みで加工待ちの画像を含め、同時保有するデータ量を制御する。

- `ResourceBudget.reserve(bytes)` / `release()`、画像処理待ち数の上限とbackpressure。
- 通信開始前の保守的な予約、実際の読取りに応じた計測、加工への引渡しでデッドロックしない所有権設計が必要。
- 大容量要件がある場合は、一時ファイルへ退避できるArtifactBufferを別途検討する。ただし既存bytes APIとの互換設計が必要。
- HTTP受信自体はstream読取り済みなので、「stream未対応」という問題ではない。
- 検証例：低速processor、大容量応答の同時受信、キャンセル時の予算解放。

### 5. RetryPolicy（優先度：低、方針拡張時）

現状：HTTP通信、認証更新、画像要求回復、workflow周回の再試行は既に存在する。HTTPの再試行status集合とworkflowのretryable判定は別の場所で定義されている。

目的：再試行理由・許可・上限の方針を明示する。必要なら `RetryDecision` を返す純粋関数または小さなpolicy型にする。HTTP要求の再送とworkflow全体の再実行は意味が異なるため、同一ループへ統合しない。非冪等要求の再送許可も維持する。

## 推奨順序

まず成果物の内容検証を追加し、次に必要に応じてcheckpointと再開を導入する。再利用判定の抽出は既存挙動を維持して行い、比較対象の変更は別の仕様変更として検討する。大量処理でメモリ圧迫が確認される場合はResourceBudgetを優先する。クラス追加自体を目的にしない。
