"""Wording, numbers and chart data for the app. No Streamlit in here, so it can be tested directly."""
import io

import pandas as pd

METRICS = {
    "revenue": "Revenue", "azure_growth_cc": "Azure growth", "gross_margin": "Gross margin",
    "operating_expenses": "Operating expenses", "net_interest_income": "Net interest income",
    "adjusted_expense": "Adjusted expense", "adjusted_eps": "Adjusted EPS", "capital_investment": "Capital spending",
}
HEADLINE = {"MSFT": "revenue", "NVDA": "revenue", "JPM": "net_interest_income", "AWK": "adjusted_eps"}
FLAGS = {"red": "🔴 Big miss", "orange": "🟠 Small miss", "green": "🟢 On plan", "blue": "🔵 Big beat", "none": "⚪ No result yet"}
FLAG_COLOURS = {"Big miss": "#dc3c3d", "Small miss": "#f18a59", "On plan": "#0aac23", "Big beat": "#257de0"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def when(period, fy_end_month):
    """FY2027Q2 with a June year end -> 'Oct–Dec 2026'."""
    fy = int(period[2:6])
    if "Q" not in period:
        return f"{fy}" if fy_end_month == 12 else f"Year to {MONTHS[fy_end_month - 1]} {fy}"
    last = fy_end_month + 3 * int(period[-1])  # months counted from January of the year before
    year = fy - 1 + (last - 1) // 12
    return f"{MONTHS[(last - 3) % 12]}–{MONTHS[(last - 1) % 12]} {year}"


def amount(value, unit):
    if pd.isna(value):
        return "–"
    if unit == "%":
        return f"{value:.1f}%"
    return f"${value:.2f}" if unit == "USD/share" else f"${value:.1f}B"


def span(low, high, unit):
    if pd.isna(low):
        return "None given"
    if low == high:
        return "≈" + amount(low, unit)
    return f"{amount(low, unit).rstrip('B%')}–{amount(high, unit).lstrip('$')}"  # one $ only: Streamlit reads two as a formula


def gap_text(gap, gap_pct, unit):
    if pd.isna(gap):
        return "–"
    return f"{gap:+.1f} points" if unit == "%" else f"{gap_pct:+.1f}%"


def table(flagged, companies):
    """Readable version of the flagged variance table."""
    c = companies.set_index("ticker")
    return pd.DataFrame([{
        "Company": c.name[r.ticker], "Metric": METRICS[r.metric], "Period": when(r.period, c.fy_end_month[r.ticker]),
        "Result": FLAGS[r.flag], "Original plan": span(r.plan_low, r.plan_high, r.unit),
        "Actual": amount(r.actual, r.unit) if r.status == "reported" else "–",
        "Gap": gap_text(r.gap, r.gap_pct, r.unit),
        "Reason given": r.reason if isinstance(r.reason, str) else "",
        "Plan source": r.plan_source, "Actual source": r.actual_source if isinstance(r.actual_source, str) else None,
    } for r in flagged.itertuples()])


def latest_headline(flagged):
    """Each company's most recent finished result on its main metric, biggest gap first."""
    f = flagged[(flagged.status == "reported") & (flagged.metric == flagged.ticker.map(HEADLINE))]
    return f.sort_values("period").groupby("ticker").tail(1).sort_values("gap_pct", key=abs, ascending=False)


def running_total(actuals, ticker, metric, fy):
    """Year-to-date total after each reported quarter: [(1, x), (2, y), ...]."""
    a = actuals[(actuals.ticker == ticker) & (actuals.metric == metric)].set_index("period").value
    out = []
    for n in range(1, 5):
        key = {1: f"FY{fy}Q1", 4: f"FY{fy}"}.get(n, f"FY{fy}YTD{n}")
        parts = [f"FY{fy}Q{i}" for i in range(1, n + 1)]
        if key in a.index:
            out.append((n, a[key]))
        elif all(p in a.index for p in parts):
            out.append((n, a[parts].sum()))
        else:
            break
    return out


def scenario_points(actuals, ahead, ticker, metric, fy_end_month, history=6):
    """Chart rows. A yearly plan is shown as a running total, a quarterly plan quarter by quarter."""
    f = ahead[(ahead.ticker == ticker) & (ahead.metric == metric)]
    year = f[~f.period.str.contains("Q")].iloc[0]
    quarters = f[f.period.str.contains("Q")].sort_values("period")
    fy, rows = int(year.period[2:6]), []
    if pd.notna(year.plan_low):
        done = running_total(actuals, ticker, metric, fy)
        rows += [dict(label=when(f"FY{fy}Q{n}", fy_end_month), reported=v) for n, v in done]
        total = dict.fromkeys(("base", "best", "worst"), done[-1][1])
        for q in quarters.itertuples():
            total = {k: total[k] + getattr(q, k) for k in total}
            rows.append(dict(label=when(q.period, fy_end_month), **total))
        for r in rows:
            r.update(plan_low=year.plan_low, plan_high=year.plan_high)
    else:
        a = actuals[(actuals.ticker == ticker) & (actuals.metric == metric) & actuals.period.str.contains("Q")]
        rows += [dict(label=when(r.period, fy_end_month), reported=r.value)
                 for r in a.sort_values("period").tail(history).itertuples()]
        rows += [dict(label=when(q.period, fy_end_month), base=q.base, best=q.best, worst=q.worst,
                      plan_low=q.plan_low, plan_high=q.plan_high) for q in quarters.itertuples()]
    out = pd.DataFrame(rows).reindex(columns=["label", "reported", "base", "best", "worst", "plan_low", "plan_high"])
    last = out.reported.last_valid_index()  # join the forecast to the last reported point
    out.loc[last, ["base", "best", "worst"]] = out.reported[last]
    return out.assign(order=range(len(out)))


def to_excel(sheets):
    """{sheet name: table} -> bytes of one styled workbook."""
    from tracker import excel  # excel uses this module, so import it late
    return excel.tables(sheets)


def outlook_points(history, ahead, further, fy_end_month, shown=6):
    """Last reported quarters, then this year's forecast and the estimate beyond, one row per quarter."""
    rows = [dict(label=when(f"FY{y}Q{q}", fy_end_month), reported=v) for (y, q), v in list(history.items())[-shown:]]
    for r in pd.concat([ahead, further]).itertuples():
        if "Q" in r.period:
            rows.append(dict(label=when(r.period, fy_end_month), base=r.base, best=r.best, worst=r.worst))
    out = pd.DataFrame(rows).reindex(columns=["label", "reported", "base", "best", "worst", "plan_low", "plan_high"])
    last = out.reported.last_valid_index()  # join the estimate to the last reported point
    out.loc[last, ["base", "best", "worst"]] = out.reported[last]
    return out.assign(order=range(len(out)))
