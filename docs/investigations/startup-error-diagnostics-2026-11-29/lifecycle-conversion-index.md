# プログラム全体のエラー変換と捕捉箇所の索引

現在の共通エラー変換・描画helperの呼出しを列挙する。呼出しがあること自体は不具合を意味しない。[ライフサイクル全体の評価](lifecycle-analysis.md)で、意図した抑制と修正すべき消失を区別している。

## 共通helperへの呼出し

| 発生元 | scope | 呼出し式 |
| --- | --- | --- |
| [src/image_downloader/application/additional_files.py:112](../../../src/image_downloader/application/additional_files.py#L112) | `AdditionalFiles._register` | `self.safe_error(error)` |
| [src/image_downloader/application/additional_files.py:141](../../../src/image_downloader/application/additional_files.py#L141) | `AdditionalFiles.safe_error` | `error_info_for(exc)` |
| [src/image_downloader/application/additional_files.py:218](../../../src/image_downloader/application/additional_files.py#L218) | `AdditionalFiles.process` | `self.safe_error(exc)` |
| [src/image_downloader/application/additional_files.py:235](../../../src/image_downloader/application/additional_files.py#L235) | `AdditionalFiles.process` | `self.safe_error(exc)` |
| [src/image_downloader/application/additional_files.py:257](../../../src/image_downloader/application/additional_files.py#L257) | `AdditionalFiles.flush_pending` | `self.safe_error(exc)` |
| [src/image_downloader/application/additional_files.py:296](../../../src/image_downloader/application/additional_files.py#L296) | `AdditionalFiles.save` | `self.safe_error(exc)` |
| [src/image_downloader/application/additional_files.py:310](../../../src/image_downloader/application/additional_files.py#L310) | `AdditionalFiles.save` | `self.safe_error(exc)` |
| [src/image_downloader/application/download_executor.py:306](../../../src/image_downloader/application/download_executor.py#L306) | `DownloadExecutor._record_operation_failure` | `error_info_for(error)` |
| [src/image_downloader/application/image_executor.py:109](../../../src/image_downloader/application/image_executor.py#L109) | `_failure_code` | `error_info_for(error)` |
| [src/image_downloader/application/image_executor.py:125](../../../src/image_downloader/application/image_executor.py#L125) | `_failure_info` | `error_info_for(error)` |
| [src/image_downloader/application/inspection.py:61](../../../src/image_downloader/application/inspection.py#L61) | `InspectionExecutor.execute` | `error_info_for(exc)` |
| [src/image_downloader/application/inspection.py:83](../../../src/image_downloader/application/inspection.py#L83) | `InspectionExecutor.execute` | `error_info_for(exc)` |
| [src/image_downloader/application/update_executor.py:98](../../../src/image_downloader/application/update_executor.py#L98) | `UpdateExecutor.execute` | `error_info_for(exc)` |
| [src/image_downloader/application/workflow.py:88](../../../src/image_downloader/application/workflow.py#L88) | `_WorkflowExecution.result` | `error_info_for(error)` |
| [src/image_downloader/application/workflow.py:165](../../../src/image_downloader/application/workflow.py#L165) | `_WorkflowExecution._run_selected` | `error_info_for(error)` |
| [src/image_downloader/application/workflow.py:168](../../../src/image_downloader/application/workflow.py#L168) | `_WorkflowExecution._run_selected` | `error_info_for(error)` |
| [src/image_downloader/application/workflow.py:304](../../../src/image_downloader/application/workflow.py#L304) | `_WorkflowExecution.round` | `error_info_for(exc)` |
| [src/image_downloader/application/workflow.py:389](../../../src/image_downloader/application/workflow.py#L389) | `_WorkflowExecution.download` | `error_info_for(exc)` |
| [src/image_downloader/application/workflow.py:392](../../../src/image_downloader/application/workflow.py#L392) | `_WorkflowExecution.download` | `error_info_for(exc)` |
| [src/image_downloader/application/workflow.py:444](../../../src/image_downloader/application/workflow.py#L444) | `_report_workflow_failure` | `error_info_for(error)` |
| [src/image_downloader/application/workflow_plan.py:97](../../../src/image_downloader/application/workflow_plan.py#L97) | `_plan_workflow` | `error_info_for(exc)` |
| [src/image_downloader/application/workflow_reporting.py:74](../../../src/image_downloader/application/workflow_reporting.py#L74) | `safe_error` | `safe_exception_name(error.exception)` |
| [src/image_downloader/application/workflow_reporting.py:99](../../../src/image_downloader/application/workflow_reporting.py#L99) | `history_details` | `safe_error(result.stop_error, root)` |
| [src/image_downloader/application/workflow_reporting.py:110](../../../src/image_downloader/application/workflow_reporting.py#L110) | `history_details` | `safe_error(i.error, root)` |
| [src/image_downloader/application/workflow_reporting.py:118](../../../src/image_downloader/application/workflow_reporting.py#L118) | `history_details` | `safe_error(a.error, root)` |
| [src/image_downloader/application/workflow_reporting.py:140](../../../src/image_downloader/application/workflow_reporting.py#L140) | `history_details` | `safe_error(r.error, root)` |
| [src/image_downloader/commands/download_payload.py:21](../../../src/image_downloader/commands/download_payload.py#L21) | `download_payload` | `safe_exception_name(item.exception_type)` |
| [src/image_downloader/commands/download_payload.py:22](../../../src/image_downloader/commands/download_payload.py#L22) | `download_payload` | `error_reason_for_code(item.code)` |
| [src/image_downloader/commands/download_payload.py:24](../../../src/image_downloader/commands/download_payload.py#L24) | `download_payload` | `error_reason_for_code(item.code)` |
| [src/image_downloader/commands/errors.py:22](../../../src/image_downloader/commands/errors.py#L22) | `_cli_error_info` | `error_info_for(error)` |
| [src/image_downloader/commands/outcome.py:152](../../../src/image_downloader/commands/outcome.py#L152) | `CommandOutcome._phase_payload` | `_error_payload(phase.failure, operation=self.operation)` |
| [src/image_downloader/commands/outcome.py:180](../../../src/image_downloader/commands/outcome.py#L180) | `CommandOutcome.finish` | `_error_payload(primary, operation=self.operation)` |
| [src/image_downloader/commands/workflow.py:58](../../../src/image_downloader/commands/workflow.py#L58) | `_failure_payload` | `_safe_error(         {             "kind": failure.kind,             "exception": safe_exception_name(failure.exception_type),             "message": error_reason_for_code(failure.code) or "image failure",             "code": failure.code,             "reason": error_reason_for_code(failure.code) or "image failure",             "output_path": failure.output_path,             "response_url": failure.response_url,             "http_status": failure.http_status,             "transport": failure.transport,         },         root,     )` |
| [src/image_downloader/commands/workflow.py:61](../../../src/image_downloader/commands/workflow.py#L61) | `_failure_payload` | `safe_exception_name(failure.exception_type)` |
| [src/image_downloader/commands/workflow.py:62](../../../src/image_downloader/commands/workflow.py#L62) | `_failure_payload` | `error_reason_for_code(failure.code)` |
| [src/image_downloader/commands/workflow.py:64](../../../src/image_downloader/commands/workflow.py#L64) | `_failure_payload` | `error_reason_for_code(failure.code)` |
| [src/image_downloader/commands/workflow.py:88](../../../src/image_downloader/commands/workflow.py#L88) | `_attempt_payload` | `_safe_error(asdict(attempt.error), root)` |
| [src/image_downloader/commands/workflow.py:119](../../../src/image_downloader/commands/workflow.py#L119) | `_round_payload` | `_safe_error(asdict(round_result.error), root)` |
| [src/image_downloader/commands/workflow.py:131](../../../src/image_downloader/commands/workflow.py#L131) | `workflow_payload` | `_safe_error(asdict(item.error), root)` |
| [src/image_downloader/commands/workflow.py:172](../../../src/image_downloader/commands/workflow.py#L172) | `workflow_payload` | `_safe_error(asdict(result.stop_error), root)` |
| [src/image_downloader/commands/workflow.py:265](../../../src/image_downloader/commands/workflow.py#L265) | `_finalize_shutdown` | `error_info_for(error)` |
| [src/image_downloader/commands/workflow.py:315](../../../src/image_downloader/commands/workflow.py#L315) | `workflow_plan_payload` | `_safe_error(asdict(result.stop_error), root)` |
| [src/image_downloader/commands/workflow.py:341](../../../src/image_downloader/commands/workflow.py#L341) | `_capture_plan` | `error_info_for(failure)` |
| [src/image_downloader/commands/workflow.py:399](../../../src/image_downloader/commands/workflow.py#L399) | `_plan_command` | `error_info_for(close_error)` |
| [src/image_downloader/observability/events.py:162](../../../src/image_downloader/observability/events.py#L162) | `EventBus._sanitize` | `error_reason_for_code(payload.error_code)` |
| [src/image_downloader/observability/events.py:164](../../../src/image_downloader/observability/events.py#L164) | `EventBus._sanitize` | `safe_exception_name(payload.error_class)` |
| [src/image_downloader/observability/logging.py:303](../../../src/image_downloader/observability/logging.py#L303) | `DownloadLogger.core` | `safe_exception_name(error)` |
| [src/image_downloader/observability/logging.py:426](../../../src/image_downloader/observability/logging.py#L426) | `DownloadLogger.error_detail` | `safe_exception_name(error)` |
| [src/image_downloader/observability/notifications.py:226](../../../src/image_downloader/observability/notifications.py#L226) | `NotificationService._deliver` | `safe_exception_name(exc)` |
| [src/image_downloader/storage/workflow_logging.py:51](../../../src/image_downloader/storage/workflow_logging.py#L51) | `item_summary` | `safe_error(item.error)` |
| [src/image_downloader/storage/workflow_logging.py:54](../../../src/image_downloader/storage/workflow_logging.py#L54) | `item_summary` | `error_reason_for_code(failure.code)` |
| [src/image_downloader/storage/workflow_logging.py:55](../../../src/image_downloader/storage/workflow_logging.py#L55) | `item_summary` | `error_reason_for_code(failure.code)` |
| [src/image_downloader/storage/workflow_logging.py:56](../../../src/image_downloader/storage/workflow_logging.py#L56) | `item_summary` | `safe_exception_name(failure.exception_type)` |
| [src/image_downloader/storage/workflow_logging.py:172](../../../src/image_downloader/storage/workflow_logging.py#L172) | `WorkflowLogWriter.finish` | `safe_error(result.stop_error)` |

## 例外捕捉箇所

| 発生元 | scope | 捕捉する型 | 分岐の特徴 |
| --- | --- | --- | --- |
| [src/image_downloader/_numeric.py:10](../../../src/image_downloader/_numeric.py#L10) | `_is_finite` | `OverflowError` | return |
| [src/image_downloader/application/additional_files.py:86](../../../src/image_downloader/application/additional_files.py#L86) | `AdditionalFiles.initialize` | `Exception` |  |
| [src/image_downloader/application/additional_files.py:182](../../../src/image_downloader/application/additional_files.py#L182) | `AdditionalFiles.callback` | `Exception` |  |
| [src/image_downloader/application/additional_files.py:191](../../../src/image_downloader/application/additional_files.py#L191) | `AdditionalFiles.run` | `Exception` | return |
| [src/image_downloader/application/additional_files.py:207](../../../src/image_downloader/application/additional_files.py#L207) | `AdditionalFiles.process` | `Exception` | return |
| [src/image_downloader/application/additional_files.py:217](../../../src/image_downloader/application/additional_files.py#L217) | `AdditionalFiles.process` | `Exception` |  |
| [src/image_downloader/application/additional_files.py:231](../../../src/image_downloader/application/additional_files.py#L231) | `AdditionalFiles.process` | `Exception` |  |
| [src/image_downloader/application/additional_files.py:253](../../../src/image_downloader/application/additional_files.py#L253) | `AdditionalFiles.flush_pending` | `Exception` |  |
| [src/image_downloader/application/additional_files.py:292](../../../src/image_downloader/application/additional_files.py#L292) | `AdditionalFiles.save` | `Exception` | return |
| [src/image_downloader/application/additional_files.py:309](../../../src/image_downloader/application/additional_files.py#L309) | `AdditionalFiles.save` | `Exception` |  |
| [src/image_downloader/application/concurrency.py:46](../../../src/image_downloader/application/concurrency.py#L46) | `bounded.start_next` | `StopIteration` | return |
| [src/image_downloader/application/concurrency.py:59](../../../src/image_downloader/application/concurrency.py#L59) | `bounded.collect` | `BaseException` |  |
| [src/image_downloader/application/concurrency.py:78](../../../src/image_downloader/application/concurrency.py#L78) | `bounded` | `asyncio.CancelledError` | raise, return |
| [src/image_downloader/application/construction.py:20](../../../src/image_downloader/application/construction.py#L20) | `_warn_cleanup_failure` | `BaseException` | pass |
| [src/image_downloader/application/construction.py:35](../../../src/image_downloader/application/construction.py#L35) | `_close_async` | `BaseException` | warn_ |
| [src/image_downloader/application/construction.py:43](../../../src/image_downloader/application/construction.py#L43) | `_run_async_cleanup` | `RuntimeError` | return |
| [src/image_downloader/application/construction.py:53](../../../src/image_downloader/application/construction.py#L53) | `_run_async_cleanup.run` | `BaseException` |  |
| [src/image_downloader/application/construction.py:63](../../../src/image_downloader/application/construction.py#L63) | `_run_async_cleanup` | `BaseException` | warn_ |
| [src/image_downloader/application/construction.py:93](../../../src/image_downloader/application/construction.py#L93) | `_ConstructionGuard.__exit__` | `BaseException` | warn_ |
| [src/image_downloader/application/construction.py:101](../../../src/image_downloader/application/construction.py#L101) | `_ConstructionGuard.__exit__` | `BaseException` | warn_ |
| [src/image_downloader/application/download_executor.py:147](../../../src/image_downloader/application/download_executor.py#L147) | `DownloadExecutor.execute` | `Exception` |  |
| [src/image_downloader/application/download_executor.py:168](../../../src/image_downloader/application/download_executor.py#L168) | `DownloadExecutor.execute` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/download_executor.py:173](../../../src/image_downloader/application/download_executor.py#L173) | `DownloadExecutor.execute` | `ImageOperationError` | raise, from None |
| [src/image_downloader/application/download_executor.py:176](../../../src/image_downloader/application/download_executor.py#L176) | `DownloadExecutor.execute` | `Exception` | raise |
| [src/image_downloader/application/image_executor.py:218](../../../src/image_downloader/application/image_executor.py#L218) | `ImageExecutor.execute` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/image_executor.py:220](../../../src/image_downloader/application/image_executor.py#L220) | `ImageExecutor.execute` | `_ImageJobError` | return |
| [src/image_downloader/application/image_executor.py:267](../../../src/image_downloader/application/image_executor.py#L267) | `ImageExecutor._fetch` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/image_executor.py:269](../../../src/image_downloader/application/image_executor.py#L269) | `ImageExecutor._fetch` | `Exception` | raise |
| [src/image_downloader/application/image_executor.py:290](../../../src/image_downloader/application/image_executor.py#L290) | `ImageExecutor._process` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/image_executor.py:292](../../../src/image_downloader/application/image_executor.py#L292) | `ImageExecutor._process` | `Exception` | raise |
| [src/image_downloader/application/image_executor.py:327](../../../src/image_downloader/application/image_executor.py#L327) | `ImageExecutor._save` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/image_executor.py:329](../../../src/image_downloader/application/image_executor.py#L329) | `ImageExecutor._save` | `Exception` | raise |
| [src/image_downloader/application/inspection.py:58](../../../src/image_downloader/application/inspection.py#L58) | `InspectionExecutor.execute` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/inspection.py:60](../../../src/image_downloader/application/inspection.py#L60) | `InspectionExecutor.execute` | `Exception` | error_info_for |
| [src/image_downloader/application/inspection.py:80](../../../src/image_downloader/application/inspection.py#L80) | `InspectionExecutor.execute` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/inspection.py:82](../../../src/image_downloader/application/inspection.py#L82) | `InspectionExecutor.execute` | `Exception` | error_info_for |
| [src/image_downloader/application/log_verification.py:142](../../../src/image_downloader/application/log_verification.py#L142) | `_scan` | `(OSError, UnicodeError, StorageSafetyError)` |  |
| [src/image_downloader/application/log_verification.py:161](../../../src/image_downloader/application/log_verification.py#L161) | `_discover` | `(OSError, StorageSafetyError)` |  |
| [src/image_downloader/application/log_verification.py:182](../../../src/image_downloader/application/log_verification.py#L182) | `verify_logs` | `ConfigurationError` |  |
| [src/image_downloader/application/log_verification.py:184](../../../src/image_downloader/application/log_verification.py#L184) | `verify_logs` | `OSError` |  |
| [src/image_downloader/application/shutdown.py:26](../../../src/image_downloader/application/shutdown.py#L26) | `warn_shutdown_failure` | `BaseException` | pass |
| [src/image_downloader/application/shutdown.py:34](../../../src/image_downloader/application/shutdown.py#L34) | `close_service` | `BaseException` | raise, warn_ |
| [src/image_downloader/application/shutdown.py:44](../../../src/image_downloader/application/shutdown.py#L44) | `_close_logger` | `Exception` | warn_ |
| [src/image_downloader/application/shutdown.py:81](../../../src/image_downloader/application/shutdown.py#L81) | `shutdown_resources` | `BaseException` |  |
| [src/image_downloader/application/site_operation.py:160](../../../src/image_downloader/application/site_operation.py#L160) | `SiteOperationFactory.resolve_access` | `ConfigurationError` | raise |
| [src/image_downloader/application/site_operation.py:162](../../../src/image_downloader/application/site_operation.py#L162) | `SiteOperationFactory.resolve_access` | `ValidationError` | raise |
| [src/image_downloader/application/site_operation.py:166](../../../src/image_downloader/application/site_operation.py#L166) | `SiteOperationFactory.resolve_access` | `ValueError` | raise |
| [src/image_downloader/application/site_operation.py:220](../../../src/image_downloader/application/site_operation.py#L220) | `SiteOperationFactory.selection` | `BaseException` | raise |
| [src/image_downloader/application/site_operation.py:374](../../../src/image_downloader/application/site_operation.py#L374) | `SiteOperationFactory.open` | `BaseException` | raise |
| [src/image_downloader/application/site_operation.py:379](../../../src/image_downloader/application/site_operation.py#L379) | `SiteOperationFactory.open` | `BaseException` | raise |
| [src/image_downloader/application/site_operation.py:396](../../../src/image_downloader/application/site_operation.py#L396) | `SiteOperationFactory.cleanup_after_failure` | `BaseException` |  |
| [src/image_downloader/application/update_executor.py:87](../../../src/image_downloader/application/update_executor.py#L87) | `UpdateExecutor.execute` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/update_executor.py:97](../../../src/image_downloader/application/update_executor.py#L97) | `UpdateExecutor.execute` | `Exception` | raise, error_info_for |
| [src/image_downloader/application/verification_recording.py:41](../../../src/image_downloader/application/verification_recording.py#L41) | `verification_evidence` | `(ValueError, OSError, StorageSafetyError)` | continue |
| [src/image_downloader/application/workflow.py:160](../../../src/image_downloader/application/workflow.py#L160) | `_WorkflowExecution._run_selected` | `TimeoutError` | raise, error_info_for |
| [src/image_downloader/application/workflow.py:172](../../../src/image_downloader/application/workflow.py#L172) | `_WorkflowExecution._run_selected` | `BaseException` | raise |
| [src/image_downloader/application/workflow.py:303](../../../src/image_downloader/application/workflow.py#L303) | `_WorkflowExecution.round` | `BaseException` | raise, error_info_for |
| [src/image_downloader/application/workflow.py:321](../../../src/image_downloader/application/workflow.py#L321) | `_WorkflowExecution._execute_round` | `asyncio.CancelledError` | raise, pass |
| [src/image_downloader/application/workflow.py:334](../../../src/image_downloader/application/workflow.py#L334) | `_WorkflowExecution._execute_round` | `asyncio.CancelledError` | pass |
| [src/image_downloader/application/workflow.py:382](../../../src/image_downloader/application/workflow.py#L382) | `_WorkflowExecution.download` | `(AuthenticationError, PluginError, RequestError, ImageProcessingError, ExistingFileConflictError)` | error_info_for |
| [src/image_downloader/application/workflow.py:390](../../../src/image_downloader/application/workflow.py#L390) | `_WorkflowExecution.download` | `BaseException` | error_info_for |
| [src/image_downloader/application/workflow.py:416](../../../src/image_downloader/application/workflow.py#L416) | `_WorkflowExecution.download` | `asyncio.CancelledError` | raise |
| [src/image_downloader/application/workflow.py:431](../../../src/image_downloader/application/workflow.py#L431) | `execute_workflow` | `Exception` | raise |
| [src/image_downloader/application/workflow.py:438](../../../src/image_downloader/application/workflow.py#L438) | `execute_workflow` | `BaseException` |  |
| [src/image_downloader/application/workflow_finalizer.py:40](../../../src/image_downloader/application/workflow_finalizer.py#L40) | `WorkflowFinalizer.finish` | `asyncio.CancelledError` | warning |
| [src/image_downloader/application/workflow_finalizer.py:67](../../../src/image_downloader/application/workflow_finalizer.py#L67) | `WorkflowFinalizer.finish` | `asyncio.CancelledError` |  |
| [src/image_downloader/application/workflow_finalizer.py:85](../../../src/image_downloader/application/workflow_finalizer.py#L85) | `revise_after_close` | `asyncio.CancelledError` |  |
| [src/image_downloader/application/workflow_finalizer.py:97](../../../src/image_downloader/application/workflow_finalizer.py#L97) | `revise_after_close` | `asyncio.CancelledError` |  |
| [src/image_downloader/application/workflow_plan.py:88](../../../src/image_downloader/application/workflow_plan.py#L88) | `_plan_workflow` | `BaseException` | raise |
| [src/image_downloader/application/workflow_plan.py:94](../../../src/image_downloader/application/workflow_plan.py#L94) | `_plan_workflow` | `(Exception, asyncio.CancelledError)` | raise, error_info_for |
| [src/image_downloader/application/workflow_recording.py:30](../../../src/image_downloader/application/workflow_recording.py#L30) | `warn_history` | `Exception` | pass |
| [src/image_downloader/application/workflow_recording.py:71](../../../src/image_downloader/application/workflow_recording.py#L71) | `record_result` | `(Exception, asyncio.CancelledError)` | warning, warn_ |
| [src/image_downloader/application/workflow_recording.py:81](../../../src/image_downloader/application/workflow_recording.py#L81) | `record_result` | `asyncio.CancelledError` | raise, warning |
| [src/image_downloader/application/workflow_recording.py:93](../../../src/image_downloader/application/workflow_recording.py#L93) | `record_result` | `Exception` | return, warning, warn_ |
| [src/image_downloader/application/workflow_recording.py:122](../../../src/image_downloader/application/workflow_recording.py#L122) | `revise_result` | `(Exception, asyncio.CancelledError)` | warning, warn_ |
| [src/image_downloader/application/workflow_recording.py:132](../../../src/image_downloader/application/workflow_recording.py#L132) | `revise_result` | `asyncio.CancelledError` | raise, warning |
| [src/image_downloader/application/workflow_recording.py:144](../../../src/image_downloader/application/workflow_recording.py#L144) | `revise_result` | `Exception` | return, warning, warn_ |
| [src/image_downloader/application/workflow_verification.py:23](../../../src/image_downloader/application/workflow_verification.py#L23) | `_files` | `ConfigurationError` | return |
| [src/image_downloader/application/workflow_verification.py:34](../../../src/image_downloader/application/workflow_verification.py#L34) | `_files` | `FileNotFoundError` |  |
| [src/image_downloader/application/workflow_verification.py:36](../../../src/image_downloader/application/workflow_verification.py#L36) | `_files` | `VerificationFileChangedError` |  |
| [src/image_downloader/application/workflow_verification.py:38](../../../src/image_downloader/application/workflow_verification.py#L38) | `_files` | `(OSError, StorageSafetyError)` |  |
| [src/image_downloader/commands/argument_rules.py:24](../../../src/image_downloader/commands/argument_rules.py#L24) | `is_http_url` | `ValueError` | return |
| [src/image_downloader/commands/config.py:189](../../../src/image_downloader/commands/config.py#L189) | `_profile_init` | `FileExistsError` | raise |
| [src/image_downloader/commands/credentials.py:37](../../../src/image_downloader/commands/credentials.py#L37) | `_stdin` | `UnicodeError` | raise, from None |
| [src/image_downloader/commands/dispatch.py:59](../../../src/image_downloader/commands/dispatch.py#L59) | `_execute` | `BaseException` |  |
| [src/image_downloader/commands/dispatch.py:81](../../../src/image_downloader/commands/dispatch.py#L81) | `main` | `KeyboardInterrupt` | return |
| [src/image_downloader/commands/dispatch.py:83](../../../src/image_downloader/commands/dispatch.py#L83) | `main` | `Exception` |  |
| [src/image_downloader/commands/dispatch.py:91](../../../src/image_downloader/commands/dispatch.py#L91) | `main` | `KeyboardInterrupt` | return |
| [src/image_downloader/commands/doctor.py:46](../../../src/image_downloader/commands/doctor.py#L46) | `doctor` | `BaseException` |  |
| [src/image_downloader/commands/outcome.py:109](../../../src/image_downloader/commands/outcome.py#L109) | `CommandOutcome.closing` | `BaseException` |  |
| [src/image_downloader/commands/outcome.py:117](../../../src/image_downloader/commands/outcome.py#L117) | `CommandOutcome.closing` | `BaseException` |  |
| [src/image_downloader/commands/outcome.py:126](../../../src/image_downloader/commands/outcome.py#L126) | `CommandOutcome.closing_sync` | `BaseException` |  |
| [src/image_downloader/commands/outcome.py:131](../../../src/image_downloader/commands/outcome.py#L131) | `CommandOutcome.closing_sync` | `BaseException` |  |
| [src/image_downloader/commands/parser.py:82](../../../src/image_downloader/commands/parser.py#L82) | `_CliArgumentParser._get_value` | `argparse.ArgumentError` | raise, return |
| [src/image_downloader/commands/parser.py:235](../../../src/image_downloader/commands/parser.py#L235) | `_CliArgumentParser.parse_args` | `ArgumentError` | raise |
| [src/image_downloader/commands/plugin.py:59](../../../src/image_downloader/commands/plugin.py#L59) | `_plugin_list` | `ConfigurationError` | warning |
| [src/image_downloader/commands/reporting.py:26](../../../src/image_downloader/commands/reporting.py#L26) | `_application_version` | `PackageNotFoundError` | return |
| [src/image_downloader/commands/reporting.py:34](../../../src/image_downloader/commands/reporting.py#L34) | `_application_version` | `(OSError, tomllib.TOMLDecodeError)` |  |
| [src/image_downloader/commands/reporting.py:156](../../../src/image_downloader/commands/reporting.py#L156) | `_user_endpoint_previews` | `ValueError` |  |
| [src/image_downloader/commands/reporting.py:305](../../../src/image_downloader/commands/reporting.py#L305) | `_endpoint_display` | `ValueError` |  |
| [src/image_downloader/commands/setup.py:46](../../../src/image_downloader/commands/setup.py#L46) | `_user_config_yaml` | `OSError` | raise |
| [src/image_downloader/commands/setup.py:68](../../../src/image_downloader/commands/setup.py#L68) | `_write_new_user_config` | `FileExistsError` | raise |
| [src/image_downloader/commands/setup.py:99](../../../src/image_downloader/commands/setup.py#L99) | `_persist_initial_user_config` | `(ConfigurationError, OSError)` | return, pass, warning |
| [src/image_downloader/commands/setup.py:105](../../../src/image_downloader/commands/setup.py#L105) | `_persist_initial_user_config` | `ConfigurationError` | pass |
| [src/image_downloader/commands/setup.py:149](../../../src/image_downloader/commands/setup.py#L149) | `_plugin_option_overrides` | `(OSError, UnicodeDecodeError, json.JSONDecodeError)` | raise |
| [src/image_downloader/commands/setup.py:178](../../../src/image_downloader/commands/setup.py#L178) | `_plugin_option_overrides` | `json.JSONDecodeError` | raise |
| [src/image_downloader/commands/setup.py:207](../../../src/image_downloader/commands/setup.py#L207) | `_option_file` | `ConfigurationError` | raise |
| [src/image_downloader/commands/validation.py:99](../../../src/image_downloader/commands/validation.py#L99) | `_check_paths` | `ConfigurationError` | raise |
| [src/image_downloader/commands/validation.py:120](../../../src/image_downloader/commands/validation.py#L120) | `_check_positional_path` | `ConfigurationError` | raise |
| [src/image_downloader/commands/validation.py:137](../../../src/image_downloader/commands/validation.py#L137) | `_check_empty_values` | `ConfigurationError` | raise, from None |
| [src/image_downloader/commands/validation.py:165](../../../src/image_downloader/commands/validation.py#L165) | `_check_verification_values` | `ValueError` | raise |
| [src/image_downloader/commands/validation.py:198](../../../src/image_downloader/commands/validation.py#L198) | `_check_workflow_target_values` | `re.error` | raise, from None |
| [src/image_downloader/commands/validation.py:252](../../../src/image_downloader/commands/validation.py#L252) | `_check_values` | `(ConfigurationError, ValueError)` | raise |
| [src/image_downloader/commands/validation.py:260](../../../src/image_downloader/commands/validation.py#L260) | `_check_values` | `ValidationError` | raise |
| [src/image_downloader/commands/validation.py:274](../../../src/image_downloader/commands/validation.py#L274) | `_check_values` | `ValidationError` | raise |
| [src/image_downloader/commands/verify.py:33](../../../src/image_downloader/commands/verify.py#L33) | `VerifyCommandHandler.handle` | `(OSError, UpdateStateError)` |  |
| [src/image_downloader/commands/workflow.py:243](../../../src/image_downloader/commands/workflow.py#L243) | `WorkflowCommandHandler.handle` | `(WorkflowExecutionError, WorkflowCancelledError)` |  |
| [src/image_downloader/commands/workflow.py:372](../../../src/image_downloader/commands/workflow.py#L372) | `_plan_command` | `(Exception, asyncio.CancelledError)` | return |
| [src/image_downloader/commands/workflow.py:392](../../../src/image_downloader/commands/workflow.py#L392) | `_plan_command` | `(Exception, asyncio.CancelledError)` |  |
| [src/image_downloader/commands/workflow_targets.py:55](../../../src/image_downloader/commands/workflow_targets.py#L55) | `_read_answer` | `(EOFError, KeyboardInterrupt)` | raise, from None |
| [src/image_downloader/commands/workflow_targets.py:209](../../../src/image_downloader/commands/workflow_targets.py#L209) | `workflow_targets_command` | `asyncio.CancelledError` | return |
| [src/image_downloader/configuration/auth_origins.py:34](../../../src/image_downloader/configuration/auth_origins.py#L34) | `_auth_pattern` | `(ValueError, TypeError)` | raise |
| [src/image_downloader/configuration/auth_origins.py:44](../../../src/image_downloader/configuration/auth_origins.py#L44) | `validate_auth_origin` | `HostGroupError` | raise |
| [src/image_downloader/configuration/auth_origins.py:46](../../../src/image_downloader/configuration/auth_origins.py#L46) | `validate_auth_origin` | `ValueError` | raise |
| [src/image_downloader/configuration/auth_origins.py:63](../../../src/image_downloader/configuration/auth_origins.py#L63) | `expand_auth_origins` | `HostGroupError` | raise |
| [src/image_downloader/configuration/auth_origins.py:65](../../../src/image_downloader/configuration/auth_origins.py#L65) | `expand_auth_origins` | `ValueError` | raise |
| [src/image_downloader/configuration/document_layers.py:56](../../../src/image_downloader/configuration/document_layers.py#L56) | `_read` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/document_layers.py:147](../../../src/image_downloader/configuration/document_layers.py#L147) | `_read_scope` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/document_layers.py:167](../../../src/image_downloader/configuration/document_layers.py#L167) | `_read_scope` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/document_layers.py:183](../../../src/image_downloader/configuration/document_layers.py#L183) | `_read_scope` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/document_layers.py:282](../../../src/image_downloader/configuration/document_layers.py#L282) | `resolve_documents` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/documents.py:158](../../../src/image_downloader/configuration/documents.py#L158) | `validate_document` | `ValidationError` | raise |
| [src/image_downloader/configuration/documents.py:212](../../../src/image_downloader/configuration/documents.py#L212) | `validate_partial_runtime.visit` | `ValidationError` | raise |
| [src/image_downloader/configuration/endpoint_origins.py:19](../../../src/image_downloader/configuration/endpoint_origins.py#L19) | `` | `ImportError` |  |
| [src/image_downloader/configuration/endpoint_origins.py:36](../../../src/image_downloader/configuration/endpoint_origins.py#L36) | `_suffix_list` | `(OSError, UnicodeError, ValueError)` | return |
| [src/image_downloader/configuration/endpoint_origins.py:83](../../../src/image_downloader/configuration/endpoint_origins.py#L83) | `OriginPattern.parse` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/endpoint_origins.py:199](../../../src/image_downloader/configuration/endpoint_origins.py#L199) | `expand_origins` | `ValueError` | raise |
| [src/image_downloader/configuration/host_groups.py:56](../../../src/image_downloader/configuration/host_groups.py#L56) | `normalize_host_groups` | `(ValueError, ConfigurationError)` | raise |
| [src/image_downloader/configuration/hosts.py:12](../../../src/image_downloader/configuration/hosts.py#L12) | `` | `ImportError` |  |
| [src/image_downloader/configuration/hosts.py:38](../../../src/image_downloader/configuration/hosts.py#L38) | `normalize_host` | `ValueError` | pass |
| [src/image_downloader/configuration/hosts.py:42](../../../src/image_downloader/configuration/hosts.py#L42) | `normalize_host` | `UnicodeError` | raise |
| [src/image_downloader/configuration/inventory.py:29](../../../src/image_downloader/configuration/inventory.py#L29) | `host_from_name` | `ValueError` | raise |
| [src/image_downloader/configuration/migration.py:327](../../../src/image_downloader/configuration/migration.py#L327) | `apply_migration` | `FileExistsError` | raise |
| [src/image_downloader/configuration/normalization.py:172](../../../src/image_downloader/configuration/normalization.py#L172) | `_apply_cleanup` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/normalization.py:174](../../../src/image_downloader/configuration/normalization.py#L174) | `_apply_cleanup` | `(OSError, UnicodeDecodeError, ValueError, YAMLError)` | raise |
| [src/image_downloader/configuration/normalization.py:193](../../../src/image_downloader/configuration/normalization.py#L193) | `_atomic_replace` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/normalization.py:195](../../../src/image_downloader/configuration/normalization.py#L195) | `_atomic_replace` | `OSError` | raise |
| [src/image_downloader/configuration/normalization.py:203](../../../src/image_downloader/configuration/normalization.py#L203) | `_atomic_replace` | `OSError` | pass |
| [src/image_downloader/configuration/plugin_layers.py:82](../../../src/image_downloader/configuration/plugin_layers.py#L82) | `_validate_endpoint_layers` | `ValidationError` | raise |
| [src/image_downloader/configuration/resolution.py:69](../../../src/image_downloader/configuration/resolution.py#L69) | `validate_config` | `ValidationError` | raise |
| [src/image_downloader/configuration/resolution.py:79](../../../src/image_downloader/configuration/resolution.py#L79) | `_read_yaml_document` | `DuplicateYamlKeyError` | raise |
| [src/image_downloader/configuration/resolution.py:87](../../../src/image_downloader/configuration/resolution.py#L87) | `_read_yaml_document` | `yaml.YAMLError` | raise |
| [src/image_downloader/configuration/resolution.py:93](../../../src/image_downloader/configuration/resolution.py#L93) | `_read_yaml_document` | `(OSError, UnicodeDecodeError)` | raise |
| [src/image_downloader/configuration/resolution.py:114](../../../src/image_downloader/configuration/resolution.py#L114) | `_resolved_yaml_path` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/resolution.py:133](../../../src/image_downloader/configuration/resolution.py#L133) | `_resolved_yaml_path` | `ValueError` | raise |
| [src/image_downloader/configuration/resolution.py:190](../../../src/image_downloader/configuration/resolution.py#L190) | `_validate_layer_values` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/resolution.py:202](../../../src/image_downloader/configuration/resolution.py#L202) | `_validate_layer_values` | `ValidationError` | raise |
| [src/image_downloader/configuration/resolution.py:241](../../../src/image_downloader/configuration/resolution.py#L241) | `_read_layer` | `ConfigurationError` | raise |
| [src/image_downloader/configuration/resolution.py:327](../../../src/image_downloader/configuration/resolution.py#L327) | `_validate_effective_auth_access` | `HostGroupError` | raise |
| [src/image_downloader/configuration/resolution.py:331](../../../src/image_downloader/configuration/resolution.py#L331) | `_validate_effective_auth_access` | `ValueError` | pass |
| [src/image_downloader/credentials/access.py:65](../../../src/image_downloader/credentials/access.py#L65) | `compile_auth_access` | `HostGroupError` | raise |
| [src/image_downloader/credentials/access.py:74](../../../src/image_downloader/credentials/access.py#L74) | `compile_auth_access` | `AuthOriginError` | raise |
| [src/image_downloader/credentials/access.py:133](../../../src/image_downloader/credentials/access.py#L133) | `console_login_approver` | `EOFError` | return |
| [src/image_downloader/credentials/keyring.py:35](../../../src/image_downloader/credentials/keyring.py#L35) | `MasterKeyStore._backend` | `VaultError` | raise |
| [src/image_downloader/credentials/keyring.py:37](../../../src/image_downloader/credentials/keyring.py#L37) | `MasterKeyStore._backend` | `Exception` | raise, from None |
| [src/image_downloader/credentials/keyring.py:48](../../../src/image_downloader/credentials/keyring.py#L48) | `MasterKeyStore.get` | `VaultError` | raise |
| [src/image_downloader/credentials/keyring.py:50](../../../src/image_downloader/credentials/keyring.py#L50) | `MasterKeyStore.get` | `Exception` | raise, from None |
| [src/image_downloader/credentials/keyring.py:62](../../../src/image_downloader/credentials/keyring.py#L62) | `MasterKeyStore.create` | `VaultError` | raise |
| [src/image_downloader/credentials/keyring.py:64](../../../src/image_downloader/credentials/keyring.py#L64) | `MasterKeyStore.create` | `Exception` | raise, from None |
| [src/image_downloader/credentials/keyring.py:73](../../../src/image_downloader/credentials/keyring.py#L73) | `MasterKeyStore.delete` | `VaultError` | raise |
| [src/image_downloader/credentials/keyring.py:75](../../../src/image_downloader/credentials/keyring.py#L75) | `MasterKeyStore.delete` | `Exception` | raise, from None |
| [src/image_downloader/credentials/overrides.py:37](../../../src/image_downloader/credentials/overrides.py#L37) | `validate_auth_changes` | `ValidationError` | raise |
| [src/image_downloader/credentials/profile_store.py:40](../../../src/image_downloader/credentials/profile_store.py#L40) | `secret_value` | `UnicodeError` | raise, from None |
| [src/image_downloader/credentials/vault.py:54](../../../src/image_downloader/credentials/vault.py#L54) | `identifier` | `ValueError` | raise, from None |
| [src/image_downloader/credentials/vault.py:104](../../../src/image_downloader/credentials/vault.py#L104) | `CredentialVault.locked` | `OSError` | raise, from None |
| [src/image_downloader/credentials/vault.py:285](../../../src/image_downloader/credentials/vault.py#L285) | `CredentialVault._validated` | `(ValueError, TypeError, UnicodeError, RecursionError)` | raise, from None |
| [src/image_downloader/credentials/vault.py:295](../../../src/image_downloader/credentials/vault.py#L295) | `CredentialVault.backup` | `ValueError` |  |
| [src/image_downloader/credentials/vault_crypto.py:28](../../../src/image_downloader/credentials/vault_crypto.py#L28) | `decode` | `(ValueError, UnicodeError, RecursionError)` | raise, from None |
| [src/image_downloader/credentials/vault_crypto.py:44](../../../src/image_downloader/credentials/vault_crypto.py#L44) | `binary` | `(ValueError, TypeError)` | raise, from None |
| [src/image_downloader/credentials/vault_crypto.py:58](../../../src/image_downloader/credentials/vault_crypto.py#L58) | `unseal` | `(InvalidTag, ValueError, TypeError, OverflowError)` | raise, from None |
| [src/image_downloader/credentials/vault_crypto.py:104](../../../src/image_downloader/credentials/vault_crypto.py#L104) | `backup_key` | `(AttributeError, UnicodeError)` | raise, from None |
| [src/image_downloader/devtools/cli.py:174](../../../src/image_downloader/devtools/cli.py#L174) | `WorkerClient.close` | `(OSError, subprocess.TimeoutExpired)` |  |
| [src/image_downloader/devtools/cli.py:178](../../../src/image_downloader/devtools/cli.py#L178) | `WorkerClient.close` | `subprocess.TimeoutExpired` |  |
| [src/image_downloader/devtools/cli.py:192](../../../src/image_downloader/devtools/cli.py#L192) | `WorkerClient.close` | `OSError` | pass |
| [src/image_downloader/devtools/cli.py:245](../../../src/image_downloader/devtools/cli.py#L245) | `session_loop` | `(ValueError, KeyError, IndexError)` |  |
| [src/image_downloader/devtools/cli.py:283](../../../src/image_downloader/devtools/cli.py#L283) | `execution_command` | `KeyboardInterrupt` |  |
| [src/image_downloader/devtools/cli.py:286](../../../src/image_downloader/devtools/cli.py#L286) | `execution_command` | `queue.Empty` |  |
| [src/image_downloader/devtools/cli.py:318](../../../src/image_downloader/devtools/cli.py#L318) | `main` | `KeyboardInterrupt` | return |
| [src/image_downloader/devtools/cli.py:320](../../../src/image_downloader/devtools/cli.py#L320) | `main` | `(ValueError, TypeError, KeyError, OSError)` | return |
| [src/image_downloader/devtools/cli.py:323](../../../src/image_downloader/devtools/cli.py#L323) | `main` | `Exception` | return |
| [src/image_downloader/devtools/generation.py:490](../../../src/image_downloader/devtools/generation.py#L490) | `apply_changes` | `BaseException` | raise |
| [src/image_downloader/devtools/loading.py:137](../../../src/image_downloader/devtools/loading.py#L137) | `_trace_method.async_call` | `BaseException` | raise |
| [src/image_downloader/devtools/loading.py:148](../../../src/image_downloader/devtools/loading.py#L148) | `_trace_method.sync_call` | `BaseException` | raise |
| [src/image_downloader/devtools/loading.py:206](../../../src/image_downloader/devtools/loading.py#L206) | `describe_methods` | `(TypeError, ValueError)` |  |
| [src/image_downloader/devtools/output.py:30](../../../src/image_downloader/devtools/output.py#L30) | `read_document` | `DuplicateYamlKeyError` | raise |
| [src/image_downloader/devtools/runtime.py:82](../../../src/image_downloader/devtools/runtime.py#L82) | `DevelopmentCredentials.get_plugin` | `SecretNotFoundError` | raise, return |
| [src/image_downloader/devtools/runtime.py:171](../../../src/image_downloader/devtools/runtime.py#L171) | `bind_input` | `(TypeError, ValueError, KeyError, AttributeError, IndexError, OSError)` | raise |
| [src/image_downloader/devtools/runtime.py:409](../../../src/image_downloader/devtools/runtime.py#L409) | `DevelopmentSession.call` | `TypeError` | raise |
| [src/image_downloader/devtools/runtime.py:451](../../../src/image_downloader/devtools/runtime.py#L451) | `DevelopmentSession.call` | `BaseException` | raise |
| [src/image_downloader/devtools/runtime.py:466](../../../src/image_downloader/devtools/runtime.py#L466) | `DevelopmentSession._bind_plugin_data` | `(TypeError, ValueError)` | raise |
| [src/image_downloader/devtools/runtime.py:565](../../../src/image_downloader/devtools/runtime.py#L565) | `DevelopmentSession.close` | `BaseException` |  |
| [src/image_downloader/devtools/transport.py:26](../../../src/image_downloader/devtools/transport.py#L26) | `_text_body` | `UnicodeError` | return |
| [src/image_downloader/devtools/transport.py:86](../../../src/image_downloader/devtools/transport.py#L86) | `FixtureTransport._body_matches` | `(ValueError, UnicodeError)` | return |
| [src/image_downloader/devtools/transport.py:121](../../../src/image_downloader/devtools/transport.py#L121) | `TraceTransport.handle_async_request` | `BaseException` | raise |
| [src/image_downloader/devtools/worker.py:99](../../../src/image_downloader/devtools/worker.py#L99) | `run` | `Exception` |  |
| [src/image_downloader/devtools/worker.py:108](../../../src/image_downloader/devtools/worker.py#L108) | `run` | `BaseException` |  |
| [src/image_downloader/devtools/worker.py:121](../../../src/image_downloader/devtools/worker.py#L121) | `run` | `BaseException` |  |
| [src/image_downloader/media/artifact_pipeline.py:244](../../../src/image_downloader/media/artifact_pipeline.py#L244) | `ArtifactPipeline._save_artifact` | `ImageDecodeError` | pass |
| [src/image_downloader/media/image_processor.py:131](../../../src/image_downloader/media/image_processor.py#L131) | `ImageProcessor._submit` | `BrokenProcessPool` | raise |
| [src/image_downloader/media/image_processor.py:135](../../../src/image_downloader/media/image_processor.py#L135) | `ImageProcessor._submit` | `BrokenProcessPool` | raise |
| [src/image_downloader/media/image_processor.py:195](../../../src/image_downloader/media/image_processor.py#L195) | `_process_image` | `(ConfigurationError, ImageDecodeError, ImageDimensionLimitError, UnsupportedImageFormatError)` | raise |
| [src/image_downloader/media/image_processor.py:197](../../../src/image_downloader/media/image_processor.py#L197) | `_process_image` | `Exception` | raise |
| [src/image_downloader/media/image_processor.py:239](../../../src/image_downloader/media/image_processor.py#L239) | `_inspect_image` | `ImageDimensionLimitError` | raise |
| [src/image_downloader/media/image_processor.py:241](../../../src/image_downloader/media/image_processor.py#L241) | `_inspect_image` | `Exception` | raise |
| [src/image_downloader/media/image_processor.py:260](../../../src/image_downloader/media/image_processor.py#L260) | `_describe_image` | `ImageDimensionLimitError` | raise |
| [src/image_downloader/media/image_processor.py:262](../../../src/image_downloader/media/image_processor.py#L262) | `_describe_image` | `Exception` | raise |
| [src/image_downloader/media/processor_chain.py:78](../../../src/image_downloader/media/processor_chain.py#L78) | `OperationProcessorChain.__aenter__` | `BaseException` | raise |
| [src/image_downloader/media/processor_chain.py:99](../../../src/image_downloader/media/processor_chain.py#L99) | `OperationProcessorChain._close` | `BaseException` | pass |
| [src/image_downloader/media/processor_chain.py:111](../../../src/image_downloader/media/processor_chain.py#L111) | `OperationProcessorChain._close` | `BaseException` | pass |
| [src/image_downloader/models.py:196](../../../src/image_downloader/models.py#L196) | `RequestResponse.set_cookies` | `CookieError` | continue |
| [src/image_downloader/models.py:869](../../../src/image_downloader/models.py#L869) | `WorkflowTargetSelector.__post_init__` | `re.error` | raise, from None |
| [src/image_downloader/observability/diagnostic_safety.py:13](../../../src/image_downloader/observability/diagnostic_safety.py#L13) | `warn_diagnostic_failure` | `Exception` | pass |
| [src/image_downloader/observability/diagnostic_safety.py:20](../../../src/image_downloader/observability/diagnostic_safety.py#L20) | `best_effort_diagnostic` | `Exception` | warn_ |
| [src/image_downloader/observability/diagnostic_safety.py:27](../../../src/image_downloader/observability/diagnostic_safety.py#L27) | `best_effort_diagnostic_sync` | `Exception` | warn_ |
| [src/image_downloader/observability/events.py:127](../../../src/image_downloader/observability/events.py#L127) | `EventBus.emit` | `Exception` |  |
| [src/image_downloader/observability/events.py:189](../../../src/image_downloader/observability/events.py#L189) | `EventBus._log_observer_failure` | `Exception` | return |
| [src/image_downloader/observability/logging.py:123](../../../src/image_downloader/observability/logging.py#L123) | `_CapturedPythonLogHandler.emit` | `Exception` | return |
| [src/image_downloader/observability/logging.py:237](../../../src/image_downloader/observability/logging.py#L237) | `DownloadLogger.flush_python_log_capture` | `queue.Empty` |  |
| [src/image_downloader/observability/logging.py:489](../../../src/image_downloader/observability/logging.py#L489) | `DownloadLogger.close` | `Exception` | warn_ |
| [src/image_downloader/observability/logging.py:493](../../../src/image_downloader/observability/logging.py#L493) | `DownloadLogger.close` | `Exception` | warn_ |
| [src/image_downloader/observability/notification_delivery.py:36](../../../src/image_downloader/observability/notification_delivery.py#L36) | `_normalize_diagnostic_host` | `ValueError` | return |
| [src/image_downloader/observability/notification_delivery.py:41](../../../src/image_downloader/observability/notification_delivery.py#L41) | `_normalize_diagnostic_host` | `UnicodeError` | return |
| [src/image_downloader/observability/notification_delivery.py:70](../../../src/image_downloader/observability/notification_delivery.py#L70) | `_refused_domains` | `(HeaderParseError, ValueError, IndexError, RecursionError)` |  |
| [src/image_downloader/observability/notification_delivery.py:120](../../../src/image_downloader/observability/notification_delivery.py#L120) | `DesktopNotificationSender.send` | `ImportError` | raise |
| [src/image_downloader/observability/notifications.py:215](../../../src/image_downloader/observability/notifications.py#L215) | `NotificationService._deliver` | `Exception` | return |
| [src/image_downloader/observability/scope.py:46](../../../src/image_downloader/observability/scope.py#L46) | `OperationDiagnosticsScope.__aexit__` | `Exception` | warn_ |
| [src/image_downloader/observability/scope.py:51](../../../src/image_downloader/observability/scope.py#L51) | `OperationDiagnosticsScope.__aexit__` | `Exception` | warn_ |
| [src/image_downloader/observability/scope.py:59](../../../src/image_downloader/observability/scope.py#L59) | `OperationDiagnosticsScope.__aexit__` | `Exception` | warn_ |
| [src/image_downloader/output/original_filename.py:144](../../../src/image_downloader/output/original_filename.py#L144) | `_decode_extended_filename` | `(LookupError, UnicodeDecodeError)` | return |
| [src/image_downloader/output/original_filename.py:151](../../../src/image_downloader/output/original_filename.py#L151) | `_url_filename` | `ValueError` | return |
| [src/image_downloader/output/output_lock.py:38](../../../src/image_downloader/output/output_lock.py#L38) | `OutputDirectoryLocks.hold` | `BaseException` | raise, pass |
| [src/image_downloader/output/output_lock.py:41](../../../src/image_downloader/output/output_lock.py#L41) | `OutputDirectoryLocks.hold` | `Exception` | pass |
| [src/image_downloader/output/output_lock.py:50](../../../src/image_downloader/output/output_lock.py#L50) | `OutputDirectoryLocks.hold` | `Exception` | pass |
| [src/image_downloader/output/output_writer.py:66](../../../src/image_downloader/output/output_writer.py#L66) | `OutputWriter._publish` | `BaseException` | raise |
| [src/image_downloader/plugins/builtin.py:55](../../../src/image_downloader/plugins/builtin.py#L55) | `_automatic_referer` | `(httpx.InvalidURL, ValueError)` | return |
| [src/image_downloader/plugins/builtin.py:81](../../../src/image_downloader/plugins/builtin.py#L81) | `_ImageParser.handle_starttag` | `ValueError` | pass |
| [src/image_downloader/plugins/html_encoding.py:72](../../../src/image_downloader/plugins/html_encoding.py#L72) | `_decode_html` | `UnicodeDecodeError` | pass |
| [src/image_downloader/plugins/install_area.py:37](../../../src/image_downloader/plugins/install_area.py#L37) | `install_area` | `(OSError, ValueError, TypeError)` | raise |
| [src/image_downloader/plugins/install_area.py:69](../../../src/image_downloader/plugins/install_area.py#L69) | `transaction_records` | `(OSError, ValueError, TypeError)` | raise |
| [src/image_downloader/plugins/install_transaction.py:25](../../../src/image_downloader/plugins/install_transaction.py#L25) | `warn_install_cleanup` | `BaseException` | pass |
| [src/image_downloader/plugins/install_transaction.py:129](../../../src/image_downloader/plugins/install_transaction.py#L129) | `PluginInstallTransaction._recover` | `BaseException` | return, warn_ |
| [src/image_downloader/plugins/install_transaction.py:139](../../../src/image_downloader/plugins/install_transaction.py#L139) | `PluginInstallTransaction._recover` | `BaseException` | pass, warn_ |
| [src/image_downloader/plugins/install_transaction.py:142](../../../src/image_downloader/plugins/install_transaction.py#L142) | `PluginInstallTransaction._recover` | `BaseException` | pass |
| [src/image_downloader/plugins/install_transaction.py:164](../../../src/image_downloader/plugins/install_transaction.py#L164) | `PluginInstallTransaction.publish` | `BaseException` | raise |
| [src/image_downloader/plugins/install_transaction.py:186](../../../src/image_downloader/plugins/install_transaction.py#L186) | `PluginInstallTransaction.close` | `BaseException` | raise, warn_ |
| [src/image_downloader/plugins/lifecycle.py:145](../../../src/image_downloader/plugins/lifecycle.py#L145) | `PluginDiscovery.discover` | `Exception` |  |
| [src/image_downloader/plugins/lifecycle.py:208](../../../src/image_downloader/plugins/lifecycle.py#L208) | `PluginManifestVerifier.verify` | `Exception` | continue |
| [src/image_downloader/plugins/lifecycle.py:217](../../../src/image_downloader/plugins/lifecycle.py#L217) | `PluginManifestVerifier.verify` | `Exception` |  |
| [src/image_downloader/plugins/lifecycle.py:245](../../../src/image_downloader/plugins/lifecycle.py#L245) | `PluginManifestVerifier._load_catalog` | `ConfigurationError` | raise, return |
| [src/image_downloader/plugins/lifecycle.py:337](../../../src/image_downloader/plugins/lifecycle.py#L337) | `PluginClassLoader._import_class` | `PluginError` | raise |
| [src/image_downloader/plugins/lifecycle.py:340](../../../src/image_downloader/plugins/lifecycle.py#L340) | `PluginClassLoader._import_class` | `Exception` | raise |
| [src/image_downloader/plugins/lifecycle.py:343](../../../src/image_downloader/plugins/lifecycle.py#L343) | `PluginClassLoader._import_class` | `BaseException` | raise |
| [src/image_downloader/plugins/lifecycle.py:404](../../../src/image_downloader/plugins/lifecycle.py#L404) | `PluginClassLoader.construct` | `PluginError` | raise |
| [src/image_downloader/plugins/lifecycle.py:406](../../../src/image_downloader/plugins/lifecycle.py#L406) | `PluginClassLoader.construct` | `Exception` | raise |
| [src/image_downloader/plugins/management.py:177](../../../src/image_downloader/plugins/management.py#L177) | `_installed_plugin_target` | `PluginError` | continue |
| [src/image_downloader/plugins/management.py:266](../../../src/image_downloader/plugins/management.py#L266) | `install_plugin` | `BaseException` | raise |
| [src/image_downloader/plugins/management.py:275](../../../src/image_downloader/plugins/management.py#L275) | `install_plugin` | `BaseException` | raise, warn_ |
| [src/image_downloader/plugins/management.py:296](../../../src/image_downloader/plugins/management.py#L296) | `_installed_directories` | `PluginError` | continue |
| [src/image_downloader/plugins/management.py:325](../../../src/image_downloader/plugins/management.py#L325) | `uninstall_plugin` | `Exception` | raise |
| [src/image_downloader/plugins/plugin_catalog.py:130](../../../src/image_downloader/plugins/plugin_catalog.py#L130) | `PluginCatalog.load` | `(OSError, UnicodeDecodeError, TypeError, ValueError, KeyError, json.JSONDecodeError, InvalidVersion)` | raise |
| [src/image_downloader/plugins/plugin_files.py:28](../../../src/image_downloader/plugins/plugin_files.py#L28) | `_is_link` | `OSError` | raise |
| [src/image_downloader/plugins/plugin_files.py:44](../../../src/image_downloader/plugins/plugin_files.py#L44) | `_read_json` | `(OSError, UnicodeDecodeError, json.JSONDecodeError)` | raise |
| [src/image_downloader/plugins/plugin_invoker.py:105](../../../src/image_downloader/plugins/plugin_invoker.py#L105) | `PluginInvoker._invoke_async` | `ImageDownloaderError` | raise |
| [src/image_downloader/plugins/plugin_invoker.py:107](../../../src/image_downloader/plugins/plugin_invoker.py#L107) | `PluginInvoker._invoke_async` | `Exception` | raise |
| [src/image_downloader/plugins/plugin_invoker.py:113](../../../src/image_downloader/plugins/plugin_invoker.py#L113) | `PluginInvoker._invoke_sync` | `ImageDownloaderError` | raise |
| [src/image_downloader/plugins/plugin_invoker.py:115](../../../src/image_downloader/plugins/plugin_invoker.py#L115) | `PluginInvoker._invoke_sync` | `Exception` | raise |
| [src/image_downloader/plugins/plugin_invoker.py:397](../../../src/image_downloader/plugins/plugin_invoker.py#L397) | `PluginInvoker.cleanup_after_use` | `ImageDownloaderError` | raise |
| [src/image_downloader/plugins/plugin_invoker.py:399](../../../src/image_downloader/plugins/plugin_invoker.py#L399) | `PluginInvoker.cleanup_after_use` | `Exception` | raise |
| [src/image_downloader/plugins/plugin_manifest.py:177](../../../src/image_downloader/plugins/plugin_manifest.py#L177) | `_validate_manifest` | `InvalidVersion` | raise |
| [src/image_downloader/plugins/plugin_manifest.py:197](../../../src/image_downloader/plugins/plugin_manifest.py#L197) | `_validate_manifest` | `(TypeError, ValueError)` | raise |
| [src/image_downloader/plugins/plugin_manifest.py:203](../../../src/image_downloader/plugins/plugin_manifest.py#L203) | `_validate_manifest` | `(TypeError, ValueError)` | raise |
| [src/image_downloader/plugins/plugin_manifest.py:265](../../../src/image_downloader/plugins/plugin_manifest.py#L265) | `read_manifest` | `ConfigurationError` | raise |
| [src/image_downloader/plugins/plugin_manifest.py:285](../../../src/image_downloader/plugins/plugin_manifest.py#L285) | `author_settings` | `(OSError, UnicodeDecodeError, yaml.YAMLError)` | raise |
| [src/image_downloader/plugins/plugin_validation.py:42](../../../src/image_downloader/plugins/plugin_validation.py#L42) | `validate_plugin_data` | `(TypeError, ValueError, RecursionError)` | raise |
| [src/image_downloader/plugins/plugin_validation.py:87](../../../src/image_downloader/plugins/plugin_validation.py#L87) | `validate_publication` | `(TypeError, ValueError, AttributeError)` | raise, return |
| [src/image_downloader/plugins/plugin_verification.py:79](../../../src/image_downloader/plugins/plugin_verification.py#L79) | `verify_plugin_signature` | `(TypeError, ValueError, InvalidSignature)` | raise |
| [src/image_downloader/plugins/runtime.py:256](../../../src/image_downloader/plugins/runtime.py#L256) | `PluginRuntime.effective_download_policy` | `ValueError` | raise |
| [src/image_downloader/plugins/runtime.py:276](../../../src/image_downloader/plugins/runtime.py#L276) | `PluginRuntime.effective_connections` | `ConfigurationError` | raise |
| [src/image_downloader/plugins/runtime.py:287](../../../src/image_downloader/plugins/runtime.py#L287) | `PluginRuntime.effective_connections` | `ValidationError` | raise |
| [src/image_downloader/plugins/runtime.py:291](../../../src/image_downloader/plugins/runtime.py#L291) | `PluginRuntime.effective_connections` | `ValueError` | raise |
| [src/image_downloader/plugins/runtime.py:388](../../../src/image_downloader/plugins/runtime.py#L388) | `PluginRuntime.prepare` | `Exception` |  |
| [src/image_downloader/plugins/runtime.py:410](../../../src/image_downloader/plugins/runtime.py#L410) | `PluginRuntime.doctor_validate` | `Exception` |  |
| [src/image_downloader/plugins/source_loader.py:31](../../../src/image_downloader/plugins/source_loader.py#L31) | `_SourceContext.check_directory` | `(ValueError, ConfigurationError)` | raise |
| [src/image_downloader/plugins/source_loader.py:58](../../../src/image_downloader/plugins/source_loader.py#L58) | `_SourceContext.read_source` | `(OSError, ValueError)` | raise |
| [src/image_downloader/privacy/log_safety.py:84](../../../src/image_downloader/privacy/log_safety.py#L84) | `safe_url` | `ValueError` |  |
| [src/image_downloader/privacy/log_safety.py:100](../../../src/image_downloader/privacy/log_safety.py#L100) | `safe_url` | `Exception` | return |
| [src/image_downloader/privacy/log_safety.py:127](../../../src/image_downloader/privacy/log_safety.py#L127) | `safe_locator` | `Exception` | return |
| [src/image_downloader/privacy/log_safety.py:137](../../../src/image_downloader/privacy/log_safety.py#L137) | `safe_relative_path` | `(OSError, ValueError)` | return |
| [src/image_downloader/storage/_path_limits.py:51](../../../src/image_downloader/storage/_path_limits.py#L51) | `_nearest_parent` | `(OSError, ValueError)` | pass |
| [src/image_downloader/storage/_path_limits.py:102](../../../src/image_downloader/storage/_path_limits.py#L102) | `_component_limit` | `(OSError, ValueError, AttributeError)` |  |
| [src/image_downloader/storage/_path_limits.py:135](../../../src/image_downloader/storage/_path_limits.py#L135) | `_path_diagnostic` | `(OSError, ValueError)` | pass |
| [src/image_downloader/storage/_path_limits.py:148](../../../src/image_downloader/storage/_path_limits.py#L148) | `_path_errors` | `(OSError, ValueError)` | raise |
| [src/image_downloader/storage/browser_cookies.py:66](../../../src/image_downloader/storage/browser_cookies.py#L66) | `_validate_state` | `(ValueError, TypeError, KeyError, AttributeError, RecursionError)` | raise, from None |
| [src/image_downloader/storage/browser_cookies.py:95](../../../src/image_downloader/storage/browser_cookies.py#L95) | `import_chrome` | `FileNotFoundError` | raise, from None |
| [src/image_downloader/storage/browser_cookies.py:97](../../../src/image_downloader/storage/browser_cookies.py#L97) | `import_chrome` | `PermissionError` | raise, from None |
| [src/image_downloader/storage/browser_cookies.py:99](../../../src/image_downloader/storage/browser_cookies.py#L99) | `import_chrome` | `VerificationFileChangedError` | raise, from None |
| [src/image_downloader/storage/browser_cookies.py:101](../../../src/image_downloader/storage/browser_cookies.py#L101) | `import_chrome` | `(ConfigurationError, StorageSafetyError)` | raise, from None |
| [src/image_downloader/storage/browser_cookies.py:103](../../../src/image_downloader/storage/browser_cookies.py#L103) | `import_chrome` | `OSError` | raise, from None |
| [src/image_downloader/storage/browser_cookies.py:113](../../../src/image_downloader/storage/browser_cookies.py#L113) | `_load` | `ImportError` | raise, from None |
| [src/image_downloader/storage/browser_cookies.py:115](../../../src/image_downloader/storage/browser_cookies.py#L115) | `_load` | `Exception` | raise, from None |
| [src/image_downloader/storage/browser_cookies.py:124](../../../src/image_downloader/storage/browser_cookies.py#L124) | `_load` | `Exception` | raise, from None |
| [src/image_downloader/storage/cookie_selection.py:25](../../../src/image_downloader/storage/cookie_selection.py#L25) | `BrowserCookieSelection.for_host` | `ValueError` |  |
| [src/image_downloader/storage/cookie_selection.py:35](../../../src/image_downloader/storage/cookie_selection.py#L35) | `BrowserCookieSelection.accepts` | `ConfigurationError` | return |
| [src/image_downloader/storage/cookies.py:70](../../../src/image_downloader/storage/cookies.py#L70) | `CookieStore._load_unlocked` | `AuthenticationError` | raise |
| [src/image_downloader/storage/cookies.py:72](../../../src/image_downloader/storage/cookies.py#L72) | `CookieStore._load_unlocked` | `(OSError, ValueError, TypeError, RecursionError, json.JSONDecodeError, InvalidTag)` | raise, from None |
| [src/image_downloader/storage/cookies.py:84](../../../src/image_downloader/storage/cookies.py#L84) | `CookieStore._save_unlocked` | `AuthenticationError` | raise |
| [src/image_downloader/storage/cookies.py:86](../../../src/image_downloader/storage/cookies.py#L86) | `CookieStore._save_unlocked` | `OSError` | raise, from None |
| [src/image_downloader/storage/cookies.py:97](../../../src/image_downloader/storage/cookies.py#L97) | `CookieStore.export_file` | `OSError` | raise |
| [src/image_downloader/storage/cookies.py:106](../../../src/image_downloader/storage/cookies.py#L106) | `CookieStore.import_file` | `OSError` | raise |
| [src/image_downloader/storage/cookies.py:112](../../../src/image_downloader/storage/cookies.py#L112) | `CookieStore.import_file` | `(ValueError, TypeError, RecursionError, json.JSONDecodeError, InvalidTag)` | raise, from None |
| [src/image_downloader/storage/cookies.py:140](../../../src/image_downloader/storage/cookies.py#L140) | `CookieStore._discover_browser` | `ImportError` | raise |
| [src/image_downloader/storage/cookies.py:226](../../../src/image_downloader/storage/cookies.py#L226) | `_normalize_browser_cookies` | `(ValueError, TypeError, AttributeError, OverflowError, RecursionError)` | raise, from None |
| [src/image_downloader/storage/filesystem.py:167](../../../src/image_downloader/storage/filesystem.py#L167) | `FileSystem._write_bytes_atomic` | `BaseException` | raise, pass |
| [src/image_downloader/storage/filesystem.py:171](../../../src/image_downloader/storage/filesystem.py#L171) | `FileSystem._write_bytes_atomic` | `BaseException` | pass |
| [src/image_downloader/storage/filesystem.py:195](../../../src/image_downloader/storage/filesystem.py#L195) | `FileSystem.open_text_append` | `Exception` | raise |
| [src/image_downloader/storage/filesystem.py:224](../../../src/image_downloader/storage/filesystem.py#L224) | `FileSystem._assert_safe_ancestors` | `ValueError` | raise |
| [src/image_downloader/storage/filesystem.py:253](../../../src/image_downloader/storage/filesystem.py#L253) | `FileSystem._lstat` | `FileNotFoundError` | return |
| [src/image_downloader/storage/filesystem.py:281](../../../src/image_downloader/storage/filesystem.py#L281) | `_remove_temporary` | `FileNotFoundError` |  |
| [src/image_downloader/storage/filesystem.py:284](../../../src/image_downloader/storage/filesystem.py#L284) | `_remove_temporary` | `(OSError, ValueError)` | pass |
| [src/image_downloader/storage/filesystem.py:286](../../../src/image_downloader/storage/filesystem.py#L286) | `_remove_temporary` | `BaseException` |  |
| [src/image_downloader/storage/filesystem.py:305](../../../src/image_downloader/storage/filesystem.py#L305) | `atomic_write` | `Exception` | raise, pass |
| [src/image_downloader/storage/filesystem.py:308](../../../src/image_downloader/storage/filesystem.py#L308) | `atomic_write` | `(OSError, ValueError)` | pass |
| [src/image_downloader/storage/interprocess_lock.py:36](../../../src/image_downloader/storage/interprocess_lock.py#L36) | `_warn_cleanup_failure` | `BaseException` | pass |
| [src/image_downloader/storage/interprocess_lock.py:70](../../../src/image_downloader/storage/interprocess_lock.py#L70) | `_file_state` | `FileNotFoundError` | return |
| [src/image_downloader/storage/interprocess_lock.py:92](../../../src/image_downloader/storage/interprocess_lock.py#L92) | `_windows_crt` | `(OSError, AttributeError)` | return |
| [src/image_downloader/storage/interprocess_lock.py:112](../../../src/image_downloader/storage/interprocess_lock.py#L112) | `_open_existing_append` | `OSError` | raise |
| [src/image_downloader/storage/interprocess_lock.py:127](../../../src/image_downloader/storage/interprocess_lock.py#L127) | `_remove_owned_temporary` | `BaseException` | warn_ |
| [src/image_downloader/storage/interprocess_lock.py:159](../../../src/image_downloader/storage/interprocess_lock.py#L159) | `_publish_windows_lock_file` | `FileExistsError` | raise, from None |
| [src/image_downloader/storage/interprocess_lock.py:169](../../../src/image_downloader/storage/interprocess_lock.py#L169) | `_publish_windows_lock_file` | `BaseException` | warn_ |
| [src/image_downloader/storage/interprocess_lock.py:174](../../../src/image_downloader/storage/interprocess_lock.py#L174) | `_publish_windows_lock_file` | `BaseException` | warn_ |
| [src/image_downloader/storage/interprocess_lock.py:208](../../../src/image_downloader/storage/interprocess_lock.py#L208) | `_WindowsLockBackend.try_acquire` | `OSError` | raise, return |
| [src/image_downloader/storage/interprocess_lock.py:227](../../../src/image_downloader/storage/interprocess_lock.py#L227) | `_PosixLockBackend.try_acquire` | `OSError` | raise, return |
| [src/image_downloader/storage/interprocess_lock.py:269](../../../src/image_downloader/storage/interprocess_lock.py#L269) | `InterProcessFileLock.acquire` | `BaseException` | raise |
| [src/image_downloader/storage/interprocess_lock.py:293](../../../src/image_downloader/storage/interprocess_lock.py#L293) | `InterProcessFileLock.acquire_async` | `BaseException` | raise |
| [src/image_downloader/storage/interprocess_lock.py:307](../../../src/image_downloader/storage/interprocess_lock.py#L307) | `InterProcessFileLock.release` | `BaseException` | raise, warn_ |
| [src/image_downloader/storage/interprocess_lock.py:310](../../../src/image_downloader/storage/interprocess_lock.py#L310) | `InterProcessFileLock.release` | `BaseException` | warn_ |
| [src/image_downloader/storage/interprocess_lock.py:328](../../../src/image_downloader/storage/interprocess_lock.py#L328) | `InterProcessFileLock._open_for_acquisition` | `_LockOpenError` |  |
| [src/image_downloader/storage/interprocess_lock.py:336](../../../src/image_downloader/storage/interprocess_lock.py#L336) | `InterProcessFileLock._open_for_acquisition` | `(OSError, _LockOpenError)` | pass |
| [src/image_downloader/storage/interprocess_lock.py:344](../../../src/image_downloader/storage/interprocess_lock.py#L344) | `InterProcessFileLock._open_for_acquisition_async` | `_LockOpenError` |  |
| [src/image_downloader/storage/interprocess_lock.py:352](../../../src/image_downloader/storage/interprocess_lock.py#L352) | `InterProcessFileLock._open_for_acquisition_async` | `(OSError, _LockOpenError)` | pass |
| [src/image_downloader/storage/interprocess_lock.py:378](../../../src/image_downloader/storage/interprocess_lock.py#L378) | `InterProcessFileLock._open_verified_windows_stream` | `_LockOpenError` | raise |
| [src/image_downloader/storage/interprocess_lock.py:388](../../../src/image_downloader/storage/interprocess_lock.py#L388) | `InterProcessFileLock._open_verified_windows_stream` | `BaseException` | raise, warn_ |
| [src/image_downloader/storage/interprocess_lock.py:391](../../../src/image_downloader/storage/interprocess_lock.py#L391) | `InterProcessFileLock._open_verified_windows_stream` | `BaseException` | warn_ |
| [src/image_downloader/storage/interprocess_lock.py:400](../../../src/image_downloader/storage/interprocess_lock.py#L400) | `InterProcessFileLock._abort_acquisition` | `BaseException` | warn_ |
| [src/image_downloader/storage/interprocess_lock.py:404](../../../src/image_downloader/storage/interprocess_lock.py#L404) | `InterProcessFileLock._abort_acquisition` | `BaseException` | warn_ |
| [src/image_downloader/storage/path_safety.py:41](../../../src/image_downloader/storage/path_safety.py#L41) | `canonical_path` | `FileNotFoundError` |  |
| [src/image_downloader/storage/path_safety.py:43](../../../src/image_downloader/storage/path_safety.py#L43) | `canonical_path` | `OSError` | raise |
| [src/image_downloader/storage/path_safety.py:57](../../../src/image_downloader/storage/path_safety.py#L57) | `existing_regular_file` | `FileNotFoundError` | raise, return, from None |
| [src/image_downloader/storage/path_safety.py:61](../../../src/image_downloader/storage/path_safety.py#L61) | `existing_regular_file` | `OSError` | raise |
| [src/image_downloader/storage/path_safety.py:73](../../../src/image_downloader/storage/path_safety.py#L73) | `existing_directory` | `FileNotFoundError` | raise, return, from None |
| [src/image_downloader/storage/path_safety.py:77](../../../src/image_downloader/storage/path_safety.py#L77) | `existing_directory` | `OSError` | raise |
| [src/image_downloader/storage/reading.py:41](../../../src/image_downloader/storage/reading.py#L41) | `has_missing_ancestor` | `FileNotFoundError` | return |
| [src/image_downloader/storage/reading.py:43](../../../src/image_downloader/storage/reading.py#L43) | `has_missing_ancestor` | `(OSError, StorageSafetyError)` | pass |
| [src/image_downloader/storage/reading.py:66](../../../src/image_downloader/storage/reading.py#L66) | `stable_file` | `FileNotFoundError` | raise |
| [src/image_downloader/storage/state.py:149](../../../src/image_downloader/storage/state.py#L149) | `UpdateState._read` | `(OSError, UnicodeDecodeError, json.JSONDecodeError)` | raise |
| [src/image_downloader/storage/transactions.py:33](../../../src/image_downloader/storage/transactions.py#L33) | `capture_result` | `BaseException` | return |
| [src/image_downloader/storage/transactions.py:44](../../../src/image_downloader/storage/transactions.py#L44) | `settle_task` | `asyncio.CancelledError` |  |
| [src/image_downloader/storage/transactions.py:46](../../../src/image_downloader/storage/transactions.py#L46) | `settle_task` | `BaseException` |  |
| [src/image_downloader/storage/transactions.py:53](../../../src/image_downloader/storage/transactions.py#L53) | `settle_task` | `BaseException` | return |
| [src/image_downloader/storage/workflow.py:85](../../../src/image_downloader/storage/workflow.py#L85) | `WorkflowState.read_feeds` | `(ValueError, OverflowError)` | raise |
| [src/image_downloader/storage/workflow.py:95](../../../src/image_downloader/storage/workflow.py#L95) | `WorkflowState._read` | `(OSError, UnicodeDecodeError, ValueError, TypeError, KeyError)` | raise |
| [src/image_downloader/storage/workflow_history.py:112](../../../src/image_downloader/storage/workflow_history.py#L112) | `_cutoff` | `OverflowError` | return |
| [src/image_downloader/storage/workflow_history.py:146](../../../src/image_downloader/storage/workflow_history.py#L146) | `WorkflowHistoryStore._read` | `(OSError, ValueError, TypeError, KeyError, OverflowError)` | raise |
| [src/image_downloader/storage/workflow_history.py:176](../../../src/image_downloader/storage/workflow_history.py#L176) | `WorkflowHistoryStore._write` | `OSError` | raise |
| [src/image_downloader/storage/workflow_logging.py:88](../../../src/image_downloader/storage/workflow_logging.py#L88) | `WorkflowLogWriter.start` | `Exception` |  |
| [src/image_downloader/storage/workflow_logging.py:100](../../../src/image_downloader/storage/workflow_logging.py#L100) | `WorkflowLogWriter._failed` | `Exception` | pass |
| [src/image_downloader/storage/workflow_logging.py:130](../../../src/image_downloader/storage/workflow_logging.py#L130) | `WorkflowLogWriter.event` | `Exception` |  |
| [src/image_downloader/storage/workflow_logging.py:159](../../../src/image_downloader/storage/workflow_logging.py#L159) | `WorkflowLogWriter.plan` | `Exception` | raise |
| [src/image_downloader/storage/workflow_targets.py:33](../../../src/image_downloader/storage/workflow_targets.py#L33) | `_validate_timestamp` | `(ValueError, OverflowError)` | raise |
| [src/image_downloader/transport/auth.py:301](../../../src/image_downloader/transport/auth.py#L301) | `OperationAuthSession._renew` | `CredentialAccessDeniedError` | raise |
| [src/image_downloader/transport/auth.py:355](../../../src/image_downloader/transport/auth.py#L355) | `OperationAuthSession._run` | `BaseException` | raise |
| [src/image_downloader/transport/endpoint_rules.py:45](../../../src/image_downloader/transport/endpoint_rules.py#L45) | `expand_connections` | `HostGroupError` | raise |
| [src/image_downloader/transport/endpoint_rules.py:47](../../../src/image_downloader/transport/endpoint_rules.py#L47) | `expand_connections` | `ValueError` | raise |
| [src/image_downloader/transport/endpoint_rules.py:52](../../../src/image_downloader/transport/endpoint_rules.py#L52) | `expand_connections` | `ValueError` | raise |
| [src/image_downloader/transport/gateway.py:242](../../../src/image_downloader/transport/gateway.py#L242) | `RequestGateway._transport` | `httpx.TransportError` | raise |
| [src/image_downloader/transport/gateway.py:290](../../../src/image_downloader/transport/gateway.py#L290) | `RequestGateway._once` | `RedirectPolicyError` | raise |
| [src/image_downloader/transport/gateway.py:393](../../../src/image_downloader/transport/gateway.py#L393) | `RequestGateway._read_response` | `ValueError` | pass |
| [src/image_downloader/transport/gateway.py:421](../../../src/image_downloader/transport/gateway.py#L421) | `RequestGateway._retry_after` | `ValueError` | return |
| [src/image_downloader/transport/gateway.py:427](../../../src/image_downloader/transport/gateway.py#L427) | `RequestGateway._retry_after` | `(TypeError, ValueError, OverflowError)` | return |
| [src/image_downloader/transport/gateway.py:467](../../../src/image_downloader/transport/gateway.py#L467) | `RequestGateway.close` | `BaseException` |  |
| [src/image_downloader/transport/gateway.py:486](../../../src/image_downloader/transport/gateway.py#L486) | `closing_gateway` | `BaseException` | raise, pass, warning |
| [src/image_downloader/transport/gateway.py:489](../../../src/image_downloader/transport/gateway.py#L489) | `closing_gateway` | `BaseException` | pass, warning |
| [src/image_downloader/transport/gateway.py:493](../../../src/image_downloader/transport/gateway.py#L493) | `closing_gateway` | `BaseException` | pass |
| [src/image_downloader/transport/metadata.py:50](../../../src/image_downloader/transport/metadata.py#L50) | `_request_origin` | `ValueError` | raise |

分岐の特徴はbodyの文字列から付けた探索用の目印であり、制御フローの確定した分類ではない。正確な本文はlifecycle-handlers.jsonと参照元を確認する。
