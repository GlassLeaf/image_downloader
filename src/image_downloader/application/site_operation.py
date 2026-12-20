"""Construction and cleanup of one selected site operation."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Mapping
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace

from pydantic import ValidationError

from .._diagnostic import classified, relate
from ..configuration.auth_origins import OriginMatcher
from ..configuration.models import AppConfig, PluginConnections, PluginDownloadPolicy
from ..configuration.paths import resolve_paths
from ..configuration.runtime_configuration import RuntimeBinding, RuntimeConfiguration
from ..credentials.access import CommandAuthAccess, LoginApprover, ResolvedAuthAccess
from ..credentials.permissions import BindingConsent, CommandPermissions
from ..credentials.plugin_secrets import RuntimeSecrets
from ..credentials.profile_store import ProfileCredentialStore
from ..diagnostics import configuration_error, validation_diagnostic
from ..exceptions import (
    ConfigurationError,
)
from ..models import (
    AuthSnapshot,
    DownloadManifest,
    RequestResponse,
    RequestSpec,
)
from ..observability.diagnostic_safety import best_effort_diagnostic
from ..observability.logging import DownloadLogger
from ..plugins.lifecycle import PluginRecord
from ..plugins.plugin_invoker import PluginInvoker
from ..plugins.plugin_manifest import PluginAuthAccessOverrides, PluginConfigOverrides, PluginDownloadPolicyOverrides
from ..plugins.runtime import PluginRuntime, safe_app_settings
from ..ports import PluginExecutionContext, SitePlugin
from ..storage.auth_sessions import AuthSessionStore
from ..storage.cookies import CookieSnapshot, CookieStore
from ..transport.endpoint_rules import expand_connections
from ..transport.gateway import OperationRequestGateway, RequestGateway, closing_gateway
from .session_persistence import (
    SessionCheckpoint,
    SessionPersistence,
    SessionToSave,
    persist_checkpoint,
    warn_checkpoint,
)


@dataclass(frozen=True, slots=True)
class _OperationDownloadPolicy:
    request_concurrency: int
    chapter_concurrency: int
    image_concurrency_per_chapter: int


def _effective_download_policy(config: AppConfig, policy: PluginDownloadPolicy) -> _OperationDownloadPolicy:
    request_concurrency = min(
        config.network.request_concurrency,
        policy.request_concurrency or config.network.request_concurrency,
    )
    chapter_concurrency = min(
        config.download.chapter_concurrency,
        policy.chapter_concurrency or config.download.chapter_concurrency,
    )
    image_concurrency = min(
        config.download.image_concurrency_per_chapter,
        policy.image_concurrency_per_chapter or config.download.image_concurrency_per_chapter,
    )
    if policy.preserve_image_start_order:
        chapter_concurrency = image_concurrency = 1
    return _OperationDownloadPolicy(request_concurrency, chapter_concurrency, image_concurrency)


class _PluginRequests:
    """Capability-reduced request port exposed through PluginExecutionContext."""

    __slots__ = ("_gateway",)

    def __init__(self, gateway: OperationRequestGateway) -> None:
        self._gateway = gateway

    async def execute(self, spec: RequestSpec) -> RequestResponse:
        return await self._gateway.execute(spec)


class _PluginAuth:
    __slots__ = ("_gateway",)

    def __init__(self, gateway: OperationRequestGateway) -> None:
        self._gateway = gateway

    async def ensure_ready(self, *, check: bool = False) -> None:
        await self._gateway.auth.ensure_ready(check=check)

    async def request_login(self, reason: str) -> bool:
        return await self._gateway.auth.request_login(reason)

    def invalidate(self, response: RequestResponse) -> bool:
        return self._gateway.auth.invalidate(response)

    def snapshot(self) -> AuthSnapshot:
        return self._gateway.auth.snapshot()


@dataclass(frozen=True, slots=True)
class SiteOperation:
    """The named, operation-owned capabilities of one selected site plugin."""

    record: PluginRecord
    plugin: SitePlugin
    context: PluginExecutionContext
    gateway: OperationRequestGateway
    policy: _OperationDownloadPolicy
    invoker: PluginInvoker


@dataclass(slots=True)
class SiteSelection:
    """Own a selected instance until an operation takes responsibility for it."""

    record: PluginRecord
    plugin: SitePlugin
    owned: bool = field(default=True, init=False)

    def claim(self) -> tuple[PluginRecord, SitePlugin]:
        if not self.owned:
            raise classified(
                RuntimeError("site selection has already been claimed"),
                "core_constraint_4bd248fb1138",
                phase="application",
            )
        self.owned = False
        return self.record, self.plugin


class SiteOperationFactory:
    def __init__(
        self,
        config: AppConfig,
        registry: PluginRuntime,
        gateway: RequestGateway,
        logger: DownloadLogger,
        credentials: ProfileCredentialStore,
        login_approver: LoginApprover | None = None,
        *,
        runtime_configuration: RuntimeConfiguration | None,
        auth_sessions: AuthSessionStore | None,
    ):
        if (runtime_configuration is None) != (auth_sessions is None):
            raise configuration_error(
                "runtime configuration and authentication session store must be supplied together",
                "configuration_value",
                field="authentication",
            )
        if runtime_configuration is not None and auth_sessions is not None:
            profile = config.profile.default
            root = resolve_paths(config)["profile"].parent.parent
            if (
                runtime_configuration.selected_profile != profile
                or runtime_configuration.config.profile.default != profile
                or credentials.profile != profile
                or auth_sessions.store.profile != profile
                or credentials.vault.filesystem.root != root
                or auth_sessions.store.vault.filesystem.root != root
                or (
                    runtime_configuration.config is not config
                    and resolve_paths(runtime_configuration.config)["profile"].parent.parent != root
                )
            ):
                raise configuration_error(
                    "authentication dependencies must use the configured profile and data root",
                    "configuration_value",
                    field="authentication",
                )
        self.config = config
        self.registry = registry
        self.gateway = gateway
        self.logger = logger
        self.credentials = credentials
        self.consent = CommandAuthAccess(login_approver)
        self.permissions = CommandPermissions(config.profile.default, login_approver, logger=logger)
        self._preview_permissions: ContextVar[CommandPermissions | None] = ContextVar(
            "preview_permissions", default=None
        )
        self._anonymous: dict[tuple[object, ...], RequestGateway] = {}
        self.runtime_configuration = runtime_configuration
        self.auth_sessions = auth_sessions
        self._runtime_bindings: dict[tuple[object, ...], RuntimeBinding] = {}
        self._scoped: dict[str, tuple[RequestGateway, CookieSnapshot, RuntimeBinding]] = {}
        self._restored_sessions: SessionCheckpoint = {}
        self._session_persistence: SessionPersistence | None = None

    def resolve_access(
        self,
        plugin_id: str,
        url: str,
        overrides: PluginAuthAccessOverrides | None = None,
        replacements: PluginAuthAccessOverrides | None = None,
        patches: PluginAuthAccessOverrides | None = None,
    ) -> ResolvedAuthAccess:
        if self.runtime_configuration is not None:
            if any(value is not None for value in (overrides, replacements, patches)):
                raise ConfigurationError(
                    "use apply_runtime_overrides() instead of legacy Request authentication fields"
                )
            binding = self.runtime_configuration.binding_for(plugin_id, url)
            access = binding.access(plugin_id)
            self._runtime_bindings[access.key] = binding
            return access
        setting = self.config.plugin_settings.get(plugin_id)
        base = setting.auth_access.model_dump(exclude_unset=True) if setting else {}
        from ..credentials.overrides import operation_access

        try:
            return operation_access(
                plugin_id,
                url,
                base,
                legacy=overrides,
                replacements=replacements,
                patches=patches,
                host_groups=setting.host_groups if setting else {},
            )
        except ConfigurationError:
            raise
        except ValidationError as exc:
            issue = exc.errors(include_url=False, include_input=False)[0]
            issue["loc"] = ("plugin_settings", plugin_id, "auth_access", *issue["loc"])
            raise validation_diagnostic(issue) from exc
        except ValueError as exc:
            raise classified(
                ConfigurationError("invalid plugin auth_access configuration"),
                "core_invalid_plugin_auth_access_configuration_56f456ed",
                {},
                phase="download",
            ) from exc

    def session(self, access: ResolvedAuthAccess, *, detached: bool = False) -> RequestGateway:
        if self.runtime_configuration is not None:
            binding = self._runtime_bindings[access.key]
            session_id = binding.session_id(self.config.profile.default, access.plugin_id)
            if session_id not in self._scoped:
                from http.cookiejar import CookieJar

                from ..storage.cookies import _deserialize

                restored = self._restored_sessions.get(session_id)
                if restored is not None and (restored[2], restored[3]) == (binding.site.mode, binding.site.origins):
                    baseline, payload, _, _ = restored
                    jar = _deserialize(payload)
                else:
                    jar = (
                        self.auth_sessions.load(session_id)
                        if binding.site.mode == "standard" and self.auth_sessions is not None
                        else CookieJar()
                    )
                    baseline = None
                for cookie in tuple(jar):
                    if not access.matcher.accepts_cookie(cookie):
                        jar.clear(cookie.domain, cookie.path, cookie.name)
                self._scoped[session_id] = (
                    self.gateway._fork(jar),
                    CookieStore.snapshot(jar) if baseline is None else baseline,
                    binding,
                )
            selected = self._scoped[session_id][0]
            return (
                selected._fork(CookieStore.clone_jar(selected.client.cookies.jar), diagnostics=False)
                if detached
                else selected
            )
        if access.site.mode == "anonymous":
            if access.session_key not in self._anonymous:
                self._anonymous[access.session_key] = self.gateway._fork()
            selected = self._anonymous[access.session_key]
        else:
            self.gateway._ensure_cookies()
            selected = self.gateway
        return (
            selected._fork(CookieStore.clone_jar(selected.client.cookies.jar), diagnostics=False)
            if detached
            else selected
        )

    def clear(self) -> None:
        self._anonymous.clear()
        self._runtime_bindings.clear()
        self._scoped.clear()
        self._restored_sessions.clear()
        self.consent.clear()
        self.permissions.clear()

    @contextmanager
    def permission_scope(self) -> Iterator[None]:
        """One isolated inspection/planning invocation, shared by its operations."""
        permissions = self.permissions.fork()
        token = self._preview_permissions.set(permissions)
        try:
            yield
        finally:
            self._preview_permissions.reset(token)
            permissions.clear()

    def persist_sessions(self) -> None:
        if self.auth_sessions is None:
            return
        if self._session_persistence is not None:
            self._session_persistence.persist(self._persistent_jars())
            return
        for session_id, baseline, jar in self._persistent_jars():
            self.auth_sessions.persist_delta(session_id, baseline, jar)

    def _persistent_jars(self) -> Iterator[SessionToSave]:
        for session_id, (gateway, baseline, binding) in self._scoped.items():
            if binding.site.mode == "anonymous":
                continue
            jar = CookieStore.clone_jar(gateway.client.cookies.jar)
            matcher = OriginMatcher.compile(binding.site.origins)
            for cookie in tuple(jar):
                if not matcher.accepts_cookie(cookie):
                    jar.clear(cookie.domain, cookie.path, cookie.name)
            yield session_id, baseline, jar

    def enable_session_checkpoints(self) -> None:
        assert self.auth_sessions is not None
        self._session_persistence = SessionPersistence(self.auth_sessions)

    async def _persist_operation_sessions(self) -> None:
        if not any(binding.site.mode == "standard" for _, _, binding in self._scoped.values()):
            return
        try:
            await self.gateway._finish_operations()
        except Exception as error:
            warn_checkpoint(error)
            return
        await persist_checkpoint(self.persist_sessions)

    @asynccontextmanager
    async def session_boundary(self) -> AsyncIterator[None]:
        """Checkpoint only after a normal result or a settled ordinary failure."""
        if self._session_persistence is None:
            yield
            return
        try:
            yield
        except Exception:
            await self._persist_operation_sessions()
            raise
        else:
            await self._persist_operation_sessions()

    def session_checkpoint(self) -> SessionCheckpoint:
        """Capture only settled, scoped cookie jars and their original merge baselines."""
        from ..storage.cookies import _serialize

        result = dict(self._restored_sessions)
        for session_id, (gateway, baseline, binding) in self._scoped.items():
            jar = CookieStore.clone_jar(gateway.client.cookies.jar)
            matcher = OriginMatcher.compile(binding.site.origins)
            for cookie in tuple(jar):
                if not matcher.accepts_cookie(cookie):
                    jar.clear(cookie.domain, cookie.path, cookie.name)
            result[session_id] = (baseline, _serialize(jar), binding.site.mode, binding.site.origins)
        return result

    def restore_session_checkpoint(self, sessions: SessionCheckpoint) -> None:
        self._restored_sessions = dict(sessions)

    async def select(
        self,
        url: str,
        overrides: PluginConfigOverrides | None,
        fallback_override: bool | None,
        plugin_id: str | None,
        force_plugin: bool,
    ) -> tuple[PluginRecord, SitePlugin]:
        if plugin_id is not None and fallback_override is not None:
            raise classified(
                ConfigurationError("explicit plugin selection cannot be combined with fallback_override"),
                "core_explicit_plugin_selection_cannot_be_combined_with_fallb_3960de1b",
                {},
                phase="download",
            )
        fallback_enabled = self.config.fallback.generic_html.enabled if fallback_override is None else fallback_override
        return await self.registry.acquire_site(
            url,
            fallback_enabled=fallback_enabled,
            overrides=overrides,
            plugin_id=plugin_id,
            force_plugin=force_plugin,
        )

    @asynccontextmanager
    async def selection(
        self,
        url: str,
        overrides: PluginConfigOverrides | None,
        fallback_override: bool | None,
        plugin_id: str | None,
        force_plugin: bool,
        *,
        diagnostics_enabled: bool = True,
    ) -> AsyncIterator[SiteSelection]:
        selected = SiteSelection(*await self.select(url, overrides, fallback_override, plugin_id, force_plugin))
        try:
            yield selected
        except BaseException as primary:
            await self.release_selection(selected, primary, diagnostics_enabled=diagnostics_enabled)
            raise
        else:
            await self.release_selection(selected, diagnostics_enabled=diagnostics_enabled)

    async def release_selection(
        self,
        selected: SiteSelection,
        primary: BaseException | None = None,
        *,
        diagnostics_enabled: bool = True,
    ) -> None:
        """Release an unclaimed selection, optionally before its feed lock exits."""
        if not selected.owned:
            return
        record, plugin = selected.claim()
        logger = self.logger if diagnostics_enabled else None
        invoker = PluginInvoker(record.id, logger)
        try:
            if primary is None:
                await invoker.cleanup_after_use(plugin)
            else:
                await self.cleanup_after_failure(invoker, plugin, primary, logger)
        finally:
            self.registry.release(record)

    def _connections(self, url: str, record: PluginRecord, plugin_config: Mapping[str, object]) -> PluginConnections:
        setting = self.config.plugin_settings.get(record.id)
        return expand_connections(
            self.registry.effective_connections(record, plugin_config=plugin_config),
            plugin_config,
            url,
            host_groups=setting.host_groups if setting else {},
        )

    def build(
        self,
        url: str,
        record: PluginRecord,
        plugin: SitePlugin,
        invoker: PluginInvoker,
        overrides: PluginConfigOverrides | None,
        download_policy_overrides: PluginDownloadPolicyOverrides | None,
        request_gateway: RequestGateway | None = None,
        auth_access_overrides: PluginAuthAccessOverrides | None = None,
        detached: bool = False,
        auth_access_replacements: PluginAuthAccessOverrides | None = None,
        auth_access_patches: PluginAuthAccessOverrides | None = None,
        _permission_consent: BindingConsent | None = None,
    ) -> tuple[PluginExecutionContext, OperationRequestGateway, _OperationDownloadPolicy]:
        self.registry.validate_operation_overrides(record, overrides)
        self.registry.validate_download_policy_overrides(record, download_policy_overrides)
        policy = _effective_download_policy(
            self.config,
            self.registry.effective_download_policy(record, download_policy_overrides),
        )
        access = self.resolve_access(
            record.id, url, auth_access_overrides, auth_access_replacements, auth_access_patches
        )
        if self.runtime_configuration is not None and _permission_consent is None:
            _permission_consent = BindingConsent(self.permissions, self._runtime_bindings[access.key], record.id)
        permission_consent = _permission_consent
        context: PluginExecutionContext | None = None
        plugin_config = self.registry.effective_config(record, overrides)
        connections = self._connections(url, record, plugin_config)
        request_gateway = request_gateway or self.session(access, detached=detached)

        def auth_flow_factory(session: OperationRequestGateway) -> object | None:
            nonlocal context
            if permission_consent is not None:
                session.auth.auth_use = permission_consent.auth_use
            secrets = RuntimeSecrets(
                record.id,
                access.site.secrets,
                store=self.credentials,
                allowed=access.site.provides_credentials,
                guard=session.auth.check_credentials,
            )
            if permission_consent is not None:

                async def prepare_credentials() -> None:
                    secrets._allowed = await permission_consent.credential_access()
                    current = session.auth.access
                    session.auth.access = replace(
                        current,
                        site=current.site.model_copy(
                            update={"credential_access": "allow" if secrets._allowed else "deny"}
                        ),
                    )

                session.auth._prepare_credentials = prepare_credentials
            session.bind_auth_context(plugin_config, secrets)
            context = PluginExecutionContext(
                plugin_config,
                safe_app_settings(self.config),
                record.manifest.value,
                record.catalog.as_json() if record.catalog else None,
                _PluginRequests(session),
                cookie_provider=session,
                auth=_PluginAuth(session),
                endpoints=session.endpoints,
            )
            return invoker.auth_flow(plugin, context)

        operation_gateway = (request_gateway or self.gateway).operation(
            plugin_id=record.id,
            operation_url=url,
            auth_flow_factory=auth_flow_factory,
            invoker=invoker,
            request_concurrency=policy.request_concurrency,
            settings=connections,
            plugin_config=plugin_config,
            access=access,
            consent=permission_consent
            or (
                CommandAuthAccess(self.consent._approver)
                if detached and self.runtime_configuration is not None
                else self.consent
            ),
            host_groups=self.config.plugin_settings[record.id].host_groups
            if record.id in self.config.plugin_settings
            else {},
        )
        if context is None:
            raise classified(
                RuntimeError("operation context was not initialized"),
                "core_constraint_dbb697513ed8",
                phase="application",
            )
        return context, operation_gateway, policy

    @asynccontextmanager
    async def open(
        self,
        url: str,
        overrides: PluginConfigOverrides | None = None,
        fallback_override: bool | None = None,
        plugin_id: str | None = None,
        force_plugin: bool = False,
        download_policy_overrides: PluginDownloadPolicyOverrides | None = None,
        request_gateway: RequestGateway | None = None,
        diagnostics_enabled: bool = True,
        selected_plugin: SiteSelection | None = None,
        auth_access_overrides: PluginAuthAccessOverrides | None = None,
        detached: bool = False,
        auth_access_replacements: PluginAuthAccessOverrides | None = None,
        auth_access_patches: PluginAuthAccessOverrides | None = None,
    ) -> AsyncIterator[SiteOperation]:
        record, plugin = (
            selected_plugin.claim()
            if selected_plugin is not None
            else await self.select(url, overrides, fallback_override, plugin_id, force_plugin)
        )
        logger: DownloadLogger | None = self.logger if diagnostics_enabled else None
        invoker = PluginInvoker(record.id, logger)
        async with AsyncExitStack() as resources:
            resources.callback(self.registry.release, record)
            try:
                self.registry.verified_record(record)
                permission_consent = None
                if self.runtime_configuration is not None:
                    self.registry.validate_operation_overrides(record, overrides)
                    self.registry.validate_download_policy_overrides(record, download_policy_overrides)
                    self._connections(url, record, self.registry.effective_config(record, overrides))
                    access = self.resolve_access(
                        record.id, url, auth_access_overrides, auth_access_replacements, auth_access_patches
                    )
                    permissions = (
                        (self._preview_permissions.get() or self.permissions.fork()) if detached else self.permissions
                    )
                    binding = self._runtime_bindings[access.key]
                    await permissions.approve(binding, record.id, "auth_use")
                    permission_consent = BindingConsent(permissions, binding, record.id)
                if detached:
                    self.registry.validate_operation_overrides(record, overrides)
                    self.registry.validate_download_policy_overrides(record, download_policy_overrides)
                    self._connections(url, record, self.registry.effective_config(record, overrides))
                    access = self.resolve_access(
                        record.id, url, auth_access_overrides, auth_access_replacements, auth_access_patches
                    )
                    temporary = (
                        self.session(access, detached=True)
                        if request_gateway is None
                        else request_gateway._fork(
                            CookieStore.clone_jar(request_gateway.client.cookies.jar), diagnostics=False
                        )
                    )
                    request_gateway = await resources.enter_async_context(closing_gateway(temporary))
                context, operation_gateway, policy = self.build(
                    url,
                    record,
                    plugin,
                    invoker,
                    overrides,
                    download_policy_overrides,
                    request_gateway,
                    auth_access_overrides,
                    detached=detached,
                    auth_access_replacements=auth_access_replacements,
                    auth_access_patches=auth_access_patches,
                    _permission_consent=permission_consent,
                )
            except BaseException as primary:
                await self.cleanup_after_failure(invoker, plugin, primary, logger)
                raise
            primary_error: BaseException | None = None
            try:
                yield SiteOperation(record, plugin, context, operation_gateway, policy, invoker)
            except BaseException as primary:
                primary_error = primary
                await self.cleanup_after_failure(invoker, plugin, primary, logger)
                raise
            else:
                try:
                    await invoker.cleanup_after_use(plugin)
                except BaseException as cleanup_error:
                    primary_error = cleanup_error
                    raise
            finally:
                try:
                    await operation_gateway.close()
                except Exception as close_error:
                    if primary_error is None:
                        raise
                    relate(primary_error, close_error, phase="http_gateway_close")

    async def cleanup_after_failure(
        self,
        invoker: PluginInvoker,
        plugin: SitePlugin,
        _primary: BaseException,
        logger: DownloadLogger | None,
    ) -> None:
        try:
            await invoker.cleanup_after_use(plugin)
        except BaseException as cleanup_error:
            relate(_primary, cleanup_error)
            if logger is not None and isinstance(cleanup_error, Exception):
                await best_effort_diagnostic(
                    logger.core,
                    "site_operation_close_failed",
                    module="plugin",
                    plugin_id=invoker.plugin_id,
                    error=cleanup_error,
                    debug=True,
                )

    def python_log_namespaces(self, site_record: PluginRecord, *, include_processors: bool) -> tuple[str, ...]:
        records = [site_record]
        if include_processors:
            records.extend(
                record
                for plugin_id in self.config.image_processors.chain
                if (record := self.registry.records.get(plugin_id)) is not None and self.registry.enabled(record)
            )
        namespaces = (self.registry.planned_module_namespace(record) for record in records)
        return tuple(namespace for namespace in namespaces if namespace is not None)

    @staticmethod
    def normalize_manifest(manifest: DownloadManifest, url: str) -> DownloadManifest:
        return replace(manifest, metadata={**manifest.metadata, "source_url": url})
