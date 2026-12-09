"""The invitation email (plan 2026-12-10-invitation-email-ses.md)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.email import Email, EmailError, LogMailer, get_mailer
from app.modules.platform import invitations
from app.modules.platform.models import Invitation, User
from tests.onboarding import ADMIN, ANITA, API, PANKAJ, Person
from tests.onboarding import register as _register


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Email]]:
    mailer = LogMailer()
    monkeypatch.setattr(invitations, "get_mailer", lambda: mailer)
    yield mailer.outbox


def _invite(client: TestClient, person: Person, email: str = ANITA, role: str = "accountant") -> dict[str, object]:
    answer = client.post(f"{API}/platform/invitations", json={"email": email, "roles": [role]}, headers=person(PANKAJ))
    assert answer.status_code == 201, answer.text
    return dict(answer.json())


def test_a_team_invitation_says_who_where_and_which_role(flow: tuple[TestClient, Person], outbox: list[Email]) -> None:
    client, person = flow
    _register(client, person)
    outbox.clear()  # the director invitation
    body = _invite(client, person)
    assert body["email_status"] == "sent" and body["email_at"]
    [email] = outbox
    assert email.to == ANITA
    assert email.subject == "Pankaj invited you to BricksPrime Khushi on Neev"
    assert "as Accountant" in email.text
    assert "http://localhost:3000/welcome" in email.text  # no Clerk in tests: the welcome link
    assert "open until" in email.text


def test_the_director_invitation_email(flow: tuple[TestClient, Person], outbox: list[Email]) -> None:
    client, person = flow
    answer = client.post(f"{API}/admin/invitations", json={"email": PANKAJ}, headers=person(ADMIN))
    assert answer.json()["email_status"] == "sent"
    [email] = outbox
    assert email.subject == "You are invited to register your business on Neev"
    assert "Register your business:" in email.text


def test_a_new_person_gets_the_clerk_sign_up_link(
    flow: tuple[TestClient, Person], outbox: list[Email], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, person = flow
    _register(client, person)
    monkeypatch.setattr(get_settings(), "clerk_secret_key", "sk_test_x")
    asked: list[str] = []

    def fake_clerk(email: str) -> str:
        asked.append(email)
        return "https://accounts.example/sign-up?__clerk_ticket=abc"

    monkeypatch.setattr(invitations, "clerk_sign_up_link", fake_clerk)
    outbox.clear()
    _invite(client, person)  # Anita has no account
    assert asked == [ANITA]
    assert "__clerk_ticket=abc" in outbox[-1].text
    # Pankaj's colleague who already has an account gets the welcome link, and Clerk is not asked.
    person("ravi@bricksprime.test")
    _invite(client, person, "ravi@bricksprime.test", "driver")
    assert asked == [ANITA]
    assert "/welcome" in outbox[-1].text


def test_names_in_the_html_are_escaped(
    flow: tuple[TestClient, Person], db_session: Session, outbox: list[Email]
) -> None:
    client, person = flow
    _register(client, person)
    pankaj = db_session.scalar(select(User).where(User.email == PANKAJ))
    assert pankaj is not None
    pankaj.full_name = "<b>Pankaj</b>\nBcc: x@evil.test"
    db_session.flush()
    _invite(client, person)
    email = outbox[-1]
    assert "<b>Pankaj" not in email.html and "&lt;b&gt;Pankaj" in email.html
    assert "\n" not in email.subject


def test_a_failure_is_recorded_and_the_invitation_stays(
    flow: tuple[TestClient, Person], db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, person = flow
    _register(client, person)

    class Broken:
        def send(self, email: Email) -> None:
            raise EmailError("MessageRejected: Email address is not verified")

    monkeypatch.setattr(invitations, "get_mailer", lambda: Broken())
    body = _invite(client, person)
    assert body["email_status"] == "failed"
    assert "not verified" in str(body["email_error"])
    listed = client.get(f"{API}/platform/invitations", headers=person(PANKAJ)).json()
    assert [i["email"] for i in listed] == [ANITA]


def test_send_again_waits_a_minute(flow: tuple[TestClient, Person], db_session: Session, outbox: list[Email]) -> None:
    client, person = flow
    _register(client, person)
    body = _invite(client, person)
    url = f"{API}/platform/invitations/{body['id']}/send"
    too_soon = client.post(url, headers=person(PANKAJ))
    assert too_soon.status_code == 422 and too_soon.json()["code"] == "too_soon"
    row = db_session.get(Invitation, body["id"])
    assert row is not None
    row.email_at = datetime.now(UTC) - timedelta(minutes=2)
    db_session.flush()
    count = len(outbox)
    again = client.post(url, headers=person(PANKAJ))
    assert again.status_code == 200 and again.json()["email_status"] == "sent"
    assert len(outbox) == count + 1
    # Only a member with platform.users.manage of that organisation can send it.
    assert client.post(url, headers=person("eve@other.test")).status_code == 403


def test_send_again_refuses_a_closed_invitation(flow: tuple[TestClient, Person], outbox: list[Email]) -> None:
    client, person = flow
    _register(client, person)
    body = _invite(client, person)
    client.delete(f"{API}/platform/invitations/{body['id']}", headers=person(PANKAJ))
    answer = client.post(f"{API}/platform/invitations/{body['id']}/send", headers=person(PANKAJ))
    assert answer.json()["code"] == "not_pending"


def test_the_admin_can_send_a_director_invitation_again(
    flow: tuple[TestClient, Person], db_session: Session, outbox: list[Email]
) -> None:
    client, person = flow
    sent = client.post(f"{API}/admin/invitations", json={"email": PANKAJ}, headers=person(ADMIN)).json()
    row = db_session.get(Invitation, sent["id"])
    assert row is not None
    row.email_at = datetime.now(UTC) - timedelta(minutes=2)
    db_session.flush()
    url = f"{API}/admin/invitations/{sent['id']}/send"
    assert client.post(url, headers=person(PANKAJ)).status_code == 403
    assert client.post(url, headers=person(ADMIN)).json()["email_status"] == "sent"
    assert len(outbox) == 2


def test_the_default_mailer_writes_to_the_log() -> None:
    get_mailer.cache_clear()
    assert isinstance(get_mailer(), LogMailer)


def test_a_refused_invitation_sends_no_email(flow: tuple[TestClient, Person], outbox: list[Email]) -> None:
    client, person = flow
    _register(client, person)
    outbox.clear()
    url = f"{API}/platform/invitations"
    assert client.post(url, json={"email": ANITA, "roles": ["no_such_role"]}, headers=person(PANKAJ)).status_code == 422
    assert client.post(url, json={"email": PANKAJ, "roles": ["manager"]}, headers=person(PANKAJ)).status_code == 422
    assert outbox == []
