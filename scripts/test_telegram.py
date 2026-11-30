"""Проверка настроек Telegram: находит chat_id и отправляет тестовое сообщение.

Запуск из корня проекта:
    .\\.venv\\Scripts\\python.exe scripts\\test_telegram.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app import notify  # noqa: E402
from app.config import settings  # noqa: E402


def find_chats() -> list[dict]:
    """Какие чаты писали боту (берём последние обновления getUpdates)."""
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/getUpdates"
    response = httpx.get(url, timeout=10)
    data = response.json()
    if not data.get("ok"):
        print("Telegram ответил ошибкой:", data.get("description"))
        return []

    chats: dict[int, dict] = {}
    for item in data.get("result", []):
        message = item.get("message") or item.get("my_chat_member") or {}
        chat = message.get("chat")
        if chat:
            chats[chat["id"]] = chat
    return list(chats.values())


def main() -> int:
    if not settings.telegram_bot_token:
        print("TELEGRAM_BOT_TOKEN не задан в .env")
        return 1

    if not settings.telegram_chat_id:
        print("TELEGRAM_CHAT_ID не задан. Ищу чаты, которые писали боту...")
        chats = find_chats()
        if not chats:
            print("Ничего не найдено: откройте бота в Telegram и нажмите /start.")
            return 1
        for chat in chats:
            name = chat.get("username") or chat.get("first_name") or chat.get("title")
            print(f"  chat_id={chat['id']}  ({name})")
        print("Впишите нужный chat_id в .env и запустите скрипт снова.")
        return 1

    text = "🧪 Тестовое сообщение Mini Monitoring: уведомления настроены."
    if notify.send(text):
        print("Сообщение отправлено. Проверьте Telegram.")
        return 0

    print("Не удалось отправить сообщение — подробности в logs/app.log")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
