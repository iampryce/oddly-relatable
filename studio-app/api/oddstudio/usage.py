"""Spending on paid providers (ElevenLabs): checked against the monthly limit and logged. Claude is not billed here:
it runs on the owner's subscription and calls this studio's MCP tools."""
from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from . import options
from .errors import BudgetExceeded
from .models import ApiUsage, now


def month_spend(db: Session) -> float:
    start = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return float(db.query(func.coalesce(func.sum(ApiUsage.cost_usd), 0.0)).filter(ApiUsage.created_at >= start).scalar())


def check_budget(db: Session, estimate: float) -> None:
    limit = options.get(db, "spending")["monthly_limit_usd"]
    spent = month_spend(db)
    if spent + estimate > limit:
        raise BudgetExceeded(f"This would pass the monthly spending limit (${spent:.2f} used of ${limit:.2f}; this step is "
                             f"about ${estimate:.2f}). Raise the limit in Settings to continue.")


def record(db: Session, service: str, purpose: str, cost: float, project_id=None, input_units: int = 0) -> None:
    db.add(ApiUsage(service=service, purpose=purpose, project_id=project_id, cost_usd=cost, input_units=input_units,
                    output_units=0))
    db.commit()
