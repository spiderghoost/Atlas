"""
ATLAS Standalone 60% / 80% / 100% Deliverable Builder
======================================================
Generates three clean, self-contained, immediately runnable Django packages:
  • deliverables/ATLAS_60pct  + ATLAS_60pct.zip  (8/26 Core FRs)
  • deliverables/ATLAS_80pct  + ATLAS_80pct.zip  (18/26 Interactive + Telegram + Admin FRs)
  • deliverables/ATLAS_100pct + ATLAS_100pct.zip (26/26 Full Graduation Showcase FRs)

Each package includes:
  • Full Django backend + SQLite warehouse (`data/atlas.sqlite3`) + trained ML artifacts
  • Offline-bundled 3D World Globe GeoJSON & JS libraries
  • Exact `atlas/milestone_config.py` pinned to 60, 80, or 100
  • One-click `RUN_ATLAS.bat` launcher & tailored milestone `README.md`
"""
import os
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_ROOT = ROOT / "deliverables"
WORKSPACE_MIRROR = Path(r"c:\Users\hp\Downloads\Default Project\deliverables")

INCLUDE_DIRS = ["atlas", "apps", "src", "results"]
INCLUDE_FILES = ["manage.py", "requirements.txt", "README.md"]
IGNORE_NAMES = {"__pycache__", ".git", ".venv", "venv", "deliverables", "staticfiles", "mlruns", ".pytest_cache", "gguf", "bin"}

MILESTONE_META = {
    60: {
        "folder": "ATLAS_60pct",
        "title": "ATLAS 60% Milestone Deliverable — Core Platform (8/26 Features)",
        "features": [
            "FR-01: 60-Second Start & Guest Mode (income ranges, no mandatory signup)",
            "FR-02: Arabic-First Bilingual App (instant RTL Arabic / LTR English switch + Large Text NFR-08)",
            "FR-03 (Basic): PocketRipple News-to-Wallet Feed with Trusted Source Badge & Anti-Panic Guard",
            "FR-04: Country-Adaptive Live Bar (Local FX + 24K/21K Gold per Gram + Brent Oil + Weather-to-Wallet)",
            "FR-07 (Base): Smart Monthly Basket & Wealth Guard (Kitchen/Transport/Utilities + 50/25/25 Hedge)",
            "FR-15: Interactive 3D World Globe Crisis Heat Map (214 countries, color-coded by threat %, click-to-zoom)",
            "FR-16: GDP & Inflation Nowcast with 90% Conformal Prediction Range (LightGBM + MAPIE)",
            "FR-17: 'Why This Number?' Local SHAP Explainer & Honest 4-Model Report Card",
        ],
    },
    80: {
        "folder": "ATLAS_80pct",
        "title": "ATLAS 80% Milestone Deliverable — Interactive + Telegram + Admin (18/26 Features)",
        "features": [
            "All 8 Core Features from 60% PLUS:",
            "FR-03 (Upgraded): Full 6-Stage PocketRipple AI Cascade & Historical Analog Retrieval (62 Crises)",
            "FR-05: Daily Wallet Brief (bilingual 3-point morning digest)",
            "FR-06: Ask ATLAS Bilingual Chat (Zero Invented Numbers) + Wallet Dictionary",
            "FR-07 (Upgraded): Family Mode Shared Wallet (up to 5 members)",
            "FR-08: My Personal Inflation & Salary-Raise Calculator (Student / Family of 4 / Retiree presets)",
            "FR-11 (Text): Telegram Wallet Bot (Egyptian Arabic & English expense parser + /balance, /report, /brief)",
            "FR-12: Community Price Reports (20 basic staples + automatic statistical outlier flagging)",
            "FR-14: 'Buy Now or Wait?' Advisor (Red/Yellow/Green verdict + confidence + NFR-04 disclaimer)",
            "FR-18: Live What-If Policy Simulator (interactive macro sliders + live SHAP recalculation)",
            "FR-20: Watchlists & Threshold Alert Rules + Evaluator",
            "FR-21: Food & Energy Security Monitor (Analyst dashboard + Citizen Food & Energy Weather)",
            "FR-26: RBAC-Protected Admin Control Panel (Sources, Flagged Prices, Data Quality, Roles, Live Sync)",
        ],
    },
    100: {
        "folder": "ATLAS_100pct",
        "title": "ATLAS 100% Final Deliverable — Full Graduation Showcase (26/26 Features)",
        "features": [
            "All 18 Features from 60% & 80% PLUS:",
            "FR-09: Savings Protection Time Machine (100% Cash vs. Wealth Guard) & Crisis Survival Runway",
            "FR-10: Seasonal Planner (Ramadan, Eid al-Fitr, Summer AC, Eid al-Adha, Back-to-School)",
            "FR-11 (Upgraded): Telegram Wallet Bot with Voice-Note Expense Logging support",
            "FR-13: Fair Price Range Checker (neutral market comparison against community price ranges)",
            "FR-19: Country Comparison (2–5 countries) & Auto 'Find Similar Economies'",
            "FR-22: Debt Health Check (IMF thresholds + -20% currency depreciation stress test)",
            "FR-23: Shock Studio (anchored to 62 Historical Crises) & One-Click Printable PDF / CSV Country Brief",
            "FR-24: Teaching & Simulation Lab (Teacher creates crisis challenges, Students optimize policy levers)",
            "FR-25: Public ATLAS Track Record (Predicted vs. Actual wins & misses) & Thumbs Up/Down Feedback",
        ],
    },
}


