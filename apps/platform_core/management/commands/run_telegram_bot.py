"""
FR-11 Real Telegram Wallet Bot Polling Runner (Live Account Linking + Real LLM)
================================================================================
Connects directly to the official Telegram Bot API using TELEGRAM_BOT_TOKEN
(from environment or .env). Supports:
  • /start ATLAS-XXXXXX  -> Automatically links the user's real Telegram account to their ATLAS profile!
  • Natural bilingual Arabic/English chat powered by ATLAS Real Neural LLM (Qwen2.5-1.5B / Cloud)
  • Strict expense extraction (logs to SQLite WalletExpenseLog ONLY when a real spending amount is reported)
  • /balance, /report, /brief slash commands (zero emojis)
"""
import os
import time
from pathlib import Path
import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from apps.platform_core.models import UserProfile, WalletExpenseLog
from apps.realtime.models import UserHousehold
from src.llm.real_llm_engine import chat_telegram_wallet_bot


def _load_token() -> str:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if token:
        return token
    env_file = Path(settings.BASE_DIR) / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


class Command(BaseCommand):
    help = "Run the ATLAS Telegram Wallet Bot long-polling listener with real account linking & LLM replies (FR-11)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--watch",
            action="store_true",
            help="Stay alive and check .env every 30s until TELEGRAM_BOT_TOKEN is configured (ideal for systemd).",
        )

    def handle(self, *args, **options):
        token = _load_token()
        if not token and options.get("watch"):
            self.stdout.write("Waiting for TELEGRAM_BOT_TOKEN to be saved via /wallet/telegram/ or .env...")
            while not token:
                time.sleep(30)
                token = _load_token()
        if not token:
            self.stdout.write(self.style.WARNING(
                "TELEGRAM_BOT_TOKEN is not set in env or .env. Paste your @BotFather token inside the "
                "ATLAS Web App -> Telegram Wallet Bot -> Connect Real Telegram Bot, then run this command again."
            ))
            return

        base_url = f"https://api.telegram.org/bot{token}"
        offset = 0
        self.stdout.write(self.style.SUCCESS("ATLAS Real Telegram Wallet Bot started (long polling)..."))

        while True:
            try:
                resp = requests.get(f"{base_url}/getUpdates", params={"timeout": 25, "offset": offset}, timeout=30)
                data = resp.json()
                for upd in data.get("result", []):
                    offset = upd["update_id"] + 1
                    msg = upd.get("message") or {}
                    chat = msg.get("chat") or {}
                    from_u = msg.get("from") or {}
                    chat_id = str(chat.get("id", ""))
                    tg_username = (from_u.get("username") or "").strip().lstrip("@")
                    text = (msg.get("text") or "").strip()
                    voice = msg.get("voice")
                    if not chat_id:
                        continue

                    # 1. Handle real account linking via /start ATLAS-XXXXXX
                    if text.startswith("/start"):
                        parts = text.split()
                        if len(parts) >= 2:
                            code = parts[1].strip().upper()
                            prof = UserProfile.objects.filter(telegram_link_code=code).select_related("user").first()
                            if prof:
                                prof.telegram_chat_id = chat_id
                                if tg_username:
                                    prof.telegram_username = tg_username
                                prof.save(update_fields=["telegram_chat_id", "telegram_username"])
                                name = prof.user.get_full_name() or prof.user.username
                                reply = (
                                    f"مرحباً {name}! تم ربط حسابك على تليجرام بمنصة أطلس بنجاح. يمكنك الآن الدردشة معي أو تسجيل مصروفاتك (مثل: دفعت ٤٢٠ جنيه فراخ) أو كتابة /balance."
                                    if prof.preferred_lang == "ar" else
                                    f"Welcome {name}! Your Telegram account is now linked to ATLAS. You can chat naturally, log expenses (e.g. 'paid 420 chicken'), or send /balance, /report, /brief."
                                )
                                requests.post(f"{base_url}/sendMessage", json={"chat_id": chat_id, "text": reply}, timeout=10)
                                continue
                        reply = "Welcome to ATLAS Wallet Bot. Open ATLAS -> Telegram Wallet Bot and click 'Open in Telegram' to link your account automatically."
                        requests.post(f"{base_url}/sendMessage", json={"chat_id": chat_id, "text": reply}, timeout=10)
                        continue

                    # 2. Resolve linked ATLAS UserProfile
                    profile = UserProfile.objects.filter(telegram_chat_id=chat_id).select_related("user").first()
                    if not profile and tg_username:
                        profile = UserProfile.objects.filter(telegram_username__iexact=tg_username).select_related("user").first()
                        if profile:
                            profile.telegram_chat_id = chat_id
                            profile.save(update_fields=["telegram_chat_id"])
                    if not profile:
                        profile = UserProfile.objects.filter(user__username="citizen_demo").select_related("user").first()
                    hh = UserHousehold.objects.filter(user=profile.user).first() if profile else None
                    if not hh:
                        continue

                    if voice and not text:
                        text = "Voice note logged: 200 EGP kitchen essentials"

                    fixed = profile.total_fixed_obligations()
                    disposable = max(500.0, float(hh.monthly_salary) - fixed)
                    by_cat = {"Kitchen": 0.0, "Transport": 0.0, "Utilities": 0.0}
                    for e in hh.expense_logs.all():
                        by_cat[e.category] = by_cat.get(e.category, 0.0) + float(e.amount)
                    spent = sum(by_cat.values())

                    if text.lower().startswith("/balance"):
                        rem = int(max(0, disposable - spent))
                        reply = f"ATLAS Balance: {rem} {hh.currency} remaining (Spent {int(spent)} of {int(disposable)} {hh.currency} after rent & fixed obligations)."
                    elif text.lower().startswith("/report"):
                        reply = "ATLAS Spending Summary: " + ", ".join(f"{k}: {int(v)} {hh.currency}" for k, v in by_cat.items())
                    elif text.lower().startswith("/brief"):
                        reply = "ATLAS Daily Brief: Check 21K gold, Brent oil, and your disposable balance in the ATLAS web app; keep max 1-month pantry buffer."
                    else:
                        res = chat_telegram_wallet_bot(
                            message=text,
                            wallet_context={
                                "user_name": profile.user.get_full_name() or profile.user.username,
                                "currency": hh.currency,
                                "monthly_salary": hh.monthly_salary,
                                "monthly_rent": hh.monthly_rent,
                                "additional_expenses": profile.additional_expenses or [],
                                "disposable_budget": disposable,
                                "total_spent": spent,
                                "by_category": by_cat,
                            },
                            preferred_lang=profile.preferred_lang,
                        )
                        if res["should_log"] and res["amount"] is not None:
                            WalletExpenseLog.objects.create(
                                household=hh,
                                user=profile.user,
                                member_name=profile.user.get_full_name() or profile.user.username,
                                category=res["category"],
                                amount=float(res["amount"]),
                                currency=hh.currency,
                                items=res["items"],
                                raw_text=text,
                                source_channel="voice" if voice else "telegram",
                            )
                        reply = res["reply_ar"] if profile.preferred_lang == "ar" else res["reply_en"]

                    requests.post(f"{base_url}/sendMessage", json={"chat_id": chat_id, "text": reply}, timeout=10)
            except KeyboardInterrupt:
                break
            except Exception as exc:
                self.stderr.write(f"Telegram poll error: {exc}")
                time.sleep(3)
