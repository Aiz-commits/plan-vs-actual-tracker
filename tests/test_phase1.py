import re

import pandas as pd
import pytest

from tracker.collect import load
from tracker.match import KEY, RULES, match
from tracker.sec import extract, period_label


@pytest.fixture(scope="module")
def d():
    return {n: load(n) for n in ("guidance", "actuals_release", "actuals_sec", "actuals", "match_report")}


def value(df, ticker, period, metric):
    return df[(df.ticker == ticker) & (df.period == period) & (df.metric == metric)].value.item()


@pytest.mark.parametrize("start,end,fye,label", [
    ("2026-07-01", "2026-09-30", 6, "FY2027Q1"),      # Microsoft
    ("2025-07-01", "2026-06-30", 6, "FY2026"),
    ("2026-07-27", "2026-10-25", 1, "FY2027Q3"),      # Nvidia
    ("2026-10-26", "2027-01-31", 1, "FY2027Q4"),      # Nvidia's 14-week quarter
    ("2026-01-26", "2027-01-31", 1, "FY2027"),        # Nvidia's 53-week year
    ("2026-01-01", "2026-09-30", 12, "FY2026YTD3"),
    ("2025-10-01", "2026-09-30", 12, None),           # rolling 12 months is not a fiscal period
])
def test_period_label(start, end, fye, label):
    assert period_label(start, end, fye) == label


def test_missing_q4_is_derived_and_restated_value_wins():
    def f(start, end, val, filed, form="10-Q"):
        return dict(start=start, end=end, val=val * 1e9, filed=filed, form=form, accn="1-2-3")
    tag = "RevenueFromContractWithCustomerExcludingAssessedTax"
    facts = {"facts": {"us-gaap": {tag: {"units": {"USD": [
        f("2025-07-01", "2026-03-31", 70, "2026-04-29"),
        f("2025-07-01", "2026-06-30", 100, "2026-07-29", "10-K"),
        f("2025-07-01", "2026-06-30", 101, "2027-07-29", "10-K")]}}}}}
    assert value(extract(facts, "MSFT", 1, 6), "MSFT", "FY2026Q4", "revenue") == 31


# Numbers read by hand from each company's own release, not from the SEC data feed.
@pytest.mark.parametrize("ticker,period,metric,released,decimals", [
    ("MSFT", "FY2026Q4", "revenue", 90.0, 1),
    ("JPM", "FY2025Q4", "noninterest_expense", 23.983, 3),
    ("JPM", "FY2026YTD3", "net_interest_income_gaap", 77.913, 3),
    ("AWK", "FY2026Q3", "eps_gaap", 1.94, 2),
    ("AWK", "FY2026YTD3", "eps_gaap", 4.56, 2),
    ("AWK", "FY2025", "eps_gaap", 5.69, 2),
])
def test_sec_figures_match_releases(d, ticker, period, metric, released, decimals):
    assert round(value(d["actuals_sec"], ticker, period, metric), decimals) == released


@pytest.mark.parametrize("period,metric,presented", [
    ("FY2025", "net_interest_income", 95.9), ("FY2025", "adjusted_expense", 95.3),
    ("FY2026YTD3", "net_interest_income", 78.2), ("FY2026YTD3", "adjusted_expense", 81.1),
])
def test_jpm_figures_match_its_presentation(d, period, metric, presented):
    assert round(value(d["actuals"], "JPM", period, metric), 1) == presented


@pytest.mark.parametrize("period", ["FY2025", "FY2026YTD3"])
def test_awk_investment_is_capex_plus_acquisitions(d, period):
    s = d["actuals_sec"]
    total = value(s, "AWK", period, "capex_gaap") + value(s, "AWK", period, "acquisitions")
    assert round(total, 1) == value(d["actuals"], "AWK", period, "capital_investment")


def test_guidance_is_complete_and_numbers_are_in_the_quote(d):
    g = d["guidance"]
    assert not g.isna().any().any()
    assert (g.low <= g.high).all() and not g.duplicated(KEY + ["date_given"]).any()
    assert g.source_url.str.match(r"https://www\.(sec\.gov|microsoft\.com)/").all()
    for r in g.itertuples():
        nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", r.evidence)]
        wanted = [round((r.low + r.high) / 2, 4)] if r.form == "plus_minus" else [r.low, r.high]
        assert all(w in nums for w in wanted), r


def test_every_guidance_item_has_a_matching_reported_line(d):
    m = d["match_report"]
    assert len(m) == len(d["guidance"])
    assert set(zip(m.ticker, m.metric)) == set(RULES)
    # each guided metric has at least one real reported figure behind it
    assert (m.groupby(["ticker", "metric"]).actual.count() > 0).all()


def test_unit_mismatch_is_rejected():
    g = pd.DataFrame([dict(ticker="MSFT", period="FY2026Q2", metric="revenue", unit="USD bn", date_given="2025-10-29")])
    a = pd.DataFrame([dict(ticker="MSFT", period="FY2026Q2", metric="revenue", unit="%", value=1, source_url="x")])
    with pytest.raises(AssertionError, match="unit mismatch"):
        match(g, a)
