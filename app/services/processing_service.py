"""Rule-based classification, dedupe, and deadline extraction. No external AI."""

import hashlib
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.entities import Deadline, Message
from app.utils.constants import MESSAGE_CATEGORIES

ADDIS_TZ = ZoneInfo("Africa/Addis_Ababa")

# Specific categories are checked in this order. General Update is the fallback.
_CATEGORY_TERMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Cancellation", ("cancellation", "canceled", "cancelled", "called off")),
    ("Class Change", ("reschedule", "rescheduled", "postponed", "room change", "class change", "moved to", "relocated")),
    ("Exam", ("examination", "exam", "midterm", "mid-term", "quiz")),
    ("Assignment", ("assignment", "homework", "coursework", "submission", "problem set", "lab report")),
)
_CONTEXT_TERMS = (
    "class", "lecture", "lab", "seminar", "course", "exam", "quiz", "midterm",
    "assignment", "homework", "campus", "university", "department", "professor",
    "instructor", "tutorial", "syllabus", "faculty", "student", "academic",
    "classroom", "timetable", "semester", "registration",
)
_SPAM_TERMS = (
    "unsubscribe", "discount", "promo", "promotion", "lottery", "casino",
    "coupon", "shopping", "clearance", "% off", "sale", "viagra",
)
_URGENT_TERMS = (
    "urgent", "asap", "immediately", "emergency", "mandatory",
    "as soon as possible", "right away", "today", "tomorrow",
)
_NEEDS_CONTEXT = {"Cancellation", "Class Change"}
_MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}

_ISO = re.compile(
    r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b(?:[T\s]+(?:at\s+)?(\d{1,2}):(\d{2})(?:\s*(am|pm))?)?",
    re.IGNORECASE,
)
_DMY = re.compile(
    r"\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b(?:\s+(?:at\s+)?(\d{1,2}):(\d{2})(?:\s*(am|pm))?)?",
    re.IGNORECASE,
)
_DMONY = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\s+(20\d{2})\b(?:\s+(?:at\s+)?(\d{1,2}):(\d{2})\s*(am|pm)?)?",
    re.IGNORECASE,
)
_MONDY = re.compile(
    r"\b([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})\b(?:\s+(?:at\s+)?(\d{1,2}):(\d{2})\s*(am|pm)?)?",
    re.IGNORECASE,
)
_RELATIVE = re.compile(
    r"\b(today|tomorrow|next week)\b(?:\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)?)?",
    re.IGNORECASE,
)
_IN_DAYS = re.compile(r"\bin\s+(\d{1,3})\s+days?\b", re.IGNORECASE)


