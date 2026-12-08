"""Inventory tables. Prefix: inv_. Stock movements are ledger rows in app.posting (led_)."""

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.modules.platform import Audited

LOCATION_KINDS = ("yard", "in_transit", "site")


class Location(Audited, Base):
    """A place that holds stock. A branch (scope 4.1) is a yard with its own GST registration."""

    __tablename__ = "inv_locations"
    __table_args__ = (
        CheckConstraint("kind IN ('yard', 'in_transit', 'site')", name="kind"),
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9_-]{1,15}$'", name="code"),
        CheckConstraint("gst_registration_id IS NULL OR kind = 'yard'", name="gst_only_yard"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(12))
    address: Mapped[str] = mapped_column(Text, server_default="")
    gst_registration_id: Mapped[int | None] = mapped_column(ForeignKey("plat_gst_registrations.id"))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class UserLocation(Base):
    """The locations where a user can work. A user with no row works at all locations."""

    __tablename__ = "inv_user_locations"

    user_id: Mapped[int] = mapped_column(ForeignKey("plat_users.id"), primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("inv_locations.id"), primary_key=True)
