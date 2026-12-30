<a id="public-signature-index"></a>

# 公開APIシグネチャ一覧

[API一覧](api-contract-inventory.md)に掲載した安定ファサードのシグネチャを示します。通常の呼び出し可能なAPIには、シグネチャと`api-contract`マーカーを一つずつ記載します。`async`メソッドは`await`してください。意味、副作用、利用上の扱いは[ライブラリAPI](library-api.md)を参照してください。

<a id="contract-categories"></a>

## 契約の分類

| 公開APIの種類 | 完全な仕様の参照先 |
| --- | --- |
| 通常の関数・具象クラス | このページで個別にマークしたコンストラクター、そのクラスで定義した公開メソッド・プロパティ |
| 不変のdataclass DTO | 後述のDTO表にあるコンストラクターとフィールド |
| Pydanticモデル | [設定](configuration.md#config-schema)にある宣言済みフィールド・既定値・Literal制約。Pydanticから継承するメソッドは除外 |
| Protocol | [プラグインフック](plugin-hooks.md)にある正確なフックシグネチャ |
| 列挙型・型エイリアス | [ライブラリAPI](library-api.md#api-download-result)と[プラグインパッケージ](plugin-package.md#plugin-catalog)にあるメンバーの`.value`とLiteralの選択肢 |
| 例外 | [エラー一覧](library-api.md#api-errors)にある独自のコンストラクターと属性。`Exception`からの継承メンバーは除外 |

<a id="configuration-and-cli-functions"></a>

## 設定とCLIの関数

| 呼び出し可能なAPI | シグネチャ |
| --- | --- |
| `validate_config` <!-- api-contract: image_downloader.config.validate_config --> | `validate_config(value: 'Mapping[str, Any] \| AppConfig') -> 'AppConfig'` |
| `deep_merge` <!-- api-contract: image_downloader.config.deep_merge --> | `deep_merge(base: 'Mapping[str, Any]', override: 'Mapping[str, Any]') -> 'dict[str, Any]'` |
| `load_yaml` <!-- api-contract: image_downloader.config.load_yaml --> | `load_yaml(path: 'Path', *, required: 'bool' = False, config_root: 'Path \| None' = None) -> 'dict[str, Any]'` |
| `normalize_host` <!-- api-contract: image_downloader.config.normalize_host --> | `normalize_host(host: 'str') -> 'tuple[str, bool]'` |
| `registrable_domain` <!-- api-contract: image_downloader.config.registrable_domain --> | `registrable_domain(host: 'str') -> 'str'` |
| `site_file_name` <!-- api-contract: image_downloader.config.site_file_name --> | `site_file_name(host: 'str') -> 'str'` |
| `load_application_config` <!-- api-contract: image_downloader.config.load_application_config --> | `load_application_config(path: 'Path', profile: 'str \| None' = None, site: 'str \| None' = None, *, require_config: 'bool' = False, runtime_override: 'Mapping[str, Any] \| None' = None, rewrite_user_layers: 'bool' = False) -> 'AppConfig'` |
| `resolve_application_config` <!-- api-contract: image_downloader.config.resolve_application_config --> | `resolve_application_config(path: 'Path \| None', profile: 'str \| None' = None, site: 'str \| None' = None, *, require_config: 'bool' = False, runtime_override: 'Mapping[str, Any] \| None' = None, source: "Literal['defaults', 'user', 'explicit'] \| None" = None, rewrite_user_layers: 'bool' = False) -> 'ResolvedApplicationConfig'` |
| `apply_overrides` <!-- api-contract: image_downloader.config.apply_overrides --> | `apply_overrides(config: 'AppConfig', override: 'Mapping[str, Any]') -> 'AppConfig'` |
| `resolve_paths` <!-- api-contract: image_downloader.config.resolve_paths --> | `resolve_paths(config: 'AppConfig') -> 'Mapping[str, Path]'` |
| `plugin_root` <!-- api-contract: image_downloader.config.plugin_root --> | `plugin_root(config: 'AppConfig') -> 'Path'` |
| `default_user_config_path` <!-- api-contract: image_downloader.config.default_user_config_path --> | `default_user_config_path() -> 'Path'` |
| `default_data_root` <!-- api-contract: image_downloader.config.default_data_root --> | `default_data_root() -> 'Path'` |
| `default_plugin_root` <!-- api-contract: image_downloader.config.default_plugin_root --> | `default_plugin_root() -> 'Path'` |
| `build_parser` <!-- api-contract: image_downloader.cli.build_parser --> | `build_parser() -> 'argparse.ArgumentParser'` |
| `run` <!-- api-contract: image_downloader.cli.run --> | `async run(args: 'argparse.Namespace') -> 'int'` |
| `doctor` <!-- api-contract: image_downloader.cli.doctor --> | `async doctor(args: 'argparse.Namespace', *, raise_errors: 'bool' = False) -> 'int'` |
| `config_command` <!-- api-contract: image_downloader.cli.config_command --> | `config_command(args: 'argparse.Namespace') -> 'int'` |
| `plugin_command` <!-- api-contract: image_downloader.cli.plugin_command --> | `plugin_command(args: 'argparse.Namespace') -> 'int'` |
| `main` <!-- api-contract: image_downloader.cli.main --> | `main(argv: 'Sequence[str] \| None' = None) -> 'int'` |

`AppConfig`、`Profile`、`Storage`、`Plugins`、`Output`、`Media`、`ConsoleLogging`、`Download`、`Logging`、`Network`、`Email`、`Notification`、`PluginSettings`、`Security`、`ImageProcessors`、`GenericHtmlFallback`、`Fallback`、`WorkflowHistory`、`WorkflowLogging`は、キーワード引数専用のPydanticモデルです。宣言済みフィールド・既定値・Literal制約の全体は[設定スキーマ](configuration.md#config-schema)を参照してください。Pydanticから継承するメソッドは、安定APIの対象外です。

| 設定DTO | 宣言されたコンストラクター・フィールド |
| --- | --- |
| `ConfigurationLayer` | `ConfigurationLayer(role: str, path: Path | None, status: LayerStatus)` |
| `ResolvedApplicationConfig` | `ResolvedApplicationConfig(config: AppConfig, main_config_path: Path | None, config_root: Path, source: str, selected_profile: str, layers: tuple[ConfigurationLayer, ...], origins: Mapping[str, str])` |

<a id="frozen-root-dtos-and-protocols"></a>

## パッケージ直下の不変DTOとプロトコル

| DTO | 宣言されたコンストラクター・フィールド |
| --- | --- |
| `Chapter` | `Chapter(number: int, title: str, subtitle: str = "", images: tuple[ImageResource, ...] = (), chapter_id: str | None = None, *, allow_empty_images: bool | None = None, published_at: str | None = None, publication_date: str | None = None, log_fields: Mapping[str, str] = <factory: freeze_mapping>, plugin_data: Mapping[str, object] = <factory: freeze_mapping>, page_url: str | None = None)` |
| `ChapterResult` | `ChapterResult(chapter: Chapter, outcomes: tuple[ImageOutcome, ...])` |
| `DownloadManifest` | `DownloadManifest(title: str, chapters: tuple[Chapter, ...], content_id: str | None = None, author: str | None = None, access: str | None = None, revision: str | None = None, metadata: Mapping[str, str] = <factory: freeze_mapping>, *, allow_empty_chapters: bool | None = None, published_at: str | None = None, publication_date: str | None = None, log_fields: Mapping[str, str] = <factory: freeze_mapping>, plugin_data: Mapping[str, object] = <factory: freeze_mapping>)` |
| `DownloadResult` | `DownloadResult(source_url: str, manifest: DownloadManifest, chapters: tuple[ChapterResult, ...], additional_files: tuple[AdditionalFileOutcome, ...] = (), artifact_run_id: str | None = None)` |
| `AdditionalFileSpec` | `AdditionalFileSpec(file_id: str, relative_path: str, request: RequestSpec | None = None, data: bytes | None = None)` |
| `DownloadHook` | `DownloadHook(point: DownloadHookPoint, notify: bool = False, additional_files: bool = False) -> None` |
| `DownloadEvent` | `DownloadEvent(point: DownloadHookPoint, operation_id: str, attempt_number: int, chapter_number: int \| None, chapter_id: str \| None, image_index: int \| None = None, status: ImageOutcomeKind \| None = None, failure_stage: FailureKind \| None = None, saved: int = 0, skipped: int = 0, failed: int = 0, image_url: str \| None = None, request_url: str \| None = None, response_url: str \| None = None) -> None` |
| `AdditionalFileHookContext` | `AdditionalFileHookContext(point: DownloadHookPoint, operation_id: str, attempt_number: int, operation_url: str, invocation_id: str = "", event: DownloadEvent \| None = None, manifest: DownloadManifest | None = None, chapter: Chapter | None = None, image: ImageResource | None = None, response: RequestResponse | None = None, artifact: ImageArtifact | None = None, image_outcome: ImageOutcome | None = None, chapter_result: ChapterResult | None = None)` |
| `AdditionalFileReceiveResult` | `AdditionalFileReceiveResult(hook: AdditionalFileHookContext, file_id: str, status: Literal['received', 'failed'], data: bytes | None = None, response: RequestResponse | None = None, error: ErrorInfo | None = None)` |
| `AdditionalFileSaveResult` | `AdditionalFileSaveResult(hook: AdditionalFileHookContext, file_id: str, status: Literal['saved', 'skipped', 'failed'], path: str | None = None, data: bytes | None = None, error: ErrorInfo | None = None, read_error: ErrorInfo | None = None)` |
| `AdditionalFileOutcome` | `AdditionalFileOutcome(file_id: str, point: DownloadHookPoint, operation_id: str, invocation_id: str, attempt_number: int, chapter_number: int | None, image_index: int | None, phase: Literal['declaration', 'hook', 'receive', 'save', 'read', 'received_callback', 'saved_callback'], status: Literal['received', 'saved', 'skipped', 'failed', 'completed', 'no_target'], path: str | None = None, error: ErrorInfo | None = None)` |
| `EffectiveRequestPreview` | `EffectiveRequestPreview(method: str, url: str, headers: tuple[TransportHeader, ...], cookies: tuple[TransportCookie, ...] = (), body: bytes = b"")` |
| `ImageArtifact` | `ImageArtifact(data: bytes, content_type: str, source_url: str, image_id: str | None = None, extension: str | None = None, history: tuple[str, ...] = ())` |
| `ImageFetchRequest` | `ImageFetchRequest(request: RequestSpec, plugin_data: Mapping[str, str] = <factory: freeze_mapping>)` |
| `ImageRequestResolutionFailure` | `ImageRequestResolutionFailure(code: str, reason: str, exception: str, phase: str = "create_image_request", diagnostic: DiagnosticSnapshot | None = None)` |
| `ImageRequestResolution` | `ImageRequestResolution(chapter_position: int, image_position: int, status: ImageRequestResolutionStatus, request: RequestSpec | None = None, plugin_data: Mapping[str, str] = <factory: freeze_mapping>, uses_image_fetch_request: bool | None = None, failure: ImageRequestResolutionFailure | None = None, effective_request: EffectiveRequestPreview | None = None)` |
| `ManifestInspectionResult` | `ManifestInspectionResult(source_url: str, plugin_id: str, manifest: DownloadManifest, request_resolution_performed: bool, image_requests: tuple[ImageRequestResolution, ...] = ())`; `failures -> tuple[ImageRequestResolution, ...]` プロパティ |
| `ImageFailure` | `ImageFailure(kind: FailureKind, exception_type: str, message: str, code: str = "unexpected_image_failure", reason: str = "unexpected image failure", response_url: str | None = None, http_status: int | None = None, output_path: str | None = None, transport: str | None = None, diagnostic: DiagnosticSnapshot | None = None)` |
| `exceptions.ErrorInfo` | `ErrorInfo(code: str, reason: str, exception: str, message: str, response_url: str | None = None, http_status: int | None = None, output_path: str | None = None, diagnostic: DiagnosticSnapshot | None = None)` |
| `ImageOutcome` | `ImageOutcome(image: ImageResource, kind: ImageOutcomeKind, path: str | None = None, failure: ImageFailure | None = None, evidence: dict[str, int | str | bool | None] | None = None)` |
| `ImageResource` | `ImageResource(url: str, index: int = 1, referer: str | None = None, headers: Mapping[str, str] = <factory: freeze_mapping>, image_id: str | None = None, metadata: Mapping[str, str] = <factory: freeze_mapping>, original_filename: str | None = None, *, plugin_data: Mapping[str, object] = <factory: freeze_mapping>)` |
| `PluginDataView` | `PluginDataView(work: Mapping[str, object] = <factory: freeze_mapping>, chapter: Mapping[str, object] = <factory: freeze_mapping>, image: Mapping[str, object] = <factory: freeze_mapping>)`。`from_resources(manifest: DownloadManifest | None = None, chapter: Chapter | None = None, image: ImageResource | None = None) -> PluginDataView`は検証済みDTOの不変データを共有する。 |
| `ImageSaveOptions` | `ImageSaveOptions(min_width: int | None = None, min_height: int | None = None, quality: int | None = None, optimize: bool | None = None, progressive: bool | None = None, lossless: bool | None = None, compress_level: int | None = None, exif: bool | None = None)` |
| `ImageTransportMetadata` | `ImageTransportMetadata(initial_request: TransportRequestMetadata, final_request: TransportRequestMetadata, response_url: str, response_headers: Mapping[str, tuple[str, ...]], plugin_data: Mapping[str, str] = <factory: freeze_mapping>, is_redacted: bool = False)` |
| `RequestSpec` | `RequestSpec(url: str, method: str = "GET", headers: Mapping[str, str] = <factory: freeze_mapping>, cookies: Mapping[str, str] = <factory: freeze_mapping>, referer: str | None = None, query: Mapping[str, str] = <factory: freeze_mapping>, form: Mapping[str, str] = <factory: freeze_mapping>, json: object | None = None, auth: AuthMode = AuthMode.AUTO, retry_non_idempotent: bool = False)` |
| `RequestResponse` | `RequestResponse(url: str, status: int, headers: Mapping[str, str], body: bytes, *, set_cookie_headers: tuple[str, ...] | None = None, auth_receipt: AuthReceipt | None = None)`。`set_cookies() -> dict[str, str]` はこの応答のCookie値を同期取得する。 |
| `TransportCookie` | `TransportCookie(name: str, value: str)` |
| `TransportHeader` | `TransportHeader(name: str, value: str)` |
| `TransportRequestMetadata` | `TransportRequestMetadata(url: str, headers: Mapping[str, tuple[str, ...]], cookies: tuple[TransportCookie, ...] = ())` |
| `UpdateCandidate` | `UpdateCandidate(url: str, content_id: str | None = None, revision: str | None = None)` |
| `UpdateSnapshot` | `UpdateSnapshot(source_url: str, candidates: tuple[UpdateCandidate, ...], checked_at: datetime)` |
| `UpdateChange` | `UpdateChange(kind: UpdateChangeKind, url: str, content_id: str | None = None, revision: str | None = None)` |
| `UpdateResult` | `UpdateResult(source_url: str, plugin_id: str, changes: tuple[UpdateChange, ...], checked_at: datetime)` |
| `WorkflowImageResult` | `WorkflowImageResult(chapter_position: int, image_position: int, image: ImageResource, status: Literal['saved', 'skipped', 'failed', 'unprocessed'], retained: bool = False, outcome: ImageOutcome | None = None, attempted: bool = False)` |
| `WorkflowAttemptResult` | `WorkflowAttemptResult(round_number: int, status: Literal['success', 'partial', 'failed', 'unprocessed'], download: DownloadResult | None = None, error: ErrorInfo | None = None, images: tuple[WorkflowImageResult, ...] = ())` |
| `WorkflowRoundResult` | `WorkflowRoundResult(round_number: int, snapshot: UpdateSnapshot | None, changes: tuple[UpdateChange, ...] = (), selected_urls: tuple[str, ...] = (), removed_urls: tuple[str, ...] = (), status: Literal['complete', 'stopped'] = 'complete', error: ErrorInfo | None = None)` |
| `WorkflowItemResult` | `WorkflowItemResult(url: str, reasons: tuple[str, ...], status: Literal['success', 'partial', 'failed', 'unprocessed', 'removed'], download: DownloadResult | None = None, error: ErrorInfo | None = None, attempts: tuple[WorkflowAttemptResult, ...] = ())` |
| `WorkflowPlanItem` | `WorkflowPlanItem(candidate: UpdateCandidate, selected: bool, reasons: tuple[str, ...])` |
| `WorkflowPlanResult` | `WorkflowPlanResult(source_url: str, download_scope: Literal['all', 'updated'], plugin_id: str | None = None, snapshot: UpdateSnapshot | None = None, changes: tuple[UpdateChange, ...] = (), first_run: bool | None = None, items: tuple[WorkflowPlanItem, ...] = (), stop_error: ErrorInfo | None = None, cancelled: bool = False)` `selected_urls -> tuple[str, ...]` プロパティ |
| `WorkflowResult` | `WorkflowResult(source_url: str, download_scope: Literal['all', 'updated'], snapshot: UpdateSnapshot | None, changes: tuple[UpdateChange, ...], items: tuple[WorkflowItemResult, ...], stop_error: ErrorInfo | None = None, cancelled: bool = False, workflow_retries: int = 1, workflow_retry_delay: float = 600.0, workflow_retry_timeout: float | None = None, rounds: tuple[WorkflowRoundResult, ...] = (), timed_out: bool = False, run_id: str | None = None, history_saved: bool | None = None, history_warning: str | None = None, workflow_log: WorkflowLogResult | None = None, workflow_log_warning: str | None = None)`  `selected_urls -> tuple[str, ...]` プロパティ |
| `WorkflowLogResult` | `WorkflowLogResult(plan_files: tuple[str, ...] = (), progress_enabled: bool = True, jsonl_path: str | None = None, text_path: str | None = None, jsonl_saved: bool | None = None, text_saved: bool | None = None, warnings: tuple[str, ...] = (), event_sequence: int = 0)` |

`<factory: name>`はdataclassの既定値生成関数を表します。構築ごとに新しい値を生成し、変更可能な既定値を共有しません。`RequestPort`、`SecretProvider`、`AuthFlow`、`SitePlugin`、`ImageProcessor`、`OutputFormatValueProvider`、`UpdateProvider`はProtocolです。正確なシグネチャと利用可能な機能の境界は[プラグインフック](plugin-hooks.md)を参照してください。サイト・画像処理プラグインの任意のライフサイクル拡張は、`output_format_values(context) -> Mapping[str, str]`と`cleanup_after_use() -> Awaitable[None] | None`です。実行環境は、後始末の完了後に同じインスタンスのフックを呼びません。`FailureKind`、`ImageOutcomeKind`、`UpdateChangeKind`の列挙値は[ライブラリAPI](library-api.md#api-download-result)で定義します。

<a id="runtime-concrete-classes"></a>

## 実行環境の具象クラス

| コンストラクター・メソッド・プロパティ | シグネチャ |
| --- | --- |
| `ArtifactPipeline` <!-- api-contract: image_downloader.runtime.ArtifactPipeline --> | `ArtifactPipeline(config: 'AppConfig', registry: 'PluginRuntime', site_record: 'PluginRecord', overrides: 'PluginConfigOverrides | None', image_processor: 'ImageProcessor', logger: 'DownloadLogger', invoker: 'PluginInvoker', processors: 'tuple[PreparedProcessor | str, ...]', *, image_format: 'ImageFormat | None' = None, image_quality: 'int | None' = None, transform_executor: 'TransformExecutor') -> 'None'` |
| `ArtifactPipeline.process` <!-- api-contract: image_downloader.runtime.ArtifactPipeline.process --> | `async process(self, plugin: 'SitePlugin', artifact: 'ImageArtifact', image: 'ImageResource', manifest: 'DownloadManifest', chapter: 'Chapter', *, transport_metadata: 'ImageTransportMetadata \| None' = None, reporter_id: 'str \| None' = None) -> 'ImageArtifact'` |
| `ChapterReporter` <!-- api-contract: image_downloader.runtime.ChapterReporter --> | `ChapterReporter(filesystem: FileSystem, chapter_directory: Path, manifest: DownloadManifest, chapter: Chapter, logger: DownloadLogger, reporter_id: str)` |
| `ChapterReporter.start` <!-- api-contract: image_downloader.runtime.ChapterReporter.start --> | `async start(self) -> 'None'` |
| `ChapterReporter.record` <!-- api-contract: image_downloader.runtime.ChapterReporter.record --> | `async record(self, position: 'int', outcome: 'ImageOutcome') -> 'None'` |
| `ChapterReporter.finish` <!-- api-contract: image_downloader.runtime.ChapterReporter.finish --> | `async finish(self, outcomes: 'tuple[ImageOutcome, ...] \| None' = None) -> 'None'` |
| `DownloadService` <!-- api-contract: image_downloader.runtime.DownloadService --> | `DownloadService(config: AppConfig, registry: PluginRuntime, dependencies: _RuntimeDependencies, *, login_approver: LoginApprover | None = None) -> None` |
| `DownloadService.download` <!-- api-contract: image_downloader.runtime.DownloadService.download --> | `async download(self, request: 'DownloadRequest') -> 'DownloadResult'` |
| `DownloadService.inspect` <!-- api-contract: image_downloader.runtime.DownloadService.inspect --> | `async inspect(self, request: 'InspectRequest') -> 'ManifestInspectionResult'` |
| `DownloadService.check_updates` <!-- api-contract: image_downloader.runtime.DownloadService.check_updates --> | `async check_updates(self, request: 'UpdateCheckRequest') -> 'UpdateResult'` |
| `DownloadService.close` <!-- api-contract: image_downloader.runtime.DownloadService.close --> | `async close(self) -> 'None'` |
| `DownloadService.plan_workflow` <!-- api-contract: image_downloader.runtime.DownloadService.plan_workflow --> | `async plan_workflow(self, request: 'WorkflowPlanRequest') -> 'WorkflowPlanResult'` |
| `DownloadService.plan_workflow_targets` <!-- api-contract: image_downloader.runtime.DownloadService.plan_workflow_targets --> | `async plan_workflow_targets(self, request: 'WorkflowPlanRequest', selector: 'WorkflowTargetSelector', status: 'WorkflowTargetStatus \| None' = None) -> 'WorkflowTargetChangePlan'` |
| `DownloadService.workflow` <!-- api-contract: image_downloader.runtime.DownloadService.workflow --> | `async workflow(self, request: 'WorkflowRequest') -> 'WorkflowResult'` |
| `OutputAllocation` <!-- api-contract: image_downloader.runtime.OutputAllocation --> | `OutputAllocation(relative_path: Path, _allocator: OutputAllocator | None = None, _key: str | None = None, _completion: asyncio.Future[bool] | None = None, _finished: bool = False)` |
| `OutputFormatContext` <!-- api-contract: image_downloader.runtime.OutputFormatContext --> | `OutputFormatContext(manifest: DownloadManifest, chapter: Chapter, operation_url: str, plugin_id: str, image: ImageResource | None = None, extension: str | None = None, original_filename: str | None = None, plugin_values: Mapping[str, Mapping[str, str]] = <factory>)` (`<factory: dict>`) |
| `OutputAllocation.should_write` <!-- api-contract: image_downloader.runtime.OutputAllocation.should_write --> | `should_write(self) -> bool` プロパティ |
| `OutputAllocation.commit` <!-- api-contract: image_downloader.runtime.OutputAllocation.commit --> | `async commit(self) -> 'None'` |
| `OutputAllocation.abort` <!-- api-contract: image_downloader.runtime.OutputAllocation.abort --> | `async abort(self) -> 'None'` |
| `OutputAllocator` <!-- api-contract: image_downloader.runtime.OutputAllocator --> | `OutputAllocator(filesystem: FileSystem, config: AppConfig)` |
| `OutputAllocator.refresh_directory` <!-- api-contract: image_downloader.runtime.OutputAllocator.refresh_directory --> | `async refresh_directory(self, directory: 'Path') -> 'None'` |
| `OutputAllocator.chapter_directory` <!-- api-contract: image_downloader.runtime.OutputAllocator.chapter_directory --> | `chapter_directory(self, context: 'OutputFormatContext') -> 'Path'` |
| `OutputAllocator.allocate` <!-- api-contract: image_downloader.runtime.OutputAllocator.allocate --> | `async allocate(self, chapter_directory: 'Path', context: 'OutputFormatContext') -> 'OutputAllocation'` |
| `OutputAllocator.allocate_relative` <!-- api-contract: image_downloader.runtime.OutputAllocator.allocate_relative --> | `async allocate_relative(self, base: 'Path') -> 'OutputAllocation'` |
| `RequestGateway` <!-- api-contract: image_downloader.runtime.RequestGateway --> | `RequestGateway(config: AppConfig, cookie_jar: CookieJar | None = None, *, logger: DownloadLogger | None = None, transport_factory: Callable[[], httpx.AsyncBaseTransport] | None = None, cookie_loader: Callable[[], CookieJar] | None = None, limit_parent: RequestGateway | None = None) -> None` |
| `RequestGateway.operation` <!-- api-contract: image_downloader.runtime.RequestGateway.operation --> | `operation(self, *, plugin_id: 'str \| None', operation_url: 'str', auth_flow_factory: 'Callable[[OperationRequestGateway], object \| None] \| None' = None, invoker: 'PluginInvoker \| None' = None, request_concurrency: 'int \| None' = None, settings: 'PluginSettings \| PluginConnections \| None' = None, plugin_config: 'Mapping[str, object] \| None' = None, access: 'ResolvedAuthAccess \| None' = None, consent: 'CommandAuthAccess \| None' = None, host_groups: 'Mapping[str, tuple[str, ...]] \| None' = None) -> 'OperationRequestGateway'` |
| `RequestGateway.execute` <!-- api-contract: image_downloader.runtime.RequestGateway.execute --> | `async execute(self, spec: 'RequestSpec') -> 'RequestResponse'` |
| `RequestGateway.get_cookie_snapshot` <!-- api-contract: image_downloader.runtime.RequestGateway.get_cookie_snapshot --> | `get_cookie_snapshot(self) -> 'dict[str, dict[str, dict[str, str]]]'` |
| `RequestGateway.close` <!-- api-contract: image_downloader.runtime.RequestGateway.close --> | `async close(self) -> 'None'` |
| `RuntimeComposer` <!-- api-contract: image_downloader.runtime.RuntimeComposer --> | `RuntimeComposer(config: AppConfig, *, config_root: Path, plugin_root: Path, output_root: Path | None = None, plugin_verification_override: PluginVerificationOverride | None = None, login_approver: LoginApprover | None = None, infrastructure: RuntimeInfrastructure | None = None) -> None` |
| `RuntimeComposer.compose` <!-- api-contract: image_downloader.runtime.RuntimeComposer.compose --> | `compose(self) -> 'DownloadService'` |
| `RuntimeComposer.compose_registry` <!-- api-contract: image_downloader.runtime.RuntimeComposer.compose_registry --> | `compose_registry(self) -> 'PluginRuntime'` |
| `RuntimeSecrets` <!-- api-contract: image_downloader.runtime.RuntimeSecrets --> | `RuntimeSecrets(plugin_id: str, references: Mapping[str, str], *, store: ProfileCredentialStore, allowed: bool = True, guard: Callable[[], None] | None = None) -> None` |
| `RuntimeSecrets.get` <!-- api-contract: image_downloader.runtime.RuntimeSecrets.get --> | `get(self, name: 'str') -> 'str'` |
| `UpdateState` <!-- api-contract: image_downloader.runtime.UpdateState --> | `UpdateState(filesystem: FileSystem, *, lock_timeout_seconds: float = 30.0)` |
| `UpdateState.records` <!-- api-contract: image_downloader.runtime.UpdateState.records --> | `records(self) -> 'dict[str, _Record]'` |
| `UpdateState.validate` <!-- api-contract: image_downloader.runtime.UpdateState.validate --> | `validate(self) -> 'None'` |
| `UpdateState.save` <!-- api-contract: image_downloader.runtime.UpdateState.save --> | `save(self, records: 'Mapping[str, Mapping[str, str \| None]]') -> 'None'` |
| `UpdateState.apply_snapshot` <!-- api-contract: image_downloader.runtime.UpdateState.apply_snapshot --> | `apply_snapshot(self, plugin_id: 'str', source_url: 'str', snapshot: 'UpdateSnapshot') -> 'tuple[UpdateChange, ...]'` |
| `UpdateState.apply_snapshot_async` <!-- api-contract: image_downloader.runtime.UpdateState.apply_snapshot_async --> | `async apply_snapshot_async(self, plugin_id: 'str', source_url: 'str', snapshot: 'UpdateSnapshot') -> 'tuple[UpdateChange, ...]'` |

`_RuntimeDependencies`は独自の公開メソッド・プロパティを持たないdataclass DTOです。コンストラクターは`_RuntimeDependencies(outputs, logs, state, events, logger, notifications, cookie_store, credentials, cookie_baseline, gateway, image_processor, transform_executor, output_locks, persist_cookies_on_close=True, runtime_configuration=None, auth_sessions=None)`です。

<a id="plugin-security-api"></a>

## プラグインのセキュリティAPI

`PluginConfigOverrides`と`PluginDownloadPolicyOverrides`は`Mapping[str, Mapping[str, Any]]`です。`PluginKind`、`PluginVerificationMode`、`PluginVerificationOverride`の正確なLiteralの選択肢は[プラグインパッケージ](plugin-package.md#plugin-catalog)を参照してください。

| DTO | 宣言されたコンストラクター・フィールド |
| --- | --- |
| `CatalogEntry` | `CatalogEntry(id: 'str', kind: 'PluginKind', manifest_digest: 'str', revoked: 'bool' = False, publisher: 'str \| None' = None, version: 'str \| None' = None, public_key: 'str \| None' = None, key_id: 'str \| None' = None, file_tree_sha256: 'str \| None' = None, content_digest: 'str \| None' = None, approval_type: 'str' = 'signed', manifest_format: 'str' = 'legacy', canonicalization: 'str' = 'legacy-json-v1', signature_algorithm: 'str \| None' = 'ed25519', highest_approved_version: 'str \| None' = None, signed_history: 'Mapping[str, Any] \| None' = None, signing_keys: 'SigningKeys \| None' = None, file_tree_sha512: 'str \| None' = None) -> None` |
| `PluginManifest` | `PluginManifest(value: 'Mapping[str, Any]', signature: 'str \| None', digest: 'str', directory: 'Path', signature_format: 'str' = 'legacy', signer: 'Mapping[str, str] \| None' = None, signing_keys: 'SigningKeys \| None' = None, signatures: 'tuple[bytes, ...]' = ()) -> None` |
| `PluginDiagnostic` | `PluginDiagnostic(name: str, source: str, loaded: bool, detail: str = "", warning: bool = False)` |
| `PluginDiscoveryResult` | `PluginDiscoveryResult(candidates: tuple[DiscoveredPlugin, ...], diagnostics: tuple[PluginDiagnostic, ...])` |
| `PluginRecord` | `PluginRecord(manifest: PluginManifest, author_defaults: Mapping[str, Any], catalog: CatalogEntry | None, builtin: bool = False, connection_defaults: Mapping[str, Any] = <factory: dict>)` |
| `PluginVerificationResult` | `PluginVerificationResult(records: tuple[PluginRecord, ...], catalog: PluginCatalog | None, diagnostics: tuple[PluginDiagnostic, ...])` |
| `PluginUninstallResult` | `PluginUninstallResult(id: str, removed_directory: bool, removed_catalog_entry: bool)` |

| コンストラクター・メソッド・プロパティ | シグネチャ |
| --- | --- |
| `CatalogEntry.content_pinned` <!-- api-contract: image_downloader.security.CatalogEntry.content_pinned --> | `content_pinned(self) -> 'bool'` プロパティ |
| `CatalogEntry.as_json` <!-- api-contract: image_downloader.security.CatalogEntry.as_json --> | `as_json(self) -> 'dict[str, object]'` |
| `PluginCatalog` <!-- api-contract: image_downloader.security.PluginCatalog --> | `PluginCatalog(entries: 'tuple[CatalogEntry, ...]', *, schema_version: 'int' = 1) -> 'None'` |
| `PluginCatalog.load` <!-- api-contract: image_downloader.security.PluginCatalog.load --> | `load(path: 'Path') -> 'PluginCatalog'` |
| `PluginCatalog.find` <!-- api-contract: image_downloader.security.PluginCatalog.find --> | `find(self, plugin_id: 'str') -> 'CatalogEntry \| None'` |
| `PluginCatalog.replace` <!-- api-contract: image_downloader.security.PluginCatalog.replace --> | `replace(self, entry: 'CatalogEntry') -> 'PluginCatalog'` |
| `PluginCatalog.remove` <!-- api-contract: image_downloader.security.PluginCatalog.remove --> | `remove(self, plugin_id: 'str') -> 'PluginCatalog'` |
| `PluginManifest.id` <!-- api-contract: image_downloader.security.PluginManifest.id --> | `id(self) -> 'str'` プロパティ |
| `PluginManifest.kind` <!-- api-contract: image_downloader.security.PluginManifest.kind --> | `kind(self) -> 'PluginKind'` プロパティ |
| `PluginClassLoader` <!-- api-contract: image_downloader.security.PluginClassLoader --> | `PluginClassLoader() -> 'None'` |
| `PluginClassLoader.register_class` <!-- api-contract: image_downloader.security.PluginClassLoader.register_class --> | `register_class(self, record: 'PluginRecord', plugin_class: 'type[object]') -> 'None'` |
| `PluginClassLoader.load_class` <!-- api-contract: image_downloader.security.PluginClassLoader.load_class --> | `load_class(self, record: 'PluginRecord') -> 'type[object]'` |
| `PluginClassLoader.module_namespace` <!-- api-contract: image_downloader.security.PluginClassLoader.module_namespace --> | `module_namespace(self, record: 'PluginRecord') -> 'str \| None'` |
| `PluginClassLoader.unload` <!-- api-contract: image_downloader.security.PluginClassLoader.unload --> | `unload(self, record: 'PluginRecord') -> 'None'` |
| `PluginClassLoader.close` <!-- api-contract: image_downloader.security.PluginClassLoader.close --> | `close(self) -> 'None'` |
| `PluginClassLoader.construct` <!-- api-contract: image_downloader.security.PluginClassLoader.construct --> | `construct(self, record: 'PluginRecord') -> 'object'` |
| `PluginClassLoader.site_instance` <!-- api-contract: image_downloader.security.PluginClassLoader.site_instance --> | `site_instance(self, record: 'PluginRecord') -> 'SitePlugin'` |
| `PluginClassLoader.processor_instance` <!-- api-contract: image_downloader.security.PluginClassLoader.processor_instance --> | `processor_instance(self, record: 'PluginRecord') -> 'ImageProcessor'` |
| `PluginClassLoader.typed_instance` <!-- api-contract: image_downloader.security.PluginClassLoader.typed_instance --> | `typed_instance(self, record: 'PluginRecord') -> 'SitePlugin \| ImageProcessor'` |
| `PluginDiscovery` <!-- api-contract: image_downloader.security.PluginDiscovery --> | `PluginDiscovery(plugin_root: 'Path', *, mode: 'PluginVerificationMode' = 'strict') -> 'None'` |
| `PluginDiscovery.discover` <!-- api-contract: image_downloader.security.PluginDiscovery.discover --> | `discover(self) -> 'PluginDiscoveryResult'` |
| `PluginManifestVerifier` <!-- api-contract: image_downloader.security.PluginManifestVerifier --> | `PluginManifestVerifier(plugin_root: 'Path', *, mode: 'PluginVerificationMode') -> 'None'` |
| `PluginManifestVerifier.verify` <!-- api-contract: image_downloader.security.PluginManifestVerifier.verify --> | `verify(self, discovery: 'PluginDiscoveryResult') -> 'PluginVerificationResult'` |
| `PluginRecord.id` <!-- api-contract: image_downloader.security.PluginRecord.id --> | `id(self) -> 'str'` プロパティ |
| `PluginRecord.kind` <!-- api-contract: image_downloader.security.PluginRecord.kind --> | `kind(self) -> 'PluginKind'` プロパティ |
| `PluginRegistry` <!-- api-contract: image_downloader.security.PluginRegistry --> | `PluginRegistry(records: 'Mapping[str, PluginRecord] | tuple[PluginRecord, ...]' = (), *, catalog: 'PluginCatalog | None' = None) -> 'None'` |
| `PluginRegistry.records` <!-- api-contract: image_downloader.security.PluginRegistry.records --> | `records(self) -> 'Mapping[str, PluginRecord]'` プロパティ |
| `PluginRegistry.get` <!-- api-contract: image_downloader.security.PluginRegistry.get --> | `get(self, plugin_id: 'str') -> 'PluginRecord \| None'` |
| `PluginRuntime` <!-- api-contract: image_downloader.security.PluginRuntime --> | `PluginRuntime(config: 'AppConfig', plugin_root: 'Path', *, mode: 'PluginVerificationMode', loader: 'PluginClassLoader | None' = None) -> 'None'` |
| `PluginRuntime.records` <!-- api-contract: image_downloader.security.PluginRuntime.records --> | `records(self) -> 'Mapping[str, PluginRecord]'` プロパティ |
| `PluginRuntime.catalog` <!-- api-contract: image_downloader.security.PluginRuntime.catalog --> | `catalog(self) -> 'PluginCatalog | None'` プロパティ |
| `PluginRuntime.register_builtin` <!-- api-contract: image_downloader.security.PluginRuntime.register_builtin --> | `register_builtin(self, plugin_class: 'type[object]') -> 'None'` |
| `PluginRuntime.validate_settings` <!-- api-contract: image_downloader.security.PluginRuntime.validate_settings --> | `validate_settings(self) -> 'None'` |
| `PluginRuntime.enabled` <!-- api-contract: image_downloader.security.PluginRuntime.enabled --> | `enabled(self, record: 'PluginRecord') -> 'bool'` |
| `PluginRuntime.effective_config` <!-- api-contract: image_downloader.security.PluginRuntime.effective_config --> | `effective_config(self, record: 'PluginRecord', overrides: 'PluginConfigOverrides \| None' = None) -> 'Mapping[str, Any]'` |
| `PluginRuntime.effective_download_policy` <!-- api-contract: image_downloader.security.PluginRuntime.effective_download_policy --> | `effective_download_policy(self, record: 'PluginRecord', overrides: 'PluginDownloadPolicyOverrides \| None' = None) -> 'PluginDownloadPolicy'` |
| `PluginRuntime.effective_connections` <!-- api-contract: image_downloader.security.PluginRuntime.effective_connections --> | `effective_connections(self, record: 'PluginRecord', *, plugin_config: 'Mapping[str, object] \| None' = None) -> 'PluginConnections'` |
| `PluginRuntime.validate_operation_overrides` <!-- api-contract: image_downloader.security.PluginRuntime.validate_operation_overrides --> | `validate_operation_overrides(self, site_record: 'PluginRecord', overrides: 'PluginConfigOverrides \| None') -> 'None'` |
| `PluginRuntime.validate_download_policy_overrides` <!-- api-contract: image_downloader.security.PluginRuntime.validate_download_policy_overrides --> | `validate_download_policy_overrides(self, site_record: 'PluginRecord', overrides: 'PluginDownloadPolicyOverrides \| None') -> 'None'` |
| `PluginRuntime.validate_candidate_overrides` <!-- api-contract: image_downloader.security.PluginRuntime.validate_candidate_overrides --> | `validate_candidate_overrides(self, overrides: 'PluginConfigOverrides \| None') -> 'None'` |
| `PluginRuntime.site_instance` <!-- api-contract: image_downloader.security.PluginRuntime.site_instance --> | `site_instance(self, record: 'PluginRecord') -> 'SitePlugin'` |
| `PluginRuntime.processor_instance` <!-- api-contract: image_downloader.security.PluginRuntime.processor_instance --> | `processor_instance(self, record: 'PluginRecord') -> 'ImageProcessor'` |
| `PluginRuntime.module_namespace` <!-- api-contract: image_downloader.security.PluginRuntime.module_namespace --> | `module_namespace(self, record: 'PluginRecord') -> 'str \| None'` |
| `PluginRuntime.close` <!-- api-contract: image_downloader.security.PluginRuntime.close --> | `close(self) -> 'None'` |
| `PluginRuntime.prepare` <!-- api-contract: image_downloader.security.PluginRuntime.prepare --> | `prepare(self) -> 'None'` |
| `PluginRuntime.doctor_validate` <!-- api-contract: image_downloader.security.PluginRuntime.doctor_validate --> | `doctor_validate(self, overrides: 'PluginConfigOverrides \| None' = None) -> 'None'` |
| `catalog_entry_for` <!-- api-contract: image_downloader.security.catalog_entry_for --> | `catalog_entry_for(manifest: 'PluginManifest', *, revoked: 'bool' = False, content_pinned: 'bool' = False) -> 'CatalogEntry'` |
| `install_plugin` <!-- api-contract: image_downloader.security.install_plugin --> | `install_plugin(plugin_root: 'Path', source: 'Path', *, options: 'TrustOptions \| None' = None, allow_unsigned: 'bool' = False) -> 'CatalogEntry \| UnapprovedInstall'` |
| `revoke_plugin` <!-- api-contract: image_downloader.security.revoke_plugin --> | `revoke_plugin(plugin_root: 'Path', plugin_id: 'str') -> 'CatalogEntry'` |
| `trust_plugin` <!-- api-contract: image_downloader.security.trust_plugin --> | `trust_plugin(plugin_root: 'Path', directory: 'Path', *, options: 'TrustOptions \| None' = None, content_digest: 'str \| None' = None) -> 'CatalogEntry'` |
| `uninstall_plugin` <!-- api-contract: image_downloader.security.uninstall_plugin --> | `uninstall_plugin(plugin_root: 'Path', plugin_id: 'str', *, forget_trust: 'bool' = False) -> 'PluginUninstallResult'` |
| `PluginUninstallResult.as_json` <!-- api-contract: image_downloader.security.PluginUninstallResult.as_json --> | `as_json(self) -> 'dict[str, object]'` |
| `safe_app_settings` <!-- api-contract: image_downloader.security.safe_app_settings --> | `safe_app_settings(config: 'AppConfig') -> 'Mapping[str, Any]'` |
| `author_config` <!-- api-contract: image_downloader.security.author_config --> | `author_config(manifest: 'PluginManifest') -> 'Mapping[str, Any]'` |
| `canonical_jcs` <!-- api-contract: image_downloader.security.canonical_jcs --> | `canonical_jcs(value: 'object') -> 'bytes'` |
| `catalog_path` <!-- api-contract: image_downloader.security.catalog_path --> | `catalog_path(plugin_root: 'Path') -> 'Path'` |
| `effective_verification_mode` <!-- api-contract: image_downloader.security.effective_verification_mode --> | `effective_verification_mode(configured: 'PluginVerificationMode', override: 'PluginVerificationOverride \| None' = None) -> 'PluginVerificationMode'` |
| `plugin_content_digest` <!-- api-contract: image_downloader.security.plugin_content_digest --> | `plugin_content_digest(directory: 'Path') -> 'str'` |
| `read_manifest` <!-- api-contract: image_downloader.security.read_manifest --> | `read_manifest(directory: 'Path', *, mode: 'PluginVerificationMode' = 'strict') -> 'PluginManifest'` |
| `verify_manifest` <!-- api-contract: image_downloader.security.verify_manifest --> | `verify_manifest(manifest: 'PluginManifest', catalog: 'PluginCatalog \| None', *, mode: 'PluginVerificationMode') -> 'CatalogEntry \| None'` |
| `verify_signed_plugin_source` <!-- api-contract: image_downloader.security.verify_signed_plugin_source --> | `verify_signed_plugin_source(manifest: 'PluginManifest') -> 'None'` |
| `write_catalog` <!-- api-contract: image_downloader.security.write_catalog --> | `write_catalog(plugin_root: 'Path', catalog: 'PluginCatalog') -> 'None'` |

| `PluginManifest.public_key` <!-- api-contract: image_downloader.security.PluginManifest.public_key --> | `public_key(self) -> 'str | None'` プロパティ |
| `PluginManifest.key_id` <!-- api-contract: image_downloader.security.PluginManifest.key_id --> | `key_id(self) -> 'str | None'` プロパティ |
| `PluginManifest.canonicalization` <!-- api-contract: image_downloader.security.PluginManifest.canonicalization --> | `canonicalization(self) -> 'str'` プロパティ |
| `PluginManifest.canonical` <!-- api-contract: image_downloader.security.PluginManifest.canonical --> | `canonical(self, value: 'object') -> 'bytes'` |
| `PluginManifest.signing_bytes` <!-- api-contract: image_downloader.security.PluginManifest.signing_bytes --> | `signing_bytes(self) -> 'bytes'` |
| `PluginClassLoader.planned_namespace` <!-- api-contract: image_downloader.security.PluginClassLoader.planned_namespace --> | `planned_namespace(self, record: 'PluginRecord') -> 'str \| None'` |
| `PluginClassLoader.validate_site_instance` <!-- api-contract: image_downloader.security.PluginClassLoader.validate_site_instance --> | `validate_site_instance(value: 'object', record: 'PluginRecord') -> 'SitePlugin'` |
| `PluginClassLoader.validate_processor_instance` <!-- api-contract: image_downloader.security.PluginClassLoader.validate_processor_instance --> | `validate_processor_instance(value: 'object') -> 'ImageProcessor'` |
| `PluginRuntime.verified_record` <!-- api-contract: image_downloader.security.PluginRuntime.verified_record --> | `verified_record(self, record: 'PluginRecord') -> 'PluginRecord'` |
| `PluginRuntime.planned_module_namespace` <!-- api-contract: image_downloader.security.PluginRuntime.planned_module_namespace --> | `planned_module_namespace(self, record: 'PluginRecord') -> 'str \| None'` |
| `PluginRuntime.plan_selection` <!-- api-contract: image_downloader.security.PluginRuntime.plan_selection --> | `plan_selection(self, url: 'str', *, fallback_enabled: 'bool', plugin_id: 'str \| None' = None, force_plugin: 'bool' = False) -> 'SelectionDecision'` |
| `PluginRuntime.verification_policy` <!-- api-contract: image_downloader.security.PluginRuntime.verification_policy --> | `verification_policy(self) -> 'dict[str, object]'` |
| `PluginRuntime.release` <!-- api-contract: image_downloader.security.PluginRuntime.release --> | `release(self, record: 'PluginRecord', *, discard: 'bool' = False) -> 'None'` |
| `PluginRuntime.acquire_site` <!-- api-contract: image_downloader.security.PluginRuntime.acquire_site --> | `async acquire_site(self, url: 'str', *, fallback_enabled: 'bool', overrides: 'PluginConfigOverrides \| None' = None, plugin_id: 'str \| None' = None, force_plugin: 'bool' = False) -> 'tuple[PluginRecord, SitePlugin]'` |
| `PluginRuntime.acquire_processor` <!-- api-contract: image_downloader.security.PluginRuntime.acquire_processor --> | `async acquire_processor(self, plugin_id: 'str', overrides: 'PluginConfigOverrides \| None' = None) -> 'tuple[PluginRecord, ImageProcessor] \| None'` |
| `SelectionDecision` | `SelectionDecision(plugin_id: 'str', origin: 'str', candidates: 'tuple[dict[str, Any], ...]', reason: 'str') -> None` |
| `plan_selection` <!-- api-contract: image_downloader.security.plan_selection --> | `plan_selection(config: 'AppConfig', url: 'str', *, fallback_enabled: 'bool', plugin_id: 'str \| None' = None, force_plugin: 'bool' = False) -> 'SelectionDecision'` |
| `TrustOptions` | `TrustOptions(expected_key_id: 'str | None' = None, allow_key_change: 'bool' = False, allow_downgrade: 'bool' = False, restore_trust: 'bool' = False) -> None` |
| `UnapprovedInstall` | `UnapprovedInstall(id: 'str', version: 'str | None') -> None` |
| `UnapprovedInstall.as_json` <!-- api-contract: image_downloader.security.UnapprovedInstall.as_json --> | `as_json(self) -> 'dict[str, object]'` |
| `canonical_rfc8785` <!-- api-contract: image_downloader.security.canonical_rfc8785 --> | `canonical_rfc8785(value: 'object') -> 'bytes'` |

<a id="logging-api"></a>

## ログAPI

`LogRecord`と`ChapterFailureRecord`はDTOです。`LogSink`は非同期のログ出力先の契約であり、各具体的な出力先が自分の出力先リソースを所有します。

| コンストラクター・メソッド・プロパティ | シグネチャ |
| --- | --- |
| `LogRecord` | `LogRecord(message: str, chapter_id: str | None = None, metadata: dict[str, str] = <factory: dict>, trusted: bool = False)` |
| `LogRecord.formatted` <!-- api-contract: image_downloader.observability.logging.LogRecord.formatted --> | `formatted(self) -> 'str'` |
| `ChapterFailureRecord` | `ChapterFailureRecord(url: str, response_url: str | None, path: str | Path | None, stage: str, image_index: int, http_status: int | None, code: str, reason: str, exception_type: str, message: str, transport: str | None = None)` |
| `LogSink` <!-- api-contract: image_downloader.observability.logging.LogSink --> | `LogSink()` |
| `LogSink.write` <!-- api-contract: image_downloader.observability.logging.LogSink.write --> | `async write(self, record: 'LogRecord') -> 'None'` |
| `LogSink.close` <!-- api-contract: image_downloader.observability.logging.LogSink.close --> | `async close(self) -> 'None'` |
| `ChapterFileSink` <!-- api-contract: image_downloader.observability.logging.ChapterFileSink --> | `ChapterFileSink(path: Path | None = None, *, filesystem: FileSystem | None = None, relative_path: Path | None = None)` |
| `ChapterFileSink.write` <!-- api-contract: image_downloader.observability.logging.ChapterFileSink.write --> | `async write(self, record: 'LogRecord') -> 'None'` |
| `ChapterFileSink.close` <!-- api-contract: image_downloader.observability.logging.ChapterFileSink.close --> | `async close(self) -> 'None'` |
| `DebugFileSink` <!-- api-contract: image_downloader.observability.logging.DebugFileSink --> | `DebugFileSink(path: Path | None = None, *, filesystem: FileSystem | None = None, relative_path: Path | None = None)` |
| `DebugFileSink.write` <!-- api-contract: image_downloader.observability.logging.DebugFileSink.write --> | `async write(self, record: 'LogRecord') -> 'None'` |
| `DebugFileSink.close` <!-- api-contract: image_downloader.observability.logging.DebugFileSink.close --> | `async close(self) -> 'None'` |
| `ConsoleSink` <!-- api-contract: image_downloader.observability.logging.ConsoleSink --> | `ConsoleSink(stream: TextIO | None = None)` |
| `ConsoleSink.write` <!-- api-contract: image_downloader.observability.logging.ConsoleSink.write --> | `async write(self, record: 'LogRecord') -> 'None'` |
| `DownloadLogger` <!-- api-contract: image_downloader.observability.logging.DownloadLogger --> | `DownloadLogger(sinks: list[LogSink] | None = None)` |
| `DownloadLogger.configure_safety` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.configure_safety --> | `configure_safety(self, logging: 'dict[str, object]', output_root: 'str \| Path \| None' = None) -> 'None'` |
| `DownloadLogger.safe_url` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.safe_url --> | `safe_url(self, value: 'str') -> 'str'` |
| `DownloadLogger.safe_locator` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.safe_locator --> | `safe_locator(self, value: 'str') -> 'str'` |
| `DownloadLogger.set_chapter_summary_console` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.set_chapter_summary_console --> | `set_chapter_summary_console(self, enabled: 'bool') -> 'None'` |
| `DownloadLogger.begin_python_log_capture` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.begin_python_log_capture --> | `begin_python_log_capture(self, namespaces: 'Iterable[str]') -> 'None'` |
| `DownloadLogger.flush_python_log_capture` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.flush_python_log_capture --> | `async flush_python_log_capture(self) -> 'None'` |
| `DownloadLogger.end_python_log_capture` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.end_python_log_capture --> | `end_python_log_capture(self) -> 'None'` |
| `DownloadLogger.register_chapter` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.register_chapter --> | `register_chapter(self, chapter_id: 'str', path: 'Path \| None' = None, *, filesystem: 'FileSystem \| None' = None, relative_path: 'Path \| None' = None) -> 'None'` |
| `DownloadLogger.core` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.core --> | `async core(self, event: 'str', *, module: 'str', chapter_id: 'str \| None' = None, url: 'str \| None' = None, path: 'str \| Path \| None' = None, method: 'str \| None' = None, status: 'int \| None' = None, bytes_count: 'int \| None' = None, count: 'int \| None' = None, plugin_id: 'str \| None' = None, attempt: 'int \| None' = None, action: 'str \| None' = None, error: 'Exception \| None' = None, url_is_locator: 'bool' = False, debug: 'bool' = False, include_chapter: 'bool' = False, policy_field: 'str \| None' = None, requested: 'int \| bool \| None' = None, actual: 'int \| bool \| None' = None, reason: 'str \| None' = None) -> 'None'` |
| `DownloadLogger.log` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.log --> | `async log(self, message: 'str', *, chapter_id: 'str \| None' = None, module: 'str' = 'library') -> 'None'` |
| `DownloadLogger.chapter_header` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.chapter_header --> | `async chapter_header(self, chapter_id: 'str', *, url: 'str', title: 'str', subtitle: 'str \| None', content_title: 'str \| None' = None, author: 'str \| None' = None, extra_fields: 'Mapping[str, str] \| None' = None, chapter_url: 'str \| None' = None) -> 'None'` |
| `DownloadLogger.chapter_download` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.chapter_download --> | `async chapter_download(self, chapter_id: 'str', url: 'str') -> 'None'` |
| `DownloadLogger.chapter_save` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.chapter_save --> | `async chapter_save(self, chapter_id: 'str', path: 'str \| Path') -> 'None'` |
| `DownloadLogger.chapter_error_group` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.chapter_error_group --> | `async chapter_error_group(self, chapter_id: 'str', category: 'str', records: 'list[ChapterFailureRecord]') -> 'None'` |
| `DownloadLogger.chapter_done` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.chapter_done --> | `async chapter_done(self, chapter_id: 'str') -> 'None'` |
| `DownloadLogger.close_chapter` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.close_chapter --> | `async close_chapter(self, chapter_id: 'str') -> 'None'` |
| `DownloadLogger.error_detail` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.error_detail --> | `async error_detail(self, error: 'Exception', *, chapter_id: 'str \| None' = None, url: 'str \| None' = None, path: 'str \| Path \| None' = None, module: 'str' = 'download', url_is_locator: 'bool' = False) -> 'None'` |
| `DownloadLogger.debug` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.debug --> | `async debug(self, message: 'str', *, chapter_id: 'str \| None' = None, module: 'str' = 'library', **metadata: 'str') -> 'None'` |
| `DownloadLogger.close` <!-- api-contract: image_downloader.observability.logging.DownloadLogger.close --> | `async close(self) -> 'None'` |
| `safe_log_text` <!-- api-contract: image_downloader.observability.logging.safe_log_text --> | `safe_log_text(value: 'str', *, maximum: 'int' = 4096) -> 'str'` |
| `mask_log_text` <!-- api-contract: image_downloader.observability.logging.mask_log_text --> | `mask_log_text(value: 'str', *, safe_query_parameters: 'set[str] \| None' = None, safe_fragment_parameters: 'set[str] \| None' = None) -> 'str'` |
| `safe_exception_name` <!-- api-contract: image_downloader.observability.logging.safe_exception_name --> | `safe_exception_name(value: 'object') -> 'str'` |
| `safe_relative_path` <!-- api-contract: image_downloader.observability.logging.safe_relative_path --> | `safe_relative_path(value: 'str \| Path', output_root: 'Path \| None') -> 'str'` |
| `safe_url` <!-- api-contract: image_downloader.observability.logging.safe_url --> | `safe_url(value: 'str', *, safe_query_parameters: 'set[str] \| None' = None, safe_fragment_parameters: 'set[str] \| None' = None) -> 'str'` |

<a id="offline-workflow-state-and-history-api"></a>

## オフラインのワークフロー状態・履歴API

これらのメソッドは同期処理で、実行環境やプラグインレジストリを必要としません。結果は不変です。

| コンストラクター・メソッド | シグネチャ |
| --- | --- |
| `WorkflowRunRecord` | `WorkflowRunRecord(run_id: str, plugin_id: str | None, feed_key: str, source_url: str, started_at: datetime, ended_at: datetime, exit_code: int, details: Mapping[str, object]) -> None` |
| `WorkflowStateItem` | `WorkflowStateItem(candidate: UpdateCandidate, completed: bool, status: Literal["completed", "pending", "cancelled"] \| None = None) -> None` |
| `WorkflowStateView` | `WorkflowStateView(plugin_id: str | None, feed_key: str, source_url: str | None, checked_at: datetime | None, items: tuple[WorkflowStateItem, ...], latest_run: WorkflowRunRecord | None = None) -> None` |
| `WorkflowPruneResult` | `WorkflowPruneResult(deleted_run_ids: tuple[str, ...], before_bytes: int, after_bytes: int, expired_count: int, over_limit: bool, dry_run: bool) -> None` |
| `WorkflowTargetSelector` | `WorkflowTargetSelector(*, url: str | None = None, url_regex: str | None = None, all_targets: bool = False, source_url: str | None = None, plugin_id: str | None = None, from_status: WorkflowTargetStatus | None = None)` |
| `WorkflowTargetRecord` | `WorkflowTargetRecord(plugin_id: str, feed_key: str, identity: str, candidate: UpdateCandidate, status: WorkflowTargetStatus)`; `completed -> bool` |
| `WorkflowTargetChange` | `WorkflowTargetChange(before: WorkflowTargetRecord | None, after: WorkflowTargetRecord)`; `requires_write -> bool` |
| `WorkflowTargetChangePlan` | `WorkflowTargetChangePlan(selector: WorkflowTargetSelector, status: WorkflowTargetStatus | None, changes: tuple[WorkflowTargetChange, ...], baseline: str, snapshot: UpdateSnapshot | None = None, plugin_id: str | None = None, download_scope: Literal['all', 'updated'] = 'updated')` |
| `WorkflowTargetChangeResult` | `WorkflowTargetChangeResult(matched_urls: int, matched_records: int, planned_records: int, approved_urls: int, approved_records: int, skipped_urls: int, skipped_records: int, unchanged_records: int, changed_records: int, dry_run: bool = False)` |
| `WorkflowStateService` | `WorkflowStateService(config: AppConfig) -> None` |
| `WorkflowStateService.list_workflows` | `list_workflows(self, *, plugin_id: str | None = None) -> tuple[WorkflowStateView, ...]` |
| `WorkflowStateService.get_workflow` | `get_workflow(self, url: str, *, plugin_id: str | None = None) -> tuple[WorkflowStateView, ...]` |
| `WorkflowStateService.list_runs` | `list_runs(self, url: str | None = None, *, plugin_id: str | None = None, limit: int = 20) -> tuple[WorkflowRunRecord, ...]` |
| `WorkflowStateService.get_run` | `get_run(self, run_id: str) -> WorkflowRunRecord | None` |
| `WorkflowStateService.prune_history` | `prune_history(self, *, dry_run: bool = False) -> WorkflowPruneResult` |
| `WorkflowStateService.list_targets` | `list_targets(self, selector: WorkflowTargetSelector) -> tuple[WorkflowTargetRecord, ...]` |
| `WorkflowStateService.plan_changes` | `plan_changes(self, selector: WorkflowTargetSelector, status: WorkflowTargetStatus \| None, *, snapshot: UpdateSnapshot \| None = None, plugin_id: str \| None = None, download_scope: str = "updated") -> WorkflowTargetChangePlan` |
| `WorkflowStateService.apply_changes` | `apply_changes(self, plan: WorkflowTargetChangePlan, approved_urls: Iterable[str]) -> WorkflowTargetChangeResult` |

<a id="operation-request-inputs-and-workflow-failures"></a>

## 操作リクエストとワークフロー例外

リクエストの全フィールドはキーワード引数専用です。リクエストは不変で、入れ子の上書きマッピングも呼び出し側の値から分離して不変にします。

| 型 | コンストラクター |
| --- | --- |
| `DownloadRequest` | `DownloadRequest(*, url: str, plugin_overrides: PluginConfigOverrides | None = None, plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None, plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None, plugin_auth_access_patches: PluginAuthAccessOverrides | None = None, fallback_override: bool | None = None, plugin_id: str | None = None, force_plugin: bool = False, plugin_download_policy_overrides: PluginDownloadPolicyOverrides | None = None, image_format: ImageFormat | None = None, image_quality: int | None = None) -> None` |
| `InspectRequest` | `InspectRequest(*, url: str, plugin_overrides: PluginConfigOverrides | None = None, plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None, plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None, plugin_auth_access_patches: PluginAuthAccessOverrides | None = None, fallback_override: bool | None = None, plugin_id: str | None = None, force_plugin: bool = False, resolve_image_requests: bool = True) -> None` |
| `UpdateCheckRequest` | `UpdateCheckRequest(*, url: str, plugin_overrides: PluginConfigOverrides | None = None, plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None, plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None, plugin_auth_access_patches: PluginAuthAccessOverrides | None = None, fallback_override: bool | None = None, plugin_id: str | None = None, force_plugin: bool = False, plugin_download_policy_overrides: PluginDownloadPolicyOverrides | None = None) -> None` |
| `WorkflowPlanRequest` | `WorkflowPlanRequest(*, url: str, download_scope: Literal['all', 'updated'] = 'updated', plugin_overrides: PluginConfigOverrides | None = None, plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None, plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None, plugin_auth_access_patches: PluginAuthAccessOverrides | None = None, fallback_override: bool | None = None, plugin_id: str | None = None, force_plugin: bool = False, plugin_download_policy_overrides: PluginDownloadPolicyOverrides | None = None) -> None` |
| `WorkflowRequest` | `WorkflowRequest(*, url: str, download_scope: Literal['all', 'updated'] = 'updated', workflow_retries: int = 1, workflow_retry_delay: float = 600.0, workflow_retry_timeout: float | None = None, workflow_progress_log: bool | None = None, plugin_overrides: PluginConfigOverrides | None = None, plugin_auth_access_overrides: PluginAuthAccessOverrides | None = None, plugin_auth_access_replacements: PluginAuthAccessOverrides | None = None, plugin_auth_access_patches: PluginAuthAccessOverrides | None = None, fallback_override: bool | None = None, plugin_id: str | None = None, force_plugin: bool = False, plugin_download_policy_overrides: PluginDownloadPolicyOverrides | None = None, image_format: ImageFormat | None = None, image_quality: int | None = None) -> None` |

| 例外 | シグネチャ |
| --- | --- |
| `WorkflowExecutionError` <!-- api-contract: image_downloader.WorkflowExecutionError --> | `WorkflowExecutionError(result: WorkflowResult, cause: Exception) -> None` |
| `WorkflowPlanError` <!-- api-contract: image_downloader.WorkflowPlanError --> | `WorkflowPlanError(result: WorkflowPlanResult, cause: Exception) -> None` |
| `WorkflowCancelledError` <!-- api-contract: image_downloader.WorkflowCancelledError --> | `WorkflowCancelledError(result: WorkflowResult) -> None` |
| `WorkflowPlanCancelledError` <!-- api-contract: image_downloader.WorkflowPlanCancelledError --> | `WorkflowPlanCancelledError(result: WorkflowPlanResult) -> None` |


## storageの操作境界

以下はstorage層内の公開操作です。パッケージのルートや互換ファサードへの再公開は追加しません。

| 操作 | シグネチャ |
| --- | --- |
| `FileSystem.shorten_component` <!-- api-contract: image_downloader.storage.filesystem.FileSystem.shorten_component --> | `shorten_component(self, value: 'str', *, parent: 'str \| Path' = '.') -> 'str'` |
| `WorkflowState.read_feeds` <!-- api-contract: image_downloader.storage.workflow.WorkflowState.read_feeds --> | `read_feeds(self, *, plugin_id: 'str \| None' = None) -> 'Iterator[tuple[WorkflowFeedSnapshot, ...]]'` |
| `source_key` <!-- api-contract: image_downloader.storage.source_identity.source_key --> | `source_key(url: str) -> str` |

`read_feeds()`は同期context managerです。`WorkflowFeedSnapshot`は`frozen=True, slots=True`で、`plugin_id: str`、`feed_key: str`、`checked_at: datetime`、`items: tuple[WorkflowStateItem, ...]`を保持します。コンテキストを抜けた後も値は不変ですが、状態の再読込は行いません。

## 資格情報保管庫API

`image_downloader.credentials`は`CredentialVault`、`ProfileCredentialStore`、`SmtpCredential`を公開します。
`RuntimeSecrets(plugin_id, references, *, store: ProfileCredentialStore)`と
`CookieStore(filesystem: FileSystem, *, store: ProfileCredentialStore, lock_timeout_seconds: float = 30.0)`にはstoreが必須です。
`RuntimeComposer`とプラグインの`get(name)`契約は維持します。CRUD・backup/restore・鍵更新の同期APIは
[資格情報保管庫](credential-vault.md#直接利用するapi)を参照してください。
`VaultError(kind: str)`は`AuthenticationError`の派生型で、秘密を含まない固定診断を返します。

## 画像変換ワーカー

| API | Signature |
| --- | --- |
| `TransformExecutor` <!-- api-contract: image_downloader.media.TransformExecutor --> | `TransformExecutor(max_workers: 'int' = 2) -> 'None'` |
| `TransformExecutor.run` <!-- api-contract: image_downloader.media.TransformExecutor.run --> | `async run(self, callback: 'Callable[[], _T]') -> '_T'` |
| `TransformExecutor.close` <!-- api-contract: image_downloader.media.TransformExecutor.close --> | `async close(self) -> 'None'` |

## 認証状態と接続先

| 型 | シグネチャ・値 |
| --- | --- |
| `AuthLease` | `AuthLease(expires_in_seconds: float | None = None, *, public_data: Mapping[str, object] | None = None)` |
| `AuthSnapshot` | `AuthSnapshot(flow_configured: bool = False, credentials_ready: bool = False, last_verified_status: AuthStatus = AuthStatus.UNKNOWN, generation: int = 0, remaining_seconds: float | None = None, public_data: Mapping[str, object] = <factory: freeze_mapping>)` |
| `AuthVerification` | `AuthVerification(status: AuthStatus, lease: AuthLease | None = None)` |
| `AuthReceipt` | `AuthReceipt(operation_id: str, generation: int)` |
| `AuthContext` | `AuthContext(config: Mapping[str, object], credentials: SecretProvider, endpoints: Mapping[str, Endpoint], requests: RequestPort)` |
| `Endpoint` | `Endpoint(origin: str | tuple[str, ...])`、`origins: tuple[str, ...]`、`origin: str`、`for_origin(self, origin: str) -> Endpoint`、`request(self, path: str, **kwargs: Any) -> RequestSpec` |
| `AuthMode` | `AUTO="auto"`, `NONE="none"`, `REQUIRED="required"` |
| `AuthDecision` | `AUTH_FAILURE="auth_failure"`, `NOT_AUTH_FAILURE="not_auth_failure"`, `UNKNOWN="unknown"` |
| `AuthStatus` | `VALID="valid"`, `INVALID="invalid"`, `UNKNOWN="unknown"` |

`PluginExecutionContext` の追加keyword引数は `auth: AuthPort | None = None`、`endpoints: Mapping[str, Endpoint] | None = None`、`plugin_data: PluginDataView | None = None`。`.plugin_data`は空が既定の`PluginDataView`、`.plugin_manifest`は既存`.manifest`の別名。`context.auth` は `async request_login(reason: str) -> bool`、 `async ensure_ready(*, check: bool = False) -> None`、`invalidate(response: RequestResponse) -> bool`、同期・通信なしの`snapshot() -> AuthSnapshot`、`context.endpoints` は読み取り専用mappingを提供する。`TransformContext.plugin_data`は引数の作品・章・画像DTOから構築する。`AuthFlow` と `BaseAuthFlow` のフックは[認証契約](plugin-hooks.md)を参照する。公開定数`PLUGIN_API_FEATURES: frozenset[str]`は`structured_plugin_data`・`auth_snapshot`・`endpoint_patterns`を含む。

`Endpoint.origins` は展開・正規化・重複除去済みの読み取り専用候補で、ワイルドカードを含み得る。`.origin` と `.request()` は単一の具体originの場合だけ利用可能で、複数候補またはワイルドカードでは `ValueError`。`.for_origin()` は候補と一致する具体originのEndpointを返し、不一致・パス付きURL・ワイルドカード入力は `ValueError`。要求構築だけでは通信せず、送信時は操作全体の最優先ルールを適用する。

`EndpointSettings.origin` は `str | tuple[str, ...]` で、YAMLでは文字列または配列を指定できる。`RequestGateway.operation(plugin_config=...)` は変数展開に使う設定スナップショットを渡す。省略時は `PluginSettings.config`、それもなければ空設定を使う。ホストアプリは実行時上書きを含む最終configを渡し、認証・実行コンテキストにも同じ値を使う。[変数と照合規則](configuration.md#config-endpoint-patterns)を参照する。

### 画像保存の任意フック

`ImageSaveOptionsProvider.image_save_options(self, artifact: ImageArtifact, context: TransformContext) -> ImageSaveOptions | None`。同期・任意実装で、サイトとプロセッサーの両方に利用できる。最終Artifactに対する最低条件を返す。API番号・マニフェストのスキーマ番号は変更しない。

`DownloadRequest`、`InspectRequest`、`UpdateCheckRequest`、`WorkflowPlanRequest`、`WorkflowRequest`は、ユーザーの認証設定の実行時上書き`plugin_auth_access_overrides: Mapping[str, Mapping[str, Any]] | None = None`を受け付けます。`RuntimeComposer`は任意の`login_approver: LoginApprover | None = None`を受け付けます。[認証アクセス設定](../how-to/auth-access-and-ephemeral-sessions.md)。

| DTO | コンストラクター・フィールド |
| --- | --- |
| `LoginApprovalRequest` | `LoginApprovalRequest(plugin_id: str, site_id: str, origins: tuple[str, ...], provides_credentials: bool, reason: str) -> None` |

`PluginSettings.host_groups: Mapping[str, tuple[str, ...]]`はユーザー専用のグループ名からDNSホスト配列への不変マッピングです。`${host_groups.<name>}`で参照します。旧`allowed_hosts`引数・設定・変数参照は廃止しました。`SiteAuthAccess.origins`は文字列入力を配列へ正規化し、原文のテンプレートを保持します。実行時にユーザー一覧から展開し、同じサイト内の認証共有範囲へ束縛します。`AuthContext.endpoints`・`context.endpoints`には展開後のorigin／パターンが入り、複数・ワイルドカードの選択には`Endpoint.for_origin()`を使用します。API番号3を維持します。


## auth-targets構成の公開入口

| 型 | 所有するデータ |
| --- | --- |
| `RuntimeConfiguration` | config, main_config_path, config_root, source, selected_profile, layers, origins, bindings, plugin_documents, shared_auth, file_configuration, auth_replacements=<factory: empty mapping>, auth_patches=<factory: empty mapping>。不変の構成全体。 |

```python
load_runtime_configuration(path, profile=None, site=None, *, require_config=False, runtime_override=None, source=None) -> RuntimeConfiguration
apply_runtime_overrides(configuration, override=None, *, auth_replacements=None, auth_patches=None) -> RuntimeConfiguration
compose_runtime(configuration, *, output_root=None, plugin_verification_override=None, login_approver=None, infrastructure=None) -> DownloadService
```

既存AppConfig・Request型・RuntimeComposerのシグネチャは維持します。新入口と旧入口の使い分けは[設定ガイド](../how-to/plugin-configuration.md#python-apiとの違い)を参照してください。

## 権限別承認の追加型

| 公開名 | 契約 |
| --- | --- |
| `PermissionApprovalRequest` | `PermissionApprovalRequest(permission, profile, plugin_id, binding, origins, credential_names)`。不変の確認データ。permissionはcredential_accessまたはauth_use、originsとcredential_namesは文字列のtuple。秘密値・保管庫参照名は含まない。 |
| `PermissionApprover` | `Callable[[PermissionApprovalRequest], Awaitable[bool]]`。新しい二権限専用。既存LoginApproverはlogin専用のまま維持する。 |
| `PermissionApprovalRequiredError` | AuthenticationErrorの追加サブクラス。codeはpermission_approval_required。 |

RuntimeInfrastructureに`permission_approver(self) -> PermissionApprover`を追加する。既存のcompose_runtime・RuntimeComposer・DownloadService・RuntimeConfiguration・_RuntimeDependenciesのシグネチャやフィールドは変更しない。
