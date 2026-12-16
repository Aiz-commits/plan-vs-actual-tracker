"""Download reported figures from SEC EDGAR (free, no key)."""
import os
import time
from datetime import date

import pandas as pd
import requests

# SEC asks callers to identify themselves. Set SEC_USER_AGENT to your own
# "app name contact@email" if you want to include a contact address.
USER_AGENT = os.environ.get("SEC_USER_AGENT", "generic-research-client/1.0")

# metric -> (SEC XBRL tag, unit in the feed, divisor, unit we store)
TAGS = {
    "MSFT": {"revenue": ("RevenueFromContractWithCustomerExcludingAssessedTax", "USD", 1e9, "USD bn")},
    "NVDA": {
        "revenue": ("Revenues", "USD", 1e9, "USD bn"),
        "gross_profit": ("GrossProfit", "USD", 1e9, "USD bn"),
        "operating_expenses": ("OperatingExpenses", "USD", 1e9, "USD bn"),
    },
    "JPM": {
        "net_interest_income_gaap": ("InterestIncomeExpenseNet", "USD", 1e9, "USD bn"),
        "noninterest_expense": ("NoninterestExpense", "USD", 1e9, "USD bn"),
    },
    "AWK": {
        "eps_gaap": ("EarningsPerShareDiluted", "USD/shares", 1, "USD/share"),
        "capex_gaap": ("PaymentsToAcquirePropertyPlantAndEquipment", "USD", 1e9, "USD bn"),
        "acquisitions": ("PaymentsToAcquireBusinessesNetOfCashAcquired", "USD", 1e9, "USD bn"),
    },
}
NOT_ADDITIVE = {"eps_gaap"}  # per-share figures cannot be subtracted to get a quarter


def get(url):
    time.sleep(0.2)  # stay well under SEC's 10 requests a second
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
    r.raise_for_status()
    return r


def period_label(start, end, fy_end_month):
    """Fiscal period for a date range: FY2026Q2, FY2026YTD3 (first 3 quarters) or FY2026."""
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    quarters = round(((e - s).days + 1) / 91.3)
    quarter = ((e.month - fy_end_month - 1) % 12) // 3 + 1
    year = e.year + (e.month > fy_end_month)
    if quarters == 4 and quarter == 4:
        return f"FY{year}"
    if quarters == 1:
        return f"FY{year}Q{quarter}"
    if quarters == quarter:
        return f"FY{year}YTD{quarter}"
    return None  # e.g. rolling 12 months


def extract(facts, ticker, cik, fy_end_month, since="2022-01-01"):
    """One row per period, keeping the most recently filed value."""
    rows = {}
    for metric, (tag, feed_unit, div, unit) in TAGS[ticker].items():
        for x in sorted(facts["facts"]["us-gaap"][tag]["units"][feed_unit], key=lambda x: x["filed"]):
            if "start" not in x or x["start"] < since or x["form"] not in ("10-K", "10-Q"):
                continue
            p = period_label(x["start"], x["end"], fy_end_month)
            if p:
                url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{x['accn'].replace('-', '')}/"
                rows[metric, p] = dict(ticker=ticker, period=p, period_end=x["end"], metric=metric,
                                       unit=unit, value=round(x["val"] / div, 6), method=f"SEC tag {tag}",
                                       source_url=url)
    return fill_quarters(rows)


def fill_quarters(rows):
    """Reports give year-to-date totals, so a missing quarter = this total minus the previous one."""
    out = dict(rows)
    for (metric, p), r in rows.items():
        if metric in NOT_ADDITIVE or "Q" in p:
            continue
        fy, _, n = p.partition("YTD")
        n = int(n or 4)
        prev = rows.get((metric, f"{fy}YTD{n - 1}" if n > 2 else f"{fy}Q1"))
        if prev and (metric, f"{fy}Q{n}") not in rows:
            out[metric, f"{fy}Q{n}"] = {**r, "period": f"{fy}Q{n}", "value": round(r["value"] - prev["value"], 6),
                                        "method": f"{p} minus {prev['period']}, {r['method']}"}
    return pd.DataFrame(out.values())


def download(companies):
    frames = []
    for c in companies.itertuples():
        facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c.cik:010d}.json").json()
        frames.append(extract(facts, c.ticker, c.cik, c.fy_end_month))
    return pd.concat(frames).sort_values(["ticker", "metric", "period_end", "period"], ignore_index=True)
