"""Local, expiring, single-use approvals. Never call issue from remote requests."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import time
import sys
from pathlib import Path

from . import private_dir

TTL_SECONDS = 900
MAX_RECEIPT = 2048
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
JOB_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
RESERVED = re.compile(r"(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])\Z", re.I)


class ApprovalError(ValueError):
    """A local approval is missing, unsafe, expired or already consumed."""


def _paths(workspace: Path, directory: Path, job: str) -> tuple[Path, Path, str]:
    root = workspace.resolve(strict=True)
    store = directory.absolute()
    if (
        not JOB_ID.fullmatch(job)
        or RESERVED.fullmatch(job)
        or store.resolve(strict=True) != store
        or not store.is_dir()
        or getattr(store.lstat(), "st_file_attributes", 0) & 1024
        or store == root
        or store.is_relative_to(root)
        or root.is_relative_to(store)
    ):
        raise ApprovalError("Approval store must be a separate trusted local directory")
    # Fail closed on Windows ACL inspection, just as with POSIX owner/mode.
    if os.name == "posix":
        info = store.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise ApprovalError("Approval directory must be private to the local operator")
    elif sys.platform == "win32":
        try:
            private_dir.require_private_windows_acl(store)
        except OSError as exc:
            raise ApprovalError("Approval directory must have a private Windows ACL") from exc
    binding = hashlib.sha256(os.path.normcase(str(root)).encode("utf-8")).hexdigest()
    return store / (job + ".json"), store / (job + ".used"), binding


def _check_hashes(manifest: str, source: str) -> None:
    if not all(isinstance(v, str) and DIGEST.fullmatch(v) for v in (manifest, source)):
        raise ApprovalError("Both reviewed SHA-256 digests are required")


def issue(workspace: Path, directory: Path, job: str, manifest: str, source: str) -> None:
    """Issue only after a local operator independently verifies the content."""
    _check_hashes(manifest, source)
    receipt, used, binding = _paths(workspace, directory, job)
    if used.exists() or used.is_symlink():
        raise ApprovalError("This job approval has already been consumed")
    data = {
        "version": 1,
        "job": job,
        "workspace": binding,
        "manifest": manifest,
        "source": source,
        "issued_at": int(time.time()),
    }
    try:
        with receipt.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(data, separators=(",", ":")))
    except FileExistsError as exc:
        raise ApprovalError("An approval already exists; use a new job identifier") from exc


def consume(workspace: Path, directory: Path, job: str, manifest: str, source: str) -> None:
    """Consume after verifying the exact private snapshot, before rendering."""
    _check_hashes(manifest, source)
    receipt, used, binding = _paths(workspace, directory, job)
    try:
        info = receipt.lstat()
        if (not stat.S_ISREG(info.st_mode) or receipt.resolve(strict=True) != receipt
                or getattr(info, "st_file_attributes", 0) & 1024):
            raise ApprovalError("Invalid approval receipt")
        if sys.platform == "win32":
            private_dir.require_private_windows_acl(receipt)
        with receipt.open("rb") as stream:
            raw = stream.read(MAX_RECEIPT + 1)
        if len(raw) > MAX_RECEIPT:
            raise ApprovalError("Invalid approval receipt")
        data = json.loads(raw)
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ApprovalError("No valid local approval receipt") from exc
    if not isinstance(data, dict) or set(data) != {"version", "job", "workspace", "manifest", "source", "issued_at"}:
        raise ApprovalError("Invalid approval receipt")
    issued_at = data["issued_at"]
    now = int(time.time())
    if (
        type(data["version"]) is not int
        or data["version"] != 1
        or data["job"] != job
        or data["workspace"] != binding
        or data["manifest"] != manifest
        or data["source"] != source
        or type(issued_at) is not int
        or not 0 <= now - issued_at < TTL_SECONDS
    ):
        raise ApprovalError("Approval expired or content changed")
    # Atomic exclusive marker: competing workers cannot both start a render.
    # Failure/crash after this point deliberately requires a new job review.
    try:
        with used.open("x", encoding="utf-8") as stream:
            stream.write("consumed\n")
    except FileExistsError as exc:
        raise ApprovalError("Local approval already consumed") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--approval-dir", required=True, type=Path)
    parser.add_argument("--job", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--confirm", required=True, choices=["APPROVE"])
    args = parser.parse_args(argv)
    try:
        issue(args.workspace, args.approval_dir, args.job, args.manifest_sha256, args.source_sha256)
    except (ApprovalError, OSError):
        print("Local approval not created; check the private directory, job and reviewed hashes.")
        return 2
    print("Local approval created; expires after 15 minutes and permits one render attempt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
