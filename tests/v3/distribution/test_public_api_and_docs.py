from __future__ import annotations

import asyncio
import importlib
import re
from dataclasses import fields
from inspect import signature
from pathlib import Path

from support.vault import cookie_store

import image_downloader.configuration.paths as configuration_paths
from image_downloader import (
    AppConfig,
    EffectiveRequestPreview,
    ExistingFileConflictError,
    ImageFailure,
    ImageRequestResolution,
    ImageRequestResolutionFailure,
    ManifestInspectionResult,
    TransportHeader,
    apply_overrides,
    load_application_config,
    resolve_application_config,
)
from image_downloader.config import plugin_root
from image_downloader.exceptions import ERROR_CATALOG
from image_downloader.runtime import DownloadService, RuntimeComposer

LINK = re.compile(r"\[[^\]]*\]\((?P<target>[^)#]+)(?:#[^)]+)?\)")
INVENTORY = re.compile(
    r"<!-- api-inventory:start (?P<module>[a-z_.]+) -->\s*(?P<names>.*?)<!-- api-inventory:end -->",
    re.DOTALL,
)

EXPECTED_EXPORTS = {
    "image_downloader": tuple(
        """
        RuntimeConfiguration load_runtime_configuration apply_runtime_overrides compose_runtime
        LoginApprovalRequest LoginApprover PermissionApprovalRequest PermissionApprover PermissionApprovalRequiredError
        PluginAuthAccess SiteAuthAccess
        CredentialAccessDeniedError LoginDeniedError LoginApprovalRequiredError
        PLUGIN_API_FEATURES PluginDataView AuthSnapshot
        WorkflowStateFormatError WorkflowStateConflictError WorkflowTargetStatus WorkflowTargetSelector
        WorkflowTargetRecord WorkflowTargetChange WorkflowTargetChangePlan WorkflowTargetChangeResult
        DownloadRequest InspectRequest UpdateCheckRequest WorkflowPlanRequest WorkflowRequest
        WorkflowExecutionError WorkflowPlanError WorkflowCancelledError WorkflowPlanCancelledError
        DownloadHookProvider DownloadEventObserver
        AdditionalFileProvider AdditionalFileReceiver AdditionalFileSaveObserver AdditionalFileHookContext
        AdditionalFileOutcome AdditionalFileReceiveResult AdditionalFileSaveResult
        AdditionalFileSpec WorkflowRetryTimeoutError WorkflowImageResult WorkflowAttemptResult
        WorkflowRoundResult WorkflowItemResult WorkflowResult WorkflowLogResult WorkflowPlanLogError
        WorkflowPlanItem WorkflowPlanResult WorkflowRunRecord WorkflowStateItem WorkflowStateView
        WorkflowPruneResult WorkflowStateService AppConfig apply_overrides AuthFlow AuthContext AuthPort
        BaseAuthFlow Endpoint AuthMode AuthDecision AuthStatus AuthLease AuthVerification AuthReceipt
        AuthScopeError AuthReentryError AuthStateUnknownError AuthenticationError Chapter ChapterResult
        CookieProvider ConfigurationError ArgumentError DownloadHook DownloadEvent DownloadHookPoint DownloadManifest
        DownloadResult DownloadService EffectiveRequestPreview ExistingFileConflictError FailureKind
        HttpStatusError HttpTransportError ImageArtifact ImageFetchRequest ImageRequestResolution
        ImageRequestResolutionFailure ImageRequestResolutionStatus ImageContentTypeError ImageDecodeError
        ImageDimensionLimitError ImageDownloaderError ImageFailure ImageMimeMismatchError ImageOutcome
        ImageOutcomeKind ImageProcessingError ImageProcessorClosedError ImageProcessor ImageResource
        ImageSaveOptions ImageSaveOptionsProvider ImageTransportMetadata ImageWorkerError InterProcessLockError
        load_application_config ManifestInspectionResult OutputAllocationError resolve_application_config
        RedirectPolicyError ResolvedApplicationConfig PluginError PluginExecutionContext PluginFormatContext
        OutputFormatValueProvider RequestPort RequestError RequestResponse RequestSpec
        ResponseSizeLimitError RuntimeComposer SecretNotFoundError SecretProvider SitePlugin StorageError
        StorageSafetyError VaultError TransformContext TransportCookie TransportHeader
        TransportRequestMetadata UnsupportedImageFormatError UnsupportedSiteFeatureError UpdateCandidate
        UpdateChange UpdateChangeKind UpdateProvider UpdateResult UpdateSnapshot UpdateStateError
        UpdateCheckUnsupportedError

        """.split()
    ),
    "image_downloader.config": tuple(
        """
        RuntimeConfiguration load_runtime_configuration apply_runtime_overrides
        AppConfig DEFAULT_CONFIG Profile Output ImageFormat Media ConsoleLogging Download Logging Network
        Email Notification
        NotificationMethod NotificationCategory PluginSettings PluginSelection SitePlugins
        AuthenticationPolicy EndpointSettings
        EndpointVerification PluginConnections Security Storage Plugins PluginDownloadPolicy
        ImageProcessors
        GenericHtmlFallback Fallback WorkflowHistory WorkflowLogging StrictModel validate_config deep_merge
        ConfigurationLayer
        ResolvedApplicationConfig load_yaml normalize_host registrable_domain site_file_name
        load_application_config resolve_application_config apply_overrides resolve_paths plugin_root
        default_user_config_path default_data_root default_plugin_root
        """.split()
    ),
    "image_downloader.runtime": tuple(
        """
        compose_runtime
        DownloadRequest InspectRequest UpdateCheckRequest WorkflowPlanRequest WorkflowRequest
        ArtifactPipeline ChapterReporter DownloadService OutputAllocation OutputAllocator OutputFormatContext
        RequestGateway
        RuntimeComposer RuntimeSecrets UpdateState _RuntimeDependencies
        """.split()
    ),
    "image_downloader.security": tuple(
        """
        CatalogEntry PluginCatalog PluginConfigOverrides PluginDownloadPolicyOverrides PluginKind PluginManifest
        PluginVerificationMode
        PluginVerificationOverride PluginClassLoader PluginDiagnostic PluginDiscovery PluginDiscoveryResult
        PluginManifestVerifier PluginRecord PluginRegistry PluginVerificationResult PluginRuntime
        SelectionDecision plan_selection
        safe_app_settings catalog_entry_for install_plugin revoke_plugin trust_plugin uninstall_plugin
        PluginUninstallResult TrustOptions UnapprovedInstall author_config canonical_jcs canonical_rfc8785
        catalog_path effective_verification_mode
        plugin_content_digest read_manifest verify_manifest verify_signed_plugin_source write_catalog
        """.split()
    ),
    "image_downloader.cli": tuple(
        """
        EXIT_SUCCESS EXIT_FAILURE EXIT_CONFIGURATION EXIT_AUTHENTICATION EXIT_PLUGIN EXIT_PARTIAL build_parser
        run doctor config_command plugin_command main
        """.split()
    ),
    "image_downloader.observability.logging": tuple(
        """
        LogRecord ChapterFailureRecord LogSink ChapterFileSink DebugFileSink ConsoleSink DownloadLogger
        safe_log_text mask_log_text safe_exception_name safe_locator safe_relative_path safe_url
        """.split()
    ),
}


