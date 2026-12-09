"""Check the complete BricksPrime sample in a rolled-back test transaction."""

from datetime import date

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.devtools import bricksprime
from app.modules.platform.models import Company, User
from tests.fixtures import add_user


def test_bricksprime_history_is_consistent_and_preserves_director(db_session: Session) -> None:
    director = add_user(db_session, "director", roles=("director",))
    reference_date = date(2026, 12, 9)

    result = bricksprime.seed(db_session, director.email, reference_date)

    assert "BricksPrime sample data is ready" in result
    company = db_session.scalar(select(Company))
    assert company is not None and company.trade_name == "BricksPrime Sample"
    user = db_session.scalar(select(User).where(User.email == director.email))
    assert user is not None and user.clerk_user_id == director.clerk_user_id and user.full_name == "Director"
    assert db_session.execute(text("SELECT min(order_date) FROM pur_orders")).scalar_one() == date(2026, 9, 11)
    assert db_session.execute(text("SELECT count(*) FROM led_journal_entries")).scalar_one() > 0
    assert db_session.execute(text("SELECT count(*) FROM led_stock_movements")).scalar_one() > 0
    assert "exists already" in bricksprime.seed(db_session, director.email, reference_date)
