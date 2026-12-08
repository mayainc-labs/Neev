from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LocationKind = Literal["yard", "in_transit", "site"]


class LocationIn(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{1,15}$", description="Saved in capitals")
    name: str = Field(min_length=2, max_length=200)
    kind: LocationKind
    address: str = ""
    gst_registration_id: int | None = Field(default=None, description="Only for a yard")


class LocationPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    address: str | None = None
    gst_registration_id: int | None = None
    active: bool | None = None


class LocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    kind: LocationKind
    address: str
    gst_registration_id: int | None
    active: bool


class UserLocationsIn(BaseModel):
    location_ids: list[int] = Field(description="Empty list: the user works at all locations")


class UserLocationsOut(BaseModel):
    user_id: int
    all_locations: bool
    location_ids: list[int]
