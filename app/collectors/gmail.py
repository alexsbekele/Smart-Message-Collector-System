import base64
import logging
import os
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.collectors.common import CollectedMessage, send_to_processing
from app.models.entities import AcademicSource, StudentSource

logger = logging.getLogger(__name__)
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"


def _gmail_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    client_file = Path(os.getenv(
        "GOOGLE_CLIENT_SECRETS_FILE",
        "credentials/google_client_secret.json",
    ))
    token_file = Path(os.getenv("GMAIL_TOKEN_FILE", "credentials/gmail_token.json"))
    credentials = None
    if token_file.exists():
        credentials = Credentials.from_authorized_user_file(
            str(token_file),
            [GMAIL_READONLY_SCOPE],
        )
    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    if not credentials or not credentials.valid:
        if not client_file.exists():
            raise FileNotFoundError(
                f"Google OAuth client file not found: {client_file}"
            )
        flow = InstalledAppFlow.from_client_secrets_file(
            str(client_file),
            [GMAIL_READONLY_SCOPE],
        )
        credentials = flow.run_local_server(port=0)
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(credentials.to_json(), encoding="utf-8")
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


def _decode_body(payload: dict) -> str:
    mime_type = payload.get("mimeType", "")
    data = payload.get("body", {}).get("data")
    if data and (mime_type == "text/plain" or not payload.get("parts")):
        raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
        text = raw.decode("utf-8", errors="replace")
        return BeautifulSoup(text, "html.parser").get_text(" ", strip=True) if mime_type == "text/html" else text
    parts = payload.get("parts", [])
    for part in parts:
        text = _decode_body(part)
        if text:
            return text
    return ""


def _headers(payload: dict) -> dict[str, str]:
    return {
        item.get("name", "").lower(): item.get("value", "")
        for item in payload.get("headers", [])
    }


def _received_at(message: dict, headers: dict[str, str]) -> datetime | None:
    internal_date = message.get("internalDate")
    if internal_date is not None:
        return datetime.fromtimestamp(int(internal_date) / 1000, tz=timezone.utc)
    date_header = headers.get("date")
    if not date_header:
        return None
    try:
        return parsedate_to_datetime(date_header)
    except (TypeError, ValueError, OverflowError):
        return None


def collect_gmail(
    db: Session,
    subscription: StudentSource,
    source: AcademicSource,
    service=None,
    test_student_id: int | None = None,
) -> int:
    configured_student = test_student_id
    if configured_student is None:
        value = os.getenv("GMAIL_TEST_STUDENT_ID")
        configured_student = int(value) if value else None
    if configured_student is None:
        raise RuntimeError("Set GMAIL_TEST_STUDENT_ID for the local Gmail test account")
    if subscription.student_id != configured_student:
        raise ValueError(
            f"Gmail OAuth is configured only for test student {configured_student}"
        )

    client = service or _gmail_service()
    query = os.getenv("GMAIL_QUERY", "newer_than:2d")
    messages = client.users().messages()
    references = []
    page_token = None
    while True:
        params = {"userId": "me", "q": query, "maxResults": 100}
        if page_token:
            params["pageToken"] = page_token
        response = messages.list(**params).execute()
        references.extend(response.get("messages", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break
    count = 0
    for reference in references:
        message = messages.get(
            userId="me",
            id=reference["id"],
            format="full",
        ).execute()
        payload = message.get("payload", {})
        headers = _headers(payload)
        content = _decode_body(payload) or message.get("snippet", "")
        if not content.strip():
            continue
        send_to_processing(
            db,
            subscription,
            source,
            CollectedMessage(
                external_id=message.get("id"),
                sender=headers.get("from"),
                subject=headers.get("subject"),
                content=content,
                received_at=_received_at(message, headers),
            ),
        )
        count += 1
    logger.info(
        "Read %d message(s) from Gmail source %s for student %s",
        count,
        source.source_id,
        subscription.student_id,
    )
    return count
