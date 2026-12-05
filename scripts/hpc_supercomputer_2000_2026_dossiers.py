"""
ATLAS MIU V100 Supercomputer — 2000–2026 Deep Bilingual Country Dossiers (All 222 Economies)
============================================================================================
Runs on the university MIU V100/A100 GPU supercomputer to synthesize comprehensive, strictly
grounded English & Arabic 2000–2026 economic & household-hardship dossiers for all 222 economies.

Inputs combined per country:
  1. Official IMF World Economic Outlook (WEO) 2000–2026 (CPI, GDP, Debt, Unemployment, GDP/capita)
  2. World Bank WDI 2000–2024 (Reserves, External Debt, Current Account)
  3. Chronic Hardship Index & IMF Laeven–Valencia crisis episodes (2000–2026)
  4. Optional live GDELT DOC 2.0 multi-language local media tone & headlines (2017–2026)
  5. Live ATLAS SQLite country news & real resident "Voices From Inside" ground reports

Output:
  results/early_warning/country_hpc_dossiers_2000_2026.json
  (Automatically loaded by ATLAS web/API when placed in results/early_warning/ and deployed to Azure.)

Usage on MIU V100 Supercomputer:
  python scripts/hpc_supercomputer_2000_2026_dossiers.py --model Qwen/Qwen2.5-7B-Instruct --fetch-gdelt
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "atlas.settings")

import django
django.setup()

from apps.realtime.models import NewsHeadline
from src.early_warning.chronic_hardship import compute_all_chronic_hardship, load_chronic_dossiers

OUT_PATH = BASE_DIR / "results" / "early_warning" / "country_hpc_dossiers_2000_2026.json"


def fetch_gdelt_local_signals(country_name: str, limit: int = 6) -> List[Dict[str, str]]:
    """Queries free GDELT DOC 2.0 API for multilingual economic & cost-of-living news."""
    try:
        q = f'"{country_name}" (inflation OR "cost of living" OR economy OR prices OR debt OR currency OR shortage)'
        url = (
            "https://api.gdeltproject.org/api/v2/doc/doc"
            f"?query={requests.utils.quote(q)}&mode=artlist&maxrecords={limit}&format=json&sort=hybridrel"
        )
        r = requests.get(url, timeout=10)
        if r.status_code != 200:
            return []
        arts = r.json().get("articles") or []
        return [
            {
                "title": str(a.get("title", ""))[:180],
                "source": str(a.get("domain", "GDELT")),
                "lang": str(a.get("language", "en")),
                "seendate": str(a.get("seendate", ""))[:8],
                "url": str(a.get("url", "")),
            }
            for a in arts[:limit]
            if a.get("title")
        ]
    except Exception:
        return []


def collect_db_headlines(country_name: str, iso3: str, limit: int = 8) -> List[str]:
    terms = [country_name]
    if len(country_name.split(",")[0]) >= 4:
        terms.append(country_name.split(",")[0])
    out: List[str] = []
    try:
        rows = NewsHeadline.objects.order_by("-published_at")[:2500]
        for h in rows:
            txt = f"{h.title} {h.source}"
            if any(t.lower() in txt.lower() for t in terms) or f"({iso3})" in txt:
                out.append(f"[{h.source}] {h.title}")
                if len(out) >= limit:
                    break
    except Exception:
        return []
    return out


def _save_checkpoint(model_id: str, countries: Dict[str, Any]) -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = OUT_PATH.with_suffix(".json.tmp")
    payload = {
        "model": model_id,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(countries),
        "countries": countries,
    }
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, OUT_PATH)


def build_prompt(iso: str, dossier: Dict[str, Any], gdelt_items: List[Dict[str, str]], db_news: List[str]) -> str:
    timeline_txt = "\n".join(
        f"- {e['year']} ({e['tag']}): {e['title_en']}"
        for e in (dossier.get("timeline_2000_2026") or [])
    )
    news_txt = "\n".join(f"- {n}" for n in db_news[:5])
    if gdelt_items:
        news_txt += "\n" + "\n".join(f"- [{g['source']}/{g['lang']}] {g['title']}" for g in gdelt_items[:4])

    return (
        "You are ATLAS Macro & Household Analyst. Write a strictly fact-grounded bilingual JSON dossier "
        f"for {dossier['name']} ({iso}) covering 2000-2026.\n"
        "STRICT RULES:\n"
        "1. NFR-02: Cite ONLY numbers explicitly present in FACTS below. Never invent statistics.\n"
        "2. Zero emojis. Write clear, grounded, human-readable prose.\n\n"
        f"FACTS:\n"
        f"- Chronic Hardship Score (2026): {dossier['chronic_hardship_pct']}%\n"
        f"- 12m New Crisis Onset Risk: {dossier['onset_risk_pct']}%\n"
        f"- Status Badge: {dossier['status_badge_en']} (Start Year: {dossier.get('episode_start_year')})\n"
        f"- IMF Latest: {json.dumps(dossier.get('imf_latest', {}))}\n"
        f"- Pain Points: {'; '.join(dossier.get('pain_points_en', []))}\n"
        f"- Historical Turning Points (2000-2026):\n{timeline_txt}\n"
        f"- Recent & Local Media Signals:\n{news_txt or 'None cached'}\n\n"
        "Return ONLY valid JSON with exact keys:\n"
        '{"inside_story_en": "3-4 crisp sentences explaining what ordinary residents face today and how this evolved since 2000", '
        '"inside_story_ar": "3-4 جمل واضحة بالعربية تشرح ما يواجهه المواطن العادي يومياً وكيف تطور الوضع منذ عام ٢٠٠٠", '
        '"key_watch_en": "1 sentence on what to watch in 2026", '
        '"key_watch_ar": "جملة واحدة بالعربية عما يجب مراقبته في ٢٠٢٦"}'
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="MIU V100 Supercomputer 2000-2026 Bilingual Country Dossier Generator")
    parser.add_argument("--model", default="Qwen/Qwen2.5-7B-Instruct", help="HuggingFace GPU model ID (7B or 14B recommended on V100)")
    parser.add_argument("--fetch-gdelt", action="store_true", help="Also query live GDELT DOC 2.0 multilingual media signals")
    parser.add_argument("--limit", type=int, default=0, help="Optional limit on number of countries (0 = all 222)")
    parser.add_argument("--refresh-imf", action="store_true", help="Refresh IMF WEO 2000-2026 data first")
    parser.add_argument("--no-resume", action="store_true", help="Regenerate even countries already saved in output JSON")
    args = parser.parse_args()

    if args.refresh_imf or not (BASE_DIR / "results" / "early_warning" / "country_chronic_2000_2026.json").exists():
        print("[1/3] Computing 2000-2026 Chronic Hardship baseline...", flush=True)
        compute_all_chronic_hardship(force_imf_refresh=args.refresh_imf)

    chronic = load_chronic_dossiers(force_reload=True).get("countries", {})
    isos = sorted(chronic.keys(), key=lambda k: -float(chronic[k].get("true_composite_risk_pct", 0)))
    if args.limit > 0:
        isos = isos[: args.limit]

    existing: Dict[str, Any] = {}
    if OUT_PATH.exists():
        try:
            existing = json.loads(OUT_PATH.read_text(encoding="utf-8")).get("countries", {})
        except Exception:
            existing = {}

    if not args.no_resume:
        pending = [
            iso for iso in isos
            if not (
                iso in existing
                and existing[iso].get("model") == args.model
                and existing[iso].get("inside_story_en")
                and existing[iso].get("inside_story_ar")
                and existing[iso].get("key_watch_en")
            )
        ]
        skipped = len(isos) - len(pending)
        if skipped:
            print(f"[RESUME] Skipping {skipped} already-completed economies; {len(pending)} remaining.", flush=True)
    else:
        pending = list(isos)

    if not pending:
        print(f"[OK] All {len(isos)} economies already completed in {OUT_PATH}", flush=True)
        return 0

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    use_gpu = torch.cuda.is_available()
    gpu_name = torch.cuda.get_device_name(0) if use_gpu else "CPU"
    print(f"[2/3] Loading {args.model} on {gpu_name} (CUDA={use_gpu}, devices={torch.cuda.device_count() if use_gpu else 0})...", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        torch_dtype=torch.float16 if use_gpu else torch.float32,
        device_map="auto" if use_gpu else None,
    )
    model.eval()

    print(f"[3/3] Generating deep 2000-2026 bilingual dossiers for {len(pending)} economies (atomic checkpoint every country)...", flush=True)
    t_start = time.time()
    for idx, iso in enumerate(pending, 1):
        c_t0 = time.time()
        d = chronic[iso]
        gdelt_items = fetch_gdelt_local_signals(d["name"]) if args.fetch_gdelt else []
        db_news = collect_db_headlines(d["name"], iso)
        prompt = build_prompt(iso, d, gdelt_items, db_news)

        messages = [
            {"role": "system", "content": "You are a precise bilingual economist. Output strict valid JSON only, with no markdown fences and no emojis."},
            {"role": "user", "content": prompt},
        ]
        text_in = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer([text_in], return_tensors="pt").to(model.device)
        with torch.no_grad():
            out_ids = model.generate(
                **inputs,
                max_new_tokens=420,
                temperature=0.25,
                do_sample=True,
                pad_token_id=tokenizer.eos_token_id,
            )
        gen_txt = tokenizer.decode(out_ids[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()

        parsed: Dict[str, Any] = {}
        try:
            s_i = gen_txt.find("{")
            e_i = gen_txt.rfind("}")
            if s_i != -1 and e_i > s_i:
                parsed = json.loads(gen_txt[s_i : e_i + 1])
        except Exception:
            parsed = {}

        existing[iso] = {
            "iso3": iso,
            "name": d["name"],
            "model": args.model,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "inside_story_en": parsed.get("inside_story_en") or " ".join(d.get("pain_points_en", [])),
            "inside_story_ar": parsed.get("inside_story_ar") or " ".join(d.get("pain_points_ar", [])),
            "key_watch_en": parsed.get("key_watch_en", ""),
            "key_watch_ar": parsed.get("key_watch_ar", ""),
            "gdelt_local_signals": gdelt_items[:4],
        }
        _save_checkpoint(args.model, existing)

        dt = time.time() - c_t0
        elapsed = time.time() - t_start
        avg_s = elapsed / idx
        eta_min = ((len(pending) - idx) * avg_s) / 60.0
        status = "JSON OK" if parsed.get("inside_story_en") else "FALLBACK"
        print(
            f"  [{idx:3d}/{len(pending)}] {iso} ({d['name'][:22]:22s}) | {dt:4.1f}s | {status:8s} | ETA {eta_min:4.1f}m",
            flush=True,
        )

    print(f"[OK] All {len(existing)} supercomputer country dossiers saved to {OUT_PATH}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
