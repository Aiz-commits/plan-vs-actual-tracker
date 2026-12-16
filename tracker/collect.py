"""Rebuild all data: python -m tracker.collect  (add --check-sources to re-read every source link)."""
import html
import re
import sys
from pathlib import Path

import pandas as pd

from tracker import flags, forecast, match, sec, variance

DATA = Path(__file__).parent.parent / "data"


def load(name):
    return pd.read_csv(DATA / f"{name}.csv")


def page_text(raw):
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def check_sources(df):
    """Rows whose quoted wording is not on the page they link to."""
    pages, bad = {}, []
    for r in df.itertuples():
        if r.source_url not in pages:
            pages[r.source_url] = page_text(sec.get(r.source_url).text)
        if r.evidence not in pages[r.source_url]:
            bad.append(f"{r.ticker} {r.period} {r.metric} {r.source_url}: {r.evidence}")
    print(f"Sources: {len(df) - len(bad)} of {len(df)} rows found word for word on {len(pages)} pages")
    return bad


def main():
    guidance, release, reasons = load("guidance"), load("actuals_release"), load("variance_reasons")
    reported = sec.download(load("companies"))
    reported.to_csv(DATA / "actuals_sec.csv", index=False)
    actuals = match.build_actuals(reported, release)
    actuals.to_csv(DATA / "actuals.csv", index=False)
    result = match.match(guidance, actuals)
    result.to_csv(DATA / "match_report.csv", index=False)
    gaps = flags.apply(variance.calculate(result), reasons)
    gaps.to_csv(DATA / "variance.csv", index=False)
    # SEC filings no longer give a separate fourth-quarter EPS, so 2025's comes from the year-end release.
    tested = forecast.backtest(reported, eps_q4={(2025, 4): 1.22})
    tested.to_csv(DATA / "backtest.csv", index=False)
    ahead = forecast.forecast(actuals, reported, gaps, tested)
    ahead.to_csv(DATA / "forecast.csv", index=False)
    print(f"{len(reported)} SEC figures, {len(guidance)} guidance rows, {len(actuals)} matched-definition actuals")
    print(gaps[["ticker", "period", "metric", "plan_low", "plan_high", "actual", "status", "gap", "gap_pct", "outside",
                "outside_pct", "flag", "explains_gap"]].round(2).to_string(index=False, na_rep="-"))
    print("\nForecast for the current fiscal year")
    print(ahead[["ticker", "period", "metric", "worst", "base", "best", "plan_low", "plan_high", "base_gap_pct",
                 "base_flag", "typical_error_pct", "years_tested"]].round(2).to_string(index=False, na_rep="-"))
    todo = flags.missing_reasons(gaps)
    if len(todo):
        print("\nNEEDS A REASON in variance_reasons.csv:\n" + todo[match.KEY + ["flag"]].to_string(index=False))
    if "--check-sources" in sys.argv:
        bad = check_sources(guidance) + check_sources(release) + check_sources(reasons)
        if bad:
            sys.exit("NOT FOUND:\n" + "\n".join(bad))


if __name__ == "__main__":
    main()
