"""Phase 2: gap between the original plan and the actual.

The budget is the FIRST guidance a company gave for a period. Later updates are shown beside it.
  gap          actual minus the middle of the original range
  gap_pct      gap as % of that middle (blank for metrics already in %, whose gap is in points)
  outside      distance beyond the nearest end of the range, 0 when inside it
  outside_pct  outside as % of that end (blank for metrics already in %)
A year still in progress gets no gap, only the share of the plan reached so far.
"""
import pandas as pd

from tracker.match import KEY

# Is a higher actual good news? None = neither (spending more on pipes is not better or worse).
HIGHER_IS_BETTER = {
    "revenue": True, "azure_growth_cc": True, "gross_margin": True, "net_interest_income": True,
    "adjusted_eps": True, "operating_expenses": False, "adjusted_expense": False, "capital_investment": None,
}

COLUMNS = ["ticker", "period", "metric", "unit", "plan_low", "plan_high", "plan", "plan_date", "actual", "status",
           "gap", "gap_pct", "outside", "outside_pct", "effect", "share_of_plan_pct",
           "latest_low", "latest_high", "latest_date", "plan_change", "plan_source", "actual_source"]


def effect(metric, gap):
    better = HIGHER_IS_BETTER[metric]
    if better is None or gap == 0:
        return "neutral"
    return "better" if (gap > 0) == better else "worse"


def calculate(matched):
    rows = []
    for (ticker, period, metric), g in matched.sort_values("date_given").groupby(KEY, sort=False):
        first, last = g.iloc[0], g.iloc[-1]
        plan = (first.low + first.high) / 2
        row = dict(ticker=ticker, period=period, metric=metric, unit=first.unit,
                   plan_low=first.low, plan_high=first.high, plan=plan, plan_date=first.date_given,
                   latest_low=last.low, latest_high=last.high, latest_date=last.date_given,
                   plan_change=(last.low + last.high) / 2 - plan,
                   actual=first.actual, status=first.actual_status, plan_source=first.source_url,
                   actual_source=first.actual_source)
        is_pct = first.unit == "%"
        if first.actual_status == "reported":
            a = first.actual
            edge = min(max(a, first.low), first.high)
            row.update(gap=a - plan, outside=a - edge, effect=effect(metric, round(a - plan, 6)))
            if not is_pct:
                row.update(gap_pct=(a - plan) / plan * 100, outside_pct=(a - edge) / edge * 100)
        elif pd.notna(first.actual) and not is_pct:
            row["share_of_plan_pct"] = first.actual / plan * 100
        rows.append(row)
    return pd.DataFrame(rows).reindex(columns=COLUMNS).sort_values(KEY, ignore_index=True).round(4)