def _documented_inventory(repository_root: Path) -> dict[str, tuple[str, ...]]:
    reference = (repository_root / "docs" / "v3" / "reference" / "api-contract-inventory.md").read_text(
        encoding="utf-8"
    )
    return {
        match.group("module"): tuple(line.strip() for line in match.group("names").splitlines() if line.strip())
        for match in INVENTORY.finditer(reference)
    }


def test_public_configuration_helpers_are_available_from_package_root(tmp_path: Path) -> None:
    config_path = tmp_path / "app.yaml"
    config_path.write_text(
        "config_version: 2\nsite_plugins:\n  order: []\nstorage: {data_root: null}\nplugins: {root: null}\n",
        encoding="utf-8",
    )

    loaded = load_application_config(config_path, require_config=True)
    resolved = resolve_application_config(config_path, require_config=True)
    overridden = apply_overrides(AppConfig(), {"output": {"existing_file": "skip"}})

    assert loaded.storage.data_root is not None
    assert resolved.config == loaded
    assert overridden.output.existing_file == "skip"


def test_embedded_tutorial_composes_with_an_uncreated_platform_plugin_root(monkeypatch, tmp_path: Path) -> None:
    platform_plugin_root = (tmp_path / "platform" / "plugins").resolve()
    config_root = (tmp_path / "config").resolve()
    config_root.mkdir()
    config = AppConfig.model_validate({"storage": {"data_root": str((tmp_path / "data").resolve())}})
    monkeypatch.setattr(configuration_paths, "default_plugin_root", lambda: platform_plugin_root)

    resolved_plugin_root = plugin_root(config)
    assert resolved_plugin_root == platform_plugin_root
    assert not resolved_plugin_root.exists()

    async def scenario() -> None:
        composer = RuntimeComposer(config, config_root=config_root, plugin_root=resolved_plugin_root)
        async with composer.compose() as service:
            assert not service._closed
        assert service._closed

    asyncio.run(scenario())
    assert not platform_plugin_root.exists()


def test_embedded_registry_only_example_closes_an_isolated_registry(monkeypatch, tmp_path: Path) -> None:
    platform_plugin_root = (tmp_path / "platform" / "plugins").resolve()
    config_root = (tmp_path / "config").resolve()
    config_root.mkdir()
    config = AppConfig.model_validate({"storage": {"data_root": str((tmp_path / "data").resolve())}})
    monkeypatch.setattr(configuration_paths, "default_plugin_root", lambda: platform_plugin_root)

    composer = RuntimeComposer(config, config_root=config_root, plugin_root=plugin_root(config))
    registry = composer.compose_registry()
    try:
        registry.doctor_validate()
        assert "core.generic-html" in registry.records
    finally:
        registry.close()

    assert not platform_plugin_root.exists()


def test_existing_file_conflict_is_a_public_storage_error() -> None:
    error = ExistingFileConflictError("chapter/0001.jpeg")

    assert error.code == "existing_file_conflict"
    assert error.relative_path == Path("chapter/0001.jpeg")
    assert error.policy == "error"


