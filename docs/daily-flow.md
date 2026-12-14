# Daily science documentary

This job targets one nine-minute, 1280×720 local review video per Denver calendar day.
It has no upload step. It sends shot descriptions to Google via the unofficial
[gflow-cli](https://github.com/ffroliva/gflow-cli). Review its terms and account risks.
Use one trusted desktop checkout. Do not put the signed-in profile or .env in GitHub.

## Linux desktop setup

Use an Ubuntu desktop with an active graphical login, systemd user services, Chrome,
uv, Python 3.12, Node 22 with npm, FFmpeg with ffprobe and espeak-ng.
Start an OpenAI-compatible local chat server with JSON output enabled
(e.g. LM Studio on localhost port 1234). Load a model and leave it running.
Create a Google Flow project. In the repository root run:

```bash
bash scripts/setup-daily.sh
```

The script installs dependencies and GFlow 0.118.0, opens sign-in if needed, asks
for the project and model IDs, and enables a persistent 06:00 America/Denver
user timer. If the server is elsewhere, set AVF_LLM_URL in .env before setup.
Add PEXELS_API_KEY or PIXABAY_API_KEY for more footage. eSpeak is the baseline voice.
For neural narration install kokoro-onnx and soundfile in the project environment
after sync, then supply models/tts/kokoro-v1.0.onnx and models/tts/voices-v1.0.bin.
Running uv sync can remove those optional extras.

## Operation

```bash
.venv/bin/python -m ai_video_factory.daily --preview
.venv/bin/python -m ai_video_factory.daily --check
systemctl --user start --no-block avf-daily.service
journalctl --user -u avf-daily.service -f
systemctl --user list-timers avf-daily.timer
systemctl --user disable --now avf-daily.timer
```

Preview selects a topic without generating. Check verifies local prerequisites and
Flow sign-in. Starting the service can consume credits. Disabling the timer stops
future triggers. Stop the service separately to interrupt a run. The PC needs to be
online with the browser session available. A missed timer can catch up at login.
An expired session requires gflow auth login --browser chrome.

Find review.mp4 and complete.json in data/projects/daily/YYYY-MM-DD. Only a QC
pass with audio and 480–600 seconds of landscape video is accepted. Review facts,
asset licenses, narration and synthetic-content disclosures before sharing.
Topic selection starts with seven what-if questions and continues with unused NASA
Science RSS items. Links identify sources, not verified narration. If the feed
runs out, extend TOPICS in daily.py. Monitor disk use and archive older runs,
retaining complete.json for deduplication.

The default reserves 10 credits per 8-second Veo Lite request, up to 50 per day
(five shots across the timeline, including intro and outro). Other scenes use
existing stock and fallback providers. Edit AVF_FLOW_DAILY_CREDITS and
AVF_FLOW_CLIP_CREDITS in .env to change limits. The CLI must be able to read a
quote within the cap. No automatic purchases or paid retries. A timeout, unreadable
quote, invalid output or failed QA stops the run. Review the journal first, then
start the same service to retry. Successful shots are reused and prior reservations
still count, including ambiguous failures. Limits are local per checkout and date,
not account-wide. Don't erase the daily cache or ledger while retrying.
