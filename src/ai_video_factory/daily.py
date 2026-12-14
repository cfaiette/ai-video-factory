"""Generate a single local science documentary per Mountain Time date."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
from zoneinfo import ZoneInfo

from .flow_clips import FlowClips, media_seconds
from .research import GoogleNewsProvider, ResearchResult, TrendingTopic
from .scheduler import scheduler_lock
from .video_pipeline import VideoJob, run_video_pipeline, _load_repo_dotenv, _find_local_browser

ROOT = Path(__file__).resolve().parents[2]
ZONE = ZoneInfo("America/Denver")
TOPICS = (
    ("What if the Moon moved twice as close to Earth?", "moon/facts"),
    ("What if sunlight vanished for one day?", "sun/facts"),
    ("Could Earth have rings like Saturn?", "saturn/facts"),
    ("What if Mars had an ocean again?", "mars/facts"),
    ("What if Jupiter replaced our Moon?", "jupiter/facts"),
    ("Could life survive under Europa's ice?", "jupiter/moons/europa"),
    ("What if Earth rotated as slowly as Venus?", "venus/facts"),
)


def choose_topic(root):
    used = {json.loads(p.read_text())["url"] for p in root.glob("*/complete.json")}
    for title, slug in TOPICS:
        url = f"https://science.nasa.gov/{slug}/"
        if url not in used:
            return {"title": title, "url": url}
    for row in GoogleNewsProvider(feed_url="https://science.nasa.gov/feed/").fetch(50):
        if row["url"].startswith("https://science.nasa.gov/") and row["url"] not in used:
            return {"title": row["title"], "url": row["url"]}
    raise RuntimeError("No unused NASA topic. Add a new question to TOPICS.")


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def produce(root, now, *, preview=False):
    folder = root / now.astimezone(ZONE).date().isoformat()
    with scheduler_lock(root):
        done = folder / "complete.json"
        if done.exists():
            return json.loads(done.read_text())
        plan = folder / "topic.json"
        topic = json.loads(plan.read_text()) if plan.exists() else choose_topic(root)
        if preview:
            return dict(topic, target_minutes=9, directory=str(folder))
        folder.mkdir(exist_ok=True)
        write_json(plan, topic)
        flow = FlowClips(folder / "flow", os.environ["AVF_FLOW_PROJECT"],
                         int(os.getenv("AVF_FLOW_DAILY_CREDITS", "50")),
                         int(os.getenv("AVF_FLOW_CLIP_CREDITS", "10")))
        description = (topic["title"] + " Distinguish measured facts from hypothetical assumptions. "
                       "Explain the physics, uncertainties and observable consequences.")
        source = TrendingTopic(topic["title"], description, "NASA Science", topic["url"], now)
        job = VideoJob(topic["title"], description, topic["url"], folder, duration_seconds=540)
        result = run_video_pipeline(
            ROOT, ROOT / "data", job, longform=True, target_duration_minutes=9,
            format_key="science_doc", flow=flow,
            research=ResearchResult([source], now, "NASA Science topic selection"),
            llm_url=os.getenv("AVF_LLM_URL", "http://localhost:1234/v1/chat/completions"),
        )
        if result.status != "pass":
            raise RuntimeError(result.error or "Pipeline QC failed")
        master = Path(result.artifacts["master"])
        seconds = media_seconds(master, master=True)
        ready = folder / "review.mp4"
        temporary = folder / ".review.tmp"
        shutil.copyfile(master, temporary)
        temporary.replace(ready)
        write_json(done, dict(topic, duration=seconds, video=str(ready), artifacts=result.artifacts))
        return json.loads(done.read_text())


def check():
    for name in ("node", "npm", "ffmpeg", "ffprobe", "gflow", "espeak-ng"):
        if not shutil.which(name):
            raise RuntimeError(f"Missing {name}")
    _find_local_browser()
    if not (ROOT / "remotion/node_modules").is_dir():
        raise RuntimeError("Run npm ci in remotion")
    if not os.getenv("AVF_FLOW_PROJECT") or not os.getenv("AVF_LLM_MODEL"):
        raise RuntimeError("Set AVF_FLOW_PROJECT and AVF_LLM_MODEL in .env")
    subprocess.run(["gflow", "auth", "status"], check=True, timeout=90)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    _load_repo_dotenv()
    if not args.preview:
        check()
    if not args.check:
        print(json.dumps(produce(ROOT / "data/projects/daily", datetime.now(ZONE),
                                 preview=args.preview), indent=2))


if __name__ == "__main__":
    main()
