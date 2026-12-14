#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
umask 077
case "$PWD:$PATH" in
    *[%\"$'\n']*) echo 'Use paths without percent signs, quotes or newlines'; exit 1 ;;
esac
uv sync --frozen
npm ci --prefix remotion --no-audit --no-fund
uv tool install 'gflow-cli==0.118.0'
if [[ ! -e .env ]]; then cp .env.example .env; fi
if ! gflow auth status; then gflow auth login --browser chrome; fi
set_config() {
    local key="$1" prompt="$2" value
    if ! grep -q "^${key}=." .env; then
        read -r -p "$prompt: " value
        [[ -n "$value" ]] || exit 1
        sed -i "/^${key}=$/d" .env
        printf '\n%s=%s\n' "$key" "$value" >> .env
    fi
}
set_config AVF_FLOW_PROJECT 'Existing Flow project ID from the project URL'
set_config AVF_LLM_MODEL 'Loaded model ID on the local chat server'
.venv/bin/python -m ai_video_factory.daily --check
.venv/bin/python -m ai_video_factory.daily --preview
units="$HOME/.config/systemd/user"
mkdir -p "$units"
cat > "$units/avf-daily.service" <<UNIT
[Unit]
Description=Render today's local AI science documentary
After=graphical-session.target
[Service]
Type=oneshot
WorkingDirectory="$PWD"
Environment="PATH=$PATH"
ExecStart="$PWD/.venv/bin/python" -m ai_video_factory.daily
UMask=0077
TimeoutStartSec=12h
UNIT
cat > "$units/avf-daily.timer" <<UNIT
[Unit]
Description=One review video each morning in Mountain Time
[Timer]
OnCalendar=*-*-* 06:00:00 America/Denver
Persistent=true
Unit=avf-daily.service
[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now avf-daily.timer
systemctl --user list-timers avf-daily.timer
