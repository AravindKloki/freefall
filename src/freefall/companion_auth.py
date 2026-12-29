"""Opt-in local receiver authentication, not a network transport or phone app.

Only the peer's pinned public key is stored. A fresh signed request is
consumed in a persistent bounded ledger before any worker dispatch.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import stat
import sys
import time
from contextlib import closing
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import private_dir

DOMAIN = b"freefall-companion-request-v1\x00"
TTL = 120
MAX_ENVELOPE = 24 * 1024
MAX_REQUESTS = 10_000
HEX32 = re.compile(r"[0-9a-f]{64}\Z")
HEX64 = re.compile(r"[0-9a-f]{128}\Z")


class AuthError(ValueError):
    """No authenticated dispatch is permitted."""


def _hex(value, pattern=HEX32):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise AuthError("Invalid pairing or signed envelope")
    return bytes.fromhex(value)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _safe_path(path, is_dir):
    path = Path(path).absolute()
    info = path.lstat()
    if (path.resolve(strict=True) != path or getattr(info, "st_file_attributes", 0) & 1024
            or not (stat.S_ISDIR(info.st_mode) if is_dir else stat.S_ISREG(info.st_mode))):
        raise AuthError("Pairing store must use direct local files")
    if os.name == "posix":
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise AuthError("Pairing store and files must be owner-private")
    elif sys.platform == "win32":
        # Fail closed: unlike the legacy brain startup helper, no warning-only
        # fallback for a failed or non-private ACL check.
        private_dir.require_private_windows_acl(path)
    else:
        raise AuthError("Private access check unavailable")
    return path


def _separate(a, b):
    if a == b or a.is_relative_to(b) or b.is_relative_to(a):
        raise AuthError("Keep pairing, approvals and job workspace separate")


def _directory(workspace, directory, approval_dir=None):
    root = Path(workspace).resolve(strict=True)
    if not root.is_dir():
        raise AuthError("Local job workspace is required")
    store = _safe_path(directory, True)
    _separate(root, store)
    if approval_dir is not None:
        approvals = _safe_path(approval_dir, True)
        _separate(root, approvals)
        _separate(store, approvals)
    digest = _sha(os.path.normcase(str(root)).encode("utf-8"))
    return store, digest


def _exclusive(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _pairs(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise AuthError("Duplicate signed-envelope field")
        result[k] = v
    return result


def _json(raw):
    value = json.loads(raw, object_pairs_hook=_pairs)
    if not isinstance(value, dict):
        raise AuthError("Invalid signed envelope")
    return value


def _connection(path):
    return sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=5)


def pair(workspace, directory, public_key, fingerprint):
    """Privileged local enrollment; fingerprint must be compared out of band."""
    key = _hex(public_key)
    if not hmac.compare_digest(_sha(key), _hex(fingerprint).hex()):
        raise AuthError("Public-key fingerprint does not match")
    Ed25519PublicKey.from_public_bytes(key)
    store, binding = _directory(workspace, directory)
    if any(store.iterdir()):
        raise AuthError("Use a fresh empty private pairing directory")
    audience = secrets.token_hex(32)
    config = {"version": 1, "workspace": binding, "audience": audience, "public_key": public_key}
    db = store / "requests.sqlite"
    _exclusive(db, b"")
    with closing(_connection(db)) as connection, connection:
        connection.execute("CREATE TABLE pairing (audience TEXT PRIMARY KEY NOT NULL)")
        connection.execute("INSERT INTO pairing VALUES (?)", (audience,))
        connection.execute("CREATE TABLE requests (nonce TEXT PRIMARY KEY NOT NULL, "
                           "request_id TEXT UNIQUE NOT NULL)")
    _exclusive(store / "pairing.json", json.dumps(config, separators=(",", ":")).encode())
    _safe_path(db, False)
    _safe_path(store / "pairing.json", False)
    return {"version": 1, "audience": audience, "peer_public_key_sha256": fingerprint,
            "signature": "Ed25519", "max_age_seconds": TTL}


def _load(workspace, directory, approval_dir):
    store, binding = _directory(workspace, directory, approval_dir)
    config_path = _safe_path(store / "pairing.json", False)
    with config_path.open("rb") as stream:
        raw = stream.read(2049)
    if len(raw) > 2048:
        raise AuthError("Invalid pairing configuration")
    config = _json(raw)
    if (set(config) != {"version", "workspace", "audience", "public_key"}
            or type(config["version"]) is not int or config["version"] != 1
            or config["workspace"] != binding):
        raise AuthError("Pairing is not bound to this workspace")
    _hex(config["audience"])
    _hex(config["public_key"])
    db = _safe_path(store / "requests.sqlite", False)
    if db.stat().st_size > 8 * 1024 * 1024:
        raise AuthError("Pairing replay ledger exceeds local budget")
    return config, db


def signing_message(audience, issued_at, nonce, raw):
    """Fixed-width domain separation; raw inner request bytes signed as-is."""
    if type(issued_at) is not int or not 0 <= issued_at < 2**63:
        raise AuthError("Invalid signed request timestamp")
    return DOMAIN + _hex(audience) + issued_at.to_bytes(8, "big") + _hex(nonce) + raw


def _consume(db, audience, nonce, request_id, issued_at):
    try:
        with closing(_connection(db)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            if not 0 <= int(time.time()) - issued_at < TTL:
                raise AuthError("Signed request expired before dispatch")
            if connection.execute("SELECT audience FROM pairing").fetchall() != [(audience,)]:
                raise AuthError("Replay ledger does not match the enrolled peer")
            if connection.execute("SELECT count(*) FROM requests").fetchone()[0] >= MAX_REQUESTS:
                raise AuthError("Replay ledger full; stop and re-enroll locally")
            connection.execute("INSERT INTO requests VALUES (?, ?)", (nonce, request_id.casefold()))
            connection.commit()
    except sqlite3.IntegrityError as exc:
        raise AuthError("Duplicate signed request") from exc
    except sqlite3.Error as exc:
        raise AuthError("Replay ledger unavailable") from exc


def read_authenticated(stream, workspace, directory, approval_dir, parse_request):
    """Verify signature, freshness, inner protocol and one-time use before dispatch."""
    try:
        config, db = _load(workspace, directory, approval_dir)
        raw = stream.read(MAX_ENVELOPE + 1)
        if len(raw) > MAX_ENVELOPE:
            raise AuthError("Signed envelope exceeds input limit")
        envelope = _json(raw)
        if set(envelope) != {"auth_version", "audience", "issued_at", "nonce", "request_b64", "signature"}:
            raise AuthError("Invalid signed envelope")
        if (type(envelope["auth_version"]) is not int or envelope["auth_version"] != 1
                or envelope["audience"] != config["audience"] or type(envelope["issued_at"]) is not int
                or not 0 <= int(time.time()) - envelope["issued_at"] < TTL):
            raise AuthError("Signed request expired or mismatched pairing")
        body = envelope["request_b64"]
        if not isinstance(body, str):
            raise AuthError("Invalid signed envelope")
        inner = base64.b64decode(body, validate=True)
        if base64.b64encode(inner).decode("ascii") != body:
            raise AuthError("Invalid signed envelope")
        signature = _hex(envelope["signature"], HEX64)
        message = signing_message(config["audience"], envelope["issued_at"], envelope["nonce"], inner)
        Ed25519PublicKey.from_public_bytes(_hex(config["public_key"])).verify(signature, message)
        request = parse_request(io.BytesIO(inner))
        _consume(db, config["audience"], envelope["nonce"], request["request_id"], envelope["issued_at"])
        return request
    except AuthError:
        raise
    except (InvalidSignature, OSError, ValueError, TypeError, RecursionError, sqlite3.Error) as exc:
        raise AuthError("Signed request not accepted") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--auth-dir", required=True, type=Path)
    parser.add_argument("--peer-public-key-hex", required=True)
    parser.add_argument("--fingerprint-sha256", required=True)
    parser.add_argument("--confirm", required=True, choices=["PAIR"])
    args = parser.parse_args(argv)
    try:
        result = pair(args.workspace, args.auth_dir, args.peer_public_key_hex, args.fingerprint_sha256)
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(2, "Local pairing not created; check private directory and independently verified public key.\n")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
