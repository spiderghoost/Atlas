#!/bin/bash
#SBATCH --job-name=atlas_dossiers_2000_2026
#SBATCH --output=logs/atlas_dossiers_%j.out
#SBATCH --error=logs/atlas_dossiers_%j.err
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00

# ATLAS MIU V100 Supercomputer Job — 2000-2026 All-222-Country Deep Bilingual Dossiers
# Generates results/early_warning/country_hpc_dossiers_2000_2026.json using Qwen2.5-7B-Instruct
# grounded in IMF WEO (2000-2026) + World Bank WDI (2000-2024) + GDELT + live country headlines.

set -euo pipefail
mkdir -p logs

source .venv/bin/activate

python manage.py collect_global_country_news --all-countries --max-per-country 4

python scripts/hpc_supercomputer_2000_2026_dossiers.py \
    --model Qwen/Qwen2.5-7B-Instruct \
    --fetch-gdelt \
    --refresh-imf

echo "[OK] Copy results/early_warning/country_hpc_dossiers_2000_2026.json to your ATLAS repo and run push_and_deploy.ps1!"
