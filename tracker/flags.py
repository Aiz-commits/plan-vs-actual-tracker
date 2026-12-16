"""Phase 3: colour flags, and the company's reason for each big gap.

  green   inside the original range, or better than it by no more than the limit
  orange  worse than the range, up to the limit
  red     worse than the range by more than the limit
  blue    better than the range by more than the limit
  none    no final result yet
Capital investment has no good or bad side, so missing that plan either way counts as worse.
"""
import pandas as pd

from tracker.match import KEY
from tracker.variance import HIGHER_IS_BETTER

LIMIT_PCT = 5.0     # % outside the range, for money and per-share metrics
LIMIT_POINTS = 1.0  # points outside the range, for metrics already in %
NEEDS_REASON = ("red", "blue")


def flag(metric, unit, outside, outside_pct, limit_pct=LIMIT_PCT, limit_points=LIMIT_POINTS):
    if pd.isna(outside):
        return "none"
    if outside == 0:
        return "green"
    size, limit = (abs(outside), limit_points) if unit == "%" else (abs(outside_pct), limit_pct)
    better = HIGHER_IS_BETTER[metric]
    if better is not None and (outside > 0) == better:
        return "blue" if size > limit else "green"
    return "red" if size > limit else "orange"


def apply(variance, reasons, limit_pct=LIMIT_PCT, limit_points=LIMIT_POINTS):
    """Variance table plus flag, reason, its source and the user's note."""
    out = variance.copy()
    out["flag"] = [flag(r.metric, r.unit, r.outside, r.outside_pct, limit_pct, limit_points) for r in out.itertuples()]
    text = reasons.rename(columns={"source_url": "reason_source"}).drop(columns="evidence")
    return out.merge(text, on=KEY, how="left", validate="one_to_one")


def missing_reasons(flagged):
    """Big gaps nobody has explained yet."""
    return flagged[flagged.flag.isin(NEEDS_REASON) & (flagged.reason.isna() | flagged.reason_source.isna())]
