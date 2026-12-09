"""Platform rules for the company, financial years, periods, and settings (work package 1).

Other modules call `check_posting_date` and `needs_director_for_backdate` before they post.
"""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.gstin import gstin_problem
from app.modules.platform import audit
from app.modules.platform.auth import CurrentUser
from app.modules.platform.models import Company, FinancialYear, GstRegistration, Period, Setting

COSTING_POOLS = ("per_location", "company_wide")

# Known settings and their default values. A value is stored only when it is changed.
SETTING_DEFAULTS: dict[str, str] = {
    # Decision D2 / D14: a back-dated document older than this many days needs director approval.
    "backdate_days_limit": "7",
}

MIN_REASON_LENGTH = 5


def _now() -> datetime:
    return datetime.now(UTC)


# --- Company ---------------------------------------------------------------------------------


def get_company(session: Session) -> Company | None:
    return session.scalar(select(Company))


def save_company(session: Session, user: CurrentUser, data: dict[str, str]) -> Company:
    """Create the company profile of the current organisation, or change it."""
    if "default_costing_pool" in data and data["default_costing_pool"] not in COSTING_POOLS:
        raise BusinessRuleError("costing_pool", "The costing pool is 'per_location' or 'company_wide'")
    company = get_company(session)
    before = audit.snapshot(company) if company else None
    if company is None:
        company = Company(created_by=user.id, **data)
        session.add(company)
    else:
        for key, value in data.items():
            setattr(company, key, value)
    session.flush()
    action = "company.update" if before else "company.create"
    audit.record(session, user, action, "company", company.id, before=before, after=audit.snapshot(company))
    return company


def add_gst_registration(
    session: Session, user: CurrentUser, gstin: str, address: str, active_from: date
) -> GstRegistration:
    gstin = gstin.strip().upper()
    problem = gstin_problem(gstin)
    if problem:
        raise BusinessRuleError("gstin", problem)
    company = get_company(session)
    if company is None:
        raise BusinessRuleError("company_missing", "Enter the company details first")
    if gstin[2:12] != company.pan:
        raise BusinessRuleError("gstin_pan", "Characters 3 to 12 of the GSTIN must be the company PAN")
    if session.scalar(select(GstRegistration).where(GstRegistration.gstin == gstin)):
        raise BusinessRuleError("gstin_duplicate", "This GSTIN is already registered")
    reg = GstRegistration(
        gstin=gstin, state_code=gstin[:2], address=address, active_from=active_from, created_by=user.id
    )
    session.add(reg)
    session.flush()
    audit.record(session, user, "gst_registration.create", "gst_registration", reg.id, after=audit.snapshot(reg))
    return reg


# --- Financial years and periods ----------------------------------------------------------------


def year_code(start: date) -> str:
    return f"{start.year}-{(start.year + 1) % 100:02d}"


