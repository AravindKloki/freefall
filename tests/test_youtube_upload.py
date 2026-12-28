import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from freefall import windows_workflow as win
from freefall import youtube_upload as upload

CHANNEL = "UC" + "A" * 22
OTHER = "UC" + "B" * 22


@pytest.fixture
def media(tmp_path):
    path = tmp_path / "verified.mp4"
    # This is an intentionally fake transport test fixture, not a video-quality test.
    path.write_bytes(b"test media snapshot" * 200)
    return path, upload._hash_media(path)[0]


def package():
    return {
        "format": "short",
        "duration_seconds": 15,
        "title": "Tamil test",
        "description": "வணக்கம்",
        "tags": ["original"],
        "chapters": [],
        "assets": [
            {
                "name": "My recording",
                "kind": "video",
                "rights": "owned",
                "evidence": "Synthetic test",
                "attribution": "",
            }
        ],
        "made_for_kids": False,
        "contains_synthetic_media": True,
    }


class MockAdapter:
    def __init__(self, channels=None, outcome=None):
        self.channels = [CHANNEL] if channels is None else channels
        self.outcome = outcome
        self.begins = 0
        self.chunks = []
        self.metadata = None

    def owned_channel_ids(self):
        return self.channels

    def begin_private(self, metadata, size):
        self.begins += 1
        self.metadata = metadata
        assert metadata["status"]["privacyStatus"] == "private"
        return "mock-session-secret"

    def put_chunk(self, session, offset, data, total):
        self.chunks.append((offset, data))
        if self.outcome == "lost":
            raise OSError("mock-session-secret")
        if self.outcome == "bad-progress":
            return {"status": 308, "next_offset": offset}
        if offset + len(data) < total:
            return {"status": 308, "next_offset": offset + len(data)}
        return {"status": 201, "video_id": "abcdefghijk", "channel_id": CHANNEL, "privacy": self.outcome or "private"}


def prepare(media, data=None):
    return upload.prepare_private_upload(media[0], data or package(), CHANNEL, "22", media[1])


def execute(media, tmp_path, adapter, data=None, approval=None):
    data = data or package()
    return upload.execute_private_upload(
        media[0], data, CHANNEL, "22", media[1], approval or prepare(media, data)["approval_sha256"], tmp_path, adapter
    )


def test_preview_and_menu(media, capsys, tmp_path):
    report = prepare(media)
    assert not report["uploaded"] and report["state"] == "local_approval_required"
    assert report["transaction"]["metadata"]["snippet"]["description"] == "வணக்கம்"
    assert report["transaction"]["metadata"]["status"]["containsSyntheticMedia"]
    path = tmp_path / "package.json"
    path.write_text(json.dumps(package()))
    with patch("builtins.input", side_effect=["10", str(media[0]), str(path), CHANNEL, "22", media[1], "q"]):
        assert win.menu(Path("unused.exe")) == 0
    assert report["approval_sha256"] in capsys.readouterr().out
    assert not list(tmp_path.glob("upload-*.json"))


@pytest.mark.parametrize("channels", [[], [OTHER], [CHANNEL, OTHER]])
def test_wrong_channel(media, tmp_path, channels):
    adapter = MockAdapter(channels)
    with pytest.raises(ValueError, match="channel differs"):
        execute(media, tmp_path, adapter)
    assert adapter.begins == 0


def test_changed_metadata_and_file(media, tmp_path):
    approval = prepare(media)["approval_sha256"]
    data = package()
    data["title"] = "Changed"
    adapter = MockAdapter()
    with pytest.raises(ValueError, match="approval"):
        execute(media, tmp_path, adapter, data, approval)
    media[0].write_bytes(b"changed")
    with pytest.raises(ValueError, match="matches"):
        prepare(media)
    assert adapter.begins == 0


def test_success_chunking_and_duplicate(media, tmp_path, monkeypatch):
    monkeypatch.setattr(upload, "CHUNK", 256)
    adapter = MockAdapter()
    result = execute(media, tmp_path, adapter)
    assert result["state"] == "private_upload_confirmed" and result["video_id"] == "abcdefghijk"
    assert adapter.begins == 1 and len(adapter.chunks) > 1
    assert hashlib.sha256(b"".join(data for _, data in adapter.chunks)).hexdigest() == media[1]
    data = package()
    data["title"] = "Changed"
    with pytest.raises(ValueError, match="already"):
        execute(media, tmp_path, adapter, data)
    assert adapter.begins == 1


@pytest.mark.parametrize("outcome", ["lost", "bad-progress", "public"])
def test_uncertain_result_does_not_retry(media, tmp_path, outcome):
    adapter = MockAdapter(outcome=outcome)
    result = execute(media, tmp_path, adapter)
    assert result["state"] == "attempted_requires_reconciliation"
    assert "secret" not in json.dumps(result)
    receipt = list(tmp_path.glob("upload-*.json"))
    assert len(receipt) == 1 and "secret" not in receipt[0].read_text()
    with pytest.raises(ValueError, match="already"):
        execute(media, tmp_path, adapter)
    assert adapter.begins == 1
