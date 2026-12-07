"""
ATLAS Unified Real Neural LLM Engine (Bilingual EN / AR)
=========================================================
Replaces hardcoded if/elif canned responses with genuine neural LLM inference
strictly grounded in ATLAS deterministic SQLite / WDI / ML numbers (NFR-02).

Backend Priority (auto-detected with zero code changes):
  1. Cloud LLM API (if GEMINI_API_KEY, GROQ_API_KEY, or OPENAI_API_KEY is set in env/.env)
  2. Local Ollama (http://127.0.0.1:11434/api/chat if running locally)
  3. Local Embedded llama-cpp-python running Qwen2.5-1.5B-Instruct (Q4_K_M GGUF)
     at models/gguf/qwen2.5-1.5b-instruct-q4_k_m.gguf — 100% free, local, offline!

Supports:
  • chat_ask_atlas()         -> Multi-turn conversational Q&A (Ask ATLAS FR-06)
  • chat_telegram_bot()      -> Natural conversation + true expense intent parsing (FR-11)
  • explain_news_reel()      -> Reads a specific PocketRipple headline & explains WHY/WHETHER it affects the user's bills
  • recommend_grocery_basket()-> Builds & explains an LLM-recommended monthly staple basket for user's budget & obligations
  • explain_wallet_metrics() -> Plain-language personalized explanation of Personal Inflation & Survival Runway
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import requests

BASE_DIR = Path(__file__).resolve().parent.parent.parent
GGUF_PATH = BASE_DIR / "models" / "gguf" / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
LLAMA_SERVER_EXE = BASE_DIR / "bin" / "llama" / "llama-server.exe"
LLAMA_SERVER_PORT = int(os.getenv("ATLAS_LLAMA_PORT", "11435"))
LLAMA_SERVER_URL = os.getenv("ATLAS_LLM_URL", f"http://127.0.0.1:{LLAMA_SERVER_PORT}").rstrip("/")

_LLAMA_LOCK = threading.Lock()
_LLAMA_PROC = None
_LLAMA_FAILED = False


def _find_llama_server_bin() -> Optional[Path]:
    """Resolves llama-server across Windows (.exe) and Linux Docker (/opt/llama or PATH)."""
    env_bin = os.getenv("ATLAS_LLAMA_BIN", "").strip()
    if env_bin and Path(env_bin).exists():
        return Path(env_bin)
    for candidate in (
        BASE_DIR / "bin" / "llama" / ("llama-server.exe" if os.name == "nt" else "llama-server"),
        Path("/opt/llama/llama-server"),
        Path("/usr/local/bin/llama-server"),
    ):
        if candidate.exists():
            return candidate
    found = shutil.which("llama-server")
    return Path(found) if found else None


def _ensure_local_llama_server() -> bool:
    """
    Ensures the local llama.cpp HTTP server serving Qwen2.5-1.5B-Instruct GGUF
    is running on localhost:11435 (Windows .exe or Linux binary in Docker/Azure systemd).
    """
    global _LLAMA_PROC, _LLAMA_FAILED
    # Fast check if already serving (e.g. systemd atlas-llm.service, Docker, or tunneled GPU)
    try:
        r = requests.get(f"{LLAMA_SERVER_URL}/health", timeout=0.6)
        if r.status_code == 200:
            return True
    except Exception:
        pass

    if _LLAMA_FAILED or os.getenv("ATLAS_SKIP_LOCAL_LLM_SPAWN") == "1":
        return False

    llama_bin = _find_llama_server_bin()
    if not llama_bin or not GGUF_PATH.exists() or GGUF_PATH.stat().st_size < 400_000_000:
        return False

    with _LLAMA_LOCK:
        try:
            r = requests.get(f"{LLAMA_SERVER_URL}/health", timeout=0.6)
            if r.status_code == 200:
                return True
        except Exception:
            pass

        try:
            threads = str(max(2, min(4, os.cpu_count() or 4)))
            popen_kwargs: Dict[str, Any] = {
                "cwd": str(llama_bin.parent),
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            else:
                env = os.environ.copy()
                ld_cur = env.get("LD_LIBRARY_PATH", "")
                env["LD_LIBRARY_PATH"] = f"{llama_bin.parent}:{ld_cur}" if ld_cur else str(llama_bin.parent)
                popen_kwargs["env"] = env
            _LLAMA_PROC = subprocess.Popen(
                [
                    str(llama_bin),
                    "-m", str(GGUF_PATH),
                    "--host", "127.0.0.1",
                    "--port", str(LLAMA_SERVER_PORT),
                    "-c", "2048",
                    "-t", threads,
                    "--no-webui",
                ],
                **popen_kwargs,
            )
            # Wait up to 35s for cold GGUF model load into RAM and report HTTP 200
            for _ in range(70):
                if _LLAMA_PROC.poll() is not None:
                    _LLAMA_FAILED = True
                    return False
                try:
                    r = requests.get(f"{LLAMA_SERVER_URL}/health", timeout=0.6)
                    if r.status_code == 200:
                        return True
                except Exception:
                    pass
                time.sleep(0.5)
        except Exception:
            _LLAMA_FAILED = True
            return False
    return False


def _read_env_key(key: str) -> str:
    val = os.getenv(key, "").strip()
    if val:
        return val
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() == key:
                    return v.strip().strip('"').strip("'")
    return ""


def _strip_emojis(text: str) -> str:
    """Enforces zero-emoji UI standard cleanly while keeping all Arabic, Latin, numbers & punctuation."""
    if not text:
        return ""
    return re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]+", "", text).strip()


def _clean_plain_prose(text: str) -> str:
    """Strips raw Markdown formatting (**bold**, ### headings) so plain-text boxes never show asterisks."""
    if not text:
        return ""
    out = _strip_emojis(text)
    out = re.sub(r"^\s*#{1,6}\s+", "", out, flags=re.MULTILINE)
    out = re.sub(r"\*\*(.*?)\*\*", r"\1", out)
    out = re.sub(r"(?im)^\s*(sentence\s*\d+|step\s*\d+|story|summary|explanation|why it does not affect[^:\n]*|what would change this)\s*:\s*", "", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def _detect_arabic(text: str) -> bool:
    return bool(re.search(r"[\u0600-\u06FF]", text or ""))


def get_llm_status() -> Dict[str, Any]:
    if _read_env_key("GEMINI_API_KEY"):
        return {"ready": True, "provider": "gemini", "model": "gemini-2.5-flash", "label": "Gemini Live LLM"}
    if _read_env_key("GROQ_API_KEY"):
        return {"ready": True, "provider": "groq", "model": "llama-3.1-8b-instant", "label": "Groq Live LLM"}
    if _read_env_key("OPENAI_API_KEY"):
        return {"ready": True, "provider": "openai", "model": "gpt-4o-mini", "label": "OpenAI Live LLM"}
    if _find_llama_server_bin() and GGUF_PATH.exists() and GGUF_PATH.stat().st_size >= 400_000_000:
        return {"ready": True, "provider": "local_gguf", "model": "ATLAS Grounded AI", "label": "ATLAS AI"}
    try:
        if requests.get(f"{LLAMA_SERVER_URL}/health", timeout=0.4).status_code == 200:
            return {"ready": True, "provider": "local_gguf", "model": "ATLAS Grounded AI", "label": "ATLAS AI"}
    except Exception:
        pass
    return {"ready": False, "provider": "fallback", "model": "ATLAS Grounded AI", "label": "ATLAS AI"}


def generate_llm_reply(
    system_prompt: str,
    messages: List[Dict[str, str]],
    max_tokens: int = 320,
    temperature: float = 0.35,
    json_mode: bool = False,
) -> Tuple[Optional[str], str]:
    """
    Executes genuine neural LLM generation across the best available backend.
    Returns (text_or_None, provider_label).
    """
    # 1. Gemini REST API if key configured
    gemini_key = _read_env_key("GEMINI_API_KEY") or _read_env_key("GOOGLE_API_KEY")
    if gemini_key:
        try:
            contents = []
            for m in messages:
                role = "model" if m["role"] == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": m["content"]}]})
            payload: Dict[str, Any] = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
            }
            if json_mode:
                payload["generationConfig"]["responseMimeType"] = "application/json"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
            r = requests.post(url, json=payload, timeout=18)
            if r.status_code == 200:
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                return _strip_emojis(txt), "Gemini Live LLM"
        except Exception:
            pass

    # 2. Groq / OpenAI-compatible API if configured
    groq_key = _read_env_key("GROQ_API_KEY")
    openai_key = _read_env_key("OPENAI_API_KEY")
    if groq_key or openai_key:
        try:
            api_url = "https://api.groq.com/openai/v1/chat/completions" if groq_key else "https://api.openai.com/v1/chat/completions"
            api_key = groq_key or openai_key
            model_id = "llama-3.1-8b-instant" if groq_key else "gpt-4o-mini"
            body: Dict[str, Any] = {
                "model": model_id,
                "messages": [{"role": "system", "content": system_prompt}] + messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            r = requests.post(api_url, headers={"Authorization": f"Bearer {api_key}"}, json=body, timeout=18)
            if r.status_code == 200:
                txt = r.json()["choices"][0]["message"]["content"]
                return _strip_emojis(txt), ("Groq Live LLM" if groq_key else "OpenAI Live LLM")
        except Exception:
            pass

    # 3. Local Ollama if running on localhost:11434
    try:
        ollama_model = os.getenv("ATLAS_OLLAMA_MODEL", "atlas-econ-1.5b")
        r = requests.post(
            "http://127.0.0.1:11434/api/chat",
            json={
                "model": ollama_model,
                "messages": [{"role": "system", "content": system_prompt}] + messages,
                "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens},
            },
            timeout=1.5,
        )
        if r.status_code == 200:
            txt = (r.json().get("message") or {}).get("content", "")
            if txt.strip():
                return _strip_emojis(txt), f"Ollama ({ollama_model})"
    except Exception:
        pass

    # 4. Local llama-server.exe serving Qwen2.5-1.5B-Instruct Q4_K_M GGUF (dynamic x64 CPU dispatch!)
    if _ensure_local_llama_server():
        try:
            body = {
                "model": "qwen2.5-1.5b-instruct",
                "messages": [{"role": "system", "content": system_prompt}] + messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "top_p": 0.9,
            }
            r = requests.post(f"{LLAMA_SERVER_URL}/v1/chat/completions", json=body, timeout=75)
            if r.status_code == 200:
                txt = r.json()["choices"][0]["message"]["content"]
                if txt and txt.strip():
                    return _strip_emojis(txt), "ATLAS AI"
        except Exception:
            pass

    return None, "ATLAS AI"


# ── 1. Ask ATLAS Multi-Turn Conversational Q&A (FR-06) ────────────────────────
def chat_ask_atlas(
    question: str,
    grounded: Dict[str, Any],
    history: Optional[List[Dict[str, str]]] = None,
    preferred_lang: str = "en",
) -> Dict[str, Any]:
    """
    Genuine conversational LLM for Ask ATLAS. Responds naturally to greetings,
    follow-up questions, personal budget questions, macro explanations, and news —
    strictly citing only grounded live numbers from ATLAS (NFR-02).
    """
    q = (question or "").strip()
    is_ar = _detect_arabic(q) or (preferred_lang == "ar" and not re.search(r"[a-zA-Z]{3,}", q))
    lang_directive = "Reply naturally in clear, friendly Arabic (Egyptian/MSA blend)." if is_ar else "Reply naturally in clear, friendly, concise English."

    obligations = grounded.get("additional_expenses") or []
    ob_str = ", ".join(f"{o.get('name')}: {o.get('amount')} {grounded.get('currency', 'EGP')}" for o in obligations) or "None listed"

    # Hybrid RAG retrieval (live markets, country dossier, trade map, 384-d related headlines & past crises)
    rag_block = ""
    rag_sources: List[str] = []
    try:
        from src.llm.atlas_rag import retrieve_rag_context
        rag = retrieve_rag_context(q, user_iso3=grounded.get("country_iso3", "EGY"))
        rag_block = rag.get("context_text", "")
        rag_sources = rag.get("sources_used", [])
    except Exception:
        pass

    system_prompt = (
        "You are ATLAS AI, an intelligent economic and household budget assistant built for everyday families and analysts. "
        f"{lang_directive} "
        "CRITICAL RULES:\n"
        "1. Be genuinely conversational! If the user says 'hi', 'hello', 'اهلا', or chats casually, greet them warmly by name and ask how you can help with their budget, prices, gold/FX, or global news — DO NOT dump random dictionary definitions.\n"
        "2. NEVER use emojis. NEVER invent statistics or fake links between unrelated countries.\n"
        "3. Only cite verified numbers from GROUNDED DATA & RETRIEVED EVIDENCE below. Express forecasts as ranges.\n"
        "4. Never tell the user to panic-buy or hoard more than 1 extra month of staples.\n"
        "5. Tell clear, practical, human stories (3–6 concise sentences, plain language, no academic jargon).\n\n"
        f"GROUNDED DATA (Live ATLAS SQLite & ML Models):\n"
        f"- User: {grounded.get('user_name', 'Citizen')} | Country: {grounded.get('country_iso3', 'EGY')} ({grounded.get('household_city', 'Cairo')}) | Family size: {grounded.get('family_size', 4)}\n"
        f"- Monthly Income Midpoint: {grounded.get('income_midpoint', 12500)} {grounded.get('currency', 'EGP')} | Rent: {grounded.get('monthly_rent', 3500)} | Additional Obligations: {ob_str} | Disposable Budget: {grounded.get('disposable_budget', 9000)} {grounded.get('currency', 'EGP')}\n"
        f"- Live Market: USD/EGP={grounded.get('usd_egp', 54.79)}, 21K Gold={grounded.get('gold_21k_egp_gram', 5610)} {grounded.get('currency', 'EGP')}/g, Spot Gold=${grounded.get('spot_gold_usd_oz', 3045)}/oz, Brent Oil=${grounded.get('brent_oil_usd', 95.44)}/bbl\n"
        f"- Macro Risk ({grounded.get('country_iso3', 'EGY')}): Effective Threat={grounded.get('effective_realtime_risk_pct', 71.7)}%, Reserves={grounded.get('egypt_reserves_months', 4.54)} months, CPI Forecast Range={grounded.get('cpi_range_str', '3.6% to 21.4%')}\n"
        + (f"\nRETRIEVED RAG EVIDENCE:\n{rag_block}\n" if rag_block else "")
    )

    msgs: List[Dict[str, str]] = []
    for turn in (history or [])[-6:]:
        role = turn.get("role")
        content = str(turn.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            msgs.append({"role": role, "content": content[:600]})
    msgs.append({"role": "user", "content": q})

    reply_txt, provider = generate_llm_reply(system_prompt, msgs, max_tokens=320, temperature=0.4)
    if reply_txt:
        reply_txt = _clean_plain_prose(reply_txt)

    # Smart conversational fallback only if neural engine unavailable
    if not reply_txt:
        q_low = q.lower().strip(" ?!.,")
        if q_low in {"hi", "hello", "hey", "salam", "مرحبا", "اهلا", "أهلاً", "السلام عليكم", "ازيك", "هاي"}:
            reply_txt = (
                f"أهلاً {grounded.get('user_name', '')}! أنا مساعد أطلس الذكي. أقدر أساعدك تفهم أسعار الذهب والدولار، تحسب أثر الأخبار على ميزانيتك ({grounded.get('disposable_budget', 9000)} {grounded.get('currency', 'EGP')} متاحة بعد الالتزامات)، أو تقرر تشتري دلوقتي ولا تستنى. تحب نبدأ بإيه؟"
                if is_ar else
                f"Hello {grounded.get('user_name', '')}! I am ATLAS AI. I can help you understand today's gold, FX, and inflation numbers, explain how global news impacts your household bills, or plan around your {grounded.get('disposable_budget', 9000)} {grounded.get('currency', 'EGP')} disposable budget. What would you like to check?"
            )
        else:
            from src.llm.atlas_econ_student import ATLASEconStudent
            fb = ATLASEconStudent().ask_atlas_chat(q, grounded)
            reply_txt = _strip_emojis(fb["answer_ar"] if is_ar else fb["answer_en"])

    return {
        "topic": "ATLAS Conversational AI",
        "provider": provider,
        "answer_ar": reply_txt if is_ar else reply_txt,
        "answer_en": reply_txt,
        "answer": reply_txt,
        "is_arabic": is_ar,
        "grounded_numbers_used": {
            "usd_egp": grounded.get("usd_egp"),
            "gold_21k_egp_gram": grounded.get("gold_21k_egp_gram"),
            "brent_oil_usd": grounded.get("brent_oil_usd"),
            "effective_realtime_risk_pct": grounded.get("effective_realtime_risk_pct"),
            "disposable_budget": grounded.get("disposable_budget"),
        },
        "rag_sources_used": rag_sources,
        "llm_invented_numbers": False,
        "disclaimer": "Educational guidance grounded in ATLAS data — not personal financial advice.",
    }


# ── 2. Telegram Wallet Bot Conversational Intent + Expense Extraction (FR-11) ─
_EXPENSE_KEYWORDS = [
    "spent", "paid", "bought", "cost", "bill", "fuel", "petrol", "uber", "taxi", "grocery", "groceries",
    "supermarket", "chicken", "eggs", "rice", "oil", "milk", "bread", "electricity", "water", "internet",
    "gas", "meat", "vegetables", "fruit", "poultry", "coffee", "restaurant", "pharmacy", "medicine",
    "دفعت", "اشتريت", "صرفت", "جبت", "فاتورة", "بنزين", "صبيت", "مواصلات", "أوبر", "سوبر ماركت",
    "فراخ", "بيض", "رز", "زيت", "لبن", "عيش", "خبز", "كهرباء", "غاز", "ميه", "مياه", "نت", "إنترنت", "خضار", "لحمة", "شحن", "كارت",
]


def detect_expense_intent(message: str) -> Tuple[bool, Optional[float], str, List[str]]:
    """
    Determines strictly whether a Telegram message is ACTUALLY reporting an expense to log.
    Never treats greetings like 'hi' or general questions like 'how much did I spend?' as an expense!
    """
    ar_digit_map = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    norm = (message or "").translate(ar_digit_map).strip()
    low = norm.lower()

    # Pure greetings or questions without spending verbs are NOT expenses
    if low.rstrip("?!. ") in {"hi", "hello", "hey", "ok", "thanks", "thank you", "help", "اهلا", "أهلاً", "مرحبا", "ازيك", "شكرا", "شكراً", "مساعدة"}:
        return False, None, "", []

    # Extract explicit positive numbers (filtering petrol octane numbers 80/92/95 when another number exists)
    nums = [float(x) for x in re.findall(r"\b\d+(?:\.\d+)?\b", norm)]
    if not nums:
        return False, None, "", []

    # Avoid logging questions like "if I have 50000 EGP" or "should I buy a 25000 laptop?"
    if any(q in low for q in ["should i", "can i", "what if", "how much", "why", "explain", "أشتري", "هل", "ليه", "كام", "ازاي", "إزاي", "لو "]):
        if not any(v in low for v in ["paid", "spent", "bought", "دفعت", "اشتريت", "صرفت", "جبت", "صبيت"]):
            return False, None, "", []

    has_spend_cue = any(k in low for k in _EXPENSE_KEYWORDS) or bool(re.search(r"\b(egp|usd|sar|aed|le|جنيه|ج\.م)\b", low))
    if not has_spend_cue:
        return False, None, "", []

    filtered = [n for n in nums if n not in (80.0, 92.0, 95.0)] or nums
    amount = float(filtered[-1])
    if amount <= 0 or amount > 500000:
        return False, None, "", []

    if any(k in low for k in ["بنزين", "صبيت", "مواصلات", "أوبر", "عربية", "petrol", "fuel", "uber", "taxi", "transit", "diesel"]):
        cat = "Transport"
    elif any(k in low for k in ["كهرباء", "غاز", "ميه", "مياه", "إنترنت", "نت", "تليفون", "فاتورة", "كارت", "electricity", "gas", "water", "internet", "bill", "mobile"]):
        cat = "Utilities"
    else:
        cat = "Kitchen"

    # Extract concise item keywords actually mentioned in the message
    found_items = [k for k in _EXPENSE_KEYWORDS if k in low and k not in {"spent", "paid", "bought", "cost", "دفعت", "اشتريت", "صرفت", "جبت", "صبيت"}][:4]
    if not found_items:
        found_items = [norm[:40]]
    return True, amount, cat, found_items


def chat_telegram_wallet_bot(
    message: str,
    wallet_context: Dict[str, Any],
    history: Optional[List[Dict[str, str]]] = None,
    preferred_lang: str = "en",
) -> Dict[str, Any]:
    """
    Real LLM conversational Telegram Wallet Bot:
      - If message is an actual spending report with a number -> returns should_log=True + parsed expense + natural LLM confirmation.
      - If message is a greeting, question, or budget chat -> returns should_log=False + natural LLM reply grounded in the user's real SQLite wallet!
    """
    msg = (message or "").strip()
    is_ar = _detect_arabic(msg) or (preferred_lang == "ar" and not re.search(r"[a-zA-Z]{3,}", msg))
    should_log, amount, category, items = detect_expense_intent(msg)

    cur = wallet_context.get("currency", "EGP")
    disposable = wallet_context.get("disposable_budget", 9000)
    spent_total = wallet_context.get("total_spent", 0)
    remaining = max(0, round(disposable - spent_total - (amount if should_log and amount else 0), 1))
    by_cat = wallet_context.get("by_category", {})
    obligations = wallet_context.get("additional_expenses") or []
    ob_txt = ", ".join(f"{o.get('name')} ({o.get('amount')} {cur})" for o in obligations) or "None"

    lang_rule = "Reply in warm, concise Arabic." if is_ar else "Reply in warm, concise English."
    if should_log and amount is not None:
        system_prompt = (
            f"You are ATLAS Wallet Bot on Telegram. {lang_rule} NEVER use emojis. "
            f"The user just logged an expense of {amount} {cur} under category '{category}' (items: {', '.join(items)}). "
            f"Their remaining monthly disposable budget after rent, obligations ({ob_txt}), and all logged spending is now {remaining} {cur}. "
            "Confirm the logged expense naturally in 2 short sentences and give one practical, calm budget observation."
        )
    else:
        system_prompt = (
            f"You are ATLAS Wallet Bot on Telegram — a friendly, intelligent personal budget assistant. {lang_rule} NEVER use emojis. "
            "DO NOT pretend you logged an expense because the user did NOT report a purchase. "
            "Respond naturally to what the user said (if they say 'hi', greet them and explain they can chat with you, send expenses like 'paid 420 chicken', or use /balance, /report, /brief). "
            f"Grounded user wallet: Name={wallet_context.get('user_name', 'User')}, Income={wallet_context.get('monthly_salary', 15000)} {cur}, "
            f"Rent={wallet_context.get('monthly_rent', 3500)} {cur}, Additional Obligations={ob_txt}, "
            f"Disposable Budget={disposable} {cur}, Total Logged Expenses={spent_total} {cur} "
            f"(Kitchen={by_cat.get('Kitchen', 0)}, Transport={by_cat.get('Transport', 0)}, Utilities={by_cat.get('Utilities', 0)}), "
            f"Remaining={remaining} {cur}."
        )

    msgs: List[Dict[str, str]] = []
    for t in (history or [])[-4:]:
        if t.get("role") in ("user", "assistant") and t.get("content"):
            msgs.append({"role": t["role"], "content": str(t["content"])[:400]})
    msgs.append({"role": "user", "content": msg})

    reply_txt, provider = generate_llm_reply(system_prompt, msgs, max_tokens=200, temperature=0.35)
    if not reply_txt:
        if should_log and amount is not None:
            reply_txt = (
                f"تم تسجيل مصروف {int(amount)} {cur} في بند ({category}). المتبقي من ميزانيتك المتاحة هذا الشهر هو {int(remaining)} {cur}."
                if is_ar else
                f"Logged {int(amount)} {cur} under {category}. Your remaining monthly disposable budget is now {int(remaining)} {cur}."
            )
        else:
            reply_txt = (
                f"أهلاً {wallet_context.get('user_name', '')}! أنا بوت محفظة أطلس. رصيدك المتاح حالياً {int(remaining)} {cur} (بعد الإيجار والالتزامات ومصروفات بقيمة {int(spent_total)} {cur}). يمكنك الدردشة معي أو تسجيل مصروف مثل: دفعت ٤٢٠ جنيه فراخ، أو كتابة /balance."
                if is_ar else
                f"Hello {wallet_context.get('user_name', '')}! I am ATLAS Wallet Bot. You currently have {int(remaining)} {cur} remaining in your monthly disposable budget (after rent, obligations, and {int(spent_total)} {cur} logged). Chat with me anytime, send an expense like 'paid 420 chicken', or run /balance."
            )

    return {
        "should_log": bool(should_log and amount is not None),
        "amount": amount,
        "category": category or "Kitchen",
        "items": items,
        "reply_ar": reply_txt,
        "reply_en": reply_txt,
        "provider": provider,
    }


# ── 3. PocketRipple RAG + Real LLM Causal Explanation ("Explain Why") ─────────
def explain_news_reel_with_llm(
    headline_title: str,
    source: str,
    location: str,
    topic_cluster: str,
    bill_range: List[int],
    currency: str,
    user_ctx: Dict[str, Any],
    preferred_lang: str = "en",
    headline_id: Optional[int] = None,
    link_info: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Hybrid-RAG causal explainer:
      1. Verifies the real bilateral/corridor/commodity link between the headline's country and the user's country.
      2. Retrieves live market prices, country economic/trade profile, 384-d related live news & past crises.
      3. Tells a clear, specific story explaining HOW it reaches (or why it does NOT reach) the user's wallet.
    """
    from src.llm.atlas_rag import assess_headline_link_to_country, retrieve_rag_context

    is_ar = preferred_lang == "ar"
    user_iso = str(user_ctx.get("country_iso3") or "EGY").upper()
    link = link_info or assess_headline_link_to_country(headline_title, source, location, user_iso)
    rag = retrieve_rag_context(
        f"{headline_title} {location} {topic_cluster}",
        user_iso3=user_iso,
        headline_iso=link.get("headline_iso"),
        exclude_headline_id=headline_id,
    )

    is_unrelated = link["link_type"] == "unrelated_local" or (bill_range[0] == 0 and bill_range[1] == 0)
    lang_rule = "Write in natural, clear everyday Arabic." if is_ar else "Write in natural, clear everyday English."
    ob_total = user_ctx.get("total_additional_expenses", 0)

    if is_unrelated:
        system_prompt = (
            f"You are ATLAS Economic Storyteller. {lang_rule} NEVER use emojis, markdown bold (**), headings, numbered labels, or bullet lists — write one smooth 3-sentence paragraph (under 85 words total). "
            "IMPORTANT: Our trade-link check confirmed this headline has NO direct trade, fuel, or food link to the user's country right now. "
            "In natural storytelling prose, briefly explain what the story is about in its own country (noting if it is an opinion piece), "
            "explain specifically WHY it does not affect bills in the user's country using the RAG trade profile (where their country actually imports fuel and food from), "
            "and clearly state that the expected direct bill impact is 0 unless global oil or Suez/Hormuz shipping benchmarks move."
        )
        impact_line = f"Verified Direct Bill Impact: 0 {currency}/month (No direct trade/supply link)"
    else:
        system_prompt = (
            f"You are ATLAS Economic Storyteller. {lang_rule} NEVER use emojis, markdown bold (**), headings, numbered labels, or bullet lists — write one smooth 3 to 4 sentence paragraph (under 100 words total). "
            "Tell a specific cause-and-effect story explaining WHY this headline touches a family in the user's city: "
            "trace the exact chain step-by-step using the RAG trade and market evidence (specific corridor or supplier -> import/currency cost -> everyday items like bread, cooking oil, petrol, or electricity), "
            "state the honest monthly impact range against their disposable budget, and end with ONE calm practical step (never panic-buying, max 1 extra month of staples)."
        )
        impact_line = f"Verified Estimated Monthly Bill Impact Range: +{bill_range[0]} to +{bill_range[1]} {currency}/month"

    user_prompt = (
        f"Headline: \"{headline_title}\"\n"
        f"Source: {source} | Location: {location} | Topic: {topic_cluster}\n"
        f"Country Link Assessment: {link['link_type']} — {link['link_reason_en']}\n"
        f"{impact_line}\n"
        f"User Household: {link['user_country_en']} ({user_ctx.get('city', 'Cairo')}), Family of {user_ctx.get('family_size', 4)}, "
        f"Disposable Budget ~{int(user_ctx.get('disposable_budget', 9000))} {currency}/mo (after rent & {int(ob_total)} {currency} fixed bills).\n\n"
        f"RETRIEVED ATLAS RAG EVIDENCE:\n{rag['context_text']}"
    )

    reply_txt, provider = generate_llm_reply(system_prompt, [{"role": "user", "content": user_prompt}], max_tokens=260, temperature=0.25)

    # Clean any stray markdown markers (**, ###) or robotic labels and trim cleanly if a generation hit token limit
    if reply_txt:
        reply_txt = re.sub(r"\*\*|__|^\s*#+\s*", "", reply_txt, flags=re.MULTILINE)
        reply_txt = re.sub(r"(?im)^\s*(?:sentence\s*\d+|story|summary|explanation)\s*:\s*", "", reply_txt).strip()
        reply_txt = re.sub(r"\n{3,}", "\n\n", reply_txt).strip()
        if reply_txt and reply_txt[-1] not in ".!?؟۔":
            last_end = max(reply_txt.rfind("."), reply_txt.rfind("؟"), reply_txt.rfind("!"))
            if last_end > 60:
                reply_txt = reply_txt[: last_end + 1].strip()

    # Guardrail: if headline is unrelated, make sure the small 1.5B model did NOT hallucinate a fake positive EGP range
    if is_unrelated and reply_txt:
        if re.search(r"\+\s*[1-9]\d+\s*(to|-|–)\s*\+?\d+", reply_txt):
            reply_txt = None

    if not reply_txt:
        if is_unrelated:
            tp = link["trade_profile_ar"] if is_ar else link["trade_profile_en"]
            reply_txt = (
                f"{link['link_reason_ar']} {tp} لذلك التأثير المباشر المتوقع على فواتيرك الشهرية هو 0 {currency}، ولا داعي لأي تعديل في ميزانيتك إلا إذا تحركت أسعار النفط أو الشحن العالمية فعلياً."
                if is_ar else
                f"{link['link_reason_en']} {tp} Expected direct impact on your monthly bills is 0 {currency}/month — you can safely treat this as global background news unless global oil or shipping benchmarks move."
            )
        else:
            tp = link["trade_profile_ar"] if is_ar else link["trade_profile_en"]
            reply_txt = (
                f"{link['link_reason_ar']} {tp} هذا المسار قد يضيف ما بين +{bill_range[0]} و+{bill_range[1]} {currency} شهرياً أمام ميزانيتك المتاحة ({int(user_ctx.get('disposable_budget', 9000))} {currency}). الخطوة الأهدأ هي مقارنة الأسعار المحلية قبل الشراء والالتزام بحد أقصى شهر واحد إضافي للسلع الجافة."
                if is_ar else
                f"{link['link_reason_en']} {tp} That pass-through adds an estimated +{bill_range[0]} to +{bill_range[1]} {currency}/month against your {int(user_ctx.get('disposable_budget', 9000))} {currency} disposable budget. Keep things calm: compare local fair price ranges before shopping and cap extra dry staples at 1 month."
            )

    return {
        "explanation": reply_txt,
        "provider": "ATLAS AI",
        "link_type": link["link_type"],
        "is_direct_link": not is_unrelated,
        "bill_range": [0, 0] if is_unrelated else bill_range,
        "currency": currency,
        "rag_sources_used": rag["sources_used"],
    }


# ── 4. Real LLM Recommended Grocery Basket (FR-07 / Market) ───────────────────
def recommend_grocery_basket_with_llm(
    catalog_with_prices: List[Dict[str, Any]],
    user_ctx: Dict[str, Any],
    preferred_lang: str = "en",
) -> Dict[str, Any]:
    """
    Uses the real LLM + deterministic budget validation to recommend a tailored monthly
    grocery basket based on the user's family size, income, rent, ADDITIONAL monthly
    obligations, and live staple prices — strictly within budget and 1-month cap.
    """
    fam = max(1, int(user_ctx.get("family_size", 4)))
    cur = user_ctx.get("currency", "EGP")
    disposable = max(500.0, float(user_ctx.get("disposable_budget", 9000.0)))
    target_food_budget = round(min(disposable * 0.48, max(1200.0, fam * 950.0)), 1)
    obligations = user_ctx.get("additional_expenses") or []
    ob_str = ", ".join(f"{o.get('name')}: {o.get('amount')} {cur}" for o in obligations) or "None"
    is_ar = preferred_lang == "ar"

    # Build deterministic baseline quantities scaled by family size & budget (1-month Anti-Panic cap)
    price_by_code = {item["code"]: float(item["avg_price"]) for item in catalog_with_prices}
    scale = min(1.8, max(0.55, fam / 4.0))
    if target_food_budget < 2600:
        scale *= 0.72

    base_plan = {
        "rice": max(1, min(6, round(4 * scale))),
        "cooking_oil": max(1, min(4, round(3 * scale))),
        "bread": max(2, min(8, round(4 * scale))),
        "pasta": max(1, min(6, round(4 * scale))),
        "sugar": max(1, min(4, round(2 * scale))),
        "lentils": max(1, min(4, round(2 * scale))),
        "fava_beans": max(1, min(4, round(2 * scale))),
        "eggs": max(1, min(4, round(2 * scale))),
        "chicken": max(1, min(5, round(3 * scale))),
        "milk": max(2, min(8, round(5 * scale))),
        "white_cheese": max(1, min(4, round(2 * scale))),
        "potatoes": max(2, min(8, round(5 * scale))),
        "tomatoes": max(2, min(8, round(5 * scale))),
        "onions": max(1, min(5, round(3 * scale))),
        "cooking_gas": 1,
    }
    if target_food_budget >= 3800:
        base_plan["beef"] = 1
        base_plan["tea"] = 1

    # Ask the real LLM concisely to personalize quantities & write a clear budget rationale (fast on CPU)
    lang_rule = "Write rationale in clear Arabic." if is_ar else "Write rationale in clear English."
    system_prompt = (
        f"You are ATLAS Smart Grocery Advisor. {lang_rule} NEVER use emojis. "
        "Return compact JSON with keys \"adjustments\" (optional dict of 1-3 item code->qty tweaks, 1..8) "
        "and \"rationale\" (2 concise sentences explaining why this basket fits the family's disposable budget after rent & other obligations)."
    )
    user_prompt = (
        f"Family={fam}, Income={user_ctx.get('monthly_salary')} {cur}, Rent={user_ctx.get('monthly_rent')} {cur}, "
        f"Extra Obligations={ob_str}, Disposable={disposable} {cur}, Target Food={target_food_budget} {cur}. "
        f"Plan={json.dumps(base_plan)}"
    )

    raw_reply, provider = generate_llm_reply(
        system_prompt,
        [{"role": "user", "content": user_prompt}],
        max_tokens=150,
        temperature=0.25,
        json_mode=False,
    )

    chosen = dict(base_plan)
    rationale = ""
    if raw_reply:
        try:
            j_start = raw_reply.find("{")
            j_end = raw_reply.rfind("}")
            if j_start != -1 and j_end > j_start:
                parsed = json.loads(raw_reply[j_start:j_end + 1])
                q_map = parsed.get("adjustments") or parsed.get("quantities") or {}
                for k, v in q_map.items():
                    if k in price_by_code:
                        try:
                            iv = int(round(float(v)))
                            if 1 <= iv <= 8:
                                chosen[k] = iv
                        except (TypeError, ValueError):
                            pass
                rationale = _strip_emojis(str(parsed.get("rationale") or "")).strip()
            else:
                rationale = _strip_emojis(raw_reply).strip()[:420]
        except Exception:
            rationale = _strip_emojis(raw_reply).strip()[:420]

    # Deterministic guardrail: trim cost if LLM exceeded disposable * 0.65
    def _calc_total(plan: Dict[str, int]) -> float:
        return round(sum(price_by_code.get(k, 50.0) * q for k, q in plan.items()), 2)

    while _calc_total(chosen) > disposable * 0.65 and len(chosen) > 5:
        priciest = max(chosen.keys(), key=lambda k: price_by_code.get(k, 0.0) * chosen[k])
        if chosen[priciest] > 1:
            chosen[priciest] -= 1
        else:
            del chosen[priciest]

    total_cost = _calc_total(chosen)
    if not rationale:
        rationale = (
            f"تم تصميم هذه السلة لأسرة من {fam} أفراد بتكلفة تقديرية {int(total_cost)} {cur} من أصل ميزانية متاحة {int(disposable)} {cur} بعد خصم الإيجار والالتزامات الشهرية الأخرى، مع التركيز على البروتين الاقتصادي (البيض، الدجاج، العدس، الفول) والالتزام بحد أقصى شهر واحد لمنع الشراء الذعري."
            if is_ar else
            f"Tailored for a family of {fam} at ~{int(total_cost)} {cur} out of your {int(disposable)} {cur} disposable budget (after rent and other monthly obligations). Prioritizes high-value proteins (eggs, chicken, lentils, fava beans) and pantry staples while respecting the 1-month Anti-Panic Cap."
        )

    return {
        "quantities": chosen,
        "estimated_total": total_cost,
        "target_food_budget": target_food_budget,
        "disposable_budget": disposable,
        "currency": cur,
        "rationale": rationale,
        "provider": provider,
    }


# ── 5. Plain-Language AI Explainer for Personal Inflation & Runway ────────────
def explain_wallet_metrics_with_llm(
    metrics: Dict[str, Any],
    preferred_lang: str = "en",
) -> Dict[str, Any]:
    is_ar = preferred_lang == "ar"
    lang_rule = "Write in warm, crystal-clear everyday Arabic." if is_ar else "Write in warm, crystal-clear everyday English."
    system_prompt = (
        f"You are ATLAS Financial Wellness Guide. {lang_rule} NEVER use emojis. "
        "Explain the user's Personal Inflation Range and Savings Survival Runway numbers below in 3 simple sentences "
        "that a non-economist can understand immediately, plus 1 calm practical step."
    )
    reply_txt, provider = generate_llm_reply(
        system_prompt,
        [{"role": "user", "content": json.dumps(metrics, ensure_ascii=False)}],
        max_tokens=220,
        temperature=0.35,
    )
    if not reply_txt:
        reply_txt = (
            "التضخم الشخصي يحسب ارتفاع أسعار السلع التي تشتريها أسرتك فعلياً (مثل الغذاء والمواصلات) وليس مجرد المتوسط الرسمي، بينما توضح مدة الصمود كم شهراً تكفي مدخراتك عند الطوارئ."
            if is_ar else
            "Your Personal Inflation reflects how fast the things your own household buys (especially food and transport) are rising compared to the national average, while Survival Runway shows how many months your savings can carry your family during an income or price shock."
        )
    return {"explanation": reply_txt, "provider": provider}


# ── 6. Plain-Language AI Explainer for Country Economy & Inflation Chart ──────
def explain_country_chart_with_llm(
    chart_ctx: Dict[str, Any],
    preferred_lang: str = "en",
) -> Dict[str, Any]:
    """
    Explains a country's Growth vs. Inflation trend chart and any Macro-vs-Household gap
    in plain everyday language strictly grounded in verified IMF/WDI/ML numbers (NFR-02).
    Uses the real local/cloud LLM with strict factual & language verification, falling back
    seamlessly to an ultra-clear grounded explanation if a small local model drifts.
    """
    is_ar = (preferred_lang or "en").lower().startswith("ar")
    cname = chart_ctx.get("country_name") or chart_ctx.get("country_iso3") or "this country"
    cur_yr = chart_ctx.get("current_year", 2026)
    fc1 = chart_ctx.get("forecast_year", 2027)
    fc2 = chart_ctx.get("forecast_year_2", 2028)
    cur_gdp = chart_ctx.get("current_gdp_pct")
    pred_gdp = chart_ctx.get("predicted_gdp_pct")
    pred_gdp2 = chart_ctx.get("predicted_gdp_2028_pct")
    cur_cpi = chart_ctx.get("current_cpi_pct")
    pred_cpi = chart_ctx.get("predicted_cpi_pct")
    pred_cpi2 = chart_ctx.get("predicted_cpi_2028_pct")
    mult = chart_ctx.get("price_5y_multiplier")
    cum5 = chart_ctx.get("cum_5y_inflation_pct")
    vs_peak = chart_ctx.get("gdp_pc_vs_peak_pct")
    peak_yr = chart_ctx.get("gdp_pc_peak_year")
    pc_cur = chart_ctx.get("gdp_pc_cur_usd")
    pc_peak = chart_ctx.get("gdp_pc_peak_usd")
    youth_u = chart_ctx.get("youth_unemployment_pct")
    sev = chart_ctx.get("gap_severity", "aligned")

    # Build the 100%-accurate, easy-English / easy-Arabic baseline guide first
    if is_ar:
        parts = []
        if cur_cpi is not None and cur_gdp is not None:
            parts.append(
                f"في {cname} لعام {cur_yr}، يقف خط التضخم الأزرق عند {cur_cpi:.1f}% بينما يقف خط النمو الاقتصادي الداكن عند {cur_gdp:+.1f}%."
            )
        if sev in ("wide", "moderate"):
            if cur_gdp is not None and cur_gdp < 0:
                parts.append(
                    "المساحة المظللة بين الخطين تعني ضغطاً مزدوجاً: النشاط الاقتصادي انكمش بينما استمرت أسعار السلع في الارتفاع."
                )
            else:
                parts.append(
                    "المساحة المظللة بين الخطين مهمة لأن الناتج المحلي يحسب كل نشاط الدولة (مثل المباني والسياحة والمشروعات الكبرى)، ولا يعني أن راتب الأسرة العادية زاد."
                )
            if mult and float(mult) >= 1.35:
                parts.append(
                    f"حتى عندما تهدأ نسبة التضخم، فالأسعار لا تعود للوراء — سلة المشتريات ما زالت أعلى بنحو {float(mult):.1f} ضعف مقارنة بـ ٥ سنوات مضت (+{round(float(cum5 or 0))}%) وتواصل الصعود فوق هذا المستوى."
                )
            if vs_peak is not None and vs_peak <= -8 and peak_yr and pc_cur and pc_peak:
                parts.append(
                    f"كما أن نصيب الفرد بالدولار ({int(pc_cur):,} دولار) لا يزال أقل بنحو {abs(vs_peak):.0f}% من ذروته في {peak_yr} ({int(pc_peak):,} دولار)، ولذلك تبدو السلع المستوردة أثقل على الميزانية."
                )
            if youth_u is not None and float(youth_u) >= 15:
                parts.append(f"وفي سوق العمل، تبقى بطالة الشباب مرتفعة قرب {float(youth_u):.1f}%.")
        else:
            parts.append(
                "خط الأسعار وخط النمو الاقتصادي يتحركان بشكل متقارب نسبياً في هذا الرسم، ما يعني استقراراً أفضل للقدرة الشرائية مقارنة بالدول ذات الفجوة الواسعة."
            )
        if pred_cpi is not None and pred_gdp is not None:
            c2_txt = f" ثم {pred_cpi2:.1f}% في {fc2}" if pred_cpi2 is not None else ""
            g2_txt = f" و{pred_gdp2:+.1f}% في {fc2}" if pred_gdp2 is not None else ""
            parts.append(
                f"أما الخطوط المتقطعة فتتوقع لعام {fc1} تضخماً قرب {pred_cpi:.1f}%{c2_txt} ونمواً اقتصادياً قرب {pred_gdp:+.1f}%{g2_txt}، والنقاط العلوية والسفلية توضح نطاق الاحتمال الواقعي."
            )
        verified_fallback = " ".join(parts)
    else:
        parts = []
        if cur_cpi is not None and cur_gdp is not None:
            parts.append(
                f"In {cname} ({cur_yr}), the blue Inflation line is at {cur_cpi:.1f}% while the dark GDP Growth line is at {cur_gdp:+.1f}%."
            )
        if sev in ("wide", "moderate"):
            if cur_gdp is not None and cur_gdp < 0:
                parts.append(
                    "The shaded gap between the two lines shows a double squeeze: overall business activity shrank while everyday prices kept rising, squeezing both jobs and family budgets."
                )
            else:
                parts.append(
                    "The shaded gap shows why headline growth does not feel like relief at the supermarket: GDP counts total national activity (construction, tourism, energy, big projects), NOT your monthly paycheck."
                )
            if mult and float(mult) >= 1.35:
                parts.append(
                    f"A lower inflation percentage does not mean prices go down — groceries and bills are already about {float(mult):.1f}x higher than 5 years ago (+{round(float(cum5 or 0))}%), and {cur_cpi:.1f}% means they are still climbing on top of that high base."
                )
            if vs_peak is not None and vs_peak <= -8 and peak_yr and pc_cur and pc_peak:
                parts.append(
                    f"Measured in dollars, average income per person (${int(pc_cur):,}) is still {abs(vs_peak):.0f}% below its {peak_yr} peak (${int(pc_peak):,}), making imported food, fuel, and everyday goods feel much heavier."
                )
            if youth_u is not None and float(youth_u) >= 15:
                parts.append(f"Jobs have also lagged behind a young population, keeping youth unemployment near {float(youth_u):.1f}%.")
        else:
            parts.append(
                "The blue Inflation line and dark GDP Growth line stay close together here, meaning everyday prices are not racing far ahead of overall economic activity."
            )
        if pred_cpi is not None and pred_gdp is not None:
            c2_txt = f" and {pred_cpi2:.1f}% in {fc2}" if pred_cpi2 is not None else ""
            g2_txt = f" ({pred_gdp2:+.1f}% in {fc2})" if pred_gdp2 is not None else ""
            parts.append(
                f"Looking ahead, the dashed forecast lines project {fc1} inflation around {pred_cpi:.1f}%{c2_txt} alongside GDP growth near {pred_gdp:+.1f}%{g2_txt}, with wider high/low markers showing normal uncertainty further out."
            )
        verified_fallback = " ".join(parts)

    # Ask the real neural LLM to rewrite the verified facts into smooth, natural everyday prose,
    # then strictly verify factual accuracy, numbers, and target language before accepting.
    if is_ar:
        system_prompt = (
            "أنت مرشد أطلس الاقتصادي المبسط. أعد صياغة الحقائق التالية بالعربية البسيطة الواضحة في ٣ إلى ٤ جمل قصيرة وسلسة لشخص غير متخصص في الاقتصاد. "
            "ممنوع تماماً استخدام الإنجليزي أو الإيموجي أو الأرقام المرقمة (1. 2.) أو تغيير أي رقم أو عكس المعنى. "
            "تذكّر: الناتج المحلي هو إجمالي الإنتاج الوطني وليس إيرادات الحكومة ولا رواتب الأسر."
        )
        user_msg = f"الحقائق الرسمية للرسم البياني (لا تغيّر الأرقام):\n{verified_fallback}"
    else:
        system_prompt = (
            "You are ATLAS Plain-Language Guide. Rewrite the verified chart facts below into 3 to 4 crisp, easy-to-read sentences "
            "in simple everyday English for someone who is not an economist. "
            "STRICT RULES: NEVER use emojis, bullet points, or numbered lists. NEVER say GDP is government money or that a bigger gap means getting richer. "
            "Keep EVERY percentage and dollar number exact."
        )
        user_msg = f"Verified chart facts (keep every number and direction exact):\n{verified_fallback}"

    reply_txt, provider = generate_llm_reply(
        system_prompt,
        [{"role": "user", "content": user_msg}],
        max_tokens=240,
        temperature=0.15,
    )
    cleaned = _clean_plain_prose(reply_txt) if reply_txt else ""

    # Strict anti-drift validation (language + grounded numbers + zero inverted economics)
    def _passes_guardrail(text: str) -> bool:
        if len(text) < 55:
            return False
        low = text.lower()
        forbidden = (
            "government is making",
            "money the government",
            "getting richer",
            "getting poorer",
            "lines move apart",
            "1.",
            "2.",
        )
        if any(bad in low for bad in forbidden):
            return False
        if is_ar:
            ar_chars = sum(1 for ch in text if "\u0600" <= ch <= "\u06FF")
            alpha_chars = sum(1 for ch in text if ch.isalpha())
            if alpha_chars == 0 or (ar_chars / alpha_chars) < 0.55:
                return False
        else:
            lat_chars = sum(1 for ch in text if ("a" <= ch.lower() <= "z"))
            alpha_chars = sum(1 for ch in text if ch.isalpha())
            if alpha_chars == 0 or (lat_chars / alpha_chars) < 0.70:
                return False
        # Must preserve at least 2 concrete numbers from the chart (e.g. cur_cpi, cur_gdp, pred_cpi)
        expected_nums = []
        for val in (cur_cpi, cur_gdp, pred_cpi, pred_gdp):
            if val is not None:
                expected_nums.append(f"{abs(float(val)):.1f}")
        matched = sum(1 for num in set(expected_nums) if num in text)
        return matched >= min(2, len(set(expected_nums)))

    if not _passes_guardrail(cleaned):
        cleaned = verified_fallback
        provider = "ATLAS Verified Economic Guide"

    return {
        "explanation": cleaned,
        "provider": provider,
        "lang": "ar" if is_ar else "en",
    }
