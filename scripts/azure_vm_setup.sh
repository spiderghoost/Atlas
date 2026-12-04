#!/usr/bin/env bash
# ==============================================================================
# ATLAS One-Command Production Installer for Microsoft Azure Ubuntu 24.04 VM
# ==============================================================================
# Installs:
#   - 4 GB Swap (OOM-proof on B2als_v2 4 GB RAM)
#   - Python 3 venv + Gunicorn + WhiteNoise + ATLAS dependencies
#   - Caddy reverse proxy (automatic free Let's Encrypt HTTPS for Name.com domain)
#   - Official Linux x64 llama-server + Qwen2.5-1.5B-Instruct GGUF (systemd service)
#   - 24/7 Django Web (atlas-web.service) + Telegram Bot (atlas-telegram.service)
#   - 6-hour live RSS/FX sync cron job
#
# Usage on Azure VM:
#   bash azure_vm_setup.sh [optional-domain-e.g.-atlasecon.app]
# ==============================================================================
set -euo pipefail

DOMAIN="${1:-}"
REPO_URL="https://github.com/spiderghoost/Atlas.git"
APP_DIR="/home/azureuser/Atlas"
PUBLIC_IP="$(curl -s https://api.ipify.org || hostname -I | awk '{print $1}')"

echo "=== [1/7] System packages & 4 GB swap ==="
if [ ! -f /swapfile ]; then
  sudo fallocate -l 4G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

sudo apt-get update -y
sudo apt-get install -y --no-install-recommends \
  git curl ca-certificates tar libgomp1 python3 python3-venv python3-pip \
  debian-keyring debian-archive-keyring apt-transport-https

echo "=== [2/7] Installing Caddy (Auto-HTTPS Reverse Proxy) ==="
if ! command -v caddy >/dev/null 2>&1; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y caddy
fi

echo "=== [3/7] Installing official Linux x64 llama-server (b12864) ==="
if [ ! -x /opt/llama/llama-server ]; then
  sudo mkdir -p /opt/llama
  curl -sSL "https://github.com/ggml-org/llama.cpp/releases/download/b12864/llama-b12864-bin-ubuntu-x64.tar.gz" -o /tmp/llama.tar.gz
  mkdir -p /tmp/llama_extract
  tar -xzf /tmp/llama.tar.gz -C /tmp/llama_extract
  find /tmp/llama_extract -maxdepth 4 \( -name "llama-server" -o -name "*.so*" \) -exec sudo cp -a {} /opt/llama/ \;
  sudo chmod +x /opt/llama/llama-server
  rm -rf /tmp/llama.tar.gz /tmp/llama_extract
fi

echo "=== [4/7] Cloning / updating spiderghoost/Atlas ==="
if [ -d "$APP_DIR/.git" ]; then
  cd "$APP_DIR"
  git fetch origin main
  git reset --hard origin/main
else
  git clone "$REPO_URL" "$APP_DIR"
  cd "$APP_DIR"
fi

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip -q
pip install -r requirements-hf.txt -q

mkdir -p data/raw data/processed models/gguf logs staticfiles

echo "=== [5/7] Writing .env & initializing Django DB + Static files ==="
if [ ! -f "$APP_DIR/.env" ]; then
  SECRET_VAL="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  cat > "$APP_DIR/.env" <<EOF
ATLAS_PRODUCTION=1
DEBUG=False
DJANGO_SECRET_KEY=${SECRET_VAL}
ATLAS_PUBLIC_IP=${PUBLIC_IP}
ATLAS_DOMAIN=${DOMAIN}
ATLAS_SKIP_LOCAL_LLM_SPAWN=1
# Optional: add GEMINI_API_KEY or GROQ_API_KEY below for <1s cloud AI replies
# GEMINI_API_KEY=
# GROQ_API_KEY=
# TELEGRAM_BOT_TOKEN=
EOF
else
  if [ -n "$DOMAIN" ]; then
    grep -q "^ATLAS_DOMAIN=" "$APP_DIR/.env" && sed -i "s|^ATLAS_DOMAIN=.*|ATLAS_DOMAIN=${DOMAIN}|" "$APP_DIR/.env" || echo "ATLAS_DOMAIN=${DOMAIN}" >> "$APP_DIR/.env"
  fi
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput --clear

