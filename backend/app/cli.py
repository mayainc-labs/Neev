"""Command-line tools for administrators.

    uv run python -m app.cli make-director <email> [--force]
    uv run python -m app.cli seed-demo <email>      (APP_ENV=local only: demo data, see devtools/demo.py)
    uv run python -m app.cli seed-showcase <email>  (APP_ENV=local only: five weeks of showcase data, see
                                                     devtools/showcase.py)
    uv run python -m app.cli seed-bricksprime <email> [--date YYYY-MM-DD]

A new Clerk user starts disabled (see webhooks.py). This command activates the user with the
given email and gives the user the director role. Use it once, for the first director. After that,
the director manages users in the ERP. When an active director exists, the command refuses unless
--force is given (for recovery only).
"""

import sys
from datetime import date

from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.modules.platform import audit
from app.modules.platform.models import Membership, Role, User, UserRole
from app.modules.platform.organizations import OrganisationChoiceError, ensure_membership, use_only_org


def make_director(email: str, force: bool = False) -> str:
    with SessionLocal() as session:
        users = list(session.scalars(select(User).where(User.email == email)))
        if not users:
            return (
                f"No user with the email {email}. Sign in once with Clerk first, so that the webhook creates the user."
            )
        if len(users) > 1:
            return f"More than one user has the email {email}. Fix the users first."
        try:
            org_id = use_only_org(session)
        except OrganisationChoiceError as exc:
            return str(exc)
        role = session.scalar(select(Role).where(Role.code == "director"))
        if role is None:
            return "The director role does not exist. Run `make migrate` first."
        active_directors = session.scalar(
            select(func.count())
            .select_from(UserRole)
            .join(Membership, Membership.user_id == UserRole.user_id)
            .where(UserRole.role_id == role.id, Membership.org_id == org_id, Membership.status == "active")
        )
        if active_directors and not force:
            return "An active director exists. The director manages users in the ERP. Use --force only for recovery."
        user = users[0]
        member = ensure_membership(session, org_id, user.id)
        before = {"status": member.status}
        user.status = "active"
        member.status = "active"
        if session.get(UserRole, (user.id, role.id)) is None:
            session.add(UserRole(user_id=user.id, role_id=role.id))
        audit.record(
            session,
            "cli",
            "user.make_director",
            "user",
            user.id,
            before=before,
            after={"status": "active", "role": "director"},
            reason="--force" if force else "",
        )
        session.commit()
        return f"{email} is now an active director."


def main(argv: list[str]) -> int:
    if len(argv) in (2, 3) and argv[0] == "make-director" and argv[2:] in ([], ["--force"]):
        print(make_director(argv[1], force=argv[2:] == ["--force"]))
        return 0
    if len(argv) == 2 and argv[0] == "seed-demo":
        from app.devtools import demo

        with SessionLocal() as session:
            use_only_org(session)
            print(demo.seed(session, argv[1]))
        return 0
    if len(argv) == 2 and argv[0] == "seed-showcase":
        from app.devtools import showcase

        with SessionLocal() as session:
            use_only_org(session)
            print(showcase.seed(session, argv[1]))
        return 0
    if argv and argv[0] == "seed-bricksprime" and len(argv) in (2, 4):
        from app.devtools import bricksprime

        if len(argv) == 4 and argv[2] != "--date":
            return 2
        reference_date = date.fromisoformat(argv[3]) if len(argv) == 4 else None
        with SessionLocal() as session:
            use_only_org(session)
            result = bricksprime.seed(session, argv[1], reference_date)
            print(result)
        return 0 if result.startswith("BricksPrime sample data is ready.") else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
