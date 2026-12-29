"""Explicit offline eSpeak NG narration takes; not a neural or cloned voice."""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from .narration_speech import Cue, MAX_AUDIO, SpeechError, Take, _inspect_wav
from .windows_workflow import desktop_app_env

# These are actual eSpeak rate/pitch/word-gap controls, not a claim of
# emotional understanding or a natural-sounding human performance.
PROSODY = {
    "neutral": (175, 50, 0),
    "warm": (153, 48, 2),
    "energetic": (199, 59, 0),
    "confident": (170, 48, 1),
    "calm": (144, 43, 3),
    "dramatic": (165, 42, 3),
    "excited": (210, 65, 0),
    "tense": (187, 44, 2),
    "triumphant": (190, 60, 1),
    "empathetic": (148, 47, 3),
}
LOCALE = re.compile(r"[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,3}")


async def _run(command, env, *, cwd=None, prompt=None, timeout=30):
    """Owned, bounded-duration local process. No shell or credential inheritance."""
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=cwd,
            env=env,
            stdin=asyncio.subprocess.PIPE if prompt is not None else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError as exc:
        raise SpeechError("Could not start the explicitly selected local speech provider") from exc
    try:
        async with asyncio.timeout(timeout):
            # All commands are fixed and trusted: voice inventory or bounded cue.
            output, _ = await process.communicate(prompt)
            if process.returncode or len(output) > 256 * 1024:
                raise SpeechError("Local speech provider failed; no automatic fallback")
            return output
    except TimeoutError as exc:
        raise SpeechError("Local speech provider timed out") from exc
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.wait()


def _job(job_id):
    if not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", job_id):
        raise ValueError("Use a stable local narration cue job ID")


def _base_env():
    return desktop_app_env(dict(os.environ))


def _local_wav(path):
    if path.is_symlink() or not path.is_file():
        raise SpeechError("Local synthesis returned no valid audio take")
    with path.open("rb") as f:
        raw = f.read(MAX_AUDIO + 1)
    duration, rate = _inspect_wav(raw)
    return raw, duration, rate


class ESpeakLocal:
    """Use an explicitly trusted installed eSpeak NG binary, never download it."""

    def __init__(self, executable: Path, *, data_dir: Path | None = None, library_dir: Path | None = None):
        try:
            exe = executable.resolve(strict=True)
        except OSError:
            raise SpeechError("Select an installed eSpeak NG executable") from None
        if not executable.is_absolute() or exe.name.lower() not in ("espeak-ng", "espeak-ng.exe") or not exe.is_file():
            raise ValueError("Select the absolute path to a trusted eSpeak NG executable")
        self.command = [str(exe)]
        self.env = _base_env()
        if data_dir is not None:
            data = data_dir.resolve(strict=True)
            if not data_dir.is_absolute() or not (data / "espeak-ng-data").is_dir():
                raise ValueError("Select the installed eSpeak NG data parent directory")
            self.command.append("--path=" + str(data))
        if library_dir is not None:
            # Optional explicitly trusted local Linux bundle, not inherited
            # linker paths or a manifest-controlled path. Windows installation
            # uses its normal bundled DLL search path.
            libs = library_dir.resolve(strict=True)
            if os.name != "posix" or not library_dir.is_absolute() or not libs.is_dir() or ":" in str(libs):
                raise ValueError("Select a trusted local POSIX eSpeak library directory")
            self.env["LD_LIBRARY_PATH"] = str(libs)

    async def _voices(self):
        raw = await _run([*self.command, "--voices"], self.env)
        # An exact installed locale is required; no automatic language fallback,
        # arbitrary voice paths/variants, or separately installed MBROLA voices.
        result = set()
        for line in raw.decode("utf-8", errors="replace").splitlines():
            fields = line.split()
            if (
                len(fields) >= 5
                and fields[0].isdigit()
                and LOCALE.fullmatch(fields[1])
                and not fields[4].startswith(("mb/", "mbrola/"))
            ):
                result.add(fields[1])
        if not result:
            raise SpeechError("eSpeak NG reported no installed built-in voices")
        return result

    async def readiness(self):
        try:
            voices = await self._voices()
            return {
                "ready": True,
                "provider": "espeak-ng",
                "voices": sorted(voices),
                "style_control": "rate, pitch, word gap; non-neural speech",
                "neural": False,
                "mixed_language_automatic": False,
            }
        except SpeechError as exc:
            return {"ready": False, "provider": "espeak-ng", "reason": str(exc)}

    async def synthesize(self, cue: Cue, *, job_id: str, approved: bool) -> Take:
        if approved is not True:
            raise SpeechError("Explicit local authorization required for synthesis")
        _job(job_id)
        if not isinstance(cue.language, str) or not LOCALE.fullmatch(cue.language):
            raise ValueError("Select an explicit installed language")
        cue.validate(languages={cue.language})
        if cue.seed is not None or cue.temperature is not None:
            raise ValueError("eSpeak NG does not support sampling seed or temperature")
        if not LOCALE.fullmatch(cue.profile_id) or not (
            cue.profile_id == cue.language or cue.profile_id.startswith(cue.language + "-")
        ):
            raise ValueError("Select a voice profile matching the cue language")
        if cue.profile_id not in await self._voices():
            raise SpeechError("Selected voice is not installed; no language fallback")
        rate, pitch, gap = PROSODY[cue.direction]
        with TemporaryDirectory(prefix="freefall-speech-") as tmp:
            path = Path(tmp) / "take.wav"
            await _run(
                [
                    *self.command,
                    "-b",
                    "1",
                    "-v",
                    cue.profile_id,
                    "-s",
                    str(rate),
                    "-p",
                    str(pitch),
                    "-g",
                    str(gap),
                    "-w",
                    str(path),
                    "--stdin",
                ],
                self.env,
                cwd=tmp,
                prompt=cue.text.encode("utf-8"),
                timeout=60,
            )
            raw, duration, sample_rate = _local_wav(path)
        ident = hashlib.sha256((job_id + "\n" + hashlib.sha256(raw).hexdigest()).encode()).hexdigest()
        return Take(
            raw,
            "espeak-ng",
            ident,
            cue.profile_id,
            cue.direction,
            cue.language,
            duration,
            sample_rate,
            False,
            f"non-neural rate={rate}wpm; pitch={pitch}; word-gap={gap}",
        )
