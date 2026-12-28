import base64
import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from datetime import datetime, timezone

import pytest

from app.collectors import collect_enabled_sources
from app.collectors.gmail import collect_gmail
from app.collectors.telegram import collect_telegram
from app.collectors.website import collect_website
from app.database import Base, SessionLocal, engine
from app.models.entities import AcademicSource, Deadline, Message, Student, StudentSource


@pytest.fixture
def db():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    student = Student(full_name="Test Student", email="test@aau.edu.et", password_hash="x")
    session.add(student)
    session.flush()
    website = AcademicSource(
        name="Class page",
        source_type="Website",
        source_url="https://classes.example.edu",
    )
    gmail = AcademicSource(name="Department Gmail", source_type="Gmail")
    telegram = AcademicSource(
        name="Department channel",
        source_type="Telegram",
        source_url="-100123",
    )
    session.add_all([website, gmail, telegram])
    session.flush()
    website_subscription = StudentSource(
        student_id=student.student_id,
        source_id=website.source_id,
        is_enabled=True,
    )
    gmail_subscription = StudentSource(
        student_id=student.student_id,
        source_id=gmail.source_id,
        is_enabled=True,
    )
    telegram_subscription = StudentSource(
        student_id=student.student_id,
        source_id=telegram.source_id,
        is_enabled=True,
    )
    session.add_all([website_subscription, gmail_subscription, telegram_subscription])
    session.commit()
    try:
        yield session, student, website, gmail, telegram
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_website_collector_processes_fake_page(db):
    session, _student, source, _gmail, _telegram = db

    class FakeResponse:
        text = """
            <main><article id="notice-1">
              <h2>Midterm exam</h2>
              <time datetime="2099-05-01T10:00:00Z"></time>
              The midterm exam is scheduled for the campus class.
            </article></main>
        """

        def raise_for_status(self):
            pass

    calls = []

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return FakeResponse()

    subscription = session.query(StudentSource).filter_by(source_id=source.source_id).one()
    assert collect_website(session, subscription, source, http_get=fake_get) == 1
    saved = session.query(Message).one()
    assert saved.category == "Exam"
    assert saved.subject == "Midterm exam"
    assert saved.received_at is not None
    assert calls[0][0] == source.source_url
    assert calls[0][1]["timeout"] == 20


def test_gmail_collector_uses_fake_readonly_message(db):
    session, student, _website, source, _telegram = db
    subscription = session.query(StudentSource).filter_by(source_id=source.source_id).one()
    raw_body = base64.urlsafe_b64encode(
        b"The midterm exam is scheduled in the campus hall."
    ).decode("ascii").rstrip("=")

    class FakeRequest:
        def __init__(self, value):
            self.value = value

        def execute(self):
            return self.value

    class FakeMessages:
        def list(self, **kwargs):
            assert kwargs == {"userId": "me", "q": "newer_than:2d", "maxResults": 100}
            return FakeRequest({"messages": [{"id": "gmail-1"}]})

        def get(self, **kwargs):
            assert kwargs == {"userId": "me", "id": "gmail-1", "format": "full"}
            return FakeRequest({
                "id": "gmail-1",
                "internalDate": "4070908800000",
                "payload": {
                    "mimeType": "text/plain",
                    "headers": [
                        {"name": "From", "value": "Instructor <teacher@example.edu>"},
                        {"name": "Subject", "value": "Midterm exam notice"},
                    ],
                    "body": {"data": raw_body},
                },
            })

    class FakeUsers:
        def messages(self):
            return FakeMessages()

    class FakeService:
        def users(self):
            return FakeUsers()

    assert collect_gmail(
        session,
        subscription,
        source,
        service=FakeService(),
        test_student_id=student.student_id,
    ) == 1
    saved = session.query(Message).one()
    assert saved.category == "Exam"
    assert saved.subject == "Midterm exam notice"
    assert saved.received_at is not None


def test_telegram_collector_routes_updates_and_persists_offset(db, tmp_path):
    session, _student, _website, _gmail, source = db
    subscription = session.query(StudentSource).filter_by(source_id=source.source_id).one()
    calls = []

    def fake_updates(token, offset):
        calls.append((token, offset))
        return [{
            "update_id": 41,
            "channel_post": {
                "message_id": 9,
                "date": 4070908800,
                "chat": {"id": -100123, "title": "Department"},
                "text": "The midterm exam is scheduled in the campus hall.",
            },
        }]

    state_file = tmp_path / "telegram_offset.txt"
    assert collect_telegram(
        session,
        [(subscription, source)],
        token="fake-token",
        fetch_updates=fake_updates,
        offset_file=state_file,
    ) == 1
    saved = session.query(Message).one()
    assert saved.category == "Exam"
    assert saved.received_at.replace(tzinfo=timezone.utc) == datetime.fromtimestamp(
        4070908800,
        tz=timezone.utc,
    )
    assert calls == [("fake-token", None)]
    assert state_file.read_text(encoding="utf-8") == "42"
    assert session.query(Deadline).count() == 0


def test_collection_continues_after_one_source_fails_and_ignores_disabled(db, monkeypatch):
    session, student, source, gmail, _telegram = db
    disabled = AcademicSource(
        name="Disabled page",
        source_type="Website",
        source_url="https://disabled.example.edu",
    )
    later = AcademicSource(
        name="Second page",
        source_type="Website",
        source_url="https://second.example.edu",
    )
    session.add_all([disabled, later])
    session.flush()
    session.add_all([
        StudentSource(student_id=student.student_id, source_id=disabled.source_id, is_enabled=False),
        StudentSource(student_id=student.student_id, source_id=later.source_id, is_enabled=True),
    ])
    session.commit()
    attempted = []

    def website_collector(_db, _subscription, item):
        attempted.append(item.source_id)
        if item.source_id == source.source_id:
            raise RuntimeError("fake source failure")

    monkeypatch.setattr("app.collectors.collect_website", website_collector)
    monkeypatch.setattr("app.collectors.collect_gmail", lambda *_args: None)
    monkeypatch.setattr("app.collectors.collect_telegram", lambda *_args: None)

    collect_enabled_sources(session)

    assert source.source_id in attempted
    assert later.source_id in attempted
    assert disabled.source_id not in attempted
    assert gmail.source_id not in attempted
