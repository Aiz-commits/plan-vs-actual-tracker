import pytest

from tracker.collect import load
from tracker.forecast import MODELS, backtest, forecast, outlook, project

Q4 = {(2025, 4): 1.22}


def run(**k):
    f = forecast(load("actuals"), load("actuals_sec"), load("variance"), load("backtest"), **k)
    return f.set_index(["ticker", "period", "metric"])


def test_trend_by_hand():
    # 100 -> 146.41 in four quarters is 10% a quarter
    h = {(2025, 2): 100, (2025, 3): 110, (2025, 4): 121, (2026, 1): 133.1, (2026, 2): 146.41}
    p = project(h, "trend")
    assert p == pytest.approx({(2026, 3): 161.051, (2026, 4): 177.1561})


def test_seasonal_by_hand():
    # this year is running 10% above last year, so each coming quarter is last year's + 10%
    h = {(2025, 1): 10, (2025, 2): 20, (2025, 3): 40, (2025, 4): 15, (2026, 1): 12, (2026, 2): 21}
    assert project(h, "seasonal") == pytest.approx({(2026, 3): 44, (2026, 4): 16.5})


def test_past_year_with_known_result():
    """JPMorgan 2025 from three quarters: 70.448 + 23.966 x (23.966 / 23.405) ^ 0.25, against 95.443 reported."""
    b = backtest(load("actuals_sec"), Q4).set_index(["ticker", "metric", "fiscal_year", "quarters_known"])
    r = b.loc[("JPM", "net_interest_income", 2025, 3)]
    assert r.actual == pytest.approx(95.443)
    assert r.forecast == pytest.approx(70.448 + 23.966 * (23.966 / 23.405) ** 0.25, abs=1e-3)
    assert abs(r.year_error_pct) < 1


def test_backtest_never_sees_the_future():
    sec = load("actuals_sec")
    before = backtest(sec, Q4).set_index(["ticker", "metric", "fiscal_year", "quarters_known"]).forecast
    hide = (sec.ticker == "JPM") & (sec.period == "FY2025Q4")
    sec.loc[hide, "value"] *= 2
    after = backtest(sec, Q4).set_index(["ticker", "metric", "fiscal_year", "quarters_known"]).forecast
    assert hide.any() and after.equals(before)


def test_full_year_is_reported_plus_forecast_quarters():
    f = run()
    r = f.loc[("JPM", "FY2026", "net_interest_income")]
    assert r.reported_so_far == pytest.approx(78.246)
    assert r.base == pytest.approx(78.246 + f.loc[("JPM", "FY2026Q4", "net_interest_income")].base, abs=1e-3)
    assert r.base == pytest.approx(78.246 + 27.145 * (27.145 / 24.071) ** 0.25, abs=1e-3)


def test_scenarios_move_only_the_quarters_to_come():
    f = run(best_pct=5, worst_pct=10)
    rev, cost = f.loc[("MSFT", "FY2027Q2", "revenue")], f.loc[("JPM", "FY2026Q4", "adjusted_expense")]
    assert (rev.best, rev.worst) == pytest.approx((rev.base * 1.05, rev.base * 0.9), abs=1e-3)
    assert (cost.best, cost.worst) == pytest.approx((cost.base * 0.95, cost.base * 1.1), abs=1e-3)
    year = f.loc[("JPM", "FY2026", "adjusted_expense")]
    assert year.worst - year.base == pytest.approx(cost.worst - cost.base, abs=1e-3)


def test_sliders_change_the_result_and_zero_gives_the_base():
    f = run(best_pct=0, worst_pct=0)
    assert f.best.equals(f.base) and f.worst.equals(f.base)


def test_only_the_current_year_and_every_model_is_tested():
    f = run()
    assert set(f.index.get_level_values("period").str[:6]) == {"FY2026", "FY2027"}
    assert set(zip(f.index.get_level_values(0), f.index.get_level_values(2))) == set(MODELS)
    assert (f.years_tested.dropna() >= 2).all()


def test_compared_with_the_original_plan():
    r = run().loc[("JPM", "FY2026", "net_interest_income")]
    assert (r.plan_low, r.latest_low) == (103, 106.2)


def test_outlook_runs_to_end_of_2027_and_widens():
    from tracker.collect import load as raw
    from tracker import db
    L = lambda n: db.typed(raw(n))
    fy_end = L("companies").set_index("ticker").fy_end_month.to_dict()
    o = outlook(L("actuals"), L("actuals_sec"), fy_end, variance=L("variance"))
    last = o[o.period.str.contains("Q")].groupby("ticker").period.max().to_dict()
    assert last == {"MSFT": "FY2028Q2", "NVDA": "FY2028Q4", "JPM": "FY2027Q4", "AWK": "FY2027Q4"}  # all reach Dec 2027
    for _, g in o[o.period.str.contains("Q")].groupby(["ticker", "metric"]):
        assert g.range_pct.is_monotonic_increasing and (g.worst != g.best).all()
    awk = o[(o.ticker == "AWK") & (o.period == "FY2027") & (o.metric == "adjusted_eps")].iloc[0]
    assert (awk.plan_low, awk.plan_high) == (6.53, 6.63)


def test_outlook_trend_carries_on_from_this_years_forecast():
    from tracker.collect import load as raw
    from tracker import db
    L = lambda n: db.typed(raw(n))
    fy_end = L("companies").set_index("ticker").fy_end_month.to_dict()
    ahead = L("forecast").set_index(["ticker", "metric", "period"]).base
    o = outlook(L("actuals"), L("actuals_sec"), fy_end).set_index(["ticker", "metric", "period"]).base
    step = ahead["MSFT", "revenue", "FY2027Q4"] / ahead["MSFT", "revenue", "FY2027Q3"]
    assert o["MSFT", "revenue", "FY2028Q1"] / ahead["MSFT", "revenue", "FY2027Q4"] == pytest.approx(step, rel=1e-3)
