"""Private upload transaction logic, with an injected, separately authorized API adapter.

No OAuth, network transport, credentials or live upload entry point in this module.
The local caller must use a reviewed adapter and bind the operator's approval to the
exact channel, metadata, media digest and category. Ambiguous outcomes stop rather
than silently start a second upload.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Protocol

from .channel_review import review_package
from .youtube_workflow import MAX_BYTES

CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}\Z")
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
CHUNK = 4 * 1024 * 1024


class UploadAdapter(Protocol):
    """Future adapter: authenticated channels.list, videos.insert, resumable PUT."""

    def owned_channel_ids(self) -> list[str]: ...
    def begin_private(self, metadata: dict, size: int) -> str: ...
    def put_chunk(self, session: str, offset: int, data: bytes, total: int) -> dict: ...


def _canonical(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _local_media(path: Path) -> Path:
    if not path.is_absolute() or str(path).startswith(("\\", "//")):
        raise ValueError("Select an absolute local media file")
    if path.is_symlink():
        raise ValueError("Media file cannot be a symbolic link")
    path = path.resolve(strict=True)
    if str(path).startswith(("\\", "//")) or not path.is_file() or path.suffix.lower() != ".mp4":
        raise ValueError("Select a local verified MP4")
    if not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError("MP4 exceeds the local size limit")
    return path


def _hash_media(path: Path, target: Path | None = None) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as src:
        dst = target.open("xb") if target else None
        try:
            while chunk := src.read(CHUNK):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ValueError("MP4 exceeds the local size limit")
                digest.update(chunk)
                if dst:
                    dst.write(chunk)
        finally:
            if dst:
                dst.close()
    if total == 0:
        raise ValueError("MP4 is empty")
    return digest.hexdigest(), total


def prepare_private_upload(
    path: Path, package: dict, channel_id: str, category_id: str, verified_media_sha256: str
) -> dict:
    """Create a deterministic review receipt; no API calls or file writes."""
    if not isinstance(channel_id, str) or not CHANNEL.fullmatch(channel_id):
        raise ValueError("Provide the selected channel ID")
    if not isinstance(category_id, str) or not re.fullmatch(r"[1-9][0-9]{0,2}", category_id):
        raise ValueError("Provide a category ID to confirm with YouTube")
    if not isinstance(verified_media_sha256, str) or not DIGEST.fullmatch(verified_media_sha256):
        raise ValueError("Require the SHA-256 from local media verification")
    reviewed = review_package(package)
    metadata = reviewed["metadata"]
    metadata["snippet"]["categoryId"] = category_id
    media_hash, size = _hash_media(_local_media(path))
    if media_hash != verified_media_sha256:
        raise ValueError("Media no longer matches the verification receipt")
    transaction = {
        "channel_id": channel_id,
        "media_sha256": media_hash,
        "media_bytes": size,
        "metadata": metadata,
        # Bind all rights evidence and editorial decisions to approval.
        "package_sha256": hashlib.sha256(_canonical(package)).hexdigest(),
    }
    return {
        "state": "local_approval_required",
        "approval_sha256": hashlib.sha256(_canonical(transaction)).hexdigest(),
        "transaction": transaction,
        "warnings": reviewed["warnings"],
        "uploaded": False,
    }


def _record(path: Path, payload: dict, *, first=False) -> None:
    # Exclusive reservation prevents concurrent duplicate attempts for this media/channel.
    if first:
        with path.open("xb") as stream:
            stream.write(_canonical(payload))
            stream.flush()
            os.fsync(stream.fileno())
        return
    target = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".upload-", delete=False) as stream:
            target = Path(stream.name)
            stream.write(_canonical(payload))
            stream.flush()
            os.fsync(stream.fileno())
        target.replace(path)
    finally:
        if target:
            target.unlink(missing_ok=True)


def execute_private_upload(
    path: Path,
    package: dict,
    channel_id: str,
    category_id: str,
    verified_media_sha256: str,
    approved_sha256: str,
    journal_dir: Path,
    adapter: UploadAdapter,
) -> dict:
    """Adapter-level upload transaction, tested offline only.

    A future operator-controlled adapter must acquire OAuth separately and enforce
    fixed official endpoints. An attempted transaction blocks duplicates even when an
    error occurs or the app exits before it can record the final response.
    """
    preview = prepare_private_upload(path, package, channel_id, category_id, verified_media_sha256)
    if approved_sha256 != preview["approval_sha256"]:
        raise ValueError("Current transaction does not match local approval")
    transaction = preview["transaction"]
    journal_dir = journal_dir.resolve(strict=True)
    if not journal_dir.is_dir():
        raise ValueError("Journal directory must exist")
    # A metadata edit must not silently create another upload of the same bytes to the same channel.
    identity = hashlib.sha256((channel_id + verified_media_sha256).encode("ascii")).hexdigest()
    journal = journal_dir / f"upload-{identity}.json"
    if journal.exists() or journal.is_symlink():
        raise ValueError("An upload has already been attempted; reconcile it before retrying")
    with TemporaryDirectory(prefix="freefall-upload-") as tmp:
        snapshot = Path(tmp) / "approved.mp4"
        digest, size = _hash_media(_local_media(path), snapshot)
        if (digest, size) != (transaction["media_sha256"], transaction["media_bytes"]):
            raise ValueError("Media changed after review")
        # Require one unambiguous selected account, not just membership in a list.
        if adapter.owned_channel_ids() != [channel_id]:
            raise ValueError("Authorized YouTube channel differs from the approved channel")
        state = {
            "approval_sha256": approved_sha256,
            "channel_id": channel_id,
            "media_sha256": digest,
            "state": "attempted_requires_reconciliation",
        }
        try:
            _record(journal, state, first=True)
        except FileExistsError:
            raise ValueError("An upload is already reserved") from None
        try:
            session = adapter.begin_private(transaction["metadata"], size)
            if not isinstance(session, str) or not 0 < len(session) <= 4096:
                raise ValueError("Invalid resumable session")
            offset = 0
            attempts = 0
            with snapshot.open("rb") as stream:
                while offset < size:
                    attempts += 1
                    if attempts > 2 * ((size + CHUNK - 1) // CHUNK) + 2:
                        raise ValueError("Upload progress exceeded bounded attempts")
                    stream.seek(offset)
                    data = stream.read(CHUNK)
                    reply = adapter.put_chunk(session, offset, data, size)
                    if not isinstance(reply, dict):
                        raise ValueError("Invalid upload response")
                    if reply.get("status") == 308:
                        # Adapter converts the acknowledged Range header to next byte.
                        next_offset = reply.get("next_offset")
                        if (
                            type(next_offset) is not int
                            or not offset < next_offset <= offset + len(data)
                            or next_offset >= size
                        ):
                            raise ValueError("Invalid resumable upload progress")
                        offset = next_offset
                        continue
                    if reply.get("status") not in (200, 201) or offset + len(data) != size:
                        raise ValueError("Upload did not confirm completion")
                    video_id = reply.get("video_id")
                    if (
                        not isinstance(video_id, str)
                        or not VIDEO.fullmatch(video_id)
                        or reply.get("channel_id") != channel_id
                        or reply.get("privacy") != "private"
                    ):
                        raise ValueError("Upload response identity or privacy could not be verified")
                    result = {**state, "state": "private_upload_confirmed", "video_id": video_id}
                    _record(journal, result)
                    return result
            raise ValueError("No completed upload response")
        except Exception:
            # Nothing is retried automatically, and adapter error strings may contain secrets.
            return state
