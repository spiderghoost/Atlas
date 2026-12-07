"""
ATLAS Admin Telegram Alert Dispatcher
=====================================
Sends concise, zero-emoji Critical/High operational alerts from ATLAS-Director
to configured Admin Telegram chats using the existing ATLAS Telegram bot token.
"""
import os
from pathlib import Path
from typing import Dict, List, Any, Tuple
import requests
from django.conf import settings

from apps.platform_core.models import UserProfile


def _read_env_value(key: str) -> str:
    val = os.getenv(key, "").strip()
    if val:
        return val
    env_path = Path(settings.BASE_DIR) / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() == key:
                    return v.strip().strip('"').strip("'")
    return ""


def get_admin_telegram_config() -> Dict[str, Any]:
    token = _read_env_value("TELEGRAM_BOT_TOKEN")
    bot_username = _read_env_value("TELEGRAM_BOT_USERNAME").lstrip("@")
    env_chat_id = _read_env_value("ATLAS_ADMIN_TELEGRAM_CHAT_ID")
    admin_chat_ids: List[str] = []
    if env_chat_id:
        admin_chat_ids.append(env_chat_id)
    for cid in (
        UserProfile.objects.filter(role="admin")
        .exclude(telegram_chat_id="")
        .values_list("telegram_chat_id", flat=True)
    ):
        c_str = str(cid).strip()
        if c_str and c_str not in admin_chat_ids:
            admin_chat_ids.append(c_str)
    return {
        "bot_configured": bool(token),
        "bot_username": bot_username,
        "admin_chat_ids": admin_chat_ids,
        "ready": bool(token and admin_chat_ids),
    }


def send_admin_telegram_message(text: str, chat_ids: List[str] = None) -> Tuple[int, str]:
    """
    Sends a plain-text alert message to all linked Admin Telegram chats.
    Never raises an unhandled exception so 24/7 cycles remain resilient.
    """
    token = _read_env_value("TELEGRAM_BOT_TOKEN")
    if not token:
        return 0, "TELEGRAM_BOT_TOKEN not configured in environment/.env"

    targets = chat_ids if chat_ids is not None else get_admin_telegram_config()["admin_chat_ids"]
    if not targets:
        return 0, "No Admin Telegram Chat ID linked yet"

    sent = 0
    last_err = ""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for cid in targets:
        try:
            r = requests.post(
                url,
                json={"chat_id": str(cid), "text": text[:3900], "disable_web_page_preview": True},
                timeout=6,
            )
            if r.status_code == 200 and r.json().get("ok"):
                sent += 1
            else:
                last_err = f"HTTP {r.status_code}: {r.text[:140]}"
        except Exception as exc:
            last_err = str(exc)[:140]

    return sent, ("ok" if sent > 0 else (last_err or "Failed to deliver Telegram alert"))


def notify_admin_proposals(proposals: List[Any]) -> int:
    """Sends a compact bundled Telegram alert for newly discovered Critical/High proposals."""
    urgent = [p for p in proposals if p.severity in ("critical", "high") and not p.telegram_notified]
    if not urgent:
        return 0

    lines = [
        f"ATLAS 24/7 Site Coordinator Alert ({len(urgent)} urgent finding{'s' if len(urgent) != 1 else ''})",
        "",
    ]
    for p in urgent[:5]:
        lines.append(f"[{p.severity.upper()}] {p.title_en}")
        lines.append(f"Agent: {p.agent_name} -> {p.sub_agent_name}")
        lines.append(f"Suggested Action: {p.suggested_action_en[:220]}")
        lines.append("")
    lines.append("Review and apply in one click at /admin-panel/")

    sent, _ = send_admin_telegram_message("\n".join(lines).strip())
    if sent > 0:
        for p in urgent[:5]:
            p.telegram_notified = True
            p.save(update_fields=["telegram_notified"])
    return sent
