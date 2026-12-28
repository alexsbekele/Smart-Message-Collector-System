import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from app.database import Base, SessionLocal, engine
from app.models.entities import AcademicSource, Deadline, Message, Student
from app.schemas.message import MessageCreate
from app.services.processing_service import ADDIS_TZ, normalized_content_hash, process_message
from app.utils.constants import MESSAGE_CATEGORIES


@pytest.fixture
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    student = Student(full_name="Liya Bekele", email="liya@aau.edu.et", password_hash="x")
    gmail = AcademicSource(name="Department Gmail", source_type="Gmail")
    telegram = AcademicSource(name="Department Telegram", source_type="Telegram")
    session.add_all([student, gmail, telegram])
    session.commit()
    try:
        yield session, student, gmail, telegram
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def _future_iso(days: int) -> str:
    return (datetime.now(ADDIS_TZ) + timedelta(days=days)).strftime("%Y-%m-%d")


def test_skips_non_academic(db):
    session, student, gmail, _telegram = db
    saved = process_message(
        session, student.student_id, gmail.source_id, "promo-1", "Shop",
        "Weekend sale", "50% off shoes this weekend only. Unsubscribe any time.",
        datetime.now(ADDIS_TZ),
    )
    assert saved is None
    assert session.query(Message).count() == 0


def test_saves_message_with_hash_id_sender_and_category(db):
    session, student, gmail, _telegram = db
    when = datetime.now(ADDIS_TZ)
    content = f"The midterm exam is on {_future_iso(20)} at 09:30 in the campus hall."
    saved = process_message(
        session, student.student_id, gmail.source_id, "gmail-99", "Dr. Bekele",
        "Midterm exam", content, when,
    )
    assert saved is not None
    assert saved.category == "Exam"
    assert saved.category in MESSAGE_CATEGORIES
    assert saved.urgency == "Urgent"
    assert saved.summary.startswith("Exam: Midterm exam")
    assert saved.content.startswith("From: Dr. Bekele\n\n")
    assert content in saved.content
    assert saved.external_id == f"{student.student_id}:{normalized_content_hash(content)}"
    assert saved.received_at is not None
    deadlines = session.query(Deadline).filter_by(message_id=saved.message_id).all()
    assert len(deadlines) == 1
    assert deadlines[0].status == "Pending"
    assert deadlines[0].extraction_confidence == 0.95
    assert deadlines[0].title.startswith("Midterm exam")
    assert deadlines[0].due_at.hour == 9
    assert deadlines[0].due_at.minute == 30


def test_skips_duplicate_content_across_sources(db):
    session, student, gmail, telegram = db
    content = "ASSIGNMENT 3 is posted on the course page."
    first = process_message(
        session, student.student_id, gmail.source_id, "g-1", "Prof. Sara",
        "Assignment 3", content, datetime.now(ADDIS_TZ),
    )
    second = process_message(
        session, student.student_id, telegram.source_id, "tg-8", "Dept channel",
        "Assignment 3", "  assignment   3 is posted on the course page. ",
        datetime.now(ADDIS_TZ),
    )
    assert first is not None
    assert first.urgency == "Urgent"
    assert second is None
    assert session.query(Message).count() == 1


def test_same_content_is_kept_for_another_student(db):
    session, student, gmail, _telegram = db
    other = Student(full_name="Jonas Alemu", email="jonas@aau.edu.et", password_hash="x")
    session.add(other)
    session.commit()
    content = "The class moved to the seminar room for the course."
    first = process_message(
        session, student.student_id, gmail.source_id, "same-ext", "Registrar",
        "Class change", content, None,
    )
    second = process_message(
        session, other.student_id, gmail.source_id, "same-ext", "Registrar",
        "Class change", content, None,
    )
    assert first is not None and second is not None
    assert first.external_id != second.external_id
    assert first.category == "Class Change"
    assert session.query(Message).count() == 2


def test_future_deadline_saved_and_past_deadline_ignored(db):
    session, student, gmail, _telegram = db
    future = _future_iso(30)
    content = (
        f"Submit the lab report by 2020-01-15. "
        f"The homework submission is due on {future}."
    )
    saved = process_message(
        session, student.student_id, gmail.source_id, "hw-1", "TA",
        "Lab report", content, datetime.now(ADDIS_TZ),
    )
    assert saved is not None
    assert saved.category == "Assignment"
    assert saved.urgency == "Normal"
    deadlines = session.query(Deadline).all()
    assert len(deadlines) == 1
    assert deadlines[0].status == "Pending"
    assert deadlines[0].due_at.strftime("%Y-%m-%d") == future
    assert deadlines[0].due_at.hour == 23 and deadlines[0].due_at.minute == 59
    assert 0 <= deadlines[0].extraction_confidence <= 1


def test_near_deadline_and_unclear_assignment_are_urgent(db):
    session, student, gmail, _telegram = db
    soon = process_message(
        session, student.student_id, gmail.source_id, "soon", "Dept",
        "Course seminar",
        f"The department shared a course seminar on {_future_iso(2)}.",
        datetime.now(ADDIS_TZ),
    )
    unclear = process_message(
        session, student.student_id, gmail.source_id, "unclear", "Prof. Sara",
        None, "Please check the new assignment posted for the course.",
        None,
    )
    assert soon is not None and soon.urgency == "Urgent"
    assert session.query(Deadline).filter_by(message_id=soon.message_id).count() == 1
    assert unclear is not None
    assert unclear.category == "Assignment"
    assert unclear.urgency == "Urgent"
    assert unclear.content.startswith("From: Prof. Sara\n\n")
    assert unclear.summary.startswith("Assignment:")


def test_routine_update_is_normal(db):
    session, student, gmail, _telegram = db
    saved = process_message(
        session, student.student_id, gmail.source_id, "syl-1", "Faculty office",
        "Syllabus", "The department published a new syllabus for the course.",
        None,
    )
    assert saved is not None
    assert saved.category == "General Update"
    assert saved.urgency == "Normal"
    assert session.query(Deadline).count() == 0


def test_message_schema_accepts_nullable_urgency():
    created = MessageCreate(
        student_id=1, source_id=1, content="Lecture notes", category="General Update",
    )
    assert created.urgency is None
    created_urgent = MessageCreate(
        student_id=1, source_id=1, content="Exam today", category="Exam", urgency="Urgent",
    )
    assert created_urgent.urgency == "Urgent"
    with pytest.raises(ValidationError):
        MessageCreate(
            student_id=1, source_id=1, content="Exam today", category="Exam", urgency="Later",
        )
