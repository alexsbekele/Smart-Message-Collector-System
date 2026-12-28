import logging

from dotenv import load_dotenv
from sqlalchemy.orm import Session

load_dotenv()

from app.collectors.gmail import collect_gmail
from app.collectors.telegram import collect_telegram
from app.collectors.website import collect_website
from app.models.entities import AcademicSource, StudentSource

logger = logging.getLogger(__name__)


def collect_enabled_sources(db: Session) -> None:
    subscriptions = (
        db.query(StudentSource, AcademicSource)
        .join(AcademicSource, AcademicSource.source_id == StudentSource.source_id)
        .filter(StudentSource.is_enabled.is_(True), AcademicSource.is_active.is_(True))
        .order_by(StudentSource.student_source_id)
        .all()
    )
    telegram_sources: list[tuple[StudentSource, AcademicSource]] = []
    for subscription, source in subscriptions:
        source_type = source.source_type.strip().lower()
        if source_type == "telegram":
            telegram_sources.append((subscription, source))
            continue
        try:
            if source_type == "gmail":
                collect_gmail(db, subscription, source)
            elif source_type == "website":
                collect_website(db, subscription, source)
            else:
                logger.warning(
                    "Unsupported source type %r for source %s",
                    source.source_type,
                    source.source_id,
                )
        except Exception:
            db.rollback()
            logger.exception(
                "Failed to collect source %s for student %s",
                source.source_id,
                subscription.student_id,
            )

    if telegram_sources:
        try:
            collect_telegram(db, telegram_sources)
        except Exception:
            db.rollback()
            logger.exception("Failed to collect Telegram updates")
