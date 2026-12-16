import pytest

from tracker.collect import load
from tracker.flags import apply, flag, missing_reasons

NAN = float("nan")


@pytest.mark.parametrize("metric,unit,outside,outside_pct,colour", [
    ("revenue", "USD bn", 0, 0, "green"),
    ("revenue", "USD bn", 5, 5.0, "green"),               # exactly on the limit is not "more than"
    ("revenue", "USD bn", 5.1, 5.1, "blue"),
    ("revenue", "USD bn", -5, -5.0, "orange"),
    ("revenue", "USD bn", -5.1, -5.1, "red"),
    ("operating_expenses", "USD bn", 6, 6.0, "red"),      # overspending is the bad side
    ("operating_expenses", "USD bn", -6, -6.0, "blue"),
    ("capital_investment", "USD bn", 6, 6.0, "red"),      # missing the plan either way
    ("capital_investment", "USD bn", -3, -3.0, "orange"),
    ("gross_margin", "%", -1.0, NAN, "orange"),
    ("gross_margin", "%", -1.1, NAN, "red"),
    ("gross_margin", "%", 1.1, NAN, "blue"),
    ("revenue", "USD bn", NAN, NAN, "none"),
])
def test_colours(metric, unit, outside, outside_pct, colour):
    assert flag(metric, unit, outside, outside_pct) == colour


def flagged(**limits):
    return apply(load("variance")[load("variance").columns[:22]], load("variance_reasons"), **limits)


def test_real_flags():
    f = flagged().set_index(["ticker", "period", "metric"]).flag
    assert list(f[f == "red"].index) == [("NVDA", "FY2026Q1", "gross_margin")]
    assert set(f[f == "blue"].index) == {
        ("NVDA", "FY2027Q3", "revenue"), ("NVDA", "FY2026Q2", "operating_expenses"),
        ("MSFT", "FY2026Q1", "azure_growth_cc"), ("MSFT", "FY2026Q4", "azure_growth_cc"),
        ("MSFT", "FY2027Q1", "azure_growth_cc")}


def test_limits_can_be_changed_and_new_big_gaps_are_listed():
    f = flagged(limit_pct=2, limit_points=20)
    assert "red" not in set(f[f.unit == "%"].flag)
    assert ("AWK", "FY2025", "capital_investment") in set(zip(*[missing_reasons(f)[k] for k in ("ticker", "period", "metric")]))


def test_every_big_gap_has_a_reason_and_source():
    f = flagged()
    assert missing_reasons(f).empty
    big = f[f.flag.isin(["red", "blue"])]
    assert len(big) == len(load("variance_reasons"))
    assert set(big.explains_gap) <= {"yes", "partly", "no"}
    assert big.reason_source.str.match(r"https://www\.(sec\.gov|microsoft\.com)/").all()
