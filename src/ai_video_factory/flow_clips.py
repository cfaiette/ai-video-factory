"""Budgeted GFlow inserts for the daily documentary timeline."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

from .edit_schema import EditDocument, scene_asset_slots


def media_seconds(path: Path, *, master=False) -> float:
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,width,height,duration:format=duration", "-of", "json", str(path)
    ], timeout=30)
    info = json.loads(raw)
    streams = {s["codec_type"]: s for s in info["streams"]}
    video = streams.get("video", {})
    if video.get("width", 0) <= video.get("height", 0):
        raise ValueError("Missing landscape video")
    bounds = (480, 600) if master else (7, 9)
    if master and "audio" not in streams:
        raise ValueError("Missing narration track")
    duration = float(info["format"]["duration"])
    for value in (duration, float(video["duration"])):
        if not bounds[0] <= value <= bounds[1]:
            raise ValueError(f"Invalid video duration {value}, expected {bounds}")
    return duration


@dataclass(frozen=True)
class FlowClips:
    cache: Path
    project: str
    budget: int = 50
    per_clip: int = 10

    def __post_init__(self):
        if not self.project.strip() or not 1 <= self.per_clip <= self.budget:
            raise ValueError("Set AVF_FLOW_PROJECT and a positive credit budget covering a clip")

    def generate(self, prompt: str) -> Path:
        self.cache.mkdir(parents=True, exist_ok=True)
        key = hashlib.sha256(prompt.encode()).hexdigest()
        target = self.cache / f"{key}.mp4"
        if target.exists():
            media_seconds(target)
            return target
        # Reserve the entire quote ceiling before submitting, even on timeout.
        ledger = self.cache / "reservations"
        spent = sum(int(v) for v in ledger.read_text().splitlines()) if ledger.exists() else 0
        if spent + self.per_clip > self.budget:
            raise RuntimeError("Daily Flow budget exhausted. Check reservations before retrying.")
        with ledger.open("a") as log:
            print(self.per_clip, file=log, flush=True)
            os.fsync(log.fileno())
        with tempfile.TemporaryDirectory(dir=self.cache) as tmp:
            video = Path(tmp).resolve() / "shot.mp4"
            subprocess.run([
                "gflow", "video", "t2v", prompt, "--project", self.project,
                "--model", "veo-lite", "--aspect", "16:9", "--duration", "8",
                "--count", "1", "--max-credits", str(self.per_clip),
                "--out-file", str(video), "--out-dir", str(video.parent),
            ], check=True, timeout=1200, stdout=subprocess.DEVNULL)
            media_seconds(video)
            video.replace(target)
        return target

    def stage(self, edit: EditDocument, assets: Path) -> int:
        slots = scene_asset_slots(edit.scenes)
        count = min(len(edit.scenes), self.budget // self.per_clip)
        for n in range(count):
            i = round(n * (len(edit.scenes) - 1) / max(1, count - 1))
            scene = edit.scenes[i]
            slot = f"scene-{slots[scene.id]:02d}" if scene.kind == "normal" else f"card-{scene.kind}"
            directory = assets / slot
            directory.mkdir(parents=True, exist_ok=True)
            prompt = (f"Cinematic science documentary. {edit.title}. Shot {i+1}: {scene.title}. "
                      f"{scene.visual or scene.narration or scene.title}. Slow continuous motion, "
                      "realistic scale, natural lighting, no text, no logos or narration.")
            shutil.copyfile(self.generate(prompt), directory / f"{slot}-clip.mp4")
        return count
