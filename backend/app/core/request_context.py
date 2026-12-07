"""The id of the current HTTP request, for the audit trail. Set by a middleware in app/main.py."""

from contextvars import ContextVar

request_id: ContextVar[str] = ContextVar("request_id", default="")
