# 実装対応表と検証記録

対象: 通常CLI全体。調査時点の[52経路](lifecycle-analysis.md)と[開始前97条件](README.md)を、変更後の実装へ対応付ける。元の調査結果は変更前の記録として保持する。

状態の「実装・検証済み」は既知の安全な情報の伝播と既存の制御規則を対象とする。任意の外部本文や記録されていない旧履歴の詳細を復元する意味ではない。「意図的な抑制を維持」は同じ行の実装済み部分と両立する。OS/Python行列の実行結果はローカルWindowsの結果と区別する。

## 追加調査52経路

| ID | 状態 | 実装内容・残す制限 | 実装 | 主な回帰検証 |
| --- | --- | --- | --- | --- |
| L01 | 実装・検証済み | 引数・設定のコア定義、field/source/行列、OS causeを共通描画 | [commands/errors.py](../../../src/image_downloader/commands/errors.py) | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| L02 | 実装・検証済み | 作成・移行・競合の定義とOS原因。絶対パスは公開しない | [configuration/migration.py](../../../src/image_downloader/configuration/migration.py) | [configuration](../../../tests/v3/configuration) |
| L03 | 実装・検証済み | 管理操作の検出条件、復旧診断、IDを確定できた除外候補だけ関連付け | [plugins/management.py](../../../src/image_downloader/plugins/management.py) | [plugins/test_install_transaction.py](../../../tests/v3/plugins/test_install_transaction.py) |
| L04 | 実装・検証済み／意図的な抑制を維持 | ChromeImportFailureの既知enumを分類。DB・鍵・外部本文は抑制 | [_diagnostic.py](../../../src/image_downloader/_diagnostic.py) | [storage_output](../../../tests/v3/storage_output) |
| L05 | 実装・検証済み／意図的な抑制を維持 | vault専用codeと暗号本文抑制を維持。Cookie形式の既知理由は保持 | [storage/cookies.py](../../../src/image_downloader/storage/cookies.py) | [credentials](../../../tests/v3/credentials) |
| L06 | 実装・検証済み | HTTP既知型、transport打切りと認証更新の試行数、status・redirect・byte上限。応答closeの副失敗も保持 | [transport/gateway.py](../../../src/image_downloader/transport/gateway.py) | [transport](../../../tests/v3/transport) |
| L07 | 実装・検証済み／意図的な抑制を維持 | plugin ID・hook・返値契約のコア定義。外部任意本文は採用しない | [plugins/plugin_invoker.py](../../../src/image_downloader/plugins/plugin_invoker.py) | [plugins/test_plugin_operation_boundary.py](../../../tests/v3/plugins/test_plugin_operation_boundary.py) |
| L08 | 実装・検証済み | fetch/process/saveの分類と安全なcauseをImageFailureへ保持 | [application/image_executor.py](../../../src/image_downloader/application/image_executor.py) | [application/test_runtime_hardening.py](../../../tests/v3/application/test_runtime_hardening.py) |
| L09 | 実装・検証済み | download/workflow双方へ診断を伝播し、既存fatal判定を維持 | [application/image_executor.py](../../../src/image_downloader/application/image_executor.py) | [application](../../../tests/v3/application) |
| L10 | 実装・検証済み／意図的な抑制を維持 | 空本文・MIME・画素数等の既知条件を定義。任意ヘッダーや画像本文は抑制 | [media/artifact_pipeline.py](../../../src/image_downloader/media/artifact_pipeline.py) | [application/test_media_processing.py](../../../tests/v3/application/test_media_processing.py) |
| L11 | 実装・検証済み／意図的な抑制を維持 | verify/load/describe/encodeの検出条件と段階をworker wireで転送 | [media/image_processor.py](../../../src/image_downloader/media/image_processor.py) | [application/test_media_processing.py](../../../tests/v3/application/test_media_processing.py) |
| L12 | 実装・検証済み／意図的な抑制を維持／実行上の限界 | 初期化失敗は型付きデータ、BrokenProcessPoolは既存の公開分類。killの内部理由は取得不能 | [media/image_processor.py](../../../src/image_downloader/media/image_processor.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L13 | 実装・検証済み | 保存形式・拡張子・EXIF・encoder制約をworkerから親まで保持 | [media/image_processor.py](../../../src/image_downloader/media/image_processor.py) | [application/test_media_processing.py](../../../tests/v3/application/test_media_processing.py) |
| L14 | 実装・検証済み | 書込み・lock・衝突・パス長・既知errnoを保持。write/abort二重故障を検証 | [output/output_writer.py](../../../src/image_downloader/output/output_writer.py) | [storage_output](../../../tests/v3/storage_output) |
| L15 | 実装・検証済み | publication済みという固定説明を保持し、確定済み結果は変更しない | [storage/filesystem.py](../../../src/image_downloader/storage/filesystem.py) | [storage_output](../../../tests/v3/storage_output) |
| L16 | 実装・検証済み | 3 DTOの末尾へdiagnostic追加。専用属性は属性ごとの公開規則で検証 | [exceptions.py](../../../src/image_downloader/exceptions.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L17 | 実装・検証済み | download failuresのJSONと通常表示を共通rendererへ | [commands/download_payload.py](../../../src/image_downloader/commands/download_payload.py) | [cli/test_cli_commands.py](../../../tests/v3/cli/test_cli_commands.py) |
| L18 | 実装・検証済み | workflow failures/attemptのJSONと通常表示を共通rendererへ | [commands/workflow.py](../../../src/image_downloader/commands/workflow.py) | [cli/test_workflow_cli.py](../../../tests/v3/cli/test_workflow_cli.py) |
| L19 | 実装・検証済み | item/round/attempt/stopのErrorInfoにsnapshotを保持 | [application/workflow.py](../../../src/image_downloader/application/workflow.py) | [application](../../../tests/v3/application) |
| L20 | 実装・検証済み | dry-runのtext・top-level error・nested stop_errorを同じ原因から描画 | [commands/workflow.py](../../../src/image_downloader/commands/workflow.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L21 | 実装・検証済み | inspect解決失敗DTOとJSON projectionへ保持 | [application/inspection.py](../../../src/image_downloader/application/inspection.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L22 | 実装・検証済み／意図的な抑制を維持 | 付随ファイルのErrorInfoを結果・通常表示・JSON・履歴へ。callback本文は抑制 | [application/additional_files.py](../../../src/image_downloader/application/additional_files.py) | [application/test_additional_files.py](../../../tests/v3/application/test_additional_files.py) |
| L23 | 実装・検証済み | codeだけで潰さず、診断kind・公開引数・関連原因を集約キーへ | [application/workflow_reporting.py](../../../src/image_downloader/application/workflow_reporting.py) | [application/test_workflow_history.py](../../../tests/v3/application/test_workflow_history.py) |
| L24 | 実装・検証済み | schema 1/2読込み、書込み2、読み取り非移行、lock下の次回保存で移行 | [storage/workflow_history_schema.py](../../../src/image_downloader/storage/workflow_history_schema.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L25 | 実装・検証済み | stateのstop/item/attempt/group/付随失敗/noticeを再描画。旧自由文を信頼しない | [commands/state_formatting.py](../../../src/image_downloader/commands/state_formatting.py) | [cli/test_workflow_state_cli.py](../../../tests/v3/cli/test_workflow_state_cli.py) |
| L26 | 意図的な抑制を維持 | 専用progress logへCLI診断本文を転載しない既存契約を維持 | [storage/workflow_logging.py](../../../src/image_downloader/storage/workflow_logging.py) | [application](../../../tests/v3/application) |
| L27 | 実装・検証済み | 既存代表選択を維持し、他の開始済み失敗をpeerへ。取消時の副失敗はnotice | [application/concurrency.py](../../../src/image_downloader/application/concurrency.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L28 | 実装・検証済み | 全closeを実行し、resourceを付けて副失敗をcleanupへ。fatal/取消し順序を維持 | [application/shutdown.py](../../../src/image_downloader/application/shutdown.py) | [application/test_service_shutdown.py](../../../tests/v3/application/test_service_shutdown.py) |
| L29 | 実装・検証済み | HTTP session/client closeの複数失敗と段階・番号を保持 | [transport/gateway.py](../../../src/image_downloader/transport/gateway.py) | [transport](../../../tests/v3/transport) |
| L30 | 実装・検証済み | site本体を通常close失敗で置換しない。gateway.execute/応答closeも保護 | [application/site_operation.py](../../../src/image_downloader/application/site_operation.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L31 | 実装・検証済み | writeを主、abortをcleanupとして保持 | [output/output_writer.py](../../../src/image_downloader/output/output_writer.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L32 | 実装・検証済み | site/processor cleanupの複数失敗を主・cleanupへ保持 | [media/processor_chain.py](../../../src/image_downloader/media/processor_chain.py) | [plugins/test_processor_lifecycle.py](../../../tests/v3/plugins/test_processor_lifecycle.py) |
| L33 | 実装・検証済み | lock・一時ファイルの主エラー保護とbest effortを維持しnoticeへ | [output/output_lock.py](../../../src/image_downloader/output/output_lock.py) | [storage_output](../../../tests/v3/storage_output) |
| L34 | 実装・検証済み | 初期化巻戻しを元エラーに関連付け、別threadにも実行notice contextを引継ぐ | [application/construction.py](../../../src/image_downloader/application/construction.py) | [application/test_service_shutdown.py](../../../tests/v3/application/test_service_shutdown.py) |
| L35 | 実装・検証済み／意図的な抑制を維持 | TaskSettlementの既存優先順位とcommit結果を維持し、隠れる副失敗を関連診断/noticeへ | [storage/transactions.py](../../../src/image_downloader/storage/transactions.py) | [application/test_service_shutdown.py](../../../tests/v3/application/test_service_shutdown.py) |
| L36 | 実装・検証済み | loggerに再帰しないnotice。sink番号・write/close・既知原因を保持 | [observability/logging.py](../../../src/image_downloader/observability/logging.py) | [observability](../../../tests/v3/observability) |
| L37 | 意図的な抑制を維持 | raw/maskedログの既存用途を維持。任意cause本文をログ全体へ展開しない | [observability/logging.py](../../../src/image_downloader/observability/logging.py) | [observability](../../../tests/v3/observability) |
| L38 | 実装・検証済み | best_effortはthrowせずnoticeへ。記録/表示不能時は固定warning | [observability/diagnostic_safety.py](../../../src/image_downloader/observability/diagnostic_safety.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L39 | 意図的な抑制を維持 | EventBusの本文REDACTEDとcode由来reasonを維持 | [observability/events.py](../../../src/image_downloader/observability/events.py) | [observability](../../../tests/v3/observability) |
| L40 | 実装・検証済み | observer隔離を維持し、event・observer番号・安全な原因をnoticeへ | [observability/events.py](../../../src/image_downloader/observability/events.py) | [observability](../../../tests/v3/observability) |
| L41 | 実装・検証済み／意図的な抑制を維持 | 例外とFalse結果をchannel付きnoticeへ。SMTP/受信者/認証の生本文は抑制 | [observability/notifications.py](../../../src/image_downloader/observability/notifications.py) | [observability](../../../tests/v3/observability) |
| L42 | 実装・検証済み | 履歴保存/訂正の失敗はnotice。成果物・完了状態・終了コードは変更しない | [application/workflow_recording.py](../../../src/image_downloader/application/workflow_recording.py) | [application/test_workflow_history.py](../../../tests/v3/application/test_workflow_history.py) |
| L43 | 実装・検証済み | jsonl/text sink別のnoticeと既存recording_failed/fallbackを維持 | [storage/workflow_logging.py](../../../src/image_downloader/storage/workflow_logging.py) | [application](../../../tests/v3/application) |
| L44 | 実装・検証済み | 必須plan保存の停止分類と既知OS causeを保持 | [storage/workflow_logging.py](../../../src/image_downloader/storage/workflow_logging.py) | [application](../../../tests/v3/application) |
| L45 | 実装・検証済み／意図的な抑制を維持 | I/O・UTF-8・JSON位置・時刻・形式/構造のコア分類。保存本文は抑制 | [storage/workflow_history.py](../../../src/image_downloader/storage/workflow_history.py) | [cli/test_workflow_state_cli.py](../../../tests/v3/cli/test_workflow_state_cli.py) |
| L46 | 実装・検証済み／意図的な抑制を維持 | 既存passed/failed/indeterminateとissue codeを維持し安全な下位診断を補足 | [application/log_verification.py](../../../src/image_downloader/application/log_verification.py) | [cli/test_verify_cli.py](../../../tests/v3/cli/test_verify_cli.py) |
| L47 | 実装・検証済み | uninstall rollbackはrecoveryへ。installのcommit済み成功を保持 | [plugins/install_transaction.py](../../../src/image_downloader/plugins/install_transaction.py) | [plugins/test_install_transaction.py](../../../tests/v3/plugins/test_install_transaction.py) |
| L48 | 実装・検証済み／意図的な抑制を維持 | 任意オブジェクトを除いた不変snapshot、pickle/JSON codec、深さ/ノード/byte上限 | [_diagnostic.py](../../../src/image_downloader/_diagnostic.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L49 | 実装・検証済み／意図的な抑制を維持 | stdlib起動境界、公開main同一性、モード判定、依存遮断、最終write/flush失敗の一回出力 | [bootstrap.py](../../../src/image_downloader/bootstrap.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L50 | 実行上の限界 | Python/起動境界が実行不能、強制kill、回復不能な枯渇、stdout/stderr双方の故障は表示保証外 | [bootstrap.py](../../../src/image_downloader/bootstrap.py) | [cli/test_lifecycle_diagnostics.py](../../../tests/v3/cli/test_lifecycle_diagnostics.py) |
| L51 | 意図的な抑制を維持 | devtoolsのraw保存と別entry pointを維持。通常CLIへrawを逆輸入しない | [devtools/output.py](../../../src/image_downloader/devtools/output.py) | [devtools](../../../tests/v3/devtools) |
| L52 | 意図的な抑制を維持 | 未一致/未作成/optional decode/PSL fallback等を通常失敗へ変えない | [media/artifact_pipeline.py](../../../src/image_downloader/media/artifact_pipeline.py) | [application](../../../tests/v3/application) |

## 開始前97条件

各項目の発生条件は変更前一覧の同じIDを参照する。コア定義全件のフィールド検証・描画・codecの整合性も検証する。外部ライブラリの未分類例外は任意本文へfallbackせず、既知の型・操作段階または従来の安全な分類を使う。

| 条件 | 対応 | 保持する情報・抑制する情報 | 主な検証群 |
| --- | --- | --- | --- |
| ARG01 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| ARG02 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| ARG03 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| ARG04 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| ARG05 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| ARG06 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| ARG07 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| ARG08 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| ARG09 | 実装・検証済み (L01) | option/argument/choices/制約、既知の下位原因。入力された不正値は抑制 | [cli/test_argument_diagnostics.py](../../../tests/v3/cli/test_argument_diagnostics.py) |
| CFG01 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG02 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG03 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG04 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG05 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG06 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG07 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG08 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG09 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG10 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG11 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG12 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG13 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG14 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG15 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG16 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG17 | 実装・検証済み (L01/L02) | コア所有の固定制約と型付きvalidator原因を保持。未知validator本文は抑制 | [configuration](../../../tests/v3/configuration) |
| CFG18 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG19 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| CFG20 | 実装・検証済み (L01/L02) | 設定の具体的な制約、field/source/行列、既知OS原因。入力値・絶対パスは抑制 | [configuration](../../../tests/v3/configuration) |
| PLG01 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG02 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG03 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG04 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG05 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG06 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG07 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG08 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG09 | 意図的な抑制を維持 (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| PLG10 | 実装・検証済み (L03/L07) | コアの探索/検証/import理由。manifestでIDを確定できた場合だけ後続へ関連付け | [plugins](../../../tests/v3/plugins) |
| SET01 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET02 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET03 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET04 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET05 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET06 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET07 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET08 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET09 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET10 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| SET11 | 実装・検証済み (L01/L07) | 対象plugin ID・制約・hookと既知の利用不可原因。不一致候補を推測で結び付けない | [plugins/test_plugin_v3.py](../../../tests/v3/plugins/test_plugin_v3.py) |
| ENV01 | 実装・検証済み (L01/L34/L38/L49) | 依存不足・初期化の段階・設定条件・巻戻し/補助失敗。外部本文は抑制 | [cli](../../../tests/v3/cli) |
| ENV02 | 実装・検証済み (L01/L34/L38/L49) | 依存不足・初期化の段階・設定条件・巻戻し/補助失敗。外部本文は抑制 | [cli](../../../tests/v3/cli) |
| ENV03 | 実装・検証済み (L01/L34/L38/L49) | 依存不足・初期化の段階・設定条件・巻戻し/補助失敗。外部本文は抑制 | [cli](../../../tests/v3/cli) |
| ENV04 | 実装・検証済み (L01/L34/L38/L49) | 依存不足・初期化の段階・設定条件・巻戻し/補助失敗。外部本文は抑制 | [cli](../../../tests/v3/cli) |
| ENV05 | 実装・検証済み (L01/L34/L38/L49) | 依存不足・初期化の段階・設定条件・巻戻し/補助失敗。外部本文は抑制 | [cli](../../../tests/v3/cli) |
| ENV06 | 実装・検証済み (L01/L34/L38/L49) | 依存不足・初期化の段階・設定条件・巻戻し/補助失敗。外部本文は抑制 | [cli](../../../tests/v3/cli) |
| ENV07 | 実装・検証済み (L01/L34/L38/L49) | 依存不足・初期化の段階・設定条件・巻戻し/補助失敗。外部本文は抑制 | [cli](../../../tests/v3/cli) |
| ENV08 | 実装・検証済み (L01/L34/L38/L49) | 依存不足・初期化の段階・設定条件・巻戻し/補助失敗。外部本文は抑制 | [cli](../../../tests/v3/cli) |
| RUN01 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN02 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN03 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN04 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN05 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN06 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN07 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN08 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN09 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN10 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN11 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| RUN12 | 実装・検証済み (L07/L08/L19) | plugin ID・hook・契約違反・空結果・優先順位競合。任意plugin本文は抑制 | [plugins](../../../tests/v3/plugins) |
| AUTH01 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH02 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH03 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH04 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH05 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH06 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH07 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH08 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH09 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH10 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH11 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH12 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH13 | 実装・検証済み (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| AUTH14 | 意図的な抑制を維持 (L04/L05/L06/L07) | host group・origin・認証phase/契約/試行・安全な専用code。鍵/資格情報本文は抑制 | [transport](../../../tests/v3/transport) |
| HTTP01 | 実装・検証済み (L06/L08/L16) | 既知HTTP型・status・redirect先・byte上限・段階。任意応答/ヘッダーは抑制 | [transport](../../../tests/v3/transport) |
| HTTP02 | 実装・検証済み (L06/L08/L16) | 既知HTTP型・status・redirect先・byte上限・段階。任意応答/ヘッダーは抑制 | [transport](../../../tests/v3/transport) |
| HTTP03 | 実装・検証済み (L06/L08/L16) | 既知HTTP型・status・redirect先・byte上限・段階。任意応答/ヘッダーは抑制 | [transport](../../../tests/v3/transport) |
| HTTP04 | 実装・検証済み (L06/L08/L16) | 既知HTTP型・status・redirect先・byte上限・段階。任意応答/ヘッダーは抑制 | [transport](../../../tests/v3/transport) |
| HTTP05 | 実装・検証済み (L06/L08/L16) | 既知HTTP型・status・redirect先・byte上限・段階。任意応答/ヘッダーは抑制 | [transport](../../../tests/v3/transport) |
| HTTP06 | 実装・検証済み (L06/L08/L16) | 既知HTTP型・status・redirect先・byte上限・段階。任意応答/ヘッダーは抑制 | [transport](../../../tests/v3/transport) |
| HTTP07 | 実装・検証済み (L06/L08/L16) | 既知HTTP型・status・redirect先・byte上限・段階。任意応答/ヘッダーは抑制 | [transport](../../../tests/v3/transport) |
| HTTP08 | 実装・検証済み (L06/L08/L16) | InvalidURLを既知分類へ。その他の未分類外部本文は安全な段階/分類に戻す | [transport](../../../tests/v3/transport) |
| OUT01 | 実装・検証済み (L14/L15/L22/L31/L33/L38) | 保存/競合/lock/パス長/付随ファイルの安全な原因。主結果を保持 | [storage_output](../../../tests/v3/storage_output) |
| OUT02 | 実装・検証済み (L14/L15/L22/L31/L33/L38) | 保存/競合/lock/パス長/付随ファイルの安全な原因。主結果を保持 | [storage_output](../../../tests/v3/storage_output) |
| OUT03 | 実装・検証済み (L14/L15/L22/L31/L33/L38) | 保存/競合/lock/パス長/付随ファイルの安全な原因。主結果を保持 | [storage_output](../../../tests/v3/storage_output) |
| OUT04 | 実装・検証済み (L14/L15/L22/L31/L33/L38) | 保存/競合/lock/パス長/付随ファイルの安全な原因。主結果を保持 | [storage_output](../../../tests/v3/storage_output) |
| OUT05 | 実装・検証済み (L14/L15/L22/L31/L33/L38) | 保存/競合/lock/パス長/付随ファイルの安全な原因。主結果を保持 | [storage_output](../../../tests/v3/storage_output) |

## 検証結果

ローカルWindows / Python 3.11で実行した。全体実行後に追加した12ケースは、最終差分の診断テストで別途検証した。下表の関連検証には全体実行と重複するケースも含むため、件数は単純合算しない。

| 検証 | 結果 |
| --- | --- |
| 既存・追加テストの全体再実行 | 4,464 passed、26 skipped、失敗なし |
| 最終のlifecycle診断テスト | 52 passed。全体実行に未収録の追加12ケースを含む |
| 診断・transportの最終差分検証 | 131 passed |
| 最終出力・CommandOutcome・JSONエラー | 114 passed |
| notice・ログ・通知・履歴表示の関連検証 | 184 passed、12 skipped |
| 公開型・module境界の追加検証 | 52 passed |
| ruff check | 成功 |
| mypy | 190 source files、成功 |
| sdist / wheelのbuild | 成功 |
| 非editableインストール後のrelease smoke（offline） | 成功 |

全体のskip 26件は、シンボリックリンク権限10件、任意のselectolax未導入4件、Mailpitの明示的な実行条件12件による。Windowsの実worker processによる転送、3種類の起動入口での依存遮断、履歴1→2の次回保存時移行、二重故障、キャンセル/fatal/commit済み状態の優先規則を含めて検証した。

検証ログは作業ディレクトリの`.runtime/lifecycle-error-audit-20261129/`へ保存した。全体のJUnitは`verified-suite.xml`、最終の診断テストは`final-lifecycle.xml`、配布物buildは`verified-build.log`。カバレッジ付きの中間実行は86.35%で75%の閾値を満たしたが、その後の最終差分のカバレッジ値はCIで再計測する。

CI定義は`.github/workflows/quality.yml`のWindows/Linux/macOS × Python 3.11/3.12/3.13/3.14、および3 OSの配布物smokeを維持する。この作業環境で実行可能なのはWindows/Python 3.11であり、他の行列の実行済みを意味しない。

### CIで検出したPython 3.12互換性の修正

[初回CI](https://github.com/GlassLeaf/image_downloader/actions/runs/46280177507)では、Python 3.12.16の`argparse`が候補一覧を引用符なしで出力するため、不明なコマンドの候補を文面から抽出する既存処理が空の候補を作り、安全な分類文へ戻っていた。候補は`_SubParsersAction.choices`から直接取得し、外部の文面解析を廃止した。通常表示・JSONと3階層のコマンドに対して、引用符なしの文面を模擬する6ケースを追加した。修正前の失敗と修正後の関連176テスト成功、およびruff・mypy成功をローカルで確認した。

## 公開境界の確認

- `ErrorInfo.message`とcode/reason、終了コードの既存分類を維持し、CLIの具体文はsnapshotから描画する。
- JSONの`details.kind`等を維持し、関連診断はcause/peer/cleanup/recovery、補助失敗はnoticesへ分離する。
- 通常表示の補足は3項目まで。関連診断を先に説明し、省略数を示す。
- 履歴は読込み1/2・保存2。読取りは元ファイルを書換えない。古い自由文をCLIへ直接出さない。
- snapshotは深さ4・合計32ノード・32KiB、noticeは異なる内容100件。同じnoticeは件数に集約する。
- 診断の不正や故障を本来の例外へ昇格させず、既存の安全な分類文へ戻す。
- 外部plugin独自の診断宣言APIは今回の対象外。raw exception/tracebackを公開fallbackにしない。
