"""Prepare the exact Freefall Rasa Tamil preview bundle from public releases.

No downloads, no network, no raw pickle fallback and no training. Run in a
trusted separate local Python environment with torch 2.10 and safetensors 0.8.
The three original public archives must be provided explicitly.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tarfile
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from freefall.rasa_speech import MODEL_FILES

ARCHIVES = {
    "rasa": (1786598723, "b96508c525a09847d557ad6c4395b0cca5a27e5660098b04cb9c578e40190c06"),
    "indic": (1520799925, "9c443f2304df959db3e8ae308a6380cefb24084901551a9e77188a992cf578e5"),
    "source": MODEL_FILES["source-v2.tar.gz"],
}
TAMIL = {
    "config.json": (9889, "ab88945f58820ddea91ba4c8fdaf80480828560661c59838e62f02acf5b9bc2b"),
    "languages.pth": (431, "89270e48bc24ea594244d290df148bea8980b00f05e54e0c6bb497358a70d621"),
    "speakers.pth": (431, "025abdfd4c309f5574990f84ff793c1f4e6322eb6c6d712717895f4cc0cf97d7"),
    "emotions.pth": (495, "418047a67a6040846f91e535d245d8c901ed5e2e209563b331fa52651403ed72"),
    "best_model.pth": (651273273, "e2a8258630acfd0fb482af5f5f8b9137a4f2ea8c91a31f760e900382f78f4f78"),
}
VOCODER = {
    "config.json": MODEL_FILES["hifigan-config.json"],
    "best_model.pth": (1016384316, "47ef386138737ae5fcfb4208495eadfdd78448531d22c09c8867b5d25b258d13"),
}


def verify(path, pin):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != pin[0]:
        raise ValueError(f"Invalid exact pinned file: {path.name}")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != pin[1]:
            raise ValueError(f"Checksum mismatch: {path.name}")


def extract_tamil(archive, dest):
    dest.mkdir()
    seen = set()
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            prefix = "checkpoints/ta/"
            if not member.name.startswith(prefix) or member.name == prefix:
                continue
            name = member.name[len(prefix) :]
            if name not in TAMIL or name in seen or not member.isfile() or member.size != TAMIL[name][0]:
                raise ValueError("Unexpected Tamil checkpoint member")
            source = tar.extractfile(member)
            if source is None:
                raise ValueError("Unreadable Tamil checkpoint")
            with source, (dest / name).open("xb") as output:
                shutil.copyfileobj(source, output, 1024 * 1024)
            verify(dest / name, TAMIL[name])
            seen.add(name)
    if seen != set(TAMIL):
        raise ValueError("Incomplete Tamil checkpoint archive")


def extract_vocoder(archive, dest):
    dest.mkdir()
    with zipfile.ZipFile(archive) as z:
        for name, spec in VOCODER.items():
            info = z.getinfo(f"ta/hifigan/{name}")
            if info.file_size != spec[0] or info.is_dir():
                raise ValueError("Unexpected vocoder checkpoint member")
            with z.open(info) as source, (dest / name).open("xb") as output:
                shutil.copyfileobj(source, output, 1024 * 1024)
            verify(dest / name, spec)


def convert(tamil, vocoder, output):
    import torch
    from safetensors.torch import save_file

    torch.set_num_threads(4)

    def safe_load(path):
        if torch.serialization.get_unsafe_globals_in_checkpoint(path):
            raise ValueError("Unsafe checkpoint globals; no fallback")
        return torch.load(path, map_location="cpu", weights_only=True)

    def save_state(state, target, count):
        if len(state) != count or any(
            not isinstance(v, torch.Tensor) or not torch.isfinite(v).all() for v in state.values()
        ):
            raise ValueError("Unexpected checkpoint state")
        save_file({k: v.detach().contiguous() for k, v in state.items()}, str(target))

    fast = safe_load(tamil / "best_model.pth")
    save_state(fast["model"], output / "fastpitch.safetensors", 183)
    del fast
    for name in ("speakers", "languages", "emotions"):
        mapping = safe_load(tamil / f"{name}.pth")
        if not isinstance(mapping, dict) or any(
            not isinstance(k, str) or type(v) is not int for k, v in mapping.items()
        ):
            raise ValueError("Unexpected label mapping")
        (output / f"{name}.json").write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    hifi = safe_load(vocoder / "best_model.pth")
    save_state(
        {k.removeprefix("model_g."): v for k, v in hifi["model"].items() if k.startswith("model_g.")},
        output / "hifigan-generator.safetensors",
        234,
    )
    for source, name in (
        (tamil / "config.json", "fastpitch-config.json"),
        (vocoder / "config.json", "hifigan-config.json"),
    ):
        shutil.copyfile(source, output / name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("rasa", "indic", "source", "output"):
        p.add_argument(f"--{name}", type=Path, required=True)
    args = p.parse_args()
    for name in ARCHIVES:
        verify(getattr(args, name), ARCHIVES[name])
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Select a fresh output directory")
    output.mkdir(mode=0o700)
    try:
        with TemporaryDirectory(prefix="rasa-prepare-") as tmp:
            root = Path(tmp)
            extract_tamil(args.rasa, root / "tamil")
            extract_vocoder(args.indic, root / "vocoder")
            convert(root / "tamil", root / "vocoder", output)
            shutil.copyfile(args.source, output / "source-v2.tar.gz")
            for name, spec in MODEL_FILES.items():
                verify(output / name, spec)
        print(json.dumps({"prepared": True, "files": len(MODEL_FILES), "training_performed": False}))
    except BaseException:
        shutil.rmtree(output)
        raise


if __name__ == "__main__":
    main()
