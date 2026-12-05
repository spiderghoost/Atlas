#!/usr/bin/env bash
# ==============================================================================
# ATLAS — One-Command MIU ICAS Tesla V100 Supercomputer Runner (Zero Sudo)
# ==============================================================================
# Usage inside ~/Atlas on ICAS:
#   git pull && bash scripts/run_icas_v100.sh
#
# Optional arguments:
#   bash scripts/run_icas_v100.sh --limit 5                       # Quick smoke test
#   bash scripts/run_icas_v100.sh --model Qwen/Qwen2.5-14B-Instruct
# ==============================================================================
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

echo "======================================================================"
echo " ATLAS MIU ICAS V100 — 2000-2026 Bilingual Country Dossiers Pipeline"
echo " Repo: $REPO_DIR"
echo "======================================================================"

# 1. Verify NVIDIA GPU
echo ""
echo "[1/6] Checking GPU hardware..."
if command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv
else
    echo "[WARN] nvidia-smi not found; will run on CPU (slower)."
fi

# 2. Pick smart HuggingFace cache directory (avoid filling small NFS home quota)
HOME_FREE_GB="$(df -BG "$HOME" | awk 'NR==2 {gsub(/G/,"",$4); print $4}' || echo 0)"
TMP_FREE_GB="$(df -BG /tmp | awk 'NR==2 {gsub(/G/,"",$4); print $4}' || echo 0)"
echo "      Disk free: HOME=${HOME_FREE_GB}GB | /tmp=${TMP_FREE_GB}GB"
if [ "${HOME_FREE_GB:-0}" -lt 25 ] && [ "${TMP_FREE_GB:-0}" -ge 25 ]; then
    export HF_HOME="/tmp/atlas_hf_cache_${USER:-atlas}"
    mkdir -p "$HF_HOME"
    echo "      Using /tmp HuggingFace cache: $HF_HOME"
fi

# 3. Ensure Python 3.11+ virtual environment (RHEL 9 default /bin/python3 is 3.9!)
echo ""
echo "[2/6] Setting up Python 3.11 virtual environment..."
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

has_good_venv() {
    [ -x "$REPO_DIR/.venv/bin/python" ] && \
    "$REPO_DIR/.venv/bin/python" -c "import sys; assert sys.version_info >= (3, 10)" >/dev/null 2>&1
}

if ! has_good_venv; then
    rm -rf "$REPO_DIR/.venv"
    if command -v python3.11 >/dev/null 2>&1; then
        echo "      Found system python3.11 -> creating .venv"
        python3.11 -m venv "$REPO_DIR/.venv"
    elif command -v python3.12 >/dev/null 2>&1; then
        echo "      Found system python3.12 -> creating .venv"
        python3.12 -m venv "$REPO_DIR/.venv"
    else
        echo "      System python3 is older than 3.10 -> installing standalone Python 3.11 via uv (no sudo)..."
        if ! command -v uv >/dev/null 2>&1; then
            curl -LsSf https://astral.sh/uv/install.sh | sh
            export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
        fi
        uv venv --seed --python 3.11 "$REPO_DIR/.venv"
    fi
fi

# shellcheck disable=SC1091
source "$REPO_DIR/.venv/bin/activate"
echo "      Active Python: $(which python) ($(python --version))"

# 4. Install CUDA PyTorch (cu124 supports Tesla V100 sm_70 cleanly) + ATLAS/HF deps
echo ""
echo "[3/6] Verifying PyTorch CUDA + Transformers + Django..."
NEED_TORCH=0
python -c "import torch; assert torch.cuda.is_available(); x=torch.randn(4,4,device='cuda')@torch.randn(4,4,device='cuda')" >/dev/null 2>&1 || NEED_TORCH=1

if [ "$NEED_TORCH" -eq 1 ]; then
    echo "      Installing PyTorch 2.6.0 (CUDA 12.4 — full Tesla V100 sm_70 support)..."
    if command -v uv >/dev/null 2>&1; then
        uv pip install --python "$REPO_DIR/.venv/bin/python" "torch==2.6.0" --index-url https://download.pytorch.org/whl/cu124
    else
        pip install --upgrade pip
        pip install "torch==2.6.0" --index-url https://download.pytorch.org/whl/cu124
    fi
fi

NEED_DEPS=0
python -c "import django, ninja, requests, feedparser, pandas, numpy, scipy, sklearn, transformers, accelerate, safetensors" >/dev/null 2>&1 || NEED_DEPS=1

if [ "$NEED_DEPS" -eq 1 ]; then
    echo "      Installing ATLAS runtime & HuggingFace dependencies..."
    DEPS=(
        "django>=5.0,<6.0"
        "django-ninja>=1.3"
        "django-cors-headers>=4.4"
        "whitenoise>=6.7"
        "numpy>=1.26"
        "pandas>=2.2"
        "polars>=1.0"
        "scikit-learn>=1.5"
        "scipy>=1.13"
        "joblib>=1.4"
        "requests>=2.32"
        "feedparser>=6.0"
        "yfinance>=0.2.40"
        "pyyaml>=6.0"
        "huggingface_hub>=0.26"
        "transformers>=4.46,<5.0"
        "accelerate>=0.34"
        "safetensors>=0.4"
    )
    if command -v uv >/dev/null 2>&1; then
        uv pip install --python "$REPO_DIR/.venv/bin/python" "${DEPS[@]}"
    else
        pip install "${DEPS[@]}"
    fi
fi

python -c "import torch, transformers; print('      [OK] PyTorch', torch.__version__, '| CUDA:', torch.cuda.is_available(), '| GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU', '| Transformers:', transformers.__version__)"

# 5. Prepare SQLite tables & live 218-country news (only once if DB has < 200 headlines)
echo ""
echo "[4/6] Preparing SQLite database & live 218-country news..."
python manage.py migrate --noinput
NEWS_COUNT="$(python -c "import os, django; os.environ.setdefault('DJANGO_SETTINGS_MODULE','atlas.settings'); django.setup(); from apps.realtime.models import NewsHeadline; print(NewsHeadline.objects.count())" 2>/dev/null || echo 0)"
echo "      Cached live headlines in SQLite: $NEWS_COUNT"
if [ "${NEWS_COUNT:-0}" -lt 200 ]; then
    echo "      Collecting live news across all 218 countries (~60-90 seconds)..."
    python manage.py collect_global_country_news --all-countries --max-per-country 3 --skip-rss
fi

# 6. Run the V100 deep 2000-2026 bilingual country dossier generator (auto-resumes!)
echo ""
echo "[5/6] Running V100 2000-2026 Deep Bilingual Dossier Generator..."
python scripts/hpc_supercomputer_2000_2026_dossiers.py --fetch-gdelt "$@"

# 7. Verify output & show exact 2-line push command
echo ""
echo "[6/6] Checking generated output..."
ls -lh results/early_warning/country_hpc_dossiers_2000_2026.json
python -c "import json; d=json.load(open('results/early_warning/country_hpc_dossiers_2000_2026.json', encoding='utf-8')); print('      [OK] Countries generated:', len(d.get('countries', {})), '| Model:', d.get('model'))"

echo ""
echo "======================================================================"
echo " DONE! Push the supercomputer dossiers to GitHub with:"
echo "   git add -f results/early_warning/country_hpc_dossiers_2000_2026.json"
echo "   git commit -m 'Add MIU V100 2000-2026 bilingual dossiers'"
echo "   git push origin main"
echo "======================================================================"