def test_cookie_store_requires_the_v3_filesystem_boundary(tmp_path: Path) -> None:
    store = cookie_store((tmp_path / "cookie").resolve())

    assert store.path.name == "cookies.v2.enc"
    assert list(store.load()) == []


def test_stable_facades_match_the_handwritten_contract_and_inventory(repository_root: Path) -> None:
    documented = _documented_inventory(repository_root)

    assert set(documented) == set(EXPECTED_EXPORTS)
    for module_name, expected in EXPECTED_EXPORTS.items():
        module = importlib.import_module(module_name)
        assert tuple(module.__all__) == expected
        assert documented[module_name] == expected


def test_representative_signatures_and_result_dtos_are_stable() -> None:
    assert tuple(signature(load_application_config).parameters) == (
        "path",
        "profile",
        "site",
        "require_config",
        "runtime_override",
        "rewrite_user_layers",
    )
    assert tuple(signature(resolve_application_config).parameters) == (
        "path",
        "profile",
        "site",
        "require_config",
        "runtime_override",
        "source",
        "rewrite_user_layers",
    )
    assert tuple(signature(RuntimeComposer).parameters) == (
        "config",
        "config_root",
        "plugin_root",
        "output_root",
        "plugin_verification_override",
        "login_approver",
        "infrastructure",
    )
    assert tuple(signature(DownloadService.download).parameters) == ("self", "request")
    assert tuple(signature(DownloadService.inspect).parameters) == ("self", "request")
    assert tuple(signature(DownloadService.check_updates).parameters) == ("self", "request")
    assert tuple(signature(DownloadService.close).parameters) == ("self",)
    assert tuple(field.name for field in fields(ImageFailure)) == (
        "kind",
        "exception_type",
        "message",
        "code",
        "reason",
        "response_url",
        "http_status",
        "output_path",
        "transport",
        "diagnostic",
    )
    assert tuple(field.name for field in fields(ImageRequestResolutionFailure)) == (
        "code",
        "reason",
        "exception",
        "phase",
        "diagnostic",
    )
    assert tuple(field.name for field in fields(ImageRequestResolution)) == (
        "chapter_position",
        "image_position",
        "status",
        "request",
        "plugin_data",
        "uses_image_fetch_request",
        "failure",
        "effective_request",
    )
    assert tuple(field.name for field in fields(EffectiveRequestPreview)) == (
        "method",
        "url",
        "headers",
        "cookies",
        "body",
    )
    assert tuple(field.name for field in fields(TransportHeader)) == ("name", "value")
    assert tuple(field.name for field in fields(ManifestInspectionResult)) == (
        "source_url",
        "plugin_id",
        "manifest",
        "request_resolution_performed",
        "image_requests",
    )
    assert tuple(AppConfig.model_fields) == (
        "profile",
        "storage",
        "plugins",
        "site_plugins",
        "output",
        "media",
        "logging",
        "network",
        "notification",
        "security",
        "download",
        "image_processors",
        "plugin_settings",
        "fallback",
        "workflow_history",
        "workflow_logging",
    )


def test_current_documentation_links_and_contracts_are_valid(repository_root: Path) -> None:
    documents = (
        repository_root / "README.md",
        repository_root / "docs" / "README.md",
        *(repository_root / "docs" / "v3").rglob("*.md"),
        repository_root / "plugin-sources" / "README.md",
        repository_root / "examples" / "plugin-v3-template" / "README.md",
        repository_root / "examples" / "legacy" / "v2" / "README.md",
    )
    assert not (repository_root / "docs" / "legacy").exists()
    assert (repository_root / "archive" / "docs" / "legacy" / "v1" / "README.md").is_file()
    assert (repository_root / "archive" / "docs" / "legacy" / "v2" / "README.md").is_file()
    assert (repository_root / "archive" / "docs" / "legacy" / "v3-pre-reorg" / "README.md").is_file()
    assert (repository_root / "archive" / "docs" / "legacy" / "v3-pre-taxonomy" / "README.md").is_file()
    for document in documents:
        for match in LINK.finditer(document.read_text(encoding="utf-8")):
            target = match.group("target")
            if target.startswith(("http:", "https:", "mailto:")):
                continue
            assert (document.parent / target).exists(), f"broken link in {document}: {target}"

    library_api = (repository_root / "docs" / "v3" / "reference" / "library-api.md").read_text(encoding="utf-8")
    assert "RuntimeComposer" in library_api
    assert "from image_downloader.config import" not in library_api
    lifecycle = (repository_root / "docs" / "v3" / "explanation" / "execution-lifecycle.md").read_text(encoding="utf-8")
    for required_topic in (
        "create_image_request",
        "recover_image_request",
        "ImageResource.url",
        "network.auth_refresh_attempts",
        "UnsupportedSiteFeatureError",
    ):
        assert required_topic in lifecycle

    reference = library_api
    for entry in ERROR_CATALOG:
        assert f"| `{entry.exception_name}` | `{entry.code}` | {entry.reason} |" in reference
