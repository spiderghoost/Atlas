#!/bin/bash
#SBATCH --job-name=atlas_global_217
#SBATCH --output=logs/atlas_global_217_%j.out
#SBATCH --error=logs/atlas_global_217_%j.err
#SBATCH --partition=gpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=02:00:00

# ATLAS Supercomputer (ICAS / MIU V100-A100) Global 217-Country Deep Analysis Job
# Collects live news for all 217 countries, retrains 4-model ML + Local SHAP + Global
# Geopolitical Overlay, and generates bilingual EN/AR deep briefs with ATLAS-Econ-1.5B.

set -euo pipefail
mkdir -p logs

source .venv/bin/activate

python scripts/hpc_global_217_country_analysis.py \
    --all-countries \
    --max-per-country 4 \
    --max-workers 16 \
    --use-gpu

echo "Sync complete. Copy results/early_warning/ and db.sqlite3 back to your ATLAS web server."
