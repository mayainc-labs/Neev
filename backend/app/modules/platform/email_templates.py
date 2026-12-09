"""The words of the invitation emails. Plain text and simple HTML, no tracking.

Every value from a person (names, the business name) is escaped in the HTML, and line breaks are removed
from the subject.
"""

from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.email import Email


def _one_line(value: str) -> str:
    return " ".join(value.split())


def _date(at: datetime) -> str:
    return at.astimezone(ZoneInfo(get_settings().app_timezone)).strftime("%d-%m-%Y")


def _html(lines: list[str], button: str, link: str, after: list[str]) -> str:
    paragraphs = "".join(f'<p style="margin:0 0 14px">{escape(line)}</p>' for line in lines)
    tail = "".join(f'<p style="margin:0 0 10px;color:#666;font-size:13px">{escape(line)}</p>' for line in after)
    return (
        '<div style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;font-size:15px;'
        'line-height:1.5;color:#1a1a1a;max-width:520px">'
        f"{paragraphs}"
        f'<p style="margin:22px 0"><a href="{escape(link, quote=True)}" style="background:#1f3bd6;color:#fff;'
        f'padding:11px 18px;border-radius:4px;text-decoration:none;font-weight:600">{escape(button)}</a></p>'
        f'<p style="margin:0 0 18px;color:#666;font-size:13px">Or open this address: {escape(link)}</p>'
        f"{tail}</div>"
    )


def team_invitation(to: str, inviter: str, business: str, roles: list[str], link: str, expires_at: datetime) -> Email:
    inviter, business = _one_line(inviter) or "A director", _one_line(business)
    role_text = ", ".join(roles)
    subject = f"{inviter} invited you to {business} on Neev"
    lines = [
        f"{inviter} invited you to join {business} on Neev, as {role_text}.",
        "Neev is the business software for purchase, stock, delivery, and accounts.",
    ]
    after = [
        f"Sign in with this email address ({to}). The invitation is open until {_date(expires_at)}.",
        "If you did not expect this email, ignore it.",
    ]
    text = "\n\n".join([*lines, f"Accept the invitation: {link}", *after])
    return Email(to=to, subject=subject, text=text, html=_html(lines, "Accept the invitation", link, after))


def director_invitation(to: str, link: str, expires_at: datetime) -> Email:
    subject = "You are invited to register your business on Neev"
    lines = [
        "You are invited to register your business on Neev.",
        "You give the business details and the GSTIN, and you become its director. Then you invite your team.",
    ]
    after = [
        f"Sign in with this email address ({to}). The invitation is open until {_date(expires_at)}.",
        "If you did not expect this email, ignore it.",
    ]
    text = "\n\n".join([*lines, f"Register your business: {link}", *after])
    return Email(to=to, subject=subject, text=text, html=_html(lines, "Register your business", link, after))
