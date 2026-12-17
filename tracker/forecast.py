"""Phase 4: forecast the rest of the current fiscal year, with base, best and worst cases.

Base case, chosen by testing on past years (see backtest):
  trend     each coming quarter grows at the average rate of the last four quarters
  seasonal  same quarter last year x this year's growth so far (American Water, whose year is seasonal)
Best and worst move the quarters still to come. For costs the best case is lower spending.
American Water's capital forecast assumes no further acquisitions, because single deals cannot be predicted.
Metrics already in % (gross margin, Azure growth) are not forecast.
"""
import pandas as pd

from tracker.flags import LIMIT_PCT, LIMIT_POINTS, flag
from tracker.variance import HIGHER_IS_BETTER

BEST_PCT, WORST_PCT = 5.0, 10.0

# (ticker, metric) -> (method, series to project, long SEC series used to test the method)
MODELS = {
    ("MSFT", "revenue"): ("trend", ["revenue"], "revenue"),
    ("NVDA", "revenue"): ("trend", ["revenue"], "revenue"),
    ("NVDA", "operating_expenses"): ("trend", ["operating_expenses"], "operating_expenses"),
    ("JPM", "net_interest_income"): ("trend", ["net_interest_income"], "net_interest_income_gaap"),
    ("JPM", "adjusted_expense"): ("trend", ["adjusted_expense"], "noninterest_expense"),
    ("AWK", "adjusted_eps"): ("seasonal", ["adjusted_eps_2026_basis", "adjusted_eps"], "eps_gaap"),
    ("AWK", "capital_investment"): ("seasonal", ["capex_gaap"], "capex_gaap"),
}


def quarters(df, ticker, metrics):
    """{(year, quarter): value}, in time order."""
    d = df[(df.ticker == ticker) & df.metric.isin(metrics) & df.period.str.contains("Q")]
    return dict(sorted(((int(p[2:6]), int(p[-1])), v) for p, v in zip(d.period, d.value)))


def project(history, method):
    """Values for the remaining quarters of the last year in history: {(year, quarter): value}."""
    (fy, done), last = list(history.items())[-1]
    left = range(done + 1, 5)
    if method == "trend":
        year_ago = history[fy - 1, done]
        growth = (last / year_ago) ** 0.25
        return {(fy, q): last * growth ** (q - done) for q in left}
    now, before = (sum(history[y, q] for q in range(1, done + 1)) for y in (fy, fy - 1))
    return {(fy, q): history[fy - 1, q] * now / before for q in left}


def backtest(sec, eps_q4=None):
    """Forecast past years using only what was known then. One row per company, metric, year and starting quarter."""
    rows = []
    for (ticker, metric), (method, _, proxy) in MODELS.items():
        h = quarters(sec, ticker, [proxy])
        if metric == "adjusted_eps":
            h = dict(sorted({**h, **(eps_q4 or {})}.items()))
        deals = quarters(sec, ticker, ["acquisitions"]) if metric == "capital_investment" else {}
        for fy in sorted({y for y, _ in h}):
            if not all((y, q) in h for y in (fy, fy - 1) for q in range(1, 5)):
                continue
            real = {q: h[fy, q] + deals.get((fy, q), 0) for q in range(1, 5)}
            for done in (1, 2, 3):
                p = project({k: v for k, v in h.items() if k <= (fy, done)}, method)
                full = sum(real[q] for q in range(1, done + 1)) + sum(p.values())
                rows.append(dict(ticker=ticker, metric=metric, fiscal_year=fy, quarters_known=done, method=method,
                                 forecast=full, actual=sum(real.values()),
                                 year_error_pct=(full / sum(real.values()) - 1) * 100,
                                 next_quarter_error_pct=(p[fy, done + 1] / real[done + 1] - 1) * 100))
    return pd.DataFrame(rows).round(4)


