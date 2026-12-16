"""Pair each guidance item with a reported figure that uses the same definition."""
import pandas as pd

KEY = ["ticker", "period", "metric"]

# (ticker, metric) -> (kind of match, where the actual comes from)
RULES = {
    ("MSFT", "revenue"): ("direct SEC line", "Revenue"),
    ("MSFT", "azure_growth_cc"): ("release only", "Growth % in the earnings release; not in SEC data feed"),
    ("NVDA", "revenue"): ("direct SEC line", "Revenue"),
    ("NVDA", "gross_margin"): ("calculated from SEC lines", "Gross profit / revenue"),
    ("NVDA", "operating_expenses"): ("direct SEC line", "Operating expenses (GAAP)"),
    ("JPM", "net_interest_income"): ("release only", "Managed net interest income; SEC line is about $0.1bn a quarter lower"),
    ("JPM", "adjusted_expense"): ("SEC line adjusted", "SEC noninterest expense minus legal expense from the release"),
    ("AWK", "adjusted_eps"): ("release only", "Adjusted EPS; SEC line is GAAP EPS"),
    ("AWK", "capital_investment"): ("release only", "Total invested incl. acquisitions; SEC capex line excludes them"),
}


def add_periods(df):
    """Add full-year or year-to-date totals from quarters (money amounts only)."""
    out = []
    q = df[df.period.str.contains("Q")].assign(fy=lambda d: d.period.str[:6], n=lambda d: d.period.str[-1].astype(int))
    for (_, _, fy), g in q.groupby(["ticker", "metric", "fy"]):
        n = g.n.max()
        if n > 1 and sorted(g.n) == list(range(1, n + 1)):
            last = g.sort_values("n").iloc[-1]
            out.append({**last[df.columns], "period": fy if n == 4 else f"{fy}YTD{n}",
                        "value": round(g.value.sum(), 6), "method": "sum of quarters"})
    return pd.DataFrame(out, columns=df.columns)


def build_actuals(sec, release):
    """Actuals on the same definition as the guidance."""
    cols = ["ticker", "period", "metric", "unit", "value", "method", "source_url"]
    rel = release.assign(method="company release")[cols]
    sec = sec[cols]

    rev, gp = (sec[(sec.ticker == "NVDA") & (sec.metric == m)].set_index("period") for m in ("revenue", "gross_profit"))
    gm = gp.assign(metric="gross_margin", unit="%", value=(gp.value / rev.value * 100).round(2),
                   method="gross profit / revenue, SEC tags").reset_index()[cols]

    exp = sec[sec.metric == "noninterest_expense"].set_index("period")
    legal = rel[rel.metric == "legal_expense"].set_index("period")
    adj = exp.loc[legal.index].assign(metric="adjusted_expense", method="SEC NoninterestExpense minus legal expense in release")
    adj["value"] = (adj.value - legal.value).round(6)
    adj = adj.reset_index()[cols]

    nii = rel[(rel.ticker == "JPM") & (rel.metric == "net_interest_income")]
    totals = add_periods(pd.concat([adj, nii], ignore_index=True))
    direct = sec[[k in RULES for k in zip(sec.ticker, sec.metric)]]
    other = rel[rel.metric != "legal_expense"]
    return pd.concat([direct, gm, adj, other, totals], ignore_index=True).sort_values(KEY, ignore_index=True)


def match(guidance, actuals):
    """Every guidance row with its actual, or year-to-date figure, or 'not reported yet'."""
    a = actuals.set_index(KEY)
    assert a.index.is_unique, "two actuals for one company, period and metric"
    rows = []
    for g in guidance.itertuples(index=False):
        kind, line = RULES[g.ticker, g.metric]
        hit, status = None, "not reported yet"
        for p in [g.period] + [f"{g.period}YTD{n}" for n in (3, 2)] + [f"{g.period}Q1"]:
            if (g.ticker, p, g.metric) in a.index:
                hit = a.loc[(g.ticker, p, g.metric)]
                status = "reported" if p == g.period else f"part year: {p}"
                break
        if hit is not None:
            assert hit.unit == g.unit, f"unit mismatch for {g.ticker} {g.period} {g.metric}"
        rows.append({**g._asdict(), "match_kind": kind, "reported_line": line, "actual_status": status,
                     "actual": None if hit is None else hit.value,
                     "actual_source": None if hit is None else hit.source_url})
    out = pd.DataFrame(rows)
    latest = out.groupby(KEY).date_given.transform("max")
    return out.assign(is_latest=out.date_given == latest)
