import hashlib
import json

import httpx
import pytest

from freefall import local_model_inventory as inv
from freefall.cli import build_parser


def row(name="qwen3:4b", **updates):
    r = {
        "name": name,
        "model": name,
        "digest": "a" * 64,
        "size": 2500000000,
        "details": {"format": "gguf", "parameter_size": "4.0B", "quantization_level": "Q4_K_M"},
    }
    r.update(updates)
    return r


def serve(data):
    requests = []
    raw = json.dumps(data).encode() if not isinstance(data, bytes) else data

    def handler(request):
        requests.append(request)
        assert request.method == "GET" and str(request.url) == inv.ENDPOINT
        assert not request.content and "authorization" not in request.headers
        return httpx.Response(200, content=raw)

    return httpx.MockTransport(handler), requests, raw


def test_inventory_sorted_fixed_get_and_no_action():
    fixture, requests, raw = serve(
        {
            "models": [
                row("zeta:2b"),
                row(),
                row("gemma:cloud"),
                row("alias:latest", remote_host="https://example.invalid"),
                row("missing", size=0),
            ]
        }
    )
    result = inv.inspect(transport=fixture)
    assert [m["model"] for m in result["models"]] == ["qwen3:4b", "zeta:2b"]
    assert result["models"][0]["member"] == "ollama:qwen3:4b"
    assert result["excluded_count"] == 3 and len(requests) == 1
    assert result["response_sha256"] == hashlib.sha256(raw).hexdigest()
    assert all(
        result[k] is False
        for k in (
            "model_contents_verified",
            "offline_inference_verified",
            "model_requested",
            "download_requested",
            "execution_authorized",
        )
    )


@pytest.mark.parametrize(
    "bad",
    [
        row("bad?secret"),
        row("bad//name"),
        row("bad..name"),
        row("a", model="b"),
        row("a", size=True),
        row("a", digest="wrong"),
        row("a", details={"format": "other"}),
        row("a", details={"format": "gguf", "remote_model": "remote"}),
        row("a", is_cloud=True),
        row("a-cloud:latest"),
    ],
)
def test_ineligible_rows_not_exposed(bad):
    fixture, _, _ = serve({"models": [bad]})
    r = inv.inspect(transport=fixture)
    assert r["models"] == [] and r["excluded_count"] == 1
    assert "secret" not in json.dumps(r)


@pytest.mark.parametrize(
    "data",
    [
        b'{"models":[],"models":[]}',
        b'{"models":null}',
        b"\xff",
        b"x" * (inv.MAX_BYTES + 1),
        {"models": [row(), row("QWEN3:4B")]},
        {"models": [None]},
        {"models": [row()] * (inv.MAX_MODELS + 1)},
    ],
)
def test_malformed_ambiguous_or_oversize_refused(data):
    fixture, _, _ = serve(data)
    with pytest.raises((ValueError, UnicodeError)):
        inv.inspect(transport=fixture)


def test_redirect_never_followed():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(302, headers={"location": "https://example.invalid"})

    with pytest.raises(httpx.HTTPStatusError):
        inv.inspect(transport=httpx.MockTransport(handler))
    assert seen == [inv.ENDPOINT]


def test_cli_unavailable_is_structured_not_external_error(monkeypatch, capsys):
    def unavailable():
        raise ValueError("private server details")

    monkeypatch.setattr(inv, "inspect", unavailable)
    args = build_parser().parse_args(["local-model-inventory"])
    assert args.func(args) == 2
    receipt = json.loads(capsys.readouterr().out)
    assert receipt == inv.unavailable() and receipt["models"] == []


def test_cli_does_not_accept_remote_or_model_options():
    for arg in ("--config", "--endpoint", "--model"):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["local-model-inventory", arg, "example.invalid"])


def test_compressed_response_refused():
    response = httpx.Response(
        200, headers={"Content-Encoding": "gzip"}, content=__import__("gzip").compress(b'{"models":[]}')
    )
    with pytest.raises(ValueError, match="compressed"):
        inv.inspect(transport=httpx.MockTransport(lambda _: response))
