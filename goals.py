"""Goal forecasting derived from current monthly saving behaviour."""

from __future__ import annotations

import math
from datetime import date


def forecast_goal(goal_amount: float, current_saved: float, monthly_income: float, monthly_spending: float) -> dict[str, object]:
    monthly_saving = monthly_income - monthly_spending
    remaining = max(goal_amount - current_saved, 0)
    if remaining == 0:
        return {"monthly_saving": monthly_saving, "months": 0, "message": "Goal already funded."}
    if monthly_saving <= 0:
        return {"monthly_saving": monthly_saving, "months": None, "message": "Your current monthly spending leaves no savings for this goal."}
    months = math.ceil(remaining / monthly_saving)
    completion_month = date.today().month - 1 + months
    completion_year = date.today().year + completion_month // 12
    completion_month = completion_month % 12 + 1
    return {
        "monthly_saving": monthly_saving,
        "months": months,
        "message": f"At this pace, you could reach the goal around {date(completion_year, completion_month, 1).strftime('%B %Y')}.",
    }