def _month_starts(start: date) -> list[date]:
    return [date(start.year + (start.month + i - 1) // 12, (start.month + i - 1) % 12 + 1, 1) for i in range(12)]


def create_financial_year(session: Session, user: CurrentUser, start_year: int) -> FinancialYear:
    """Create the year 1 April `start_year` to 31 March, with 12 open monthly periods."""
    company = get_company(session)
    if company is None:
        raise BusinessRuleError("company_missing", "Enter the company details first")
    start = date(start_year, 4, 1)
    if session.scalar(select(FinancialYear).where(FinancialYear.start_date == start)):
        raise BusinessRuleError("year_exists", f"The financial year {year_code(start)} already exists")
    year = FinancialYear(
        code=year_code(start),
        start_date=start,
        end_date=date(start_year + 1, 3, 31),
        costing_pool=company.default_costing_pool,
        created_by=user.id,
    )
    starts = _month_starts(start)
    ends = [s - timedelta(days=1) for s in starts[1:]] + [year.end_date]
    year.periods = [Period(start_date=s, end_date=e, created_by=user.id) for s, e in zip(starts, ends, strict=True)]
    session.add(year)
    session.flush()
    audit.record(session, user, "financial_year.create", "financial_year", year.id, after=audit.snapshot(year))
    return year


def set_costing_pool(session: Session, user: CurrentUser, year_id: int, pool: str) -> FinancialYear:
    """Change the costing pool of a year. Not permitted after the first posting in that year (D1)."""
    if pool not in COSTING_POOLS:
        raise BusinessRuleError("costing_pool", "The costing pool is 'per_location' or 'company_wide'")
    # Lock the row and read it again: a posting in another transaction can set first_posting_at.
    year = session.get(FinancialYear, year_id, with_for_update=True, populate_existing=True)
    if year is None:
        raise BusinessRuleError("not_found", "Financial year not found")
    if year.first_posting_at is not None:
        raise BusinessRuleError(
            "costing_pool_fixed",
            f"The year {year.code} has postings. Change the costing pool only before the first posting",
        )
    before = {"costing_pool": year.costing_pool}
    year.costing_pool = pool
    session.flush()
    audit.record(
        session,
        user,
        "financial_year.costing_pool",
        "financial_year",
        year.id,
        before=before,
        after={"costing_pool": pool},
    )
    return year


def close_period(session: Session, user: CurrentUser, period_id: int) -> Period:
    period = _get_period(session, period_id)
    if period.status == "closed":
        raise BusinessRuleError("period_closed", "This period is already closed")
    period.status = "closed"
    period.closed_by = user.id
    period.closed_at = _now()
    session.flush()
    audit.record(
        session, user, "period.close", "period", period.id, before={"status": "open"}, after={"status": "closed"}
    )
    return period


def reopen_period(session: Session, user: CurrentUser, period_id: int, reason: str) -> Period:
    """Reopen a closed period. The permission check (director only) is on the endpoint."""
    reason = reason.strip()
    if len(reason) < MIN_REASON_LENGTH:
        raise BusinessRuleError("reason", f"Write a reason of at least {MIN_REASON_LENGTH} characters")
    period = _get_period(session, period_id)
    if period.status == "open":
        raise BusinessRuleError("period_open", "This period is already open")
    period.status = "open"
    period.reopened_by = user.id
    period.reopened_at = _now()
    period.reopen_reason = reason
    session.flush()
    audit.record(
        session,
        user,
        "period.reopen",
        "period",
        period.id,
        before={"status": "closed"},
        after={"status": "open"},
        reason=reason,
    )
    return period


def period_for_date(session: Session, day: date) -> Period | None:
    return session.scalar(select(Period).where(Period.start_date <= day, Period.end_date >= day))


def check_posting_date(session: Session, day: date) -> Period:
    """Raise BusinessRuleError when no document can post on `day`: no financial year, or a closed period."""
    period = period_for_date(session, day)
    if period is None:
        raise BusinessRuleError("no_financial_year", f"No financial year includes {day:%d-%m-%Y}")
    if period.status == "closed":
        raise BusinessRuleError("period_closed", f"The period of {day:%d-%m-%Y} is closed")
    return period


def needs_director_for_backdate(session: Session, document_date: date, today: date) -> bool:
    """True when the document is older than the back-dated days limit (D2, D14)."""
    return (today - document_date).days > get_int_setting(session, "backdate_days_limit")


def _get_year(session: Session, year_id: int) -> FinancialYear:
    year = session.get(FinancialYear, year_id)
    if year is None:
        raise BusinessRuleError("not_found", "Financial year not found")
    return year


def _get_period(session: Session, period_id: int) -> Period:
    period = session.get(Period, period_id, with_for_update=True)
    if period is None:
        raise BusinessRuleError("not_found", "Period not found")
    return period


# --- Settings ----------------------------------------------------------------------------------


def get_setting(session: Session, key: str) -> str:
    if key not in SETTING_DEFAULTS:
        raise BusinessRuleError("unknown_setting", f"Unknown setting {key}")
    row = session.scalar(select(Setting).where(Setting.key == key))
    return row.value if row else SETTING_DEFAULTS[key]


def get_int_setting(session: Session, key: str) -> int:
    return int(get_setting(session, key))


def all_settings(session: Session) -> dict[str, str]:
    return {key: get_setting(session, key) for key in SETTING_DEFAULTS}


def set_setting(session: Session, user: CurrentUser, key: str, value: str) -> str:
    if key not in SETTING_DEFAULTS:
        raise BusinessRuleError("unknown_setting", f"Unknown setting {key}")
    if key == "backdate_days_limit" and (not value.isdigit() or not 0 <= int(value) <= 365):
        raise BusinessRuleError("setting_value", "The back-dated days limit is a whole number from 0 to 365")
    before = get_setting(session, key)
    row = session.scalar(select(Setting).where(Setting.key == key))
    if row is None:
        session.add(Setting(key=key, value=value, changed_by=user.id))
    else:
        row.value = value
        row.changed_by = user.id
    session.flush()
    audit.record(session, user, "setting.change", "setting", key, before={"value": before}, after={"value": value})
    return value
