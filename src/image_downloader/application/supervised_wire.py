"""Private, versioned value transport for the CLI execution worker.

Only known core value types can be reconstructed. Plugin instances and image
payloads never cross this connection.
"""

from __future__ import annotations

import asyncio
import base64
import json
import math
import socket
import threading
from collections.abc import Mapping
from dataclasses import fields
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from .. import models
from .._diagnostic import DiagnosticSnapshot, from_wire, to_wire
from ..configuration.models import AppConfig, SiteAuthAccess
from ..configuration.resolution import ConfigurationLayer
from ..configuration.runtime_configuration import RuntimeBinding, RuntimeConfiguration
from ..configuration.runtime_documents import AuthPermissions
from ..credentials.access import LoginApprovalRequest
from ..credentials.permissions import PermissionApprovalRequest
from ..exceptions import ERROR_CATALOG, ErrorInfo, ImageFailureContext, error_info_for
from ..observability.events import EventName, EventPayload
from ..observability.log_sinks import LogRecord
from .requests import DownloadRequest, UpdateCheckRequest

_VALUES = {
    cls.__name__: cls
    for cls in (
        ConfigurationLayer,
        RuntimeBinding,
        RuntimeConfiguration,
        DownloadRequest,
        UpdateCheckRequest,
        LoginApprovalRequest,
        PermissionApprovalRequest,
        ErrorInfo,
        ImageFailureContext,
        EventPayload,
        LogRecord,
        models.ImageResource,
        models.Chapter,
        models.DownloadManifest,
        models.ImageFailure,
        models.ImageOutcome,
        models.ChapterResult,
        models.DownloadResult,
        models.AdditionalFileOutcome,
        models.UpdateCandidate,
        models.UpdateChange,
        models.UpdateSnapshot,
        models.UpdateResult,
    )
}
_MODELS = {cls.__name__: cls for cls in (AppConfig, SiteAuthAccess, AuthPermissions)}
_ENUMS = {
    cls.__name__: cls
    for cls in (
        models.ImageOutcomeKind,
        models.FailureKind,
        models.UpdateChangeKind,
        models.AdditionalFileHookPoint,
        EventName,
    )
}
_ERRORS = {entry.exception_name: entry for entry in ERROR_CATALOG}


def _encode(value: Any) -> Any:
    if isinstance(value, Enum) and _ENUMS.get(type(value).__name__) is type(value):
        return {"$": "enum", "type": type(value).__name__, "value": value.value}
    if isinstance(value, float) and not math.isfinite(value):
        return {"$": "float", "value": str(value)}
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, DiagnosticSnapshot):
        return {"$": "diagnostic", "value": to_wire(value)}
    if isinstance(value, Path):
        return {"$": "path", "value": str(value)}
    if isinstance(value, datetime):
        return {"$": "datetime", "value": value.isoformat()}
    if isinstance(value, date):
        return {"$": "date", "value": value.isoformat()}
    if isinstance(value, bytes):
        return {"$": "bytes", "value": base64.b64encode(value).decode("ascii")}
    if isinstance(value, Mapping):
        if all(isinstance(key, str) and key != "$" for key in value):
            return {key: _encode(item) for key, item in value.items()}
        return {"$": "mapping", "value": [[_encode(key), _encode(item)] for key, item in value.items()]}
    if isinstance(value, list):
        return [_encode(item) for item in value]
    if isinstance(value, (tuple, set, frozenset)):
        return {"$": type(value).__name__, "value": [_encode(item) for item in value]}
    return _encode_core_value(value)


def _encode_core_value(value: Any) -> Any:
    name = type(value).__name__
    if _MODELS.get(name) is type(value):
        return {
            "$": "model",
            "type": name,
            "value": _encode(value.model_dump(exclude_unset=True, by_alias=True, warnings=False)),
        }
    if _VALUES.get(name) is type(value):
        return {"$": "value", "type": name, "value": {f.name: _encode(getattr(value, f.name)) for f in fields(value)}}
    for base in (
        models.DownloadManifest,
        models.Chapter,
        models.ImageResource,
        models.UpdateSnapshot,
        models.UpdateCandidate,
    ):
        if isinstance(value, base):
            return {
                "$": "value",
                "type": base.__name__,
                "value": {f.name: _encode(getattr(value, f.name)) for f in fields(base)},
            }
    raise TypeError("unsupported execution worker value")


