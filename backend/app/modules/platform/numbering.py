"""Document numbers: GRN/26-27/0001.

A number is taken in the same transaction as the document, with a row lock on the series. When the
transaction rolls back, the number is not used, so no gap comes from a failed save. A saved
document keeps its number for ever, also when it is rejected: a number is never reused.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.modules.platform.models import FinancialYear, NumberSeries
from app.modules.platform.permissions import DOCUMENT_TYPES


def next_number(session: Session, document_type: str, document_date: date) -> str:
    doc_type = DOCUMENT_TYPES.get(document_type)
    if doc_type is None:
        raise BusinessRuleError("unknown_document_type", f"Unknown document type {document_type}")
    year = session.scalar(
        select(FinancialYear).where(FinancialYear.start_date <= document_date, FinancialYear.end_date >= document_date)
    )
    if year is None:
        raise BusinessRuleError("no_financial_year", f"No financial year includes {document_date:%d-%m-%Y}")

    # Create the series once; concurrent first calls do not fail.
    session.execute(
        insert(NumberSeries)
        .values(document_type=document_type, financial_year_id=year.id, prefix=f"{doc_type.prefix}/{year.code[2:]}/")
        .on_conflict_do_nothing(constraint="uq_plat_number_series_type_year")
    )
    series = session.scalars(
        select(NumberSeries)
        .where(NumberSeries.document_type == document_type, NumberSeries.financial_year_id == year.id)
        .with_for_update()
    ).one()
    number = series.next_number
    series.next_number = number + 1
    session.flush()
    return f"{series.prefix}{number:0{series.padding}d}"
