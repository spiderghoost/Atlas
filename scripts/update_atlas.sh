#!/usr/bin/env bash
# Fast 5-second live updater on the Azure VM (preserves SQLite database & .env secrets!)
set -euo pipefail

APP_DIR="/home/azureuser/Atlas"
cd "$APP_DIR"

echo "[ATLAS Update] Pulling latest main from GitHub..."
git pull --ff-only origin main

source .venv/bin/activate
pip install -q -r requirements-hf.txt
python manage.py migrate --noinput
python manage.py collectstatic --noinput

echo "[ATLAS Update] Restarting Gunicorn..."
sudo systemctl restart atlas-web.service
sudo systemctl is-active --quiet atlas-web.service && echo "[OK] ATLAS is live and running!"
