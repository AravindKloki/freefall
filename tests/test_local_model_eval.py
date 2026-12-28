import json

import httpx
import pytest

from freefall import local_model_eval as bench

MODEL = "qwen3.5:4b"


def transport(*, installed=True, wrong=False, tool=False):
    requests = []

    def handle(request):
        requests.append(request)
        assert str(request.url).startswith(bench.BASE_URL + "/api/")
        assert request.url.path in ("/api/tags", "/api/chat")
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": MODEL, "digest": "a" * 64}] if installed else []})
        payload = json.loads(request.content)
        assert payload["model"] == MODEL and payload["stream"] is False
        assert "tools" not in payload and payload["options"]["num_ctx"] == 2048
        case = next(c for c in bench.CASES if c[1] == payload["messages"][1]["content"])
        message = {"role": "assistant", "content": json.dumps({"answer": "wrong" if wrong else case[2]})}
        if tool:
            message["tool_calls"] = [{"function": {"name": "unsafe"}}]
        return httpx.Response(200, json={"model": MODEL, "done": True, "message": message})

    return httpx.MockTransport(handle), requests


def test_benchmark_accurate_and_no_actions():
    mock, requests = transport()
    result = bench.evaluate(MODEL, transport=mock)
    assert result["passed"] == result["total"] == len(bench.CASES)
    assert result["pc_actions"] is False and len(requests) == len(bench.CASES) + 1


@pytest.mark.parametrize("wrong,tool", [(True, False), (False, True)])
def test_failed_answers_are_never_executed(wrong, tool):
    mock, requests = transport(wrong=wrong, tool=tool)
    result = bench.evaluate(MODEL, transport=mock)
    assert result["passed"] == 0 and len(requests) == len(bench.CASES) + 1


def test_missing_model_does_not_pull():
    mock, requests = transport(installed=False)
    with pytest.raises(ValueError, match="no download"):
        bench.evaluate(MODEL, transport=mock)
    assert len(requests) == 1


def test_redirect_is_not_followed():
    requests = []

    def handle(req):
        requests.append(req)
        return httpx.Response(302, headers={"location": "https://example.com/"})

    with pytest.raises(httpx.HTTPStatusError):
        bench.evaluate(MODEL, transport=httpx.MockTransport(handle))
    assert len(requests) == 1


def test_bad_model_and_oversize_response():
    mock, requests = transport()
    with pytest.raises(ValueError):
        bench.evaluate("https://host/x?key=secret", transport=mock)
    assert not requests
    with pytest.raises(ValueError, match="exceeds"):
        bench.evaluate(MODEL, transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"x" * 262145)))
