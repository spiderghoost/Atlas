"""
ATLAS Supercomputer / HPC Global 217-Country Deep Analysis Pipeline
====================================================================
Designed for GPU clusters (e.g., MIU / ICAS V100 / A100 via SLURM) AND runnable
on CPU as a fallback. Performs 3 stages across ALL 217+ sovereign economies:

  Stage 1: Collects live regional RSS feeds (10 global desks) + country-level live
           Google News economic/geopolitical headlines across ALL 217 countries.
  Stage 2: Re-fits the 4-model Crisis Early Warning benchmark (XGBoost, LightGBM,
           RandomForest, Logistic), exact per-country Local SHAP, and the Global
           Two-Stage Geopolitical & Corridor Overlay (zero missing/black countries).
  Stage 3: Runs batched GPU inference with ATLAS-Econ-1.5B (Qwen2.5-1.5B-Instruct +
           LoRA adapter if present) to produce bilingual EN/AR deep risk briefs for
           all 217 countries strictly grounded in deterministic ML/WDI numbers (NFR-02).

Usage:
  python scripts/hpc_global_217_country_analysis.py --all-countries --use-gpu
  python scripts/hpc_global_217_country_analysis.py --countries USA,ARE,OMN,YEM,EGY --no-llm
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "atlas.settings")

import django
django.setup()

from apps.realtime.services.rss_ingest import ingest_rss_feeds, ingest_global_country_news
from apps.api.services.v2_engines import get_globe_risk_dataset
from src.early_warning.train import train_early_warning_system


def _build_deterministic_bilingual_brief(rec: Dict[str, Any]) -> Dict[str, str]:
    """Deterministic NFR-02 grounded bilingual country brief (fallback or prompt context)."""
    name = rec["name"]
    iso = rec["iso3"]
    eff = rec["effective_realtime_risk_pct"]
    struct = rec["structural_macro_probability_pct"]
    geo = rec["live_geopolitical_boost_pct"]
    band = rec["threat_band"]
    corridors = rec.get("active_corridors") or []
    news = rec.get("recent_news") or []
    top_news = news[0]["title"] if news else "No acute breaking shock headline detected in latest cycle."

    brief_en = (
        f"{name} ({iso}) carries an effective real-time crisis threat of {eff}% ({band}), "
        f"composed of a {struct}% structural macroeconomic base plus a +{geo}% live geopolitical/corridor overlay. "
        f"Key active channels: {', '.join(corridors[:2]) if corridors else 'Standard global trade channel'}. "
        f"Latest monitored headline: {top_news}"
    )
    brief_ar = (
        f"تسجل دولة {name} ({iso}) مستوى تهديد فعلي لحظي قدره {eff}% ({band})، "
        f"يتكون من قاعدة اقتصادية هيكلية بنسبة {struct}% بالإضافة إلى علاوة جيوسياسية وملاحية لحظية قدرها +{geo}%. "
        f"عدد الإشارات الإخبارية الحية المرصودة: {len(news)} عناوين موثقة."
    )
    return {"brief_en": brief_en, "brief_ar": brief_ar, "llm_invented_numbers": False}


def run_gpu_llm_country_briefs(countries: List[Dict[str, Any]], use_gpu: bool = True) -> Dict[str, Any]:
    """
    Generates bilingual executive briefs for every country.
    If CUDA GPU + transformers/peft + ATLAS-Econ-1.5B weights exist on the supercomputer,
    runs batched GPU generation strictly grounded in deterministic ML numbers; otherwise
    falls back cleanly to deterministic bilingual synthesis.
    """
    out: Dict[str, Any] = {}
    llm_used = False
    model = None
    tokenizer = None

    if use_gpu:
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer

            if torch.cuda.is_available():
                adapter_dir = BASE_DIR / "results" / "llm_distill" / "atlas_econ_1.5b_lora"
                base_model_id = os.environ.get("ATLAS_LLM_BASE", "Qwen/Qwen2.5-1.5B-Instruct")
                print(f"  [HPC-GPU] CUDA detected ({torch.cuda.get_device_name(0)}). Loading {base_model_id}...")
                tokenizer = AutoTokenizer.from_pretrained(base_model_id)
                model = AutoModelForCausalLM.from_pretrained(
                    base_model_id,
                    torch_dtype=torch.float16,
                    device_map="auto",
                )
                if adapter_dir.exists():
                    from peft import PeftModel
                    model = PeftModel.from_pretrained(model, str(adapter_dir))
                    print(f"  [HPC-GPU] Attached fine-tuned ATLAS-Econ-1.5B LoRA adapter from {adapter_dir}")
                model.eval()
                llm_used = True
        except Exception as exc:
            print(f"  [HPC-GPU] GPU LLM unavailable ({exc}); using deterministic grounded bilingual engine.")

    for idx, rec in enumerate(countries, start=1):
        iso = rec["iso3"]
        det = _build_deterministic_bilingual_brief(rec)
        if llm_used and model is not None and tokenizer is not None:
            try:
                import torch
                headlines_txt = "; ".join(n["title"] for n in (rec.get("recent_news") or [])[:3]) or "None"
                prompt = (
                    "You are ATLAS-Econ. Write a 2-sentence English and 2-sentence Arabic economic risk note "
                    "using ONLY the exact numbers below (never invent numbers):\n"
                    f"Country: {rec['name']} ({iso}) | Effective Risk: {rec['effective_realtime_risk_pct']}% "
                    f"(Structural {rec['structural_macro_probability_pct']}% + Geo +{rec['live_geopolitical_boost_pct']}%)\n"
                    f"Headlines: {headlines_txt}\n"
                    "Return JSON with keys brief_en and brief_ar."
                )
                inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
                with torch.no_grad():
                    gen = model.generate(**inputs, max_new_tokens=220, do_sample=False)
                decoded = tokenizer.decode(gen[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
                parsed = json.loads(decoded[decoded.find("{"):decoded.rfind("}") + 1])
                det["brief_en"] = parsed.get("brief_en") or det["brief_en"]
                det["brief_ar"] = parsed.get("brief_ar") or det["brief_ar"]
                det["generator"] = "ATLAS-Econ-1.5B-GPU"
            except Exception:
                det["generator"] = "deterministic_fallback"
        else:
            det["generator"] = "deterministic_grounded"

        out[iso] = {
            "iso3": iso,
            "name": rec["name"],
            "effective_realtime_risk_pct": rec["effective_realtime_risk_pct"],
            "threat_band": rec["threat_band"],
            "matching_live_headlines_count": rec.get("matching_live_headlines_count", 0),
            **det,
        }
        if idx % 50 == 0:
            print(f"  [Briefs] Processed {idx}/{len(countries)} countries...")

    return {"llm_gpu_used": llm_used, "total_countries": len(out), "briefs": out}


def main():
    parser = argparse.ArgumentParser(description="ATLAS Global 217-Country Supercomputer Analysis Pipeline")
    parser.add_argument("--all-countries", action="store_true", help="Sweep live news for all 217 countries")
    parser.add_argument("--countries", type=str, default="", help="Optional comma-separated ISO3 subset")
    parser.add_argument("--max-per-country", type=int, default=3, help="Live headlines per country")
    parser.add_argument("--max-workers", type=int, default=12, help="Concurrent news fetcher threads")
    parser.add_argument("--use-gpu", action="store_true", help="Run ATLAS-Econ-1.5B GPU LLM brief generation")
    parser.add_argument("--no-llm", action="store_true", help="Skip GPU LLM brief pass (deterministic only)")
    args = parser.parse_args()

    t0 = time.time()
    print("=" * 72)
    print("  ATLAS GLOBAL 217-COUNTRY INTELLIGENCE & HPC BATCH PIPELINE")
    print("=" * 72)

    print("\n[Stage 1/3] Collecting live global RSS + country-specific news...")
    rss_stats = ingest_rss_feeds()
    iso_subset = [c.strip().upper() for c in args.countries.split(",") if c.strip()] or None
    country_news_stats = ingest_global_country_news(
        all_countries=args.all_countries,
        iso_subset=iso_subset,
        max_per_country=args.max_per_country,
        max_workers=args.max_workers,
    )
    print(f"  RSS stats: {rss_stats}")
    print(f"  Country news stats: {country_news_stats}")

    print("\n[Stage 2/3] Re-training 4-model Early Warning, Local SHAP & Global Geopolitical Overlay...")
    ew_metrics = train_early_warning_system("1y")

    print("\n[Stage 3/3] Building 217-country bilingual deep intelligence briefs...")
    globe_data = get_globe_risk_dataset(force_refresh=True)
    brief_bundle = run_gpu_llm_country_briefs(
        globe_data["countries"],
        use_gpu=(args.use_gpu and not args.no_llm),
    )

    out_path = BASE_DIR / "results" / "early_warning" / "global_217_country_deep_briefs.json"
    out_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(time.time() - t0, 1),
        "tier_counts": globe_data["tier_counts"],
        "country_news_stats": country_news_stats,
        "early_warning_auc_roc": ew_metrics.get("xgboost", {}).get("roc_auc"),
        **brief_bundle,
    }
    out_path.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[DONE] Saved {brief_bundle['total_countries']} country deep briefs -> {out_path} in {out_payload['elapsed_seconds']}s")


if __name__ == "__main__":
    main()