def copy_clean_tree(src: Path, dst: Path):
    def _ignore(directory, names):
        return [n for n in names if n in IGNORE_NAMES or n.endswith(".pyc") or n.endswith(".log")]
    shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=True)


def build_package(milestone: int):
    meta = MILESTONE_META[milestone]
    target_dir = OUT_ROOT / meta["folder"]
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    for d in INCLUDE_DIRS:
        if (ROOT / d).exists():
            copy_clean_tree(ROOT / d, target_dir / d)

    for f in INCLUDE_FILES:
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, target_dir / f)

    # Copy SQLite DB & compact contrastive model head (skip multi-GB checkpoints if any)
    (target_dir / "data").mkdir(exist_ok=True)
    db_src = ROOT / "data" / "atlas.sqlite3"
    if db_src.exists():
        shutil.copy2(db_src, target_dir / "data" / "atlas.sqlite3")

    ce_src = ROOT / "models" / "atlas-crisis-embed-384d"
    if ce_src.exists():
        copy_clean_tree(ce_src, target_dir / "models" / "atlas-crisis-embed-384d")

    # Pin milestone_config.py to this exact deliverable milestone
    (target_dir / "atlas" / "milestone_config.py").write_text(
        f'"""Pinned ATLAS {milestone}% Milestone Deliverable Configuration."""\n'
        f"import os\n\n"
        f"DEFAULT_MILESTONE = {milestone}\n\n"
        f"def get_active_milestone() -> int:\n"
        f'    raw = os.getenv("ATLAS_MILESTONE", str(DEFAULT_MILESTONE)).strip()\n'
        f"    try:\n"
        f"        val = int(raw)\n"
        f"        if val in (60, 80, 100):\n"
        f"            return val\n"
        f"    except ValueError:\n"
        f"        pass\n"
        f"    return DEFAULT_MILESTONE\n",
        encoding="utf-8",
    )

    # One-click Windows launcher
    (target_dir / "RUN_ATLAS.bat").write_text(
        "@echo off\r\n"
        f"echo Starting {meta['title']}...\r\n"
        f"set ATLAS_MILESTONE={milestone}\r\n"
        "if exist ..\\..\\.venv\\Scripts\\python.exe (\r\n"
        "  ..\\..\\.venv\\Scripts\\python.exe manage.py runserver 127.0.0.1:8000\r\n"
        ") else if exist .venv\\Scripts\\python.exe (\r\n"
        "  .venv\\Scripts\\python.exe manage.py runserver 127.0.0.1:8000\r\n"
        ") else (\r\n"
        "  python manage.py runserver 127.0.0.1:8000\r\n"
        ")\r\n",
        encoding="utf-8",
    )

    # Tailored Deliverable README
    feat_md = "\n".join(f"- {item}" for item in meta["features"])
    (target_dir / f"README_{milestone}PCT.md").write_text(
        f"# {meta['title']}\n\n"
        f"## Quick Start (Single Command — Backend + Frontend + 3D World Globe)\n"
        f"```powershell\n"
        f"python manage.py runserver 127.0.0.1:8000\n"
        f"```\n"
        f"Open **http://127.0.0.1:8000/** for the full bilingual web app (or **http://127.0.0.1:8000/api/docs** for Swagger API docs).\n\n"
        f"## Seeded RBAC Demo Accounts\n"
        f"| Role | Username | Password |\n"
        f"|---|---|---|\n"
        f"| Citizen | `citizen_demo` | `AtlasCitizen2026!` |\n"
        f"| Analyst | `analyst_demo` | `AtlasAnalyst2026!` |\n"
        f"| Teacher | `teacher_demo` | `AtlasTeacher2026!` |\n"
        f"| Student | `student_demo` | `AtlasStudent2026!` |\n"
        f"| Admin | `admin_demo` | `AtlasAdmin2026!` |\n\n"
        f"## Included Features ({milestone}% Milestone)\n{feat_md}\n",
        encoding="utf-8",
    )

    # Create ZIP archive
    zip_path = OUT_ROOT / f"{meta['folder']}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in target_dir.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, arcname=str(Path(meta["folder"]) / file_path.relative_to(target_dir)))

    WORKSPACE_MIRROR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(zip_path, WORKSPACE_MIRROR / zip_path.name)
    print(f"[OK] Built {meta['folder']} -> {zip_path} ({zip_path.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    for m in (60, 80, 100):
        build_package(m)
    print("All 3 milestone deliverables (60%, 80%, 100%) built and mirrored cleanly!")
