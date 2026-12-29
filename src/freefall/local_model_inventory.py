"""Read a bounded inventory from the fixed local Ollama endpoint.

No account/config reading, model requests, pulls, installs, or provider fallback.
Reported metadata is not proof of model contents, execution locality or quality.
"""

from __future__ import annotations

import hashlib
import json
import re
import time

import httpx

ENDPOINT = "http://127.0.0.1:11434/api/tags"
SCHEMA = "freefall.local-model-inventory.v1"
MAX_BYTES = 256 * 1024
MAX_MODELS = 256
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,95}(?::[A-Za-z0-9._-]{1,48})?\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
META = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}\Z")


def _object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate inventory field")
        out[key] = value
    return out


def _meta(details, key):
    value = details.get(key)
    return value if isinstance(value, str) and META.fullmatch(value) else None


def _parse(raw: bytes) -> dict:
    data = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_object)
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        raise ValueError("invalid inventory shape")
    models = data["models"]
    if len(models) > MAX_MODELS:
        raise ValueError("inventory exceeds model count limit")
    seen = set()
    rows = []
    excluded = 0
    for item in models:
        if not isinstance(item, dict):
            raise ValueError("invalid inventory row")
        name = item.get("name")
        if not isinstance(name, str) or not NAME.fullmatch(name) or ".." in name or "//" in name:
            excluded += 1
            continue
        # Case-insensitive duplicate identity is ambiguous, even if one row is excluded.
        if name.casefold() in seen:
            raise ValueError("duplicate inventory model")
        seen.add(name.casefold())
        details = item.get("details")
        # Cloud models may appear in a local server inventory. Exclude known cloud
        # markers and require ordinary GGUF, nonzero reported storage, and digest.
        # This is a conservative metadata filter, not authentication of the server.
        digest = item.get("digest")
        size = item.get("size")
        alternate = item.get("model", name)
        if (
            alternate != name
            or "cloud" in name.lower().split(":")[-1]
            or name.lower().split(":")[0].endswith("-cloud")
            or any(
                item.get(k) or (isinstance(details, dict) and details.get(k))
                for k in ("remote_host", "remote_model", "cloud", "is_cloud")
            )
            or not isinstance(details, dict)
            or details.get("format") != "gguf"
            or not isinstance(digest, str)
            or not DIGEST.fullmatch(digest)
            or type(size) is not int
            or not 1 <= size <= 16 * 1024**4
        ):
            excluded += 1
            continue
        rows.append(
            {
                "member": "ollama:" + name,
                "model": name,
                "reported_digest": digest,
                "reported_size_bytes": size,
                "reported_parameter_size": _meta(details, "parameter_size"),
                "reported_quantization": _meta(details, "quantization_level"),
            }
        )
    rows.sort(key=lambda r: r["model"].casefold())
    return {
        "schema": SCHEMA,
        "status": "available",
        "endpoint": ENDPOINT,
        "models": rows,
        "excluded_count": excluded,
        "response_sha256": hashlib.sha256(raw).hexdigest(),
        "model_contents_verified": False,
        "offline_inference_verified": False,
        "model_requested": False,
        "download_requested": False,
        "execution_authorized": False,
    }


def inspect(*, transport: httpx.BaseTransport | None = None) -> dict:
    """One bounded GET, never follows redirects or environment proxies."""
    deadline = time.monotonic() + 6
    with httpx.Client(
        transport=transport,
        trust_env=False,
        follow_redirects=False,
        timeout=httpx.Timeout(4, connect=2),
    ) as client:
        with client.stream(
            "GET", ENDPOINT, headers={"Accept": "application/json", "Accept-Encoding": "identity"}
        ) as response:
            response.raise_for_status()
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise ValueError("compressed inventory refused")
            length = response.headers.get("content-length")
            if length is not None and (not length.isdecimal() or int(length) > MAX_BYTES):
                raise ValueError("inventory exceeds declared byte limit")
            raw = bytearray()
            for chunk in response.iter_bytes():
                if time.monotonic() > deadline:
                    raise ValueError("inventory deadline exceeded")
                if len(raw) + len(chunk) > MAX_BYTES:
                    raise ValueError("inventory exceeds byte limit")
                raw.extend(chunk)
            if time.monotonic() > deadline:
                raise ValueError("inventory deadline exceeded")
    return _parse(bytes(raw))


def unavailable() -> dict:
    """No external error body, path or arbitrary server content returned."""
    return {
        "schema": SCHEMA,
        "status": "unavailable",
        "endpoint": ENDPOINT,
        "models": [],
        "excluded_count": 0,
        "response_sha256": None,
        "model_contents_verified": False,
        "offline_inference_verified": False,
        "model_requested": False,
        "download_requested": False,
        "execution_authorized": False,
    }


def main() -> int:
    try:
        result = inspect()
    except (httpx.HTTPError, ValueError, TypeError, RecursionError, UnicodeError, OSError):
        print(json.dumps(unavailable(), ensure_ascii=True))
        return 2
    print(json.dumps(result, ensure_ascii=True))
    return 0
