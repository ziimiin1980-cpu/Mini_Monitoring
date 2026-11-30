from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import notify
from app.alerts import consecutive_failures, process_result
from app.checks.base import CheckOutcome
from app.config import settings
from app.db import Base
from app.models import AlertState, CheckResult, Target

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

START = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


@pytest.fixture
def session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(settings, "telegram_chat_id", "42")


@pytest.fixture
def messages(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(notify, "send", lambda text: sent.append(text) or True)
    return sent


def make_target(session, name="Сайт"):
    target = Target(
        name=name,
        type="http",
        config={"url": "https://example.com"},
        interval_seconds=60,
        timeout_seconds=5,
        enabled=True,
    )
    session.add(target)
    session.commit()
    session.refresh(target)
    return target


def add_result(session, target_id, moment, ok=True, error=None):
    session.add(
        CheckResult(
            target_id=target_id,
            checked_at=moment,
            ok=ok,
            latency_ms=100 if ok else None,
            error=error,
        )
    )
    session.commit()


def check(session, target, ok, moment, error=None):
    add_result(session, target.id, moment, ok=ok, error=error)
    outcome = CheckOutcome(ok=ok, latency_ms=100 if ok else None, error=error)
    process_result(
        session,
        target_id=target.id,
        target_name=target.name,
        target_type=target.type,
        config=target.config,
        outcome=outcome,
        moment=moment,
    )


def state(session, target_id) -> AlertState:
    session.expire_all()
    return session.get(AlertState, target_id)


def test_consecutive_failures_counts_only_tail(session):
    target = make_target(session)
    add_result(session, target.id, START, ok=False)
    add_result(session, target.id, START + timedelta(minutes=1), ok=True)
    add_result(session, target.id, START + timedelta(minutes=2), ok=False)
    add_result(session, target.id, START + timedelta(minutes=3), ok=False)

    assert consecutive_failures(session, target.id, limit=2) == 2


def test_first_failure_is_silent(session, enabled, messages):
    target = make_target(session)

    check(session, target, ok=False, moment=START, error="Таймаут")

    assert messages == []
    assert state(session, target.id).is_down is False


def test_second_failure_triggers_alert(session, enabled, messages):
    target = make_target(session)
    check(session, target, ok=False, moment=START)
    check(session, target, ok=False, moment=START + timedelta(minutes=1), error="503")

    assert len(messages) == 1
    assert "Проблема" in messages[0]
    assert "503" in messages[0]
    assert state(session, target.id).is_down is True


def test_repeated_failure_within_cooldown_is_silent(session, enabled, messages):
    target = make_target(session)
    check(session, target, ok=False, moment=START)
    check(session, target, ok=False, moment=START + timedelta(minutes=1))
    check(session, target, ok=False, moment=START + timedelta(minutes=10))

    assert len(messages) == 1


def test_reminder_after_cooldown(session, enabled, messages):
    target = make_target(session)
    check(session, target, ok=False, moment=START)
    check(session, target, ok=False, moment=START + timedelta(minutes=1))
    check(session, target, ok=False, moment=START + timedelta(minutes=35))

    assert len(messages) == 2
    assert "Всё ещё недоступно" in messages[1]


def test_recovery_after_alert(session, enabled, messages):
    target = make_target(session)
    check(session, target, ok=False, moment=START)
    check(session, target, ok=False, moment=START + timedelta(minutes=1))
    check(session, target, ok=True, moment=START + timedelta(minutes=2))

    assert len(messages) == 2
    assert "Восстановлено" in messages[1]
    assert state(session, target.id).is_down is False


def test_recovery_without_alert_is_silent(session, enabled, messages):
    target = make_target(session)
    check(session, target, ok=True, moment=START)

    assert messages == []


def test_new_failure_after_recovery_alerts_again(session, enabled, messages):
    target = make_target(session)
    check(session, target, ok=False, moment=START)
    check(session, target, ok=False, moment=START + timedelta(minutes=1))
    check(session, target, ok=True, moment=START + timedelta(minutes=2))
    check(session, target, ok=False, moment=START + timedelta(minutes=3))
    check(session, target, ok=False, moment=START + timedelta(minutes=4))

    assert [("Восстановлено" in text) for text in messages] == [False, True, False]


def test_no_notifications_when_disabled(session, messages):
    target = make_target(session)
    check(session, target, ok=False, moment=START)
    check(session, target, ok=False, moment=START + timedelta(minutes=1))

    assert messages == []
    assert session.scalars(select(AlertState)).all() == []


def test_target_description_for_each_type():
    from app.alerts import describe_target

    assert describe_target("http", {"url": "https://example.com"}) == "https://example.com"
    assert describe_target("tcp", {"host": "10.0.0.1", "port": 22}) == "10.0.0.1:22"
    assert describe_target("process", {"name": "nginx"}) == "процесс nginx"
    assert describe_target("unknown", {}) is None
