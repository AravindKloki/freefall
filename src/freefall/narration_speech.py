"""Explicit opt-in narration synthesis, with no implicit provider switching.

Voice-agent-style separation: the editor chooses a cue and a reviewed voice
profile; the provider returns a bounded audio take. The mixer owns timing.
VoiceLabs REST is an eligible paid-plan API. The explicit local providers
use the same take contract without network generation or automatic substitution.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import math
import os
import re
import shutil
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from .narration_mix import DIRECTIONS

BASE = "https://app.voicelabs.now/v1"
MAX_AUDIO = 12 * 1024 * 1024
MAX_JSON = 256 * 1024
LANGUAGES = frozenset("zh en ja ko de fr ru pt es it he ar da el fi hi ms nl no pl sv sw tr".split())
SAFE_ERRORS = frozenset(
    (
        "unauthorized",
        "insufficient_scope",
        "pro_plan_required",
        "quota_exhausted",
        "rate_limit_exceeded",
        "not_found",
        "invalid_request",
        "idempotency_key_reused",
        "upstream_error",
    )
)


class SpeechError(RuntimeError):
    pass


@dataclass(frozen=True)
class Cue:
    text: str
    direction: str
    language: str
    profile_id: str
    seed: int | None = None
    temperature: float | None = None

    def validate(self, *, languages=LANGUAGES):
        if (
            not isinstance(self.text, str)
            or not 1 <= len(self.text.strip()) <= 1200
            or any(ord(c) < 32 and c not in "\n\t\r" for c in self.text)
        ):
            raise ValueError("Provide a bounded spoken cue")
        if (
            not isinstance(self.direction, str)
            or self.direction not in DIRECTIONS
            or not isinstance(self.language, str)
            or self.language not in languages
        ):
            raise ValueError("Unsupported cue language or direction for this adapter")
        if not isinstance(self.profile_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", self.profile_id):
            raise ValueError("Use an explicit built-in provider profile ID")
        if self.seed is not None and (type(self.seed) is not int or not 0 <= self.seed <= 2**53 - 1):
            raise ValueError("Invalid narration seed")
        if self.temperature is not None and (
            type(self.temperature) not in (int, float)
            or not math.isfinite(self.temperature)
            or not 0.05 <= self.temperature <= 2
        ):
            raise ValueError("Invalid narration temperature")


@dataclass(frozen=True)
class Take:
    wav: bytes
    provider: str
    generation_id: str
    profile_id: str
    direction: str
    language: str
    duration: float
    sample_rate: int
    sandbox: bool
    style_control: str = "explicit-profile-selection; direction is review metadata"


class SpeechProvider(Protocol):
    async def synthesize(self, cue: Cue, *, job_id: str, approved: bool) -> Take: ...


def _inspect_wav(raw: bytes):
    if not 0 < len(raw) <= MAX_AUDIO:
        raise SpeechError("Speech response exceeds audio budget")
    try:
        with wave.open(io.BytesIO(raw), "rb") as w:
            rate, channels, n = w.getframerate(), w.getnchannels(), w.getnframes()
            if (
                not 8000 <= rate <= 96000
                or channels not in (1, 2)
                or w.getsampwidth() != 2
                or w.getcomptype() != "NONE"
                or not 0 < n <= rate * 60
                or len(w.readframes(n)) != n * channels * 2
            ):
                raise SpeechError("Unexpected or overlong generated PCM WAV")
    except (wave.Error, EOFError) as exc:
        raise SpeechError("Provider did not return a complete PCM WAV") from exc
    return round(n / rate, 6), rate


def _signed_audio(url: str, gen: str) -> str:
    # The short-lived signed URL is untrusted service data. Never follow a
    # foreign host, redirect, credentials-bearing URI, or arbitrary path.
    try:
        u = urlsplit(url)
        if (
            u.scheme != "https"
            or u.hostname != "app.voicelabs.now"
            or u.port not in (None, 443)
            or u.username is not None
            or u.password is not None
            or u.path != f"/v1/audio/{gen}"
            or not u.query
            or u.fragment
        ):
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise SpeechError("Untrusted generated-audio location") from exc
    return url


def _client():
    # Respect the normal HTTPS proxy without loading an unrelated SOCKS
    # ALL_PROXY transport (optional dependency on many Windows installs).
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    if proxy and urlsplit(proxy).scheme in ("http", "https"):
        return httpx.AsyncClient(proxy=proxy, trust_env=True)
    return httpx.AsyncClient(trust_env=False)


class VoiceLabsREST:
    def __init__(
        self,
        api_key: str | None,
        *,
        client: httpx.AsyncClient | None = None,
        allow_sandbox: bool = False,
        poll_interval: float = 2,
        timeout: float = 120,
    ):
        self._key = api_key
        self._client = client
        self.allow_sandbox = allow_sandbox
        self.poll_interval = min(5, max(0.1, poll_interval))
        self.timeout = min(180, max(1, timeout))

    async def _request(self, cli, method, path, *, payload=None, idempotency=None, binary=False):
        headers = {}
        url = path if binary else BASE + path
        if not binary:
            headers["x-api-key"] = self._key
        if idempotency is not None:
            headers["Idempotency-Key"] = idempotency
        try:
            async with cli.stream(method, url, json=payload, headers=headers, follow_redirects=False, timeout=20) as r:
                cap = MAX_AUDIO if binary else MAX_JSON
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    if len(buf) + len(chunk) > cap:
                        raise SpeechError("Speech provider response exceeded byte budget")
                    buf.extend(chunk)
                if not 200 <= r.status_code < 300:
                    try:
                        obj = json.loads(buf)
                        code = obj.get("code") if isinstance(obj, dict) else None
                    except (ValueError, TypeError):
                        code = None
                    raise SpeechError(
                        f"VoiceLabs HTTP {r.status_code}: {code if code in SAFE_ERRORS else 'request failed'}"
                    )
                sandbox = r.headers.get("x-voicelabs-sandbox", "").lower() == "true"
                if binary:
                    return bytes(buf), sandbox
                obj = json.loads(buf)
                if not isinstance(obj, dict):
                    raise SpeechError("Unexpected speech provider JSON")
                return obj, sandbox or obj.get("sandbox") is True
        except (httpx.HTTPError, ValueError):
            # No credentials, URLs or remote response text in exceptions.
            raise SpeechError("VoiceLabs request failed or timed out; do not resubmit automatically") from None

    async def readiness(self):
        """Read-only profile readiness, with no account creation or generation."""
        if not self._key:
            return {"ready": False, "reason": "VOICELABS_API_KEY missing; REST requires an eligible plan"}
        try:
            async with _client() as owned:
                cli = self._client or owned
                data, sandbox = await self._request(cli, "GET", "/voices")
                profiles = data.get("data")
                if not isinstance(profiles, list):
                    raise SpeechError("Unexpected voice inventory")
                presets = [
                    dict(
                        id=p["id"],
                        language=p.get("language"),
                        engine=p.get("default_engine"),
                        has_personality=p.get("has_personality") is True,
                    )
                    for p in profiles
                    if isinstance(p, dict) and p.get("voice_type") == "preset" and isinstance(p.get("id"), str)
                ]
                return {
                    "ready": bool(presets) and (not sandbox or self.allow_sandbox),
                    "sandbox": sandbox,
                    "presets": presets,
                    "style_control": "profile-level only",
                }
        except SpeechError as exc:
            return {"ready": False, "reason": str(exc)}

    async def synthesize(self, cue: Cue, *, job_id: str, approved: bool) -> Take:
        cue.validate()
        if approved is not True:
            raise SpeechError("Explicit local authorization required for remote synthesis")
        if not self._key:
            raise SpeechError("VOICELABS_API_KEY missing; REST requires an eligible plan")
        if not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", job_id):
            raise ValueError("Use a stable local narration cue job ID")
        gen = None
        completed = False
        async with _client() as owned:
            cli = self._client or owned
            try:
                async with asyncio.timeout(self.timeout):
                    voice_list, sandbox = await self._request(cli, "GET", "/voices")
                    if sandbox and not self.allow_sandbox:
                        raise SpeechError("Canned sandbox is not a real narration provider")
                    profiles = voice_list.get("data")
                    if not isinstance(profiles, list):
                        raise SpeechError("Unexpected voice inventory")
                    selected = next(
                        (x for x in profiles if isinstance(x, dict) and x.get("id") == cue.profile_id), None
                    )
                    if not selected or selected.get("voice_type") != "preset":
                        raise SpeechError("Selected built-in voice is not available; no silent fallback")
                    if selected.get("language") != cue.language:
                        raise SpeechError("Selected profile language does not match the cue")
                    if cue.temperature is not None and selected.get("default_engine") not in (
                        "chatterbox",
                        "chatterbox_turbo",
                    ):
                        raise SpeechError("Selected voice engine does not support temperature")
                    body = {"text": cue.text, "voice_id": cue.profile_id, "language": cue.language}
                    if cue.seed is not None:
                        body["seed"] = cue.seed
                    if cue.temperature is not None:
                        body["temperature"] = cue.temperature
                    idem = hashlib.sha256(
                        (job_id + "\n" + json.dumps(body, sort_keys=True, ensure_ascii=False)).encode()
                    ).hexdigest()
                    started, flag = await self._request(cli, "POST", "/speech", payload=body, idempotency=idem)
                    sandbox |= flag
                    gen = started.get("id")
                    if not isinstance(gen, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", gen):
                        raise SpeechError("Provider did not return a valid generation ID")
                    if sandbox and not self.allow_sandbox:
                        raise SpeechError("Canned sandbox cannot be used as a real voice")
                    while True:
                        status, flag = await self._request(cli, "GET", "/generations/" + gen)
                        sandbox |= flag
                        if status.get("id") != gen:
                            raise SpeechError("Speech generation identity changed")
                        state = status.get("status")
                        if state == "failed":
                            raise SpeechError("Speech generation failed; do not silently retry")
                        if state == "completed" and status.get("has_audio") is True:
                            completed = True
                            url = _signed_audio(status.get("audio_url"), gen)
                            raw, flag = await self._request(cli, "GET", url, binary=True)
                            sandbox |= flag
                            if sandbox and not self.allow_sandbox:
                                raise SpeechError("Canned sandbox cannot be used as real narration")
                            duration, rate = _inspect_wav(raw)
                            return Take(
                                raw,
                                "voicelabs-rest",
                                gen,
                                cue.profile_id,
                                cue.direction,
                                cue.language,
                                duration,
                                rate,
                                sandbox,
                            )
                        if state != "generating":
                            raise SpeechError("Unexpected speech generation status")
                        await asyncio.sleep(self.poll_interval)
            except (asyncio.CancelledError, TimeoutError):
                if gen and not completed:
                    try:
                        await self._request(cli, "POST", "/generations/" + gen + "/cancel")
                    except SpeechError:
                        pass
                raise


def _mix_ready(ffmpeg: Path, source: Path, target: Path) -> dict:
    """Normalize reviewed PCM speech without trimming or altering the original."""
    from . import youtube_workflow as yt

    ffmpeg = yt._tool(ffmpeg, "ffmpeg")
    with wave.open(str(source), "rb") as w:
        n, rate = w.getnframes(), w.getframerate()
    yt._run(
        ffmpeg,
        [
            "-nostdin",
            "-v",
            "error",
            "-n",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "wav",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-vn",
            "-sn",
            "-dn",
            "-map_metadata",
            "-1",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s16le",
            str(target),
        ],
        timeout=30,
    )
    raw = target.read_bytes()
    duration, sample_rate = _inspect_wav(raw)
    with wave.open(io.BytesIO(raw), "rb") as w:
        actual = w.getnframes()
        if w.getnchannels() != 1 or sample_rate != 48000 or abs(actual * rate - n * 48000) > rate * 2:
            raise SpeechError("Mixer-normalized take failed source-duration verification")
    return {
        "file": target.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "duration": duration,
        "sample_rate": sample_rate,
        "samples": actual,
    }


def write_take(take: Take, output: Path, *, allow_sandbox: bool = False, ffmpeg: Path | None = None):
    if take.sandbox and not allow_sandbox:
        raise SpeechError("Refusing to write canned sandbox audio as a narration take")
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new local voice take directory")
    _inspect_wav(take.wav)
    output.mkdir()
    try:
        p = output / "take.wav"
        p.write_bytes(take.wav)
        record = {
            k: getattr(take, k)
            for k in (
                "provider",
                "generation_id",
                "profile_id",
                "direction",
                "language",
                "duration",
                "sample_rate",
                "sandbox",
                "style_control",
            )
        }
        record["sha256"] = hashlib.sha256(take.wav).hexdigest()
        record["requires_listening_review"] = True
        if ffmpeg is not None:
            if take.sandbox:
                raise SpeechError("Canned sandbox waveform is not a mixer-ready voice")
            record["mix_ready"] = _mix_ready(ffmpeg, p, output / "take-48k.wav")
        (output / "take.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        return record
    except BaseException:
        shutil.rmtree(output)
        raise


def main():
    import argparse

    p = argparse.ArgumentParser(description="Explicit local or VoiceLabs REST narration generation")
    p.add_argument(
        "--provider",
        choices=[
            "voicelabs-rest",
            "espeak-ng",
            "indic-parler",
            "mithi-flash",
            "mithi-edge",
            "rasa-tamil",
            "chatterbox-nano",
        ],
        default="voicelabs-rest",
    )
    p.add_argument("--espeak-path", type=Path)
    p.add_argument("--espeak-data-dir", type=Path)
    p.add_argument("--espeak-library-dir", type=Path)
    p.add_argument("--rasa-model-dir", type=Path)
    p.add_argument("--rasa-emotion", choices=["angry", "disgust", "fear", "happy", "sad", "surprise"])
    p.add_argument("--mithi-model-dir", type=Path)
    p.add_argument("--nano-model-dir", type=Path)
    p.add_argument("--indic-model-dir", type=Path)
    p.add_argument("--indic-tokenizer-dir", type=Path)
    p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    p.add_argument("--doctor", action="store_true")
    p.add_argument("--text-file", type=Path)
    p.add_argument("--profile-id")
    p.add_argument("--language", default="en")
    p.add_argument("--direction", default="neutral")
    p.add_argument("--job-id")
    p.add_argument("--output", type=Path)
    p.add_argument("--mix-ffmpeg", type=Path, help="Trusted local FFmpeg for a separate mono 48k PCM16 take")
    p.add_argument("--confirm", choices=["GENERATE"])
    args = p.parse_args()
    if args.provider == "chatterbox-nano" and args.mix_ffmpeg:
        p.error("Nano preview emits only its native watermarked WAV; mix conversion not validated")
    if args.provider != "chatterbox-nano" and args.nano_model_dir:
        p.error("Nano model path requires --provider chatterbox-nano")
    if args.provider != "rasa-tamil" and (args.rasa_model_dir or args.rasa_emotion):
        p.error("Rasa options require --provider rasa-tamil")
    if args.provider not in ("mithi-flash", "mithi-edge") and args.mithi_model_dir:
        p.error("Mithi model path requires --provider mithi-flash or mithi-edge")
    if args.provider != "indic-parler" and (args.indic_model_dir or args.indic_tokenizer_dir):
        p.error("Neural model paths require --provider indic-parler")
    if args.provider != "espeak-ng" and (args.espeak_path or args.espeak_data_dir or args.espeak_library_dir):
        p.error("eSpeak paths require --provider espeak-ng")
    if args.provider == "indic-parler":
        from .indic_speech import IndicParlerLocal

        if args.indic_model_dir is None or args.indic_tokenizer_dir is None:
            p.error("Select the authorized local neural model and description tokenizer")
        provider = IndicParlerLocal(args.indic_model_dir, args.indic_tokenizer_dir, device=args.device)
    elif args.provider == "rasa-tamil":
        from .rasa_speech import RasaTamilLocal

        if args.rasa_model_dir is None:
            p.error("Select a prepared exact local Rasa model directory")
        provider = RasaTamilLocal(args.rasa_model_dir, device=args.device, emotion=args.rasa_emotion)
    elif args.provider == "chatterbox-nano":
        from .nano_speech import NanoLocal

        if args.nano_model_dir is None:
            p.error("Select the prepared exact local Chatterbox Nano bundle")
        provider = NanoLocal(args.nano_model_dir, device=args.device)
    elif args.provider in ("mithi-flash", "mithi-edge"):
        from .mithi_speech import MithiLocal

        if args.mithi_model_dir is None:
            p.error("Select an authorized exact local Mithi model directory")
        provider = MithiLocal(args.mithi_model_dir, device=args.device, provider=args.provider)
    elif args.provider == "espeak-ng":
        from .local_speech import ESpeakLocal

        if args.espeak_path is None:
            p.error("Select an explicitly trusted --espeak-path")
        provider = ESpeakLocal(args.espeak_path, data_dir=args.espeak_data_dir, library_dir=args.espeak_library_dir)
    else:
        provider = VoiceLabsREST(os.environ.get("VOICELABS_API_KEY"))
    if args.doctor:
        print(json.dumps(asyncio.run(provider.readiness())))
        return
    if not all((args.text_file, args.profile_id, args.job_id, args.output)) or args.confirm != "GENERATE":
        p.error("Provide cue, profile, job, output and explicit --confirm GENERATE")
    if args.output.exists() or args.output.is_symlink():
        p.error("Choose a fresh output directory before synthesis")
    if args.text_file.stat().st_size > 10000:
        p.error("Cue file exceeds byte budget")
    cue = Cue(args.text_file.read_text(encoding="utf-8"), args.direction, args.language, args.profile_id)
    take = asyncio.run(provider.synthesize(cue, job_id=args.job_id, approved=True))
    print(json.dumps(write_take(take, args.output, ffmpeg=args.mix_ffmpeg)))


if __name__ == "__main__":
    main()
