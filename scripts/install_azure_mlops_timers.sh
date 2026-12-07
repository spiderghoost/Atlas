#!/usr/bin/env bash
set -euo pipefail

# Installs and enables ATLAS Two-Speed MLOps systemd timers on Azure Ubuntu VM:
#   1. atlas-realtime-3h.timer  -> Every 3 hours (live RSS + all-222 country news rotation + live markets + NLP decay)
#   2. atlas-daily-ml.timer     -> Daily at 03:00 UTC (Stage-B geopolitical/news Ridge recalibration + 2000-2026 index refresh)

APP_DIR="/home/azureuser/Atlas"
VENV_PY="${APP_DIR}/.venv/bin/python"

sudo tee /etc/systemd/system/atlas-realtime-3h.service >/dev/null <<EOF
[Unit]
Description=ATLAS 3-Hour Live News, Market & NLP Shock Sync
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=azureuser
WorkingDirectory=${APP_DIR}
EnvironmentFile=-${APP_DIR}/.env
ExecStart=${VENV_PY} manage.py run_atlas_mlops --mode realtime
Nice=10
TimeoutStartSec=300
EOF

sudo tee /etc/systemd/system/atlas-realtime-3h.timer >/dev/null <<EOF
[Unit]
Description=Run ATLAS Live News & Market Sync every 3 hours

[Timer]
OnCalendar=00/3:15:00
RandomizedDelaySec=120
Persistent=true

[Install]
WantedBy=timers.target
EOF

sudo tee /etc/systemd/system/atlas-daily-ml.service >/dev/null <<EOF
[Unit]
Description=ATLAS Daily Stage-B ML Recalibration & 2000-2026 Index Refresh
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=azureuser
WorkingDirectory=${APP_DIR}
EnvironmentFile=-${APP_DIR}/.env
ExecStart=${VENV_PY} manage.py run_atlas_mlops --mode daily
Nice=15
TimeoutStartSec=480
EOF

sudo tee /etc/systemd/system/atlas-daily-ml.timer >/dev/null <<EOF
[Unit]
Description=Run ATLAS Daily ML Recalibration at 03:00 UTC

[Timer]
OnCalendar=*-*-* 03:00:00
RandomizedDelaySec=180
Persistent=true

[Install]
WantedBy=timers.target
EOF

# 3. atlas-agent-light.timer -> Every 1 hour (ultra-light stats, prices & user-pulse watchdog)
sudo tee /etc/systemd/system/atlas-agent-light.service >/dev/null <<EOF
[Unit]
Description=ATLAS 24/7 Site Coordinator - Hourly Lightweight Watchdog
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=azureuser
WorkingDirectory=${APP_DIR}
EnvironmentFile=-${APP_DIR}/.env
ExecStart=${VENV_PY} manage.py run_site_agents --mode light --no-llm
Nice=15
CPUQuota=35%
MemoryMax=512M
TimeoutStartSec=180
EOF

sudo tee /etc/systemd/system/atlas-agent-light.timer >/dev/null <<EOF
[Unit]
Description=Run ATLAS Site Coordinator Lightweight Watchdog every hour

[Timer]
OnCalendar=hourly
RandomizedDelaySec=120
Persistent=true

[Install]
WantedBy=timers.target
EOF

# 4. atlas-agent-deep.timer -> Every 6 hours (full 3-tier internet, World Bank/RSS & 222-country sweep)
sudo tee /etc/systemd/system/atlas-agent-deep.service >/dev/null <<EOF
[Unit]
Description=ATLAS 24/7 Site Coordinator - 6-Hour Deep Internet & Country Sweep
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=azureuser
WorkingDirectory=${APP_DIR}
EnvironmentFile=-${APP_DIR}/.env
ExecStart=${VENV_PY} manage.py run_site_agents --mode deep
Nice=15
CPUQuota=40%
MemoryMax=768M
TimeoutStartSec=360
EOF

sudo tee /etc/systemd/system/atlas-agent-deep.timer >/dev/null <<EOF
[Unit]
Description=Run ATLAS Site Coordinator Deep Internet Sweep every 6 hours

[Timer]
OnCalendar=00/6:40:00
RandomizedDelaySec=180
Persistent=true

[Install]
WantedBy=timers.target
EOF

# 5. atlas-telegram-bot.service -> Lightweight 24/7 Telegram Wallet Bot listener (auto-starts once token is saved!)
sudo tee /etc/systemd/system/atlas-telegram-bot.service >/dev/null <<EOF
[Unit]
Description=ATLAS 24/7 Telegram Wallet Bot Listener
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=azureuser
WorkingDirectory=${APP_DIR}
EnvironmentFile=-${APP_DIR}/.env
ExecStart=${VENV_PY} manage.py run_telegram_bot --watch
Nice=15
MemoryMax=256M
Restart=always
RestartSec=10
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now atlas-realtime-3h.timer atlas-daily-ml.timer atlas-agent-light.timer atlas-agent-deep.timer atlas-telegram-bot.service

echo "[OK] ATLAS MLOps, 24/7 Site Coordinator timers, and Telegram Bot daemon enabled:"
systemctl list-timers --all 'atlas-*' --no-pager
