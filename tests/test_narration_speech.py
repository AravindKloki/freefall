import asyncio
import io
import wave

import httpx
import pytest

from freefall.narration_speech import Cue, SpeechError, VoiceLabsREST, write_take

VOICE = "2d5ffde1-1d07-48c7-892e-a1a1062e1b73"
GEN = "abc123"


def wav():
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"\x00\x12" * 24000)
    return b.getvalue()


def test_real_route_contract(tmp_path):
    calls = []
    cue = Cue("What a finish!", "triumphant", "en", VOICE)

    async def run():
        def reply(req):
            calls.append(req)
            if req.url.path == "/v1/voices":
                return httpx.Response(200, json={"data":[{"id": VOICE, "voice_type":"preset",
                    "default_engine":"kokoro", "language":"en", "has_personality":False}]})
            if req.url.path == "/v1/speech":
                assert req.headers["idempotency-key"]
                assert req.headers["x-api-key"] == "test-key"
                assert b"instructions" not in req.content
                assert b"What a finish!" in req.content
                return httpx.Response(200, json={"id":GEN,"status":"generating","voice":VOICE})
            if req.url.path == "/v1/generations/" + GEN:
                return httpx.Response(200, json={"id":GEN,"status":"completed","has_audio":True,
                    "audio_url":f"https://app.voicelabs.now/v1/audio/{GEN}?sig=sample"})
            assert req.url.path == "/v1/audio/" + GEN
            assert "x-api-key" not in req.headers
            return httpx.Response(200, content=wav())
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            backend = VoiceLabsREST("test-key", client=client)
            assert (await backend.readiness())["ready"]
            take = await backend.synthesize(cue, job_id="test", approved=True)
            assert take.duration == 1 and not take.sandbox and take.direction == "triumphant"
            record = write_take(take, tmp_path / "out")
            assert record["requires_listening_review"] and not record["sandbox"]
    asyncio.run(run())
    assert sum(x.method == "POST" for x in calls) == 1


@pytest.mark.parametrize("kind", ["no_approval","missing_key","unsupported_language","temperature","foreign_url",
                                 "free_plan", "sandbox", "cloned"])
def test_fail_closed(kind):
    calls = []
    def reply(req):
        calls.append(req)
        if req.url.path == "/v1/voices":
            if kind == "free_plan":
                return httpx.Response(403, json={"code":"pro_plan_required","detail":"private content"})
            return httpx.Response(200, json={"data":[{"id":VOICE, "voice_type":"cloned" if kind=="cloned" else "preset",
               "default_engine":"kokoro", "language":"en"}]}, headers={"X-VoiceLabs-Sandbox":"true"} if kind=="sandbox" else {})
        if req.url.path == "/v1/speech":
            return httpx.Response(200,json={"id":GEN,"status":"generating","voice":VOICE})
        if req.url.path == "/v1/generations/"+GEN:
            return httpx.Response(200,json={"id":GEN,"status":"completed","has_audio":True,
                "audio_url":"https://evil.example/private?sig=bad"})
        raise AssertionError("Unexpected request to external URL")
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            provider=VoiceLabsREST(None if kind=="missing_key" else "secret", client=client)
            cue=Cue("Test", "excited", "ta" if kind=="unsupported_language" else "en", VOICE,
                    temperature=.7 if kind=="temperature" else None)
            with pytest.raises((SpeechError,ValueError)) as err:
                await provider.synthesize(cue, job_id="test", approved=kind!="no_approval")
            assert "secret" not in str(err.value) and "private content" not in str(err.value)
    asyncio.run(run())
    if kind in {"no_approval","missing_key","unsupported_language"}:
        assert not calls
    if kind != "foreign_url":
        assert not any(c.method=="POST" for c in calls)
