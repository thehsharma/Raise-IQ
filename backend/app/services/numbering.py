"""Human-readable document numbers.

Staff refer to work as "RFQ-2026-0042", not as database id 173. These
functions generate that format.

A note on the race condition: two requests arriving in the same millisecond
could compute the same next number. The columns carry a UNIQUE constraint, so
the second insert fails loudly instead of silently issuing a duplicate
quotation number. At this scale (tens of enquiries a day) that is the right
trade-off; a high-volume system would use a database sequence instead.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import RFQ, Order, ProductionJob, Quotation

#: Width of the zero-padded counter, e.g. 0042.
_COUNTER_WIDTH = 4


def _next_number(db: Session, model, column, prefix: str, year: int) -> str:
    """Find the highest number issued this year and add one."""
    year_prefix = f"{prefix}-{year}-"
    highest = db.scalar(
        select(func.max(column)).where(column.like(f"{year_prefix}%"))
    )
    if highest:
        try:
            counter = int(str(highest).rsplit("-", 1)[-1]) + 1
        except ValueError:  # pragma: no cover - only if data was hand-edited
            counter = 1
    else:
        counter = 1
    return f"{year_prefix}{counter:0{_COUNTER_WIDTH}d}"


def next_rfq_number(db: Session, on: date | None = None) -> str:
    """e.g. RFQ-2026-0001"""
    return _next_number(db, RFQ, RFQ.rfq_number, "RFQ", (on or date.today()).year)


def next_quotation_number(db: Session, on: date | None = None) -> str:
    """e.g. QT-2026-0001"""
    return _next_number(db, Quotation, Quotation.quotation_number, "QT", (on or date.today()).year)


def next_order_number(db: Session, on: date | None = None) -> str:
    """e.g. SO-2026-0001 (sales order)"""
    return _next_number(db, Order, Order.order_number, "SO", (on or date.today()).year)


def next_job_number(db: Session, on: date | None = None) -> str:
    """e.g. JC-2026-0001 (job card)"""
    return _next_number(db, ProductionJob, ProductionJob.job_number, "JC", (on or date.today()).year)
