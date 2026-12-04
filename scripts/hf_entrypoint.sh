#!/usr/bin/env bash
set -euo pipefail

echo "[ATLAS HF Space] Running Django migrations..."
python manage.py migrate --noinput

# Seed demo accounts/ecosystem if User table is empty
python manage.py shell -c "
from django.contrib.auth.models import User
from django.core.management import call_command
if not User.objects.filter(username='citizen_demo').exists():
    print('[ATLAS HF Space] Seeding demo ecosystem...')
    call_command('seed_atlas_v2_demo')
else:
    print('[ATLAS HF Space] SQLite database already seeded.')
" || true

# Background task: if no cloud LLM key is configured, fetch Qwen2.5-1.5B GGUF from HF Hub
# (fast internal HF CDN download) and start local llama-server on 127.0.0.1:11435
if [ -z "${GEMINI_API_KEY:-}" ] && [ -z "${GROQ_API_KEY:-}" ] && [ -z "${OPENAI_API_KEY:-}" ]; then
  (
    MODEL_FILE="models/gguf/qwen2.5-1.5b-instruct-q4_k_m.gguf"
    if [ ! -f "$MODEL_FILE" ]; then
      echo "[ATLAS HF Space] Downloading Qwen2.5-1.5B-Instruct GGUF from Hugging Face Hub..."
      python -c "
from huggingface_hub import hf_hub_download
hf_hub_download(
    repo_id='Qwen/Qwen2.5-1.5B-Instruct-GGUF',
    filename='qwen2.5-1.5b-instruct-q4_k_m.gguf',
    local_dir='models/gguf',
)
print('[ATLAS HF Space] GGUF model download complete.')
" || echo "[ATLAS HF Space] Warning: GGUF download skipped."
    fi
    if [ -f "$MODEL_FILE" ] && [ -x "/opt/llama/llama-server" ]; then
      echo "[ATLAS HF Space] Launching local llama-server on 127.0.0.1:11435..."
      LD_LIBRARY_PATH=/opt/llama /opt/llama/llama-server \
        -m "$MODEL_FILE" \
        --host 127.0.0.1 \
        --port 11435 \
        -c 2048 \
        -t 2 \
        --no-webui \
        > logs/llama_server.log 2>&1 &
    fi
  ) &
else
  echo "[ATLAS HF Space] Cloud LLM API key detected — skipping local GGUF download."
fi

echo "[ATLAS HF Space] Starting Gunicorn on 0.0.0.0:${PORT:-7860}..."
exec gunicorn atlas.wsgi:application \
    --bind "0.0.0.0:${PORT:-7860}" \
    --workers 2 \
    --threads 4 \
    --timeout 120 \
    --access-logfile - \
    --error-logfile -
