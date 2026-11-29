# プログラム全体のエラー詳細の消失経路と設計の対応範囲

調査日: 2026年11月29日。対象は現在の通常CLI全体とライブラリ内部の実行・終了経路。起動、設定、プラグイン、HTTPと認証、画像処理と保存、workflow、inspect、state、verify、管理操作、付随処理、終了までを追跡した。開発ツールは別entry pointとして区別した。[開始前の一覧](README.md)、[改修案の比較](design-options.md)から対象を拡張した調査である。

前回の構造化診断という方針は継続できる。ただし、例外へDiagnosticを付けて共通CLI描画を直すだけでは不足する。例外から結果DTOへの縮約、結果から画面や履歴への再変換、並列失敗の選択、後始末、process間転送を含める必要がある。

特に、既に安全な具体文があるのに後段で捨てる経路と、主エラーが後始末の例外に置き換わる経路がある。後者にはメッセージの改善に加え、制御フローの修正が必要になる。

## 追加確認した具体例

| 条件 | 現在の結果 | 前回案だけでは不足する点 |
| --- | --- | --- |
| network.request_concurrency=0でworkflow dry-run | JSONのexecution.errorには具体的な制約文とfield/行列があるが、通常表示とresult.stop_errorはconfiguration is invalid | 通常workflow描画が共通rendererを迂回し、結果DTOも縮約する |
| パス長診断のImageFailureをJSONへ変換 | 短縮方法を説明する安全なmessageが、storage operation failedへ上書きされる | 最終トップレベル例外だけでなく、failuresのprojectionも直す必要がある |
| byte上限・未対応画像形式・redirect先を持つ例外 | limit_bytes/image_format/redirect_urlは例外の属性として存在しても、共通ErrorInfoとトップレベルJSONへ写されない | 文面だけでなく専用属性のprojectionも必要。値は公開規則で検証する |
| inspectで診断付きConfigurationErrorが発生 | 解決失敗結果はcode/reason/exception/phaseだけになる | 例外ではなく結果として返るため、DTOと個別のJSON描画を拡張する必要がある |
| site本体とgateway closeの二重故障 | 本体ConfigurationErrorがcloseのRuntimeErrorに置換され、最終codeもunexpected_runtime_errorへ変わる | 主・副の失敗を別保持する制御フローが必要 |
| writeとallocation abortの二重故障 | 書込みOSErrorがabortのRuntimeErrorに置換される | 同上。通常のabortは予約処理であり、例外的な二重故障を注入して確認した |
| 複数jobまたはresourceの失敗 | 代表一件だけを伝播し、他の失敗を構造化結果として返さない | cause-chainに加えpeer/cleanupの集合が必要 |
| Diagnostic付き例外をpickle | cannot pickle 'mappingproxy' object | process転送に適した診断形式が必要。現行の通常workerが常にこの例外を投げるという意味ではない |
| 保存用ErrorSummaryへdiagnosticを追加 | extra_forbiddenで拒否される | 追加fieldに合わせて永続schemaと読込み互換も更新する必要がある |

二重故障は実関数に模擬依存を渡して確認したものであり、実ファイルの破損や実ネットワーク障害を発生させたものではない。元の例外はPythonのcontextに残る場合があるが、現在の画面・JSONはそのcontextを辿らない。

## 対応範囲の記号

| 記号 | 前回案との関係 | 必要な対応 |
| --- | --- | --- |
| D | 前回B/Cの発生元の診断で対応できる | 安全なkind・引数・文面を生成する |
| S | Cの方向性で対応できるが結果の設計を追加する必要がある | 例外から独立した安全な診断snapshotをDTOへ保持する |
| R | 最終表示を共通化する対象の追加が必要 | 通常表示、JSON、nested failures、workflow/state/inspect等を同じ規則で描画する |
| W | 転送と保存の追加設計が必要 | pickle/JSON codec、schema、集約、旧形式との互換を扱う |
| M | 原因の単純な伝播だけでは不足する | 主エラー・因果・並列peer・cleanup・復旧を分けて保持する |
| N | best effortの性質を維持する別経路が必要 | 診断失敗自身を再throwせず、独立したnoticeへ記録する |
| F | 詳細の抑制やfallbackが意図された箇所 | 生本文を復活させず、必要な安全な分類のみを補う |
| B | 通常の診断モデルの外側にある境界 | bootstrap、最終出力、process異常終了等を別に扱う |

