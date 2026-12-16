import pandas as pd
import pytest

from tracker.collect import load
from tracker.variance import HIGHER_IS_BETTER, calculate


@pytest.fixture(scope="module")
def v():
    return load("variance").set_index(["ticker", "period", "metric"])


# Worked out by hand from the published guidance and results, not copied from the program.
@pytest.mark.parametrize("key,gap,gap_pct,outside,effect", [
    (("MSFT", "FY2027Q1", "revenue"), 1.879, 2.0785, 1.329, "better"),             # 92.279 vs 89.85-90.95
    (("NVDA", "FY2027Q3", "revenue"), 7.844, 7.2630, 5.684, "better"),             # 115.844 vs 108 +/- 2%
    (("NVDA", "FY2027Q3", "operating_expenses"), -0.044, -0.4783, -0.044, "better"),  # 9.156 vs 9.2
    (("NVDA", "FY2026Q4", "operating_expenses"), 0.094, 1.4030, 0.094, "worse"),   # 6.794 vs 6.7
    (("JPM", "FY2025", "net_interest_income"), 1.868, 1.9872, 1.868, "better"),    # 95.868 vs first 94, not last 95.8
    (("JPM", "FY2025", "adjusted_expense"), 0.279, 0.2937, 0.279, "worse"),        # 95.279 vs first 95
    (("AWK", "FY2025", "adjusted_eps"), 0.04, 0.7018, 0, "better"),                # 5.74 inside 5.65-5.75
    (("AWK", "FY2025", "capital_investment"), -0.1, -3.0303, -0.1, "neutral"),     # 3.2 vs first 3.3
])
def test_gap_by_hand(v, key, gap, gap_pct, outside, effect):
    r = v.loc[key]
    assert (r.gap, r.gap_pct, r.outside) == pytest.approx((gap, gap_pct, outside), abs=1e-4)
    assert r.effect == effect


def test_percent_metrics_are_in_points(v):
    r = v.loc[("NVDA", "FY2026Q1", "gross_margin")]  # 60.52% vs 70.6% +/- 0.5
    assert r.gap == pytest.approx(-10.08) and r.outside == pytest.approx(-9.58)
    assert pd.isna(r.gap_pct) and pd.isna(r.outside_pct)


@pytest.mark.parametrize("key,share", [
    (("JPM", "FY2026", "net_interest_income"), 75.967),   # 78.246 / 103
    (("AWK", "FY2026", "adjusted_eps"), 76.2768),         # 4.63 / 6.07
    (("AWK", "FY2026", "capital_investment"), 75.6757),   # 2.8 / 3.7
])
def test_year_in_progress_has_share_not_gap(v, key, share):
    assert v.loc[key].share_of_plan_pct == pytest.approx(share, abs=1e-3)
    assert pd.isna(v.loc[key].gap)


def test_budget_is_the_first_guidance_and_updates_are_kept(v):
    r = v.loc[("JPM", "FY2026", "net_interest_income")]
    assert (r.plan, r.plan_date, r.latest_low, r.plan_change) == (103, "2026-01-13", 106.2, 3.2)
    assert v.loc[("AWK", "FY2025", "adjusted_eps")].plan_date == "2024-10-30"


def test_unreported_periods_have_no_numbers(v):
    r = v.loc[("MSFT", "FY2027Q2", "revenue")]
    assert r[["actual", "gap", "gap_pct", "share_of_plan_pct"]].isna().all()


def test_one_row_per_plan_and_every_metric_has_a_direction(v):
    assert v.index.is_unique
    assert set(v.index.get_level_values("metric")) == set(HIGHER_IS_BETTER)
    assert len(calculate(load("match_report"))) == len(v)
