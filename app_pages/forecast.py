import pandas as pd
import streamlit as st

from tracker import ui, view
from tracker.forecast import BEST_PCT, MODELS, WORST_PCT, forecast, history, outlook

NOTES = {
    ("NVDA", None): "Nvidia's current quarter has 14 weeks instead of 13. The forecast does not add the extra week, so the real figures could be higher.",
    ("AWK", "capital_investment"): "The company says its plan is on track. This forecast is higher because spending has grown faster than last year. It assumes no further acquisitions.",
    ("AWK", "adjusted_eps"): "The company recently raised the bottom of its range to $6.07, so it expects a stronger last quarter than this forecast does.",
}

st.title("Where will this year end?")
c, ticker = ui.pick_company()
metric = st.segmented_control("Measure", [m for t, m in MODELS if t == ticker], format_func=view.METRICS.get, required=True,
                              default=view.HEADLINE[ticker], key=f"fc_{ticker}")
lower = metric in ("operating_expenses", "adjusted_expense")
left, right = st.columns(2)
best = left.slider(f"Best case: coming quarters are this much {'lower' if lower else 'higher'}", 0.0, 30.0, BEST_PCT, 0.5, format="%.1f%%", key="best")
worst = right.slider(f"Worst case: coming quarters are this much {'higher' if lower else 'lower'}", 0.0, 30.0, WORST_PCT, 0.5, format="%.1f%%", key="worst")

actuals = ui.load("actuals")
ahead = forecast(actuals, ui.load("actuals_sec"), ui.load("variance"), ui.load("backtest"), best, worst,
                 st.session_state.limit_pct, st.session_state.limit_points)
f = ahead[(ahead.ticker == ticker) & (ahead.metric == metric)]
r = f[f.plan_low.notna()].iloc[0]  # the period the company gave a plan for
unit, period = r.unit, view.when(r.period, c.fy_end_month)
row = st.columns([1.5, 1, 1, 1])
row[0].metric(f"Original plan, {period}", view.span(r.plan_low, r.plan_high, unit), border=True)
for col, case, title in zip(row[1:], ("worst", "base", "best"), ("Worst case", "Base case", "Best case")):
    col.metric(title, view.amount(r[case], unit), border=True)
    col.caption(ui.BADGE[r[f"{case}_flag"]])

year = f[~f.period.str.contains("Q")].iloc[0]
if pd.isna(year.plan_low):
    st.markdown(ui.safe(f"**{view.when(year.period, c.fy_end_month)}:** {view.amount(year.worst, unit)} worst, {view.amount(year.base, unit)} base, "
                        f"{view.amount(year.best, unit)} best. {c['name']} gives no plan for the full year."))
with st.container(border=True):
    st.subheader(":material/show_chart: Reported so far, and the forecast")
    st.altair_chart(ui.scenario_chart(view.scenario_points(actuals, ahead, ticker, metric, c.fy_end_month), unit),
                    alt="Reported figures, forecast with best and worst cases, and the original plan")
    st.caption(("Each point is one quarter." if pd.isna(year.plan_low) else "Each point is the total for the year so far.")
               + " The shaded area runs from the worst to the best case.")

further = outlook(actuals, ui.load("actuals_sec"), ui.load("companies").set_index("ticker").fy_end_month.to_dict(),
                  best, worst, variance=ui.load("variance"))
mine = further[(further.ticker == ticker) & (further.metric == metric)]
if len(mine):
    with st.container(border=True):
        st.subheader(":material/update: Estimate to the end of 2027")
        q = mine[mine.period.str.contains("Q")]
        st.caption(f"An estimate, not a plan the company gave. It carries the same method forward. The further out, the less "
                   f"certain, so the range widens: ±{q.range_pct.iloc[0]:.0f}% at first, ±{q.range_pct.iloc[-1]:.0f}% by the last quarter.")
        pts = view.outlook_points(history(actuals, ui.load("actuals_sec"), ticker, metric), f[f.period.str.contains("Q")], mine, c.fy_end_month)
        st.altair_chart(ui.scenario_chart(pts, unit, plan_line=False), alt="Reported quarters, then the estimate to the end of 2027")
        table = pd.DataFrame({"Period": [view.when(p, c.fy_end_month) for p in mine.period],
                              "Worst case": [view.amount(v, unit) for v in mine.worst],
                              "Estimate": [view.amount(v, unit) for v in mine.base],
                              "Best case": [view.amount(v, unit) for v in mine.best],
                              "Company plan": [view.span(lo, hi, unit) if pd.notna(lo) else "None given"
                                               for lo, hi in zip(mine.plan_low, mine.plan_high)]})
        st.dataframe(table, hide_index=True, alt="Estimate for each quarter to the end of 2027")
        if ticker == "NVDA":
            st.warning("Nvidia has grown very fast lately, and this method assumes that pace carries on all year. "
                       "Treat these figures as an upper-end scenario, not an expectation.", icon=":material/warning:")

st.markdown(f"**How reliable is it?** In {int(r.years_tested)} past years, the same method was off by {r.typical_error_pct:.1f}% on average "
            "for this kind of period. That is a small test, so treat it as a rough guide.")
for (t, m), text in NOTES.items():
    if t == ticker and m in (None, metric):
        st.info(ui.safe(text), icon=":material/info:")
with st.expander("How the base case works"):
    st.write("It uses the same quarter last year and applies this year's growth so far, because this company's year is seasonal."
             if r.method == "seasonal" else "Each coming quarter grows at the average rate of the last four quarters.")