def _decode(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode(item) for item in value]
    if not isinstance(value, dict):
        return value
    kind = value.get("$")
    if kind is None:
        return {key: _decode(item) for key, item in value.items()}
    data = value["value"]
    if kind == "diagnostic":
        return from_wire(data)
    if kind == "enum":
        return _ENUMS[value["type"]](data)
    if kind == "path":
        return Path(data)
    if kind == "datetime":
        return datetime.fromisoformat(data)
    if kind == "date":
        return date.fromisoformat(data)
    if kind == "bytes":
        return base64.b64decode(data, validate=True)
    if kind == "float":
        return {"nan": math.nan, "inf": math.inf, "-inf": -math.inf}[data]
    if kind in {"tuple", "set", "frozenset"}:
        constructor = {"tuple": tuple, "set": set, "frozenset": frozenset}[kind]
        return constructor(_decode(item) for item in data)
    if kind == "mapping":
        return {_decode(key): _decode(item) for key, item in data}
    if kind == "model":
        return _MODELS[value["type"]].model_validate(_decode(data))
    if kind == "value":
        return _VALUES[value["type"]](**_decode(data))
    raise ValueError("unknown execution worker value")


def encode_error(error: BaseException) -> dict[str, Any]:
    info = error_info_for(error)
    entry = _ERRORS.get(info.exception)
    attributes = {name: getattr(error, name, None) for name in entry.attributes} if entry else {}
    attributes = {name: value for name, value in attributes.items() if name not in {"result", "cause"}}
    return {
        "info": info,
        "attributes": attributes,
        "context": getattr(error, "image_failure", None),
        "fatal": type(error).__name__ if not isinstance(error, Exception) else None,
    }


def decode_error(payload: dict[str, Any]) -> BaseException:
    fatal = payload["fatal"]
    if fatal == "CancelledError":
        return asyncio.CancelledError()
    if fatal == "KeyboardInterrupt":
        return KeyboardInterrupt()
    if fatal == "SystemExit":
        return SystemExit(1)
    info: ErrorInfo = payload["info"]
    entry = _ERRORS.get(info.exception)
    if entry is None:
        error: BaseException = RuntimeError(info.message)
    else:
        error = entry.exception.__new__(entry.exception)
        Exception.__init__(error, info.message)
        for name, value in payload["attributes"].items():
            if name in entry.attributes:
                setattr(error, name, value)
        if info.code != entry.code:
            error.code = info.code
            error.reason = info.reason
        error.image_failure = payload["context"]
    error.__dict__["_core_snapshot"] = info.diagnostic
    return error


class Channel:
    """A private framed socket; writers from concurrent transform threads serialize frames."""

    def __init__(self, connection: socket.socket) -> None:
        self.connection = connection
        self._write_lock = threading.Lock()

    def send(self, message: Any) -> None:
        data = json.dumps(_encode(message), ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
        with self._write_lock:
            header = len(data).to_bytes(8, "big")
            if len(data) <= 16 * 1024:
                self.connection.sendall(header + data)
            else:
                self.connection.sendall(header)
                self.connection.sendall(data)

    def _receive_exactly(self, size: int) -> bytearray:
        result = bytearray()
        while len(result) < size:
            data = self.connection.recv(min(65536, size - len(result)))
            if not data:
                raise EOFError("execution worker disconnected")
            result.extend(data)
        return result

    def receive(self) -> Any:
        return _decode(json.loads(self._receive_exactly(int.from_bytes(self._receive_exactly(8), "big"))))

    def close(self) -> None:
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.connection.close()


class AsyncChannel:
    def __init__(self, connection: socket.socket) -> None:
        self.connection = connection
        connection.setblocking(False)

    async def send(self, message: Any) -> None:
        data = json.dumps(_encode(message), ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
        loop = asyncio.get_running_loop()
        header = len(data).to_bytes(8, "big")
        if len(data) <= 16 * 1024:
            await loop.sock_sendall(self.connection, header + data)
        else:
            await loop.sock_sendall(self.connection, header)
            await loop.sock_sendall(self.connection, data)

    async def _receive_exactly(self, size: int) -> bytearray:
        result = bytearray()
        loop = asyncio.get_running_loop()
        while len(result) < size:
            data = await loop.sock_recv(self.connection, min(65536, size - len(result)))
            if not data:
                raise EOFError("execution worker disconnected")
            result.extend(data)
        return result

    async def receive(self) -> Any:
        return _decode(json.loads(await self._receive_exactly(int.from_bytes(await self._receive_exactly(8), "big"))))

    def close(self) -> None:
        self.connection.close()

    def abort(self) -> None:
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
