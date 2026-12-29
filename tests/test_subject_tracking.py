"""Native seeded tracker, review proposal and actual guided-crop render."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from freefall import editorial_timeline as ed
from freefall import subject_tracking as tracking
from freefall import youtube_workflow as yt


def _write_clip(path, frames, ffmpeg, np, *, break_at=None, cut=False):
    w,h = 640,360
    # A textured original moving target against a fixed, nonuniform background.
    # No real person, reference footage or music used.
    rng = np.random.default_rng(73)
    tile = rng.integers(20, 100, size=(h,w,3), dtype=np.uint8)
    texture = np.zeros((48,72,3), np.uint8)
    texture[:,:,:] = (32, 215, 30)
    texture[::7,::5,:] = (220,245,230)
    raw = path.with_suffix(".rgb")
    with raw.open("wb") as out:
        for i in range(frames):
            frame = tile.copy()
            if break_at is not None and i >= break_at and cut:
                frame[:,:,:] = (220, 30, 200)
            if break_at is None or i < break_at:
                x,y = 28+7*i,146
                frame[y:y+48,x:x+72] = texture
            out.write(frame.tobytes())
    subprocess.run([str(ffmpeg),"-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","640x360","-r","30",
                    "-i",str(raw),"-c:v","libx264","-pix_fmt","yuv420p","-threads","2",str(path)], check=True, timeout=30)
    raw.unlink()


def _project(root, *, break_at=None, cut=False):
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    if not hasattr(cv2,"TrackerCSRT_create"):
        pytest.skip("Optional contrib tracker")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg required")
    ffmpeg, ffprobe = Path(ffmpeg), Path(ffprobe)
    source = root / "subject.mp4"
    _write_clip(source, 65, ffmpeg, np, break_at=break_at, cut=cut)
    asset = dict(file=source.name, sha256=yt.sha256(source), rights="owned", rights_note="Original synthetic test")
    shot = dict(asset=asset, start_frame=5, frames=45, transition_frames=0,
                framing="center-crop", grade="neutral", purpose="Follow subject")
    data = dict(version=1, format="vertical", shots=[shot.copy(),shot.copy()], narration=None)
    p = root / "timeline.json"
    p.write_text(json.dumps(data))
    return p,data,ffmpeg,ffprobe


def test_real_tracking_proposal_and_render(tmp_path):
    np=pytest.importorskip("numpy")
    p,data,ffmpeg,ffprobe = _project(tmp_path)
    manifest_sha=yt.sha256(p)
    proposal = tracking.propose(p,0,[63,146,72,48],ffmpeg,ffprobe)
    assert proposal["status"] == "candidate", proposal
    assert proposal["tracked_frames"] == 45
    assert not proposal["auto_applied"]
    assert proposal["manifest_sha256"] == manifest_sha == yt.sha256(p)
    assert proposal["asset_sha256"] == yt.sha256(tmp_path/"subject.mp4")
    keys = proposal["crop_keyframes"]
    assert 2 <= len(keys) <= 12 and keys[0]["frame"] == 0 and keys[-1]["frame"] == 44
    assert keys[-1]["x"] > keys[0]["x"]+500
    # Explicitly apply reviewed proposal in a separate edit plan; normal renderer
    # still binds exact asset/manifest hashes and requires no new tracker dependency.
    data["shots"][0].update(framing="guided-crop",crop_keyframes=keys)
    reviewed=tmp_path/"reviewed.json"
    reviewed.write_text(json.dumps(data))
    result=ed.render(reviewed,tmp_path/"out",ffmpeg,ffprobe)
    assert result["frames"]==90
    film=tmp_path/"out"/"film.mp4"
    for i in (0,22,44):
        b=subprocess.check_output([str(ffmpeg),"-v","error","-i",str(film),"-vf",f"select=eq(n\\,{i}),scale=180:320","-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],timeout=30)
        rgb=np.frombuffer(b,np.uint8).reshape(320,180,3).astype(int)
        good = (rgb[:,:,1] > 110) & (rgb[:,:,1] > rgb[:,:,0]+45) & (rgb[:,:,1] > rgb[:,:,2]+45)
        ys,xs=np.where(good)
        assert len(xs) > 600, (i,len(xs))
        assert abs(xs.mean()-90)<35,(i,xs.mean())


@pytest.mark.parametrize("cut",[False,True])
def test_subject_disappears_or_hard_cut(tmp_path,cut):
    p,data,ffmpeg,ffprobe = _project(tmp_path,break_at=25,cut=cut)
    proposal=tracking.propose(p,0,[63,146,72,48],ffmpeg,ffprobe)
    assert proposal["status"] == "manual-review-required", proposal
    assert proposal["crop_keyframes"] is None
    assert proposal["tracked_frames"] < 45


def test_invalid_seed_and_scope(tmp_path):
    p,data,ffmpeg,ffprobe = _project(tmp_path)
    with pytest.raises(ValueError,match="inside"):
        tracking.propose(p,0,[620,0,72,48],ffmpeg,ffprobe)
    with pytest.raises(ValueError,match="existing shot"):
        tracking.propose(p,99,[63,146,72,48],ffmpeg,ffprobe)
    data["shots"][0]["asset"]["sha256"]="0"*64
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError,match="changed"):
        tracking.propose(p,0,[63,146,72,48],ffmpeg,ffprobe)


def test_fit_refuses_subject_too_wide_and_jitter():
    wide=[(0,50,300,80) for _ in range(20)]
    assert tracking._fit(wide,640,360,198,352)[0] is None
    jitter=[(10+(i%2)*400,100,40,40) for i in range(40)]
    assert tracking._fit(jitter,640,360,198,352)[0] is None


def test_menu_cancel(monkeypatch,capsys):
    from freefall.windows_workflow import subject_tracking_menu
    answers=iter(["timeline.json","0","2 3 60 30","ffmpeg","ffprobe","NO"])
    monkeypatch.setattr("builtins.input",lambda _:next(answers))
    def refuse(*args,**kwargs):
        raise AssertionError("Should not track without explicit TRACK")
    monkeypatch.setattr(tracking,"propose",refuse)
    subject_tracking_menu()
    assert "Cancelled" in capsys.readouterr().out
