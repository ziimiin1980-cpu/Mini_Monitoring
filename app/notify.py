"""Отправка уведомлений в Telegram."""

import html
import logging
from datetime import datetime

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
REQUEST_TIMEOUT = 10


def notifications_enabled() -> bool:
    return bool(settings.telegram_bot_token and settings.telegram_chat_id)


def _send(text: str) -> bool:
    """Отправляет сообщение боту. Никогда не выбрасывает исключений."""
    if not notifications_enabled():
        return False

    url = f"{TELEGRAM_API}/bot{settings.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": settings.telegram_chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        response = httpx.post(url, json=payload, timeout=REQUEST_TIMEOUT)
    except Exception as exc:  # сеть, DNS, таймаут
        # Токен в текст ошибки не попадает — только адрес API
        logger.warning("Не удалось отправить уведомление в Telegram: %s", exc)
        return False

    if response.status_code != 200:
        logger.warning(
            "Telegram ответил кодом %s: %s",
            response.status_code,
            response.text[:200],
        )
        return False

    return True


def format_failure(
    title: str,
    subtitle: str | None,
    failures: int,
    error: str | None,
    moment: datetime,
) -> str:
    lines = [f"🔴 <b>Проблема:</b> {html.escape(title)}"]
    if subtitle:
        lines.append(html.escape(subtitle))
    lines.append(f"Проверка не прошла {failures} раза подряд")
    if error:
        lines.append(f"Ошибка: {html.escape(error)}")
    lines.append(f"Время: {moment:%d.%m.%Y %H:%M}")
    return "\n".join(lines)


def format_reminder(
    title: str,
    subtitle: str | None,
    failures: int,
    error: str | None,
    moment: datetime,
) -> str:
    lines = [f"🔴 <b>Всё ещё недоступно:</b> {html.escape(title)}"]
    if subtitle:
        lines.append(html.escape(subtitle))
    lines.append(f"Ошибок подряд: {failures}")
    if error:
        lines.append(f"Ошибка: {html.escape(error)}")
    lines.append(f"Время: {moment:%d.%m.%Y %H:%M}")
    return "\n".join(lines)


def format_recovery(
    title: str,
    subtitle: str | None,
    latency_ms: int | None,
    moment: datetime,
) -> str:
    lines = [f"✅ <b>Восстановлено:</b> {html.escape(title)}"]
    if subtitle:
        lines.append(html.escape(subtitle))
    if latency_ms is not None:
        lines.append(f"Снова работает: ответ за {latency_ms} мс")
    else:
        lines.append("Снова работает")
    lines.append(f"Время: {moment:%d.%m.%Y %H:%M}")
    return "\n".join(lines)


def send(alert_text: str) -> bool:
    return _send(alert_text)
