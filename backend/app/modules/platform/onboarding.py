"""Onboarding: the "Getting started" checklist and the tours that each user has seen.

The platform module cannot import the other modules (they import platform). So each module
registers its own checklist steps with `register_onboarding_step`. A step is done when its SQL
`EXISTS` check is true. The frontend has the step text and the screen link.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.modules.platform.models import UserGuide

# Keys that a client can mark as seen. A client cannot store other keys.
CHECKLIST_HIDDEN = "checklist.hidden"
TOUR_KEYS = ("tour.receipt", "tour.trip", "tour.approvals", "tour.transfer")
GUIDE_KEYS = (CHECKLIST_HIDDEN, *TOUR_KEYS)


@dataclass(frozen=True)
class OnboardingStep:
    key: str
    order: int
    permission: str
    # The step is done when this SQL returns a row. Write it as "SELECT 1 FROM … WHERE … LIMIT 1".
    done_sql: str


_STEPS: dict[str, OnboardingStep] = {}


def register_onboarding_step(step: OnboardingStep) -> None:
    _STEPS[step.key] = step


@dataclass(frozen=True)
class StepState:
    key: str
    order: int
    done: bool


def checklist(session: Session, can: Callable[[str], bool]) -> list[StepState]:
    """The steps that the user has the permission to do, in order, with their state."""
    out: list[StepState] = []
    for step in sorted(_STEPS.values(), key=lambda s: s.order):
        if not can(step.permission):
            continue
        done = session.execute(text(step.done_sql)).first() is not None
        out.append(StepState(step.key, step.order, done))
    return out


def seen_guides(session: Session, user_id: int) -> list[str]:
    return list(
        session.scalars(select(UserGuide.guide_key).where(UserGuide.user_id == user_id).order_by(UserGuide.guide_key))
    )


def _check_key(guide_key: str) -> None:
    if guide_key not in GUIDE_KEYS:
        raise NotFoundError("Guide", guide_key)


def mark_seen(session: Session, user_id: int, guide_key: str) -> None:
    _check_key(guide_key)
    session.execute(insert(UserGuide).values(user_id=user_id, guide_key=guide_key).on_conflict_do_nothing())
    session.commit()


def forget(session: Session, user_id: int, guide_key: str | None) -> None:
    """Show one guide again, or all of them when guide_key is None."""
    stmt = delete(UserGuide).where(UserGuide.user_id == user_id)
    if guide_key is not None:
        _check_key(guide_key)
        stmt = stmt.where(UserGuide.guide_key == guide_key)
    session.execute(stmt)
    session.commit()
