import logging
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.collectors.common import CollectedMessage, send_to_processing
from app.models.entities import AcademicSource, StudentSource

logger = logging.getLogger(__name__)


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            return parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None


def collect_website(
    db: Session,
    subscription: StudentSource,
    source: AcademicSource,
    http_get=None,
) -> int:
    if not source.source_url:
        raise ValueError(f"Website source {source.source_id} has no source_url")

    response = (http_get or requests.get)(
        source.source_url,
        timeout=20,
        headers={"User-Agent": "SmartMessageCollector/1.0"},
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    articles = soup.select("article")
    if not articles:
        articles = [soup.select_one("main") or soup.body or soup]

    hostname = urlparse(source.source_url).hostname or source.name
    collected = 0
    for index, article in enumerate(articles):
        heading = article.find(["h1", "h2", "h3"])
        subject = heading.get_text(" ", strip=True) if heading else None
        content = article.get_text(" ", strip=True)
        if not content:
            continue
        time_tag = article.find("time")
        received_at = _parse_datetime(
            (time_tag.get("datetime") or time_tag.get_text(strip=True))
            if time_tag else None
        )
        article_id = article.get("id") or article.get("data-id")
        external_id = f"{source.source_url}#{article_id or index}"
        send_to_processing(
            db,
            subscription,
            source,
            CollectedMessage(external_id, hostname, subject, content, received_at),
        )
        collected += 1
    logger.info(
        "Read %d item(s) from website source %s for student %s",
        collected,
        source.source_id,
        subscription.student_id,
    )
    return collected
