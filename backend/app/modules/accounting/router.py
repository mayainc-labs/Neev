"""Accounting API: chart of accounts."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.accounting import permissions as perm
from app.modules.accounting import service
from app.modules.accounting.schemas import AccountIn, AccountOut, AccountPatch, AccountType
from app.modules.platform import CurrentUser, get_current_user, require_permission

router = APIRouter(prefix="/accounting", tags=["accounting"])

SessionDep = Annotated[Session, Depends(get_session)]
Reader = Annotated[CurrentUser, Depends(get_current_user)]
Editor = Annotated[CurrentUser, Depends(require_permission(perm.ACCOUNTS_EDIT))]


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(
    _: Reader, session: SessionDep, type: AccountType | None = None, active: bool | None = None
) -> list[AccountOut]:
    return [AccountOut.model_validate(a) for a in service.list_accounts(session, type, active)]


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(body: AccountIn, user: Editor, session: SessionDep) -> AccountOut:
    account = service.create_account(session, user, body.model_dump())
    session.commit()
    return AccountOut.model_validate(account)


@router.patch("/accounts/{account_id}", response_model=AccountOut)
def update_account(account_id: int, body: AccountPatch, user: Editor, session: SessionDep) -> AccountOut:
    account = service.update_account(session, user, account_id, body.model_dump(exclude_unset=True))
    session.commit()
    return AccountOut.model_validate(account)
