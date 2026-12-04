"""
One-command deployer for ATLAS -> Hugging Face Spaces (Docker SDK, CPU Basic 16 GB RAM, Free).
==============================================================================================
Usage (PowerShell):
    $env:HF_TOKEN = "hf_xxxxxxxxxxxxxxxxxxxxxxxxx"
    python scripts/deploy_hf_space.py --space-name atlas

Or if already authenticated via `hf auth login` / `huggingface-cli login`:
    python scripts/deploy_hf_space.py --space-name atlas
"""

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent

INCLUDE_FILES = [
    "Dockerfile",
    ".dockerignore",
    "manage.py",
    "requirements-hf.txt",
]

INCLUDE_DIRS = [
    "atlas",
    "apps",
    "src",
    "scripts",
    "configs",
    "results",
]

INCLUDE_DATA_FILES = [
    "data/atlas.sqlite3",
    "data/icas_v100_bundle.json",
    "data/atlas_crisis_early_warning_dataset.csv",
    "data/atlas_indicators_codebook.csv",
    "data/atlas_macroeconomic_database_2000_2024.csv",
]

EXCLUDE_DIR_NAMES = {"__pycache__", ".venv", "venv", ".git", "node_modules", "mlruns", "logs"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".exe", ".dll", ".gguf", ".zip"}


def stage_space_bundle(staging_dir: Path) -> int:
    count = 0
    # Copy HF Space YAML README.md
    shutil.copy2(ROOT / "README_HF.md", staging_dir / "README.md")
    count += 1

    for rel in INCLUDE_FILES:
        src = ROOT / rel
        if src.exists():
            shutil.copy2(src, staging_dir / rel)
            count += 1

    for rel in INCLUDE_DATA_FILES:
        src = ROOT / rel
        if src.exists():
            dst = staging_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            count += 1

    for dname in INCLUDE_DIRS:
        src_dir = ROOT / dname
        if not src_dir.exists():
            continue
        for p in src_dir.rglob("*"):
            if any(part in EXCLUDE_DIR_NAMES for part in p.parts):
                continue
            if p.is_file():
                if p.suffix.lower() in EXCLUDE_SUFFIXES:
                    continue
                rel = p.relative_to(ROOT)
                dst = staging_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)
                count += 1

    # Ensure LF line endings on scripts/hf_entrypoint.sh
    ep = staging_dir / "scripts" / "hf_entrypoint.sh"
    if ep.exists():
        ep.write_bytes(ep.read_bytes().replace(b"\r\n", b"\n"))

    return count


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload ATLAS to Hugging Face Spaces (Docker)")
    parser.add_argument("--space-name", default="atlas", help="Space name under your HF username (default: atlas)")
    parser.add_argument("--private", action="store_true", help="Create Space as private (default: public)")
    parser.add_argument("--token", default=os.getenv("HF_TOKEN", "").strip(), help="Hugging Face Write token (or set HF_TOKEN env var)")
    args = parser.parse_args()

    api = HfApi(token=args.token or None)
    try:
        me = api.whoami()
    except Exception as exc:
        print(f"[ERROR] Not authenticated with Hugging Face: {exc}")
        print("Create a Write token at https://huggingface.co/settings/tokens and set $env:HF_TOKEN='hf_...'")
        return 1

    username = me["name"]
    repo_id = f"{username}/{args.space_name}"
    print(f"[HF] Authenticated as: {username}")
    print(f"[HF] Ensuring Docker Space exists: https://huggingface.co/spaces/{repo_id}")

    api.create_repo(
        repo_id=repo_id,
        repo_type="space",
        space_sdk="docker",
        private=args.private,
        exist_ok=True,
    )

    with tempfile.TemporaryDirectory(prefix="atlas_hf_stage_") as tmp:
        stage_dir = Path(tmp)
        nfiles = stage_space_bundle(stage_dir)
        total_mb = sum(p.stat().st_size for p in stage_dir.rglob("*") if p.is_file()) / (1024 * 1024)
        print(f"[HF] Staged {nfiles} files ({total_mb:.2f} MB). Uploading to Hugging Face Spaces...")

        api.upload_folder(
            folder_path=str(stage_dir),
            repo_id=repo_id,
            repo_type="space",
            commit_message="Deploy ATLAS Economic Intelligence Platform (Docker Space)",
            delete_patterns=["apps/**", "atlas/**", "src/**", "scripts/**"],
        )

    direct_url = f"https://{username.lower().replace('_', '-')}-{args.space_name.lower().replace('_', '-')}.hf.space"
    print("\n[OK] Upload complete!")
    print(f"  Space page : https://huggingface.co/spaces/{repo_id}")
    print(f"  Direct URL : {direct_url}")
    print("  Tip        : Add GEMINI_API_KEY or GROQ_API_KEY in Space Settings -> Variables & Secrets for <1s replies.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
