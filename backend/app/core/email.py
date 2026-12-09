"""Outgoing email (plan 2026-12-10-invitation-email-ses.md).

Modules send email only through `get_mailer()`. EMAIL_BACKEND chooses the sender:

- "log" (the default): the email goes to the log, and `outbox` keeps it (local development and tests);
- "ses": Amazon SES, with the server's IAM role. No access keys in the settings.
"""

import logging
from dataclasses import dataclass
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
    if s.email_backend == "ses":
        if not s.email_from:
            raise RuntimeError("EMAIL_FROM is required when EMAIL_BACKEND is ses")
        return SesMailer(s.email_from, s.email_reply_to, s.ses_configuration_set, s.ses_region)
    return LogMailer()