## 消失経路と設計の対応表

通常CLIの到達経路と共有ライブラリの検出条件を種類ごとにまとめた。同じ関数を複数の操作が使う場合は一項目へ統合している。Dを付けるだけでその行のすべてが直るわけではなく、併記したS/R/W/M/N等も必要である。


### 開始と設定と管理コマンド

| 項目 | 処理 | 消える情報または経路 | 対応範囲 | 追加対応 | 主な発生元 |
| --- | --- | --- | --- | --- | --- |
| L01 | 引数解析と設定解決 | 具体文付きの経路もあるが、パス・未知ID・重複等は固定文へ。入力不正を安全な一文へ統合するものもある | D / R | 前回97項目を継続対象にする。下位のOS理由は型付けして補足 | [commands/errors.py:25](../../../src/image_downloader/commands/errors.py#L25) |
| L02 | config init/profile init/migrateのファイル作成と移行 | 既存ファイル・移行先競合・I/O失敗がConfigurationErrorまたは未知例外となり、具体文が消える | D | 操作種別・競合・アクセス・移行段階を安全な診断にする | [configuration/migration.py:317](../../../src/image_downloader/configuration/migration.py#L317) |
| L03 | plugin install/trust/revoke/uninstall | 不在・重複配置・catalog不整合・検証・publication失敗の内部説明がC/Pへ。発見時の不正unitをcontinueする経路もある | D / N | 既知の条件を種別化し、スキップした候補を関連診断として保持 | [plugins/management.py:303](../../../src/image_downloader/plugins/management.py#L303) |
| L04 | Cookie import/exportとブラウザーimport | ChromeImportFailureという安全なenumがあるのに、最終CLIはauthentication failedへ。dependency_missingとsource_accessも同じ表示 | D / S | 既存enumを診断へ写す。ブラウザーDB・鍵・依存ライブラリの生本文は出さない | [storage/browser_cookies.py:35](../../../src/image_downloader/storage/browser_cookies.py#L35) |
| L05 | credential/vault操作と暗号化Cookie読書き | VaultErrorは複数の安全なcodeを既に持つ。一方Cookieの一般AuthenticationErrorやパス検査のConfigurationErrorは包括化 | D / F | 既存vault分類を維持し、操作段階を補足。暗号内部や鍵の原文は復元しない | [credentials/vault.py:87](../../../src/image_downloader/credentials/vault.py#L87) |

### 取得と画像処理と保存

| 項目 | 処理 | 消える情報または経路 | 対応範囲 | 追加対応 | 主な発生元 |
| --- | --- | --- | --- | --- | --- |
| L06 | HTTPリトライと認証更新とredirect | transportの下位型・最後の失敗・試行回数、個別の認証やredirect理由が短縮。最終エラーだけが残る | D / M | 既知原因の診断と試行要約を捕捉時に保持。既存のretry判定は変えない | [transport/gateway.py:192](../../../src/image_downloader/transport/gateway.py#L192) |
| L07 | create_image_request/recover/transform/image_save_options等のhook | 任意例外をplugin hook failedへ包み、最後にplugin operation failedへ。ID・hook・契約違反が消える | D / S | 前回のhook対応を画像取得後の全hookにも適用 | [plugins/plugin_invoker.py:102](../../../src/image_downloader/plugins/plugin_invoker.py#L102) |
| L08 | 画像fetch/process/saveの一般例外 | RequestError/ImageProcessingError/StorageErrorへ分類し、さらにErrorInfoへ。元の原因は例外チェーンだけに残る | D / S | stageと安全なOS/HTTP/画像原因を分類前にsnapshot化 | [application/image_executor.py:94](../../../src/image_downloader/application/image_executor.py#L94) |
| L09 | 通常downloadとworkflowの画像失敗 | workflowは一部のunexpected例外をoriginalで扱うため、同じ画像処理原因でもコードや表示経路が異なる | S / R | 診断を双方で保持しつつ、fatal判定とコード選択は既存規則を維持 | [application/image_executor.py:151](../../../src/image_downloader/application/image_executor.py#L151) |
| L10 | 空画像・不正MIME・MIME不一致・画素数上限 | クラスの分類は残るが、空本文かdecode不良か、どの上限・MIMEが問題か等の情報は不足 | D / W | 安全な検出種別・数値をproducerで保持。画像本文や任意ヘッダーは載せない | [media/artifact_pipeline.py:295](../../../src/image_downloader/media/artifact_pipeline.py#L295) |
| L11 | Pillowのverify/load/describe/encode | 複数操作の一般例外をinvalid image data/cannot determine image dimensionsへ包む。最後はimage data cannot be decoded | D / W | worker内で処理段階と既知の原因型を分類。encode失敗までdecode分類となる現行挙動の変更は別判断 | [media/image_processor.py:148](../../../src/image_downloader/media/image_processor.py#L148) |
| L12 | 画像worker processの故障 | BrokenProcessPoolをImageWorkerErrorへ変換。初期化・異常終了等の詳細は失われる。remote tracebackは型付きcauseの代用にならない | W / B | 取得可能なworker段階を安全なwireデータで返す。突然のkillの内部理由は保証しない | [media/image_processor.py:125](../../../src/image_downloader/media/image_processor.py#L125) |
| L13 | 出力オプション・EXIF・形式や拡張子の不整合 | 画像worker内のConfigurationError本文がCLIで包括化 | D / W | 設定値を無条件転載せず、既知の形式・field・制約をsnapshot化 | [media/image_processor.py:286](../../../src/image_downloader/media/image_processor.py#L286) |
| L14 | 保存先・lock・名前衝突・disk full等 | OS例外をStorageErrorへまとめる経路と、StorageSafetyError/lock専用コードの内部理由が消える経路がある | D / S | write/flush/fsync/publish/lock等の段階と既知errnoを保持 | [output/output_writer.py:49](../../../src/image_downloader/output/output_writer.py#L49) |
| L15 | 原子的publication後の一時link削除失敗 | file was published but its temporary link could not be removedがstorage_safety_errorの一般文になり、既に公開済みという事実も見えにくい | D / S | published/uncommitted/unknown等の確定した状態を安全な診断に含める。保存結果を診断都合で変更しない | [storage/filesystem.py:140](../../../src/image_downloader/storage/filesystem.py#L140) |

### 結果データと画面と履歴への変換

| 項目 | 処理 | 消える情報または経路 | 対応範囲 | 追加対応 | 主な発生元 |
| --- | --- | --- | --- | --- | --- |
| L16 | 共通ErrorInfoと画像失敗DTOへの変換 | Diagnosticを参照せずErrorInfoからImageFailureを生成。具体文を失うほか、limit_bytes/image_format/redirect_url等は共通ErrorInfoにも入らない | D / S | 既知属性を安全な診断へ写し、ImageFailureにもsnapshotを運ぶ | [application/image_executor.py:364](../../../src/image_downloader/application/image_executor.py#L364) |
| L17 | downloadのJSON failures | ImageFailure.messageを使用せずcodeからmessageを再作成。既存の安全なパス長の対処文さえ消える | S / R | 任意のmessageをそのまま採用せず、検証済みsnapshotから再描画する | [commands/download_payload.py:13](../../../src/image_downloader/commands/download_payload.py#L13) |
| L18 | workflow内の画像・attempt JSON | 同じく_failure_payloadでcodeからmessageを作り直す | S / R | downloadと共通の安全な失敗描画を使う | [commands/workflow.py:57](../../../src/image_downloader/commands/workflow.py#L57) |
| L19 | workflowのitem/round/attempt/stop/plan | error_info_forへの縮約を複数箇所で行い、例外から離れた時点で具体文と原因を失う | S | 各結果DTOへsnapshotを保存。例外オブジェクトを長期保持しない | [application/workflow.py:338](../../../src/image_downloader/application/workflow.py#L338) |
| L20 | workflowとdry-runの通常表示 | stop_error.reasonを印字しtext_handles_errorで共通描画を抑止。既にあるDiagnosticでも通常表示は包括化しうる | R / S | 特別描画も共通の診断rendererを使用。top-level errorとnested stop_errorを一致させる | [commands/workflow.py:320](../../../src/image_downloader/commands/workflow.py#L320) |
| L21 | inspectのcreate_image_request/effective_request失敗 | ImageRequestResolutionFailureにはcode/reason/exception/phaseしかなく、具体文・field・sourceが入らない | S / R | failure DTOと_failure_jsonの両方を拡張。全体例外のrendererだけでは直らない | [application/inspection.py:31](../../../src/image_downloader/application/inspection.py#L31) |
| L22 | 付随ファイルのhook/受信/保存/read/callback | ErrorInfoへ縮約してAdditionalFileOutcomeに残す。主処理を継続するためexecution.errorには出ない | S / N | 付随処理のsnapshotを結果へ保持。主処理の成否や継続方針を維持 | [application/additional_files.py:102](../../../src/image_downloader/application/additional_files.py#L102) |
| L23 | workflow履歴のfailure_groups | kind/code/status/URL/path等で集約し、message・原因種別・hookを保持しない。別原因が一群になる場合がある | S / W | 診断のkindと公開引数から安定した集約キーを作り、件数と必要な例を保存 | [application/workflow_reporting.py:147](../../../src/image_downloader/application/workflow_reporting.py#L147) |
| L24 | workflow-history.jsonの厳密なschema | ErrorSummary等はextra=forbid。診断fieldを付け足すだけでは読込みで拒否される | W | schema・読書き・旧形式互換・サイズ制限を同時に設計。旧messageを信頼済み本文として復活させない | [storage/workflow_history_schema.py:15](../../../src/image_downloader/storage/workflow_history_schema.py#L15) |
| L25 | state workflowの通常表示 | 保存データにmessageがあってもreasonだけを印字。JSONと通常表示が異なる | W / R | 保存データのkindと引数を検証して再描画。既存の任意messageを直接printしない | [commands/state_formatting.py:68](../../../src/image_downloader/commands/state_formatting.py#L68) |
| L26 | workflowの専用progress log | 意図的にmessageとURL/pathを除きcode/reason等だけに縮約 | W / F | 生例外を残さない規則を維持。必要なら安全なkind等のみをschema付きで追加 | [storage/workflow_logging.py:34](../../../src/image_downloader/storage/workflow_logging.py#L34) |

### 複数失敗と後始末とキャンセル

| 項目 | 処理 | 消える情報または経路 | 対応範囲 | 追加対応 | 主な発生元 |
| --- | --- | --- | --- | --- | --- |
| L27 | 並列jobが複数失敗 | boundedは全開始済みjobを回収するが、優先順で一件だけraiseし、他の例外を返さない | M | 主エラー選択を維持しpeerとして安全な他失敗を保持。すべてをcauseと呼ばない | [application/concurrency.py:33](../../../src/image_downloader/application/concurrency.py#L33) |
| L28 | 複数リソースのshutdown | 全closeを試みるが、一件だけ返して他は固定warning。CommandOutcomeも戻された一件しか構造化できない | M / N | resource別の終了reportを追加し、主・副・中断の既存優先順位を維持 | [application/shutdown.py:49](../../../src/image_downloader/application/shutdown.py#L49) |
| L29 | HTTP gatewayの複数session/client close | 複数失敗を収集しても最終的に一件だけraise | M | gateway内部からもresource別の副診断を運ぶ | [transport/gateway.py:455](../../../src/image_downloader/transport/gateway.py#L455) |
| L30 | site operation本体失敗後のgateway.close | finallyでcloseが失敗すると本体例外を置換しうる。故障注入でConfigurationErrorがRuntimeErrorに置換された | M | 安全な診断の付与だけでは不足。非致命的な後始末失敗は副次失敗として分ける制御フローが必要 | [application/site_operation.py:322](../../../src/image_downloader/application/site_operation.py#L322) |
| L31 | 画像書込み失敗後のallocation.abort | abortも失敗すると書込み例外を置換しうる。故障注入でdisk-full相当OSErrorがRuntimeErrorになった | M | 書込み失敗とabort失敗を別保持。通常abortは予約処理なので二重故障は例外的だが、置換可能性を除く | [output/output_writer.py:49](../../../src/image_downloader/output/output_writer.py#L49) |
| L32 | site/processor hookのcleanup | 主失敗がある場合はログだけ、loggerなしなら無表示。processorは最初のcleanup失敗しか伝播しない | M / N | 主失敗とcleanupの関連診断を収集。cleanupで元の結果を壊さない | [media/processor_chain.py:93](../../../src/image_downloader/media/processor_chain.py#L93) |
| L33 | 出力lock解放や一時ファイル後始末 | 主エラーを守るため副失敗をログまたはpassで抑制。副失敗の種類は失われる | M / N | 既存の主エラー保護を維持し、独立したnoticeへ安全な種類を記録 | [output/output_lock.py:33](../../../src/image_downloader/output/output_lock.py#L33) |
| L34 | 初期化途中の巻戻し | resource名付きwarningはあるが、cleanup理由や複数失敗を保存しない | M / N | construction reportへ安全な副診断を保存。新しいloggerの生成には依存しない | [application/construction.py:82](../../../src/image_downloader/application/construction.py#L82) |
| L35 | キャンセル・fatalとtransaction settlement | 一つの優先結果だけが外へ出る。取消しと書込みエラーが同時なら既存の優先順位により片方が見えなくなる | M / F | TaskSettlementの情報を安全なreportへ写す。取消しを通常失敗へ変更しない | [storage/transactions.py:67](../../../src/image_downloader/storage/transactions.py#L67) |

### ログと通知と記録の障害

| 項目 | 処理 | 消える情報または経路 | 対応範囲 | 追加対応 | 主な発生元 |
| --- | --- | --- | --- | --- | --- |
| L36 | loggerの複数sinkへの配信とclose | 失敗を集めても固定warningとなり、どのsinkがなぜ失敗したかは残らない | N / M | loggerへ再帰せず記録できる、上限付きの診断noticeを使う | [observability/logging.py:469](../../../src/image_downloader/observability/logging.py#L469) |
| L37 | logger.error_detailとcoreログ | error_detailは現在の例外本文のみをマスクし、cause-chainは辿らない。coreは例外クラス等だけ | D / N / F | 安全なsnapshotと文脈は記録可能。任意のcause本文を全ログへ展開しない | [observability/logging.py:415](../../../src/image_downloader/observability/logging.py#L415) |
| L38 | best_effortの診断書込み | 例外を捕捉し固定warningだけにするため、診断自身の安全なDiagnosticも残らない | N | 診断失敗用の独立経路を設ける。主処理への再throwで解決しない | [observability/diagnostic_safety.py:17](../../../src/image_downloader/observability/diagnostic_safety.py#L17) |
| L39 | EventBusでのpayload安全化 | error本文をREDACTED、reasonをcodeから再生成。これは現行の安全性契約 | F / N | 本文を復活させず、安全な種別・処理段階等だけを別の許可項目で扱う | [observability/events.py:130](../../../src/image_downloader/observability/events.py#L130) |
| L40 | event observerの失敗 | observerの例外を吸収し、loggerがなければ無表示。observerログ自体の失敗も抑制 | N / F | observer隔離を維持して件数・event・安全な種類をnoticeへ | [observability/events.py:178](../../../src/image_downloader/observability/events.py#L178) |
| L41 | 通知の送信失敗 | 一般失敗はFalseと安全化event/coreログへ。SMTP拒否は専用診断が既にある。他のtimeout/TLS/資格情報等は弱い | N / D / F | 送信channelと安全な失敗分類を保存。受信者・認証値・SMTP生応答を表示しない | [observability/notifications.py:201](../../../src/image_downloader/observability/notifications.py#L201) |
| L42 | workflow history保存・修正の失敗 | 原因を捕捉してhistory_saved=falseと固定warningだけに置換 | N / W | 保存先役割・operation・既知OS分類をnoticeへ。workflowの成否は維持 | [application/workflow_recording.py:34](../../../src/image_downloader/application/workflow_recording.py#L34) |
| L43 | progress log作成・append・flush・fsyncの失敗 | jsonl/text別のwarningは残るが原因は失う。残存sinkへrecording_failedを追記する設計はある | N / W | 既存のsink独立性に安全な原因種別を追加。全sink不通なら外部出力を保証しない | [storage/workflow_logging.py:92](../../../src/image_downloader/storage/workflow_logging.py#L92) |
| L44 | workflow planファイル保存失敗 | 任意例外をWorkflowPlanLogErrorへ包み、具体的なOS理由を失う | D / S | 既知OS分類と計画保存段階を保持。必須plan保存の失敗という既存の停止方針を維持 | [storage/workflow_logging.py:144](../../../src/image_downloader/storage/workflow_logging.py#L144) |

### 永続データと検証と別の実行境界

| 項目 | 処理 | 消える情報または経路 | 対応範囲 | 追加対応 | 主な発生元 |
| --- | --- | --- | --- | --- | --- |
| L45 | state/historyの読込みとschema違反 | I/O・文字コード・JSON・時刻・schema不正をUpdateStateErrorへまとめ、CLIでも包括文へ | D / W | 保存データの値を出さず、読込み・構文・バージョン・構造等を分類 | [storage/workflow_history.py:128](../../../src/image_downloader/storage/workflow_history.py#L128) |
| L46 | verify logs/workflow | 例外をunreadable_or_changed等のissueに変換。履歴取得失敗もworkflow_history_unreadableとなる | S / R / F | passed/failed/indeterminateを維持して、既知の安全な下位issueを補足 | [application/log_verification.py:134](../../../src/image_downloader/application/log_verification.py#L134) |
| L47 | plugin installの復旧とuninstallのrollback | 復旧失敗が固定warningまたは成功確定処理に吸収される。uninstallのrollback失敗は元の失敗を置換しうる | M / N | 復旧状態と主副診断を別保持。確定済みcommitを診断都合で失敗へ戻さない | [plugins/install_transaction.py:123](../../../src/image_downloader/plugins/install_transaction.py#L123) |
| L48 | workerへの診断データの直送 | 現在のDiagnostic.detailsはMappingProxyType。診断付き例外のpickleはTypeErrorとなるため、そのままprocessへ広げられない | W | pickle/JSON可能なcodecとwire DTOを設ける。これは前回案をworkerへ拡張する際の制約 | [diagnostics.py:22](../../../src/image_downloader/diagnostics.py#L22) |
| L49 | Python起動時の必須依存importと最終標準出力 | CLI境界より前のimport失敗、finish中のBrokenPipeError等は通常のerror payloadを通らない | B | 必要なら軽量bootstrapと出力失敗の方針を別設計。壊れたstdoutへJSONを二度書かない | [commands/dispatch.py:71](../../../src/image_downloader/commands/dispatch.py#L71) |
| L50 | 強制終了・process異常終了・回復不能な資源枯渇 | Pythonが安全に動けなければ最終診断を生成・表示できない | B | 取得済みの安全な進捗までが上限。完全な診断保証は行わない | [media/image_processor.py:125](../../../src/image_downloader/media/image_processor.py#L125) |
| L51 | 開発ツールの別entry point | devtoolsはraw exceptionとtracebackを保持する別契約。consoleの省略と保存内容の消失は同じでない | B / F | 通常CLIの安全な診断をraw保存から逆輸入しない。必要なら別の安全な表示を追加 | [devtools/output.py:57](../../../src/image_downloader/devtools/output.py#L57) |
| L52 | 許容されたfallbackや通常の不一致判定 | PSL取得不能、optional画像情報のdecode不良、未一致・データ未作成等をNone/False/継続へ変える | F | すべてのexceptをエラー表示へ変えない。ユーザー判断に影響する安全なnoticeだけを検討 | [media/artifact_pipeline.py:228](../../../src/image_downloader/media/artifact_pipeline.py#L228) |

## 前回案へ追加する設計

### 例外から独立した診断snapshot

現在のDiagnosticは例外に付く情報であり、ErrorInfo・ImageFailure・ImageRequestResolutionFailure等へ変換した後の情報保持を担わない。型付けされたkind、公開可能な引数、処理段階、設定元、関連診断からなるsnapshotを定義する。例外そのものやtracebackを結果や履歴へ保存しない。

共有ErrorInfoの分類文は維持し、snapshotを別に運ぶ。対象は少なくとも画像失敗、inspect解決失敗、workflowのURL・attempt・round・stop、付随ファイル、終了処理、補助的な記録の失敗となる。公開DTOに任意fieldを追加する場合、既存の位置引数は維持できても、fields/asdict/JSONの列挙結果は変わるため、完全に無変更のAPIとは扱わない。

専用例外が持つ属性も自動では伝わらない。ResponseSizeLimitError.limit_bytes、UnsupportedImageFormatError.image_format、RedirectPolicyError.redirect_urlは現行のerror_info_forとCLI payloadに含まれない。数値上限、許可された形式、URL用の既存抑制を適用した対象先など、属性ごとの公開規則で診断へ写す。公開例外の属性一覧に載っていることだけで、その値を無検証で公開してよいとは扱わない。[共通変換](../../../src/image_downloader/exceptions.py#L462)、[公開例外一覧](../../v3/reference/library-api.md#api-errors)。

既にImageFailure.messageへ入っている文字列をそのまま採用するだけでは、任意の本文を公開しうる。snapshotのkindと公開引数を検証し、文面を再生成する。現行の安全なパス長説明もこの経路へ写して、後段の再一般化を防ぐ。

### 通常表示と結果表示と保存データの描画

共通のrendererの対象をトップレベルのexecution.errorだけに限定しない。download.failures、workflowのattemptとstop、inspect、stateの履歴表示、終了処理の診断まで含める。通常表示にmessageと必要なfield/source/少数の関連原因を出し、JSONにも同じ意味の情報を残す。

履歴のmessageはファイルから読み戻した任意データでもある。古い履歴のmessageを安全とみなして直接表示する修正にはしない。新しいkindと引数を検証し、既知の文面から生成する。snapshotのない過去の履歴で、記録されていない詳細を復元することはできない。

### 主エラーと複数の関連失敗

単一のcause-chainだけでは、並列失敗やcleanupを表現しきれない。最低限、次の関係を区別する。

| 関係 | 意味 | 主エラーとの扱い |
| --- | --- | --- |
| cause | ある失敗を引き起こした既知の下位原因 | 外側の操作文脈も保持する |
| peer | 同じ並列実行で別jobも失敗 | 代表エラーの原因と断定しない |
| cleanup | 本体の処理後や初期化巻戻しで発生 | 通常の副エラーで主エラーを置換しない |
| recovery | rollback・復旧・commit確認で発生 | 確定したトランザクション状態とともに記録 |
| notice | ログ・通知・履歴等の補助的な処理で発生 | 既存の主処理の成否を変更しない |

代表エラーを選ぶ既存の優先順位は維持する。fatalなBaseExceptionやキャンセルとtransactionの優先関係も、本文を増やす目的で変更しない。ExceptionGroupをそのまま上位へ投げるだけでは、例外型・code・終了コードとcatchの互換が変わる。

主エラー選択後も、関連する安全な診断を上限付きで保持する。深さ、件数、重複、表示例数を制限し、切捨て件数を残す。発生済みの画像失敗がledgerに残っていても、coordinatorで捨てた別jobの例外が必ず復元できるとは限らない。

site operationのfinally、OutputWriterのabort、uninstallのrollbackは、診断の追加だけではなく例外の優先順位を維持する制御フローが必要な箇所となる。既に主エラーを守るlock解放・一時ファイルcleanupの処理は、その保証を維持して副診断を補う。

### process転送と永続schema

現在のMappingProxyTypeを含むDiagnosticを、そのままProcessPoolExecutorから返す設計にはできない。読み取り専用の内部表現とwire表現を分け、標準のpickleとJSONで扱える要素へ変換するcodecを用意する。

画像worker内で、verify/load/describe/encodeなどの処理段階と安全な原因を確定して転送する。親processでremote traceback文字列を解析して原因を復元する方式にはしない。workerが突然終了した場合は、親が分かる段階とprocess故障の分類までが上限である。

workflow履歴のErrorSummary・FailureGroup・AdditionalFileSummary等とprogress recordのschemaも更新する。新readerが旧データを読む互換と、旧readerが新データを読む互換は別であり、後者は現在のextra=forbidでは自動的に成立しない。schema versionまたは任意項目の導入方針と、容量・保持期間・原子的保存を明示する。

集約は自由文messageで比較せず、kindと公開引数のうち集約に必要な項目からsignatureを作る。異なる制約やhookの失敗を同じcodeという理由だけで一群に潰さない。一方、per-imageのすべてを無制限に履歴へ保存する変更にはしない。

### 補助的な失敗を保持する独立経路

ログ・通知・履歴が失敗したとき、同じloggerへ診断を書き直すだけでは失敗の再帰が起こる。operationに属する上限付きのnotice bufferを用意し、phase、resource/channel、操作、既知の安全な分類を保持する。

本体結果、終了report、CLIの最終JSONに必要な要約を含める。stderr等が使える場合は安全な要約を表示し、記録先がすべて不通なら既存の固定warningを最小限のfallbackとする。履歴保存失敗の診断が、その履歴ファイルにしか保存されない設計を避ける。

ログ障害・observer障害・通知障害を新たに主エラーとしてthrowして解決しない。保存済みファイル、既存の成功判定、best effortの契約を維持する。SMTP拒否の現行の安全な診断やvaultの固定分類は、共通化の参考になる。

### 起動境界と最終出力と別entry point

CLIのimport前の失敗まで整形したいなら、第三者依存を読み込む前の軽量bootstrapで既知の必須依存不足等を扱う設計が必要になる。既存の共通CLI rendererを変えるだけでは届かない。

最終stdoutのBrokenPipeError等も、通常の実行結果とは別の出力障害である。JSONの書込みに失敗した後、同じstdoutへ別のJSONを追加しようとしない。stderrも使えない場合、強制killや回復不能なprocess故障の場合には、プログラム内の最終診断を保証できない。

開発ツールはraw exceptionとtracebackを保存する別の契約を持つ。consoleがsummary表示でもraw保存が失われたとは限らない。開発ツールのrawデータを通常CLIの診断へそのまま流す改修にはしない。inspectの明示的なHTTP previewや、原URLを記録する専用workflowログも、一般のエラー診断とは出力規則を分離する。

## 修正の優先順

| 優先 | 対象 | 理由 |
| --- | --- | --- |
| 高 | site operation close、write後のabort、rollbackの主副エラー | 原因だけでなく最終例外やcodeまで変わりうる |
| 高 | workflowの通常表示、download/workflowの失敗projection | 既に得られた安全な具体文まで失う。トップレベルだけの修正では残る |
| 高 | snapshotとprocess codecと結果DTOの共通規則 | 他の発生元を増やしても途中で落とさないための基盤 |
| 次 | 前回の未知ID・ID重複等と、画像・状態・ブラウザーimportのproducer | コアが既に認識している具体的な条件を保持できる |
| 次 | 複数失敗と終了report、notice buffer | 代表一件以外の実行・後始末・記録の失敗を追跡できる |
| 次 | 永続schema、履歴の集約と再描画 | 現在のJSON/画面を直した後、履歴で再び詳細が落ちることを防ぐ |
| 別設計 | bootstrap、最終出力失敗、開発ツール | 通常CLIと異なる実行境界・出力契約を持つ |

原子的な保存やinstallが確定済みなら、観測した副エラーだけを理由に結果を失敗へ変更しない。診断で確定したcommit状態を伝えることと、実行結果を変更することを区別する。

## 検証と対応の限界

今回の追加確認は24ケース。実関数の結果projection、隔離したworkflow dry-run、模擬pluginでのinspect、例外のpickle、故障注入による並列・終了・予約abortの挙動を確認した。uninstallのrollback置換はソース確認であり、故障注入はしていない。実サイトや実アカウントの資格情報は使っていない。

既存のoutput settlement、logging failure consistency、shutdown diagnostics、workflow displayのテストは48件成功した。この成功は、今回示した二重故障や詳細保持まで既存テストが検証していることを意味しない。

静的索引には、legacy名のファイルを除いた394個のexcept節と、共通のエラー変換・描画helperへの54呼出しを収録した。devtoolsと共用helperの未到達分岐も含むため、394種類の独立したCLIエラーという意味ではない。[索引](lifecycle-conversion-index.md)、[捕捉箇所のデータ](lifecycle-handlers.json)、[再現データ](lifecycle-reproductions.json)。

機微情報を含む任意の外部本文を、そのまま完全保持して通常表示することは対象にしない。コアが定義する具体的な説明、公開可能な文脈、既知原因の分類を保持する。意図的な暗号・認証の秘匿、許容fallback、キャンセルやfatalの意味、すでに失われた過去の履歴を自動で復元することは別問題である。

本体コードとユーザー設定の変更は行っていない。
