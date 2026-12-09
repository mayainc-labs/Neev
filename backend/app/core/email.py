"""Outgoing email (plan 2026-12-10-invitation-email-ses.md).

Modules send email only through `get_mailer()`. EMAIL_BACKEND chooses the sender:

- "log" (the default): the email goes to the log, and `outbox` keeps it (local development and tests);
- "smtp": an SMTP server with STARTTLS, for example Gmail with an app password (no domain needed);
- "ses": Amazon SES, with the server's IAM role. No access keys in the settings.
"""

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import get_settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str


class EmailError(Exception):
    """The email was not accepted for sending."""


class Mailer(Protocol):
    def send(self, email: Email) -> None: ...


class LogMailer:
    """Writes each email to the log, and keeps it in `outbox`."""

    def __init__(self) -> None:
        self.outbox: list[Email] = []

    def send(self, email: Email) -> None:
        self.outbox.append(email)
        log.info("Email to %s: %s\n%s", email.to, email.subject, email.text)


class SmtpMailer:
    """Sends through an SMTP server with STARTTLS. For Gmail: smtp.gmail.com, port 587, the account's email,
    and an app password (Google account → Security → 2-Step Verification → App passwords)."""

    def __init__(self, host: str, port: int, user: str, password: str, sender: str, reply_to: str) -> None:
        self._host, self._port = host, port
        self._user, self._password = user, password
        self._sender, self._reply_to = sender, reply_to

    def _message(self, email: Email) -> EmailMessage:
        message = EmailMessage()  # the default policy refuses line breaks in headers
        message["From"] = self._sender
        message["To"] = email.to
        message["Subject"] = email.subject
        if self._reply_to:
            message["Reply-To"] = self._reply_to
        message.set_content(email.text)
        message.add_alternative(email.html, subtype="html")
        return message

    def send(self, email: Email) -> None:
        try:
            message = self._message(email)
            with smtplib.SMTP(self._host, self._port, timeout=15) as server:
                server.starttls()
                server.login(self._user, self._password)
                server.send_message(message)
        except smtplib.SMTPAuthenticationError as exc:
            # Never put the password or the server's full answer in the message.
            raise EmailError(f"The SMTP server refused the sign-in of {self._user} (code {exc.smtp_code})") from exc
        except (smtplib.SMTPException, OSError, ValueError) as exc:
            raise EmailError(f"SMTP: {exc}"[:300]) from exc


class SesMailer:
    """Sends through Amazon SES (API v2)."""

    def __init__(self, sender: str, reply_to: str, configuration_set: str, region: str) -> None:
        import boto3

        self._client: Any = boto3.client("sesv2", region_name=region)
        self._sender = sender
        self._reply_to = [reply_to] if reply_to else []
        self._configuration_set = configuration_set

    def send(self, email: Email) -> None:
        params: dict[str, Any] = {
            "FromEmailAddress": self._sender,
            "Destination": {"ToAddresses": [email.to]},
            "Content": {
                "Simple": {
                    "Subject": {"Data": email.subject, "Charset": "UTF-8"},
                    "Body": {
                        "Text": {"Data": email.text, "Charset": "UTF-8"},
                        "Html": {"Data": email.html, "Charset": "UTF-8"},
                    },
                }
            },
        }
        if self._reply_to:
            params["ReplyToAddresses"] = self._reply_to
        if self._configuration_set:
            params["ConfigurationSetName"] = self._configuration_set
        try:
            self._client.send_email(**params)
        except Exception as exc:  # botocore errors, network errors
            raise EmailError(str(exc)[:300]) from exc


@lru_cache
def get_mailer() -> Mailer:
    s = get_settings()
    if s.email_backend == "smtp":
        if not (s.smtp_host and s.smtp_user and s.smtp_password):
            raise RuntimeError("SMTP_HOST, SMTP_USER, and SMTP_PASSWORD are required when EMAIL_BACKEND is smtp")
        sender = s.email_from or f"Neev <{s.smtp_user}>"
        return SmtpMailer(s.smtp_host, s.smtp_port, s.smtp_user, s.smtp_password, sender, s.email_reply_to)
    if s.email_backend == "ses":
        if not s.email_from:
            raise RuntimeError("EMAIL_FROM is required when EMAIL_BACKEND is ses")
        return SesMailer(s.email_from, s.email_reply_to, s.ses_configuration_set, s.ses_region)
    return LogMailer()
