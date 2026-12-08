"""Chart of accounts rules. Every change writes an audit row in the same transaction."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.modules.accounting.models import Account
from app.modules.platform import CurrentUser, record_audit, snapshot


def get_account(session: Session, account_id: int) -> Account:
    account = session.get(Account, account_id)
    if account is None:
        raise NotFoundError("Account", account_id)
    return account


def account_by_code(session: Session, code: str) -> Account:
    account = session.scalar(select(Account).where(Account.code == code))
    if account is None:
        raise NotFoundError("Account", code)
    return account


def list_accounts(session: Session, type_: str | None, active: bool | None) -> Sequence[Account]:
    stmt = select(Account).order_by(Account.code)
    if type_:
        stmt = stmt.where(Account.type == type_)
    if active is not None:
        stmt = stmt.where(Account.active == active)
    return session.scalars(stmt).all()


def _check_parent(session: Session, account_id: int | None, type_: str, parent_id: int | None) -> None:
    if parent_id is None:
        return
    parent = get_account(session, parent_id)
    if parent.is_posting:
        raise BusinessRuleError("parent_is_posting", f"{parent.code} is a posting account. A parent must be a group")
    if parent.type != type_:
        raise BusinessRuleError("parent_type", f"The parent {parent.code} is {parent.type}, not {type_}")
    seen: set[int] = set()
    node: Account | None = parent
    while node is not None:  # A parent must not be the account itself or one of its children.
        if node.id == account_id or node.id in seen:
            raise BusinessRuleError("parent_loop", "This parent makes a loop in the chart of accounts")
        seen.add(node.id)
        node = session.get(Account, node.parent_id) if node.parent_id else None


def create_account(session: Session, user: CurrentUser, data: dict[str, Any]) -> Account:
    data["code"] = data["code"].upper()
    if session.scalar(select(Account).where(Account.code == data["code"])) is not None:
        raise BusinessRuleError("duplicate_account", f"Account {data['code']} exists already")
    _check_parent(session, None, data["type"], data.get("parent_id"))
    account = Account(**data, created_by=user.id)
    session.add(account)
    session.flush()
    record_audit(session, user, "account.create", "account", account.id, after=snapshot(account))
    return account


def update_account(session: Session, user: CurrentUser, account_id: int, changes: dict[str, Any]) -> Account:
    account = get_account(session, account_id)
    if "parent_id" in changes:
        _check_parent(session, account.id, account.type, changes["parent_id"])
    if changes.get("active") is False and not account.is_posting:
        children = session.scalar(select(Account).where(Account.parent_id == account.id, Account.active.is_(True)))
        if children is not None:
            raise BusinessRuleError("group_has_children", f"{account.code} has active accounts under it")
    before = snapshot(account)
    for name, value in changes.items():
        setattr(account, name, value)
    session.flush()
    after = snapshot(account)
    if after != before:
        record_audit(session, user, "account.update", "account", account.id, before=before, after=after)
    return account


def check_posting_account(session: Session, account_id: int) -> Account:
    """For the posting engine: the account exists, is a posting account, and is active."""
    account = get_account(session, account_id)
    if not account.is_posting:
        raise BusinessRuleError("not_posting_account", f"{account.code} is a group account. Post to a posting account")
    if not account.active:
        raise BusinessRuleError("account_inactive", f"{account.code} is not active")
    return account
