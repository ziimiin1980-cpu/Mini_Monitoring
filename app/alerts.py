"""Логика тревог: когда сообщать о падении, напоминать и сообщать о восстановлении."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import notify
from app.checks.base import CheckOutcome
from app.config import settings
from app.models import AlertState, CheckResult

logger = logging.getLogger(__name__)


def describe_target(target_type: str, config: dict[str, Any]) -> str | None:
    """Короткое описание объекта проверки для сообщения."""
    if target_type == "http":
        return str(config.get("url") or "") or None
    if target_type == "tcp":
        host = config.get("host", "")
        port = config.get("port", "")
        return f"{host}:{port}" if host else None
    if target_type == "process":
        return f"процесс {config.get('name', '')}".strip()
    return None


def _aware(value: datetime) -> datetime:
    """SQLite хранит время без зоны — приводим к UTC, как в PostgreSQL."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def consecutive_failures(session: Session, target_id: int, limit: int) -> int:
    """Сколько последних проверок подряд завершились ошибкой."""
    recent = session.scalars(
        select(CheckResult.ok)
        .where(CheckResult.target_id == target_id)
        .order_by(CheckResult.checked_at.desc(), CheckResult.id.desc())
        .limit(max(limit, 1))
    ).all()

    count = 0
    for ok in recent:
        if ok:
            break
        count += 1
    return count


def _get_state(session: Session, target_id: int) -> AlertState:
    state = session.get(AlertState, target_id)
    if state is None:
        state = AlertState(target_id=target_id, is_down=False)
        session.add(state)
        session.flush()
    return state


def process_result(
    session: Session,
    *,
    target_id: int,
    target_name: str,
    target_type: str,
    config: dict[str, Any],
    outcome: CheckOutcome,
    moment: datetime,
) -> None:
    """Решает, нужно ли уведомление, и отправляет его.

    Состояние хранится в БД (таблица alert_states), поэтому после перезапуска
    приложение не пришлёт повторную тревогу «с нуля».
    """
    if not notify.notifications_enabled():
        return

    state = _get_state(session, target_id)
    subtitle = describe_target(target_type, config)

    if outcome.ok:
        if not state.is_down:
            return
        text = notify.format_recovery(target_name, subtitle, outcome.latency_ms, moment)
        if notify.send(text):
            state.is_down = False
            state.last_alert_at = moment
            session.commit()
            logger.info("Отправлено уведомление о восстановлении цели '%s'", target_name)
        return

    failures = consecutive_failures(session, target_id, settings.alert_after_failures)
    if failures < settings.alert_after_failures:
        return

    cooldown = timedelta(minutes=settings.alert_cooldown_minutes)
    if state.is_down and state.last_alert_at is not None:
        if moment - _aware(state.last_alert_at) < cooldown:
            return
        text = notify.format_reminder(target_name, subtitle, failures, outcome.error, moment)
    else:
        text = notify.format_failure(target_name, subtitle, failures, outcome.error, moment)

    if notify.send(text):
        state.is_down = True
        state.last_alert_at = moment
        session.commit()
        logger.info("Отправлено уведомление о падении цели '%s'", target_name)