def forecast(actuals, sec, variance, tested, best_pct=BEST_PCT, worst_pct=WORST_PCT,
             limit_pct=LIMIT_PCT, limit_points=LIMIT_POINTS):
    """One row per coming quarter and for the full year, with the original plan where there is one."""
    both = pd.concat([actuals, sec[sec.metric == "capex_gaap"]], ignore_index=True)
    plans = variance.set_index(["ticker", "period", "metric"])
    rows = []
    for (ticker, metric), (method, names, _) in MODELS.items():
        h = quarters(both, ticker, names)
        fy, done = list(h)[-1]
        p = project(h, method)
        if not p:
            continue
        a = actuals[(actuals.ticker == ticker) & (actuals.metric == metric)].set_index("period")
        so_far = f"FY{fy}YTD{done}" if done > 1 else f"FY{fy}Q1"
        ytd = a.value[so_far] if so_far in a.index else sum(h[fy, q] for q in range(1, done + 1))
        lower_is_best = HIGHER_IS_BETTER[metric] is False
        best, worst = (1 - best_pct / 100, 1 + worst_pct / 100) if lower_is_best else (1 + best_pct / 100, 1 - worst_pct / 100)
        t = tested[(tested.ticker == ticker) & (tested.metric == metric) & (tested.quarters_known == done)]
        for q in [*p, "year"]:
            start, rest = (ytd, sum(p.values())) if q == "year" else (0, p[q])
            period = f"FY{fy}" if q == "year" else f"FY{q[0]}Q{q[1]}"
            row = dict(ticker=ticker, period=period, metric=metric, unit=a.unit.iloc[-1], method=method,
                       reported_so_far=ytd if q == "year" else None,
                       base=start + rest, best=start + rest * best, worst=start + rest * worst)
            if q == "year" or q == list(p)[0]:
                row["typical_error_pct"] = t["year_error_pct" if q == "year" else "next_quarter_error_pct"].abs().mean()
                row["years_tested"] = len(t)
            if (ticker, period, metric) in plans.index:
                g = plans.loc[(ticker, period, metric)]
                row.update(plan_low=g.plan_low, plan_high=g.plan_high, latest_low=g.latest_low, latest_high=g.latest_high)
                for case in ("base", "best", "worst"):
                    edge = min(max(row[case], g.plan_low), g.plan_high)
                    row[f"{case}_flag"] = flag(metric, row["unit"], row[case] - edge, (row[case] / edge - 1) * 100,
                                               limit_pct, limit_points)
                row["base_gap_pct"] = (row["base"] / g.plan - 1) * 100
            rows.append(row)
    return pd.DataFrame(rows).round(4)


UNTIL = (2027, 12)  # extend estimates through the end of calendar 2027


def _start(fy, q, fy_end_month):
    """(year, month) a fiscal quarter starts in, as one number: year * 12 + month - 1."""
    end = fy * 12 + fy_end_month - 1 - 3 * (4 - q)
    return end - 2


def outlook(actuals, sec, fy_end, best_pct=BEST_PCT, worst_pct=WORST_PCT, until=UNTIL, variance=None):
    """Estimates after the current fiscal year, through the end of `until` (year, month).

    The same base method carries on: trend keeps the same quarterly growth, seasonal keeps this year's growth on
    last year's quarter. The best and worst cases widen with the square root of how many quarters ahead it is.
    The current year's forecast is left to forecast() and is not repeated here.
    """
    both = pd.concat([actuals, sec[sec.metric == "capex_gaap"]], ignore_index=True)
    limit = until[0] * 12 + until[1] - 1
    rows = []
    for (ticker, metric), (method, names, _) in MODELS.items():
        h = quarters(both, ticker, names)
        if not h:
            continue
        (fy, done), last = list(h.items())[-1]
        known = {**h, **project(h, method)}
        growth = (last / h[fy - 1, done]) ** 0.25
        now, before = (sum(h[y, q] for q in range(1, done + 1)) for y in (fy, fy - 1))
        unit = actuals[(actuals.ticker == ticker) & (actuals.metric == metric)].unit.iloc[-1]
        lower_is_best = HIGHER_IS_BETTER[metric] is False
        mine = []
        y, q = fy, 4
        while True:
            y, q = (y + 1, 1) if q == 4 else (y, q + 1)
            if _start(y, q, fy_end[ticker]) > limit:
                break
            k = (y - fy) * 4 + q - done  # quarters after the last reported one
            base = last * growth ** k if method == "trend" else known[y - 1, q] * now / before
            known[y, q] = base
            up, down = best_pct / 100 * k ** 0.5, worst_pct / 100 * k ** 0.5
            best, worst = (base * (1 - up), base * (1 + down)) if lower_is_best else (base * (1 + up), base * (1 - down))
            mine.append(dict(ticker=ticker, period=f"FY{y}Q{q}", metric=metric, unit=unit, method=method, quarters_ahead=k,
                             base=base, best=best, worst=worst, range_pct=max(up, down) * 100))
        for year in sorted({int(r["period"][2:6]) for r in mine}):
            qs = [r for r in mine if r["period"].startswith(f"FY{year}Q")]
            if len(qs) == 4:
                mine.append(dict(ticker=ticker, period=f"FY{year}", metric=metric, unit=unit, method=method,
                                 quarters_ahead=qs[-1]["quarters_ahead"], base=sum(r["base"] for r in qs),
                                 best=sum(r["best"] for r in qs), worst=sum(r["worst"] for r in qs)))
        rows += mine
    out = pd.DataFrame(rows)
    if variance is not None and len(out):  # the company's own plan, where it gave one this far ahead
        out = out.merge(variance[["ticker", "period", "metric", "plan_low", "plan_high"]], how="left")
    return out.round(4)


def history(actuals, sec, ticker, metric):
    """Reported quarters used by the forecast: {(year, quarter): value}."""
    both = pd.concat([actuals, sec[sec.metric == "capex_gaap"]], ignore_index=True)
    return quarters(both, ticker, MODELS[ticker, metric][1])
