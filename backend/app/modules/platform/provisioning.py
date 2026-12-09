"""The start data of a new organisation (plan 2026-12-09-platform-onboarding.md, part 1).

Each module registers a seed function. `provision` runs them in registration order, with the new
organisation on the session. Platform does not import other modules (layer rule): the modules
register here at start-up.
"""

from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.tenancy import current_org
from app.modules.platform.models import Role, RolePermission

OrgSeed = Callable[[Session], None]
_SEEDS: dict[str, OrgSeed] = {}


def register_org_seed(name: str, seed: OrgSeed) -> None:
    _SEEDS[name] = seed


# code -> (name, all permissions, permission codes). The codes are strings, so platform does not
# import the modules that own them. A director can change these permissions later.
_VIEW = ["catalog.view", "inventory.view", "logistics.view", "parties.view", "purchasing.view"]
STANDARD_ROLES: dict[str, tuple[str, bool, list[str]]] = {
    "director": ("Director", True, []),
    "accountant": (
        "Accountant",
        False,
        [
            *_VIEW,
            "accounting.accounts.edit",
            "approvals.view",
            "catalog.edit",
            "inventory.adjustments.edit",
            "inventory.transfers.edit",
            "logistics.trips.edit",
            "parties.edit",
            "platform.period.close",
            "purchasing.bills.edit",
            "purchasing.orders.edit",
            "purchasing.receipts.edit",
        ],
    ),
    "manager": (
        "Manager",
        False,
        [
            *_VIEW,
            "approvals.view",
            "catalog.edit",
            "inventory.adjustments.edit",
            "inventory.transfers.edit",
            "logistics.trips.edit",
            "parties.edit",
            "purchasing.bills.edit",
            "purchasing.orders.edit",
            "purchasing.receipts.edit",
        ],
    ),
    "yard_staff": (
        "Yard staff",
        False,
        [*_VIEW, "inventory.transfers.edit", "logistics.trips.edit", "purchasing.receipts.edit"],
    ),
    "driver": ("Driver", False, ["logistics.view", "parties.view", "catalog.view"]),
    "labour": ("Labour", False, ["inventory.view", "catalog.view"]),
    "viewer": ("Viewer", False, list(_VIEW)),
}


def seed_roles(session: Session) -> None:
    for code, (name, all_permissions, codes) in STANDARD_ROLES.items():
        role = Role(code=code, name=name, all_permissions=all_permissions, is_system=True)
        session.add(role)
        session.flush()
        session.add_all(RolePermission(role_id=role.id, code=c) for c in sorted(set(codes)))
    session.flush()


register_org_seed("platform.roles", seed_roles)


def provision(session: Session) -> None:
    """Add the start data to the organisation on the session (a new, empty organisation)."""
    if current_org(session) is None:
        raise RuntimeError("Put the new organisation on the session first")
    for seed in _SEEDS.values():
        seed(session)
