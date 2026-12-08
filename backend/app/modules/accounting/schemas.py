from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AccountType = Literal["asset", "liability", "equity", "income", "expense"]


class AccountIn(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9.-]{0,19}$")
    name: str = Field(min_length=2, max_length=200)
    type: AccountType
    parent_id: int | None = None
    is_posting: bool = Field(description="False for a group account")


class AccountPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    parent_id: int | None = None
    active: bool | None = None


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    type: AccountType
    parent_id: int | None
    is_posting: bool
    active: bool
