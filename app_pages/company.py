import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from tracker import db, excel, ui, view

st.title("One company: plan against result")
c, ticker = ui.pick_company()
f = ui.flagged()
f = f[f.ticker == ticker]
metric = st.segmented_control("Measure", list(f.metric.unique()), format_func=view.METRICS.get, required=True,
                              default=view.HEADLINE[ticker], key=f"metric_{ticker}")
m = f[f.metric == metric].sort_values("period")
unit, yearly = m.unit.iloc[0], not m.period.str.contains("Q").any()
ahead = ui.load("forecast")


def name(period):
    return view.when(period, c.fy_end_month)


now = m[m.status != "reported"].iloc[0]  # the plan now running
last = m[m.status == "reported"].iloc[-1]
fc = ahead[(ahead.ticker == ticker) & (ahead.metric == metric) & (ahead.period == now.period)]
row = st.columns([1.5, 1, 1, 1])
row[0].metric(f"Plan, {name(now.period)}", view.span(now.plan_low, now.plan_high, unit), border=True, height="stretch")
if yearly:
    row[1].metric("Actual so far", view.amount(now.actual, unit), border=True, height="stretch")
    row[2].metric("Share of plan reached", f"{now.share_of_plan_pct:.0f}%", border=True, height="stretch",
                  help="A year in progress has no gap yet, only the part of the plan already reached")
else:
    row[1].metric(f"Actual, {name(last.period)}", view.amount(last.actual, unit), border=True, height="stretch")
    row[2].metric(f"Gap, {name(last.period)}", view.gap_text(last.gap, last.gap_pct, unit), border=True, height="stretch")
row[3].metric(f"Forecast, {name(now.period)}", view.amount(fc.base.iloc[0], unit) if len(fc) else "Not forecast", border=True, height="stretch")
if now.plan_change:
    st.caption(ui.safe(f"The company has since updated this plan to {view.span(now.latest_low, now.latest_high, unit)} ({now.latest_date})."))

with st.container(border=True):
    if yearly:
        st.subheader(":material/show_chart: How the year is building towards the plan")
        pts = view.scenario_points(ui.load("actuals"), ahead, ticker, metric, c.fy_end_month)
        st.altair_chart(ui.scenario_chart(pts, unit), alt="Running total for the year against the original plan")
        st.caption("Each point is the total for the year so far. The shaded area runs from the worst to the best case.")
    else:
        st.subheader(":material/show_chart: Plan and actual, quarter by quarter")
        d = m.assign(label=m.period.map(name), plan_text=[view.span(r.plan_low, r.plan_high, unit) for r in m.itertuples()],
                     actual_text=[view.amount(r.actual, unit) for r in m.itertuples()],
                     gap_text=[view.gap_text(r.gap, r.gap_pct, unit) for r in m.itertuples()])
        st.altair_chart(ui.plan_chart(d, unit), alt="Plan range and actual for each quarter")

st.subheader(f":material/table_rows: All {c['name']} plans")
table = view.table(f.sort_values(["metric", "period"], ascending=[True, False]), ui.load("companies")).drop(columns="Company")
st.dataframe(table, hide_index=True, column_config=ui.link_columns(), alt=f"All {c['name']} plans and results")
ui.export(f"{ticker}_plan_vs_actual.xlsx", excel.report(f, ui.load("companies"), None, ahead[ahead.ticker == ticker],
                       ui.outlook().query("ticker == @ticker")),
          "export_one")

big = f[f.flag.isin(["red", "blue"])]
if len(big):
    st.subheader(":material/lightbulb: Why the big gaps happened")
for r in big.itertuples():
    with st.container(border=True):
        st.markdown(f"{ui.BADGE[r.flag]}: **{view.METRICS[r.metric]}, {name(r.period)}**")
        if not isinstance(r.reason, str):
            st.write("No reason recorded yet.")
            continue
        st.markdown(ui.safe(r.reason) + f" [Source]({r.reason_source})")
        old = r.user_note if isinstance(r.user_note, str) else ""
        if not db.can_edit_notes():
            if old:
                st.caption("Note: " + ui.safe(old))
            continue
        key = f"note_{r.ticker}_{r.period}_{r.metric}"
        with st.form(key + "_form", border=False):
            note = st.text_input("Your note", old, key=key, max_chars=500)
            if st.form_submit_button("Save note") and note != old:
                try:
                    ui.save_note(r.ticker, r.period, r.metric, note)
                    st.toast("Note saved")
                except (SQLAlchemyError, LookupError):
                    st.error("The note was not saved, because the database did not accept it. Try again.")
