"""The SMTP sender (Gmail with an app password). A fake server: no real email goes out."""

import smtplib
from email.message import EmailMessage
from typing import Any, ClassVar

import pytest

from app.core import email as email_module
from app.core.config import get_settings
from app.core.email import Email, EmailError, SmtpMailer, get_mailer

EMAIL = Email(to="anita@bricksprime.test", subject="Pankaj invited you", text="Hello", html="<p>Hello</p>")


class FakeSmtp:
    calls: ClassVar[list[tuple[str, Any]]] = []
    fail: ClassVar[Exception | None] = None

    def __init__(self, host: str, port: int, timeout: float) -> None:
        FakeSmtp.calls.append(("connect", (host, port, timeout)))

    def __enter__(self) -> "FakeSmtp":
        return self

    def __exit__(self, *_: object) -> None:
        FakeSmtp.calls.append(("quit", None))

    def starttls(self) -> None:
        FakeSmtp.calls.append(("starttls", None))

    def login(self, user: str, password: str) -> None:
        if FakeSmtp.fail:
            raise FakeSmtp.fail
        FakeSmtp.calls.append(("login", user))

    def send_message(self, message: EmailMessage) -> None:
        FakeSmtp.calls.append(("send", message))


@pytest.fixture(autouse=True)
def fake_server(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSmtp.calls = []
    FakeSmtp.fail = None
    monkeypatch.setattr(email_module.smtplib, "SMTP", FakeSmtp)


def _mailer() -> SmtpMailer:
    return SmtpMailer("smtp.gmail.com", 587, "neev.invites@gmail.com", "app-pass", "Neev <neev.invites@gmail.com>", "")


def test_it_uses_tls_signs_in_and_sends_text_and_html() -> None:
    _mailer().send(EMAIL)
    steps = [name for name, _ in FakeSmtp.calls]
    assert steps == ["connect", "starttls", "login", "send", "quit"]
    assert FakeSmtp.calls[0][1] == ("smtp.gmail.com", 587, 15)
    message: EmailMessage = FakeSmtp.calls[3][1]
    assert message["From"] == "Neev <neev.invites@gmail.com>"
    assert message["To"] == "anita@bricksprime.test"
    assert message["Subject"] == "Pankaj invited you"
    assert message.get_body(("plain",)).get_content().strip() == "Hello"  # type: ignore[union-attr]
    assert message.get_body(("html",)).get_content().strip() == "<p>Hello</p>"  # type: ignore[union-attr]


def test_a_refused_sign_in_does_not_show_the_password() -> None:
    FakeSmtp.fail = smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted app-pass")
    with pytest.raises(EmailError) as error:
        _mailer().send(EMAIL)
    assert "app-pass" not in str(error.value)
    assert "neev.invites@gmail.com" in str(error.value) and "535" in str(error.value)


def test_a_network_failure_is_an_email_error() -> None:
    FakeSmtp.fail = OSError("Connection refused")
    with pytest.raises(EmailError, match="Connection refused"):
        _mailer().send(EMAIL)


def test_a_line_break_in_the_subject_is_refused() -> None:
    with pytest.raises(EmailError):
        _mailer().send(Email(to="a@b.test", subject="Hi\nBcc: x@evil.test", text="", html=""))
    assert not any(name == "send" for name, _ in FakeSmtp.calls)


def test_the_smtp_backend_needs_its_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "email_backend", "smtp")
    monkeypatch.setattr(s, "smtp_user", "")
    get_mailer.cache_clear()
    with pytest.raises(RuntimeError, match="SMTP_USER"):
        get_mailer()
    monkeypatch.setattr(s, "smtp_user", "neev.invites@gmail.com")
    monkeypatch.setattr(s, "smtp_password", "app-pass")
    get_mailer.cache_clear()
    mailer = get_mailer()
    assert isinstance(mailer, SmtpMailer)
    mailer.send(EMAIL)
    message: EmailMessage = next(arg for name, arg in FakeSmtp.calls if name == "send")
    assert message["From"] == "Neev <neev.invites@gmail.com>"  # the default sender is the SMTP user
    get_mailer.cache_clear()
