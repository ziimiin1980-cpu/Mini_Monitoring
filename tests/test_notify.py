from datetime import datetime

import pytest

from app import notify
from app.config import settings


class FakeResponse:
    def __init__(self, status_code: int = 200, text: str = ""):
        self.status_code = status_code
        self.text = text


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(settings, "telegram_chat_id", "42")


@pytest.fixture
def sent(monkeypatch):
    calls: list[dict] = []

    def fake_post(url, json=None, timeout=None):
        calls.append({"url": url, "json": json, "timeout": timeout})
        return FakeResponse(200)

    monkeypatch.setattr("app.notify.httpx.post", fake_post)
    return calls


def test_notifications_disabled_without_settings():
    assert notify.notifications_enabled() is False
    assert notify.send("привет") is False


def test_send_builds_correct_request(enabled, sent):
    assert notify.send("привет") is True

    assert len(sent) == 1
    request = sent[0]
    assert "/bottest-token/sendMessage" in request["url"]
    assert request["json"]["chat_id"] == "42"
    assert request["json"]["text"] == "привет"
    assert request["json"]["parse_mode"] == "HTML"


def test_send_handles_bad_status(enabled, monkeypatch):
    monkeypatch.setattr(
        "app.notify.httpx.post",
        lambda *args, **kwargs: FakeResponse(403, "Forbidden"),
    )

    assert notify.send("привет") is False


def test_send_handles_network_error(enabled, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("нет сети")

    monkeypatch.setattr("app.notify.httpx.post", boom)

    assert notify.send("привет") is False


def test_failure_text_is_escaped_and_complete():
    moment = datetime(2026, 11, 30, 14, 22)

    text = notify.format_failure(
        "<b>Сайт</b>", "https://example.com", 2, "Ожидался 200, получен 503", moment
    )

    assert "&lt;b&gt;Сайт&lt;/b&gt;" in text
    assert "https://example.com" in text
    assert "2 раза подряд" in text
    assert "503" in text
    assert "30.11.2026 14:22" in text


def test_recovery_text_mentions_latency():
    text = notify.format_recovery(
        "Сайт", "https://example.com", 214, datetime(2026, 11, 30, 14, 40)
    )

    assert "Восстановлено" in text
    assert "214 мс" in text


def test_reminder_text_differs_from_first_alert():
    moment = datetime(2026, 11, 30, 15, 10)

    first = notify.format_failure("Сайт", None, 2, "ошибка", moment)
    reminder = notify.format_reminder("Сайт", None, 5, "ошибка", moment)

    assert "Проблема" in first
    assert "Всё ещё недоступно" in reminder
    assert "Ошибок подряд: 5" in reminder
