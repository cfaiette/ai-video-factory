import json
from datetime import datetime, timedelta
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from ai_video_factory import daily
from ai_video_factory.flow_clips import FlowClips, media_seconds
from ai_video_factory.longform import generate_longform_script, longform_to_edit_document
from ai_video_factory.video_pipeline import attach_scene_assets
from test_longform import make_fake_chat


def timeline():
    script = generate_longform_script(
        "Moon", "Distance", "https://science.nasa.gov/moon/facts/",
        target_minutes=9, chat_fn=make_fake_chat(), format_key="science_doc",
        verify_source_urls=False,
    )
    edit = longform_to_edit_document(script)
    assert 513 <= edit.duration_frames / edit.fps <= 567
    return edit


def movie(path, seconds):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=160x90:rate=1", "-f", "lavfi", "-i",
                    "sine=sample_rate=8000", "-t", str(seconds), "-c:v", "mpeg4",
                    "-c:a", "aac", str(path)], check=True)


def test_flow_stages_and_reuses_inserts(tmp_path, monkeypatch):
    edit = timeline()
    movie(tmp_path / "source.mp4", 8)
    calls = []
    run = subprocess.run

    def invoke(cmd, **opts):
        if cmd[0] != "gflow":
            return run(cmd, **opts)
        calls.append(cmd)
        assert cmd[cmd.index("--max-credits")+1] == "10"
        assert cmd[cmd.index("--project")+1] == "myproject"
        shutil.copyfile(tmp_path / "source.mp4", cmd[cmd.index("--out-file")+1])

    monkeypatch.setattr(subprocess, "run", invoke)
    flow = FlowClips(tmp_path / "cache", "myproject")
    for folder in ("first", "second"):
        assert flow.stage(edit, tmp_path / folder) == 5
        scenes = attach_scene_assets(edit, tmp_path / folder).scenes
        assert scenes[0].clip and scenes[-1].clip
        assert sum(bool(s.clip) for s in scenes) == 5
    assert len(calls) == 5
    with pytest.raises(RuntimeError, match="budget"):
        flow.generate("another shot")


def test_timeout_still_reserves(tmp_path, monkeypatch):
    flow = FlowClips(tmp_path, "project", 10)

    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired("gflow", 1200)

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(subprocess.TimeoutExpired):
        flow.generate("Moon")
    with pytest.raises(RuntimeError, match="budget"):
        flow.generate("Moon")


def test_one_review_per_denver_day(tmp_path, monkeypatch):
    movie(tmp_path / "fixture.mp4", 540)
    calls = []
    monkeypatch.setenv("AVF_FLOW_PROJECT", "project")

    def render(root, data, job, **params):
        assert params["longform"] and params["target_duration_minutes"] == 9
        assert params["research"].topics[0].url == job.source_url
        calls.append(job.topic)
        return SimpleNamespace(status="pass", artifacts={"master": str(tmp_path / "fixture.mp4")})

    monkeypatch.setattr(daily, "run_video_pipeline", render)
    now = datetime(2026, 12, 14, 22, tzinfo=daily.ZONE)
    assert daily.produce(tmp_path, now, preview=True)["target_minutes"] == 9
    assert not calls
    result = daily.produce(tmp_path, now)
    assert result["duration"] == 540
    assert daily.produce(tmp_path, now + timedelta(hours=1)) == result
    daily.produce(tmp_path, now + timedelta(hours=3))
    assert len(set(calls)) == len(calls) == 2


@pytest.mark.parametrize("seconds", [479, 601])
def test_rejects_wrong_duration(tmp_path, seconds):
    movie(tmp_path / "wrong.mp4", seconds)
    with pytest.raises(ValueError, match="duration"):
        media_seconds(tmp_path / "wrong.mp4", master=True)
