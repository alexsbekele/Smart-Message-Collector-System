import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from sqlalchemy.orm import Session

from app.collectors.common import CollectedMessage, send_to_processing
from app.models.entities import AcademicSource, StudentSource

logger = logging.getLogger(__name__)


def _read_offset(path: Path) -> int | None:
    if not path.exists():
        return None
    return int(path.read_text(encoding="utf-8").strip())


def _write_offset(path: Path, offset: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(offset), encoding="utf-8")


def _fetch_updates(token: str, offset: int | None) -> list[dict]:
    params = {"timeout": 0}
    if offset is not None:
        params["offset"] = offset
    try:
        response = requests.get(
            f"https://api.telegram.org/bot{token}/getUpdates",
            params=params,
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Telegram getUpdates request failed ({type(exc).__name__})"
        ) from None
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram getUpdates failed: {payload}")
    return payload.get("result", [])


def _update_message(update: dict) -> dict | None:
    return update.get("message") or update.get("channel_post")


def collect_telegram(
    db: Session,
    subscriptions: list[tuple[StudentSource, AcademicSource]],
    token: str | None = None,
    fetch_updates=None,
    offset_file: str | Path | None = None,
) -> int:
    bot_token = token or os.getenv("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN to collect Telegram messages")
    state_file = Path(
        offset_file or os.getenv("TELEGRAM_OFFSET_FILE", "credentials/telegram_offset.txt")
    )
    offset = _read_offset(state_file)
    updates = (fetch_updates or _fetch_updates)(bot_token, offset)
    sources_by_chat: dict[str, list[tuple[StudentSource, AcademicSource]]] = {}
    for subscription, source in subscriptions:
        if source.source_url:
            sources_by_chat.setdefault(source.source_url.strip(), []).append(
                (subscription, source)
            )
        else:
            logger.warning(
                "Telegram source %s has no source_url chat id; skipping",
                source.source_id,
            )

    count = 0
    processing_failed = False
    for update in updates:
        message = _update_message(update)
        if not message:
            continue
        chat = message.get("chat", {})
        matches = sources_by_chat.get(str(chat.get("id")), [])
        text = message.get("text") or message.get("caption") or ""
        if not text.strip():
            continue
        sender = message.get("from", {})
        sender_name = " ".join(
            value for value in (sender.get("first_name"), sender.get("last_name"))
            if value
        ) or sender.get("username") or chat.get("title")
        received_at = message.get("date")
        when = (
            datetime.fromtimestamp(int(received_at), tz=timezone.utc)
            if received_at is not None else None
        )
        for subscription, source in matches:
            try:
                send_to_processing(
                    db,
                    subscription,
                    source,
                    CollectedMessage(
                        external_id=f"{chat.get('id')}:{message.get('message_id')}",
                        sender=sender_name,
                        subject=chat.get("title"),
                        content=text,
                        received_at=when,
                    ),
                )
                count += 1
            except Exception:
                db.rollback()
                processing_failed = True
                logger.exception(
                    "Failed to process Telegram source %s for student %s",
                    source.source_id,
                    subscription.student_id,
                )

    if updates and not processing_failed:
        _write_offset(state_file, max(int(item["update_id"]) for item in updates) + 1)
    logger.info("Read %d message(s) from Telegram updates", count)
    return count
