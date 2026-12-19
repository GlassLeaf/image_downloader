"""In-memory image outcomes and retry policy for one workflow invocation."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from uuid import uuid4

from ..exceptions import ErrorInfo
from ..models import (
    AdditionalFileHookContext,
    AdditionalFileOutcome,
    ChapterResult,
    DownloadManifest,
    DownloadResult,
    ImageOutcome,
    ImageOutcomeKind,
    ImageResource,
    WorkflowImageResult,
)


def retryable(code: str, http_status: int | None = None) -> bool:
    if code in {
        "auth_scope_error",
        "auth_reentry_error",
        "auth_state_unknown",
        "credential_access_denied",
        "login_denied",
        "login_approval_required",
        "permission_approval_required",
    }:
        return False
    if code == "http_status_error":
        return http_status in {401, 403, 408, 429} or (http_status is not None and 500 <= http_status < 600)
    return code in {
        "request_error",
        "http_transport_error",
        "authentication_error",
        "plugin_error",
        "image_processing_error",
        "image_decode_error",
        "image_content_type_error",
        "image_mime_mismatch",
        "image_worker_error",
    }


class ImageLedger:
    """Retain only unambiguous, unchanged image results, including fail-fast successes."""

    def __init__(self, source_url: str) -> None:
        self.source_url = source_url
        self.plugin_id: str | None = None
        self.manifest: DownloadManifest | None = None
        self.outcomes: dict[tuple[int, int], ImageOutcome] = {}
        self.retained: set[tuple[int, int]] = set()
        self.attempted: set[tuple[int, int]] = set()
        self.operation_id = uuid4().hex
        self.attempt_number = 0
        self.additional_files: list[AdditionalFileOutcome] = []
        self._additional_identities: dict[int, tuple[str, str]] = {}
        self._current_additional_identities: dict[tuple[int, int], tuple[str, str]] = {}
        self.on_change: Callable[..., None] | None = None

    def _changed(self, name: str, *args: object) -> None:
        if self.on_change is not None:
            self.on_change(name, *args)

    def mark_attempted(self, chapter_position: int, image_position: int) -> None:
        self.attempted.add((chapter_position, image_position))
        self._changed("mark_attempted", chapter_position, image_position)

    def retained_outcome(self, chapter_position: int, image_position: int) -> ImageOutcome | None:
        position = (chapter_position, image_position)
        return self.outcomes[position] if position in self.retained else None

    @staticmethod
    def can_retain(outcome: ImageOutcome, image: ImageResource) -> bool:
        # Compare acquisition and transform inputs; save hooks are stable within the operation.
        return outcome.image == image and (
            outcome.kind is not ImageOutcomeKind.FAILED or not ImageLedger._retryable_outcome(outcome)
        )

    def start_attempt(self) -> None:
        self.attempt_number += 1
        self.retained = set(self.outcomes)
        self.attempted = set()

    @staticmethod
    def _identities(manifest: DownloadManifest) -> dict[tuple[int, int], tuple[str, str]]:
        chapter_keys = ["id:" + c.chapter_id if c.chapter_id else f"number:{c.number}" for c in manifest.chapters]
        counts = Counter(chapter_keys)
        identities = {}
        for chapter_position, chapter in enumerate(manifest.chapters):
            keys = ["id:" + i.image_id if i.image_id else "locator:" + i.url for i in chapter.images]
            image_counts = Counter(keys)
            for image_position, key in enumerate(keys):
                if counts[chapter_keys[chapter_position]] == 1 and image_counts[key] == 1:
                    identities[chapter_position, image_position] = (chapter_keys[chapter_position], key)
        return identities

    def begin(self, manifest: DownloadManifest, plugin_id: str) -> None:
        old = {}
        if self.manifest is not None and self.plugin_id == plugin_id:
            for pos, identity in self._identities(self.manifest).items():
                if pos in self.outcomes:
                    old[identity] = self.outcomes[pos]
        self.manifest, self.plugin_id = manifest, plugin_id
        self.outcomes = {}
        self.retained = set()
        self.attempted = set()
        for pos, identity in self._identities(manifest).items():
            outcome = old.get(identity)
            image = manifest.chapters[pos[0]].images[pos[1]]
            if outcome is not None and self.can_retain(outcome, image):
                self.outcomes[pos] = replace(outcome, image=image)
                self.retained.add(pos)
        identities = self._identities(manifest)
        self._current_additional_identities = {
            (
                id(manifest.chapters[chapter_position]),
                id(manifest.chapters[chapter_position].images[image_position]),
            ): identity
            for (chapter_position, image_position), identity in identities.items()
        }
        retained = {identities[pos]: pos for pos in self.retained}
        kept = []
        associations = {}
        for item in self.additional_files:
            item_identity = self._additional_identities.get(id(item))
            if item.image_index is None or item.attempt_number == self.attempt_number:
                kept.append(item)
            elif item_identity is not None and item_identity in retained:
                chapter_position, image_position = retained[item_identity]
                item = replace(
                    item,
                    chapter_number=manifest.chapters[chapter_position].number,
                    image_index=manifest.chapters[chapter_position].images[image_position].index,
                )
                kept.append(item)
            else:
                continue
            if item_identity is not None:
                associations[id(item)] = item_identity
        self.additional_files, self._additional_identities = kept, associations
        if self.on_change is not None:
            retained_additional = tuple(
                (item, self._additional_identities.get(id(item))) for item in self.additional_files
            )
            self._changed("begin", manifest, plugin_id, self.outcomes, tuple(self.retained), retained_additional)

    def record_additional(self, outcome: AdditionalFileOutcome, hook: AdditionalFileHookContext) -> None:
        identity = (
            self._current_additional_identities.get((id(hook.chapter), id(hook.image)))
            if hook.manifest is not None and hook.chapter is not None and hook.image is not None
            else None
        )
        self.record_associated(outcome, identity)

    def record_associated(self, outcome: AdditionalFileOutcome, identity: tuple[str, str] | None) -> None:
        self.additional_files.append(outcome)
        if identity is not None:
            self._additional_identities[id(outcome)] = identity
        self._changed("record_associated", outcome, identity)

    @staticmethod
    def _retryable_outcome(outcome: ImageOutcome) -> bool:
        failure = outcome.failure
        return failure is not None and retryable(failure.code, failure.http_status)

    def record(self, chapter_position: int, image_position: int, outcome: ImageOutcome) -> None:
        self.outcomes[chapter_position, image_position] = outcome
        self._changed("record", chapter_position, image_position, outcome)

    def adopt_begin(
        self,
        manifest: DownloadManifest,
        plugin_id: str,
        outcomes: dict[tuple[int, int], ImageOutcome],
        retained: tuple[tuple[int, int], ...],
        additional: tuple[tuple[AdditionalFileOutcome, tuple[str, str] | None], ...],
    ) -> None:
        """Use the worker's actual retention decision, including on plugin DTO subclasses."""
        self.manifest, self.plugin_id = manifest, plugin_id
        self.outcomes, self.retained, self.attempted = outcomes, set(retained), set()
        self.additional_files = []
        self._additional_identities = {}
        for outcome, identity in additional:
            self.record_associated(outcome, identity)

    def checkpoint(self) -> tuple:
        return (
            self.operation_id,
            self.attempt_number,
            self.plugin_id,
            self.manifest,
            self.outcomes,
            tuple(self.retained),
            tuple(self.attempted),
            tuple((item, self._additional_identities.get(id(item))) for item in self.additional_files),
        )

    def restore_checkpoint(self, checkpoint: tuple) -> None:
        (
            self.operation_id,
            self.attempt_number,
            self.plugin_id,
            self.manifest,
            self.outcomes,
            retained,
            attempted,
            additional,
        ) = checkpoint
        self.retained, self.attempted = set(retained), set(attempted)
        for outcome, identity in additional:
            self.record_associated(outcome, identity)
        # begin() reconstructs the local mapping from the newly inspected manifest.

    def result(self) -> DownloadResult | None:
        if self.manifest is None:
            return None
        return DownloadResult(
            self.source_url,
            self.manifest,
            tuple(
                ChapterResult(
                    chapter,
                    tuple(
                        self.outcomes[chapter_position, image_position]
                        for image_position in range(len(chapter.images))
                        if (chapter_position, image_position) in self.outcomes
                    ),
                )
                for chapter_position, chapter in enumerate(self.manifest.chapters)
            ),
            tuple(self.additional_files),
        )

    def images(self) -> tuple[WorkflowImageResult, ...]:
        if self.manifest is None:
            return ()
        return tuple(
            WorkflowImageResult(
                chapter_position + 1,
                image_position + 1,
                image,
                self.outcomes[chapter_position, image_position].kind.value
                if (chapter_position, image_position) in self.outcomes
                else "unprocessed",
                (chapter_position, image_position) in self.retained,
                self.outcomes.get((chapter_position, image_position)),
                (chapter_position, image_position) in self.attempted,
            )
            for chapter_position, chapter in enumerate(self.manifest.chapters)
            for image_position, image in enumerate(chapter.images)
        )

    def needs_retry(self, error: ErrorInfo | None) -> bool:
        if error is not None and retryable(error.code, error.http_status):
            return True
        return any(
            i.status == "unprocessed" or (i.outcome is not None and self._retryable_outcome(i.outcome))
            for i in self.images()
        )
