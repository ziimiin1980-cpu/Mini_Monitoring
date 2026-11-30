import pytest

from app.config import settings


@pytest.fixture(autouse=True)
def disable_notifications(monkeypatch):
    """Тесты не должны ходить в Telegram, даже если в .env указаны токен и chat_id.

    Тесты уведомлений включают настройки явно внутри себя.
    """
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    monkeypatch.setattr(settings, "telegram_chat_id", "")