def normalized_content_hash(content: str) -> str:
    normalized = " ".join(content.lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def process_message(
    db: Session,
    student_id: int,
    source_id: int,
    external_id: str | None,
    sender: str | None,
    subject: str | None,
    content: str,
    received_at: datetime | None,
) -> Message | None:
    """Save one academic message, or return None when it is skipped.

    The source ``external_id`` is not stored. ``(source_id, external_id)`` is
    unique, so the row uses ``{student_id}:{content_hash}`` and the same text
    can still be kept for a different student. Duplicates are the same
    normalized content for one student on any source.
    """
    del external_id  # identity is the content hash, not the source message id
    if not content or not content.strip():
        return None

    blob = "\n".join(part.strip() for part in (subject, content) if part and part.strip())
    category = _classify(blob)
    if category is None:
        return None

    digest = normalized_content_hash(content)
    stored_external_id = f"{student_id}:{digest}"
    duplicate = (
        db.query(Message)
        .filter(Message.student_id == student_id, Message.external_id == stored_external_id)
        .first()
    )
    if duplicate is not None:
        return None

    now = datetime.now(ADDIS_TZ)
    deadlines = _future_deadlines(blob, now)
    urgency = _urgency(category, blob, [item[0] for item in deadlines], now)
    message = Message(
        student_id=student_id,
        source_id=source_id,
        external_id=stored_external_id,
        subject=(subject or "").strip() or None,
        content=_with_sender(sender, content),
        category=category,
        urgency=urgency,
        summary=_summary(category, subject, content),
        received_at=received_at,
    )
    db.add(message)
    db.flush()
    for due_at, confidence in deadlines:
        db.add(Deadline(
            message_id=message.message_id,
            title=_deadline_title(subject, category, due_at),
            due_at=due_at,
            status="Pending",
            extraction_confidence=confidence,
        ))
    db.commit()
    db.refresh(message)
    return message


def _contains(text: str, term: str) -> bool:
    if " " in term or "%" in term:
        return term.lower() in text.lower()
    return re.search(rf"\b{re.escape(term.lower())}\b", text.lower()) is not None


def _classify(text: str) -> str | None:
    """Return a MESSAGE_CATEGORIES value, or None when the text is not academic."""
    has_context = any(_contains(text, term) for term in _CONTEXT_TERMS)
    spam = any(_contains(text, term) for term in _SPAM_TERMS)
    for category, terms in _CATEGORY_TERMS:
        if not any(_contains(text, term) for term in terms):
            continue
        if category in _NEEDS_CONTEXT and not has_context:
            continue
        if category not in MESSAGE_CATEGORIES:
            continue
        return category
    if has_context and not spam:
        return "General Update"
    return None


def _urgency(category: str, text: str, dues: list[datetime], now: datetime) -> str:
    if category in ("Cancellation", "Exam"):
        return "Urgent"
    if any(_contains(text, term) for term in _URGENT_TERMS):
        return "Urgent"
    if any(due - now <= timedelta(days=3) for due in dues):
        return "Urgent"
    if not dues and category == "General Update":
        return "Normal"
    if dues and category in ("Assignment", "Class Change", "General Update"):
        if all(due - now >= timedelta(days=7) for due in dues):
            return "Normal"
    return "Urgent"


def _summary(category: str, subject: str | None, content: str) -> str:
    if subject and subject.strip():
        headline = " ".join(subject.split())
    else:
        first_sentence = re.split(r"(?<=[.!?])\s", content.strip(), maxsplit=1)[0]
        headline = " ".join(first_sentence.split())
    if len(headline) > 140:
        headline = headline[:137].rstrip() + "..."
    return f"{category}: {headline}"


def _with_sender(sender: str | None, content: str) -> str:
    who = (sender or "").strip() or "Unknown"
    return f"From: {who}\n\n{content.strip()}"


def _deadline_title(subject: str | None, category: str, due_at: datetime) -> str:
    base = subject.strip() if subject and subject.strip() else f"{category} deadline"
    stamp = due_at.strftime("%Y-%m-%d")
    title = base if stamp in base else f"{base} ({stamp})"
    return title[:255]


def _clock(hour: str | None, minute: str | None, ampm: str | None) -> tuple[int, int, bool]:
    """Return hour, minute, and whether a clock time was present in the text."""
    if hour is None or minute is None:
        return 23, 59, False
    value = int(hour)
    if ampm:
        marker = ampm.lower()
        if marker == "am":
            value = 0 if value == 12 else value
        elif marker == "pm":
            value = value if value == 12 else value + 12
    if not 0 <= value <= 23 or not 0 <= int(minute) <= 59:
        return 23, 59, False
    return value, int(minute), True


def _aware(year: int, month: int, day: int, hour: int, minute: int) -> datetime | None:
    try:
        return datetime(year, month, day, hour, minute, tzinfo=ADDIS_TZ)
    except ValueError:
        return None


def _future_deadlines(text: str, now: datetime) -> list[tuple[datetime, float]]:
    found: list[tuple[int, int, datetime, float]] = []

    def add(start: int, end: int, due: datetime | None, confidence: float) -> None:
        if due is None or due <= now:
            return
        found.append((start, end, due, confidence))

    for match in _ISO.finditer(text):
        hour, minute, has_time = _clock(match.group(4), match.group(5), match.group(6))
        due = _aware(int(match.group(1)), int(match.group(2)), int(match.group(3)), hour, minute)
        add(match.start(), match.end(), due, 0.95 if has_time else 0.85)
    for match in _DMY.finditer(text):
        hour, minute, has_time = _clock(match.group(4), match.group(5), match.group(6))
        due = _aware(int(match.group(3)), int(match.group(2)), int(match.group(1)), hour, minute)
        add(match.start(), match.end(), due, 0.9 if has_time else 0.8)
    for match in _DMONY.finditer(text):
        month = _MONTHS.get(match.group(2).lower())
        if month is None:
            continue
        hour, minute, has_time = _clock(match.group(4), match.group(5), match.group(6))
        due = _aware(int(match.group(3)), month, int(match.group(1)), hour, minute)
        add(match.start(), match.end(), due, 0.95 if has_time else 0.85)
    for match in _MONDY.finditer(text):
        month = _MONTHS.get(match.group(1).lower())
        if month is None:
            continue
        hour, minute, has_time = _clock(match.group(4), match.group(5), match.group(6))
        due = _aware(int(match.group(3)), month, int(match.group(2)), hour, minute)
        add(match.start(), match.end(), due, 0.95 if has_time else 0.85)
    for match in _RELATIVE.finditer(text):
        word = match.group(1).lower()
        hour, minute, has_time = _clock(match.group(2), match.group(3), match.group(4))
        day = now.date()
        if word == "tomorrow":
            day = day + timedelta(days=1)
        elif word == "next week":
            day = day + timedelta(days=7)
        due = _aware(day.year, day.month, day.day, hour, minute)
        confidence = 0.45 if word == "next week" else (0.6 if has_time else 0.5)
        add(match.start(), match.end(), due, confidence)
    for match in _IN_DAYS.finditer(text):
        day = now.date() + timedelta(days=int(match.group(1)))
        due = _aware(day.year, day.month, day.day, 23, 59)
        add(match.start(), match.end(), due, 0.5)

    found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    accepted: list[tuple[datetime, float]] = []
    occupied: list[tuple[int, int]] = []
    for start, end, due, confidence in found:
        if any(start < occupied_end and end > occupied_start for occupied_start, occupied_end in occupied):
            continue
        occupied.append((start, end))
        if any(existing == due for existing, _confidence in accepted):
            continue
        accepted.append((due, confidence))
    return accepted