# Seed metadata, ICAS bundle, historical crises & 5 demo RBAC accounts if fresh DB
python manage.py shell -c "
from django.contrib.auth.models import User
from django.core.management import call_command
if not User.objects.filter(username='citizen_demo').exists():
    print('[ATLAS] Fresh DB detected — seeding metadata, ICAS bundle & demo ecosystem...')
    try: call_command('seed_macro_metadata')
    except Exception as e: print('seed_macro_metadata:', e)
    try: call_command('seed_historical_crises')
    except Exception as e: print('seed_historical_crises:', e)
    try: call_command('import_icas_bundle')
    except Exception as e: print('import_icas_bundle:', e)
    call_command('seed_atlas_v2_demo')
else:
    print('[ATLAS] Existing database detected — preserving user data.')
"

echo "=== [6/7] Downloading Qwen2.5-1.5B-Instruct GGUF (for 100% free local LLM) ==="
MODEL_FILE="$APP_DIR/models/gguf/qwen2.5-1.5b-instruct-q4_k_m.gguf"
if [ ! -f "$MODEL_FILE" ]; then
  python3 -c "
from huggingface_hub import hf_hub_download
hf_hub_download(
    repo_id='Qwen/Qwen2.5-1.5B-Instruct-GGUF',
    filename='qwen2.5-1.5b-instruct-q4_k_m.gguf',
    local_dir='$APP_DIR/models/gguf',
)
print('GGUF ready.')
"
fi

echo "=== [7/7] Configuring systemd services (Web + Local LLM + Caddy HTTPS) ==="
sudo tee /etc/systemd/system/atlas-llm.service >/dev/null <<EOF
[Unit]
Description=ATLAS Local Neural LLM Server (Qwen2.5-1.5B)
After=network.target

[Service]
User=azureuser
WorkingDirectory=/opt/llama
Environment="LD_LIBRARY_PATH=/opt/llama"
ExecStart=/opt/llama/llama-server -m ${MODEL_FILE} --host 127.0.0.1 --port 11435 -c 2048 -t 2 --no-webui
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo tee /etc/systemd/system/atlas-web.service >/dev/null <<EOF
[Unit]
Description=ATLAS Django Gunicorn Web Server
After=network.target atlas-llm.service

[Service]
User=azureuser
WorkingDirectory=${APP_DIR}
EnvironmentFile=${APP_DIR}/.env
ExecStart=${APP_DIR}/.venv/bin/gunicorn atlas.wsgi:application --bind 127.0.0.1:8000 --workers 2 --threads 4 --timeout 120
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

if [ -n "$DOMAIN" ]; then
  sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
${DOMAIN}, www.${DOMAIN} {
    encode gzip zstd
    reverse_proxy 127.0.0.1:8000
}
EOF
else
  sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
:80 {
    encode gzip zstd
    reverse_proxy 127.0.0.1:8000
}
EOF
fi

sudo systemctl daemon-reload
sudo systemctl enable --now atlas-llm.service atlas-web.service caddy.service
sudo systemctl restart caddy.service

# Schedule live news + market sync every 6 hours
({ crontab -l 2>/dev/null || true; } | grep -v "ingest_realtime" || true; echo "0 */6 * * * cd ${APP_DIR} && ${APP_DIR}/.venv/bin/python manage.py ingest_realtime >> ${APP_DIR}/logs/cron_sync.log 2>&1") | crontab -

echo ""
echo "=============================================================="
echo "  ATLAS DEPLOYED LIVE ON AZURE!"
if [ -n "$DOMAIN" ]; then
  echo "  URL: https://${DOMAIN}"
else
  echo "  URL: http://${PUBLIC_IP}"
fi
echo "  Update anytime: bash ${APP_DIR}/scripts/update_atlas.sh"
echo "=============================================================="
