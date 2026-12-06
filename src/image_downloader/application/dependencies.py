"""dependencies runtime responsibilities."""

from __future__ import annotations

from dataclasses import dataclass

from ..configuration.runtime_configuration import RuntimeConfiguration
from ..credentials.profile_store import ProfileCredentialStore
from ..media.image_processor import ImageProcessor
from ..media.transform_executor import TransformExecutor
from ..observability.events import EventBus
from ..observability.logging import (
    DownloadLogger,
)
from ..observability.notifications import (
    NotificationService,
)
from ..output.output_lock import OutputDirectoryLocks
from ..storage import FileSystem
from ..storage.auth_sessions import AuthSessionStore
from ..storage.cookies import CookieSnapshot, CookieStore
from ..storage.state import UpdateState
from ..transport.gateway import RequestGateway


@dataclass(frozen=True, slots=True)
class _RuntimeDependencies:
    """Service-owned infrastructure assembled by the composition root."""

    outputs: FileSystem
    logs: FileSystem
    state: UpdateState
    events: EventBus
    logger: DownloadLogger
    notifications: NotificationService
    cookie_store: CookieStore
    credentials: ProfileCredentialStore
    cookie_baseline: CookieSnapshot
    gateway: RequestGateway
    image_processor: ImageProcessor
    transform_executor: TransformExecutor
    output_locks: OutputDirectoryLocks
    persist_cookies_on_close: bool = True
    runtime_configuration: RuntimeConfiguration | None = None
    auth_sessions: AuthSessionStore | None = None
