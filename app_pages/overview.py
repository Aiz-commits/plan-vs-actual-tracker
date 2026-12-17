import altair as alt
import streamlit as st

from tracker import ui, view

st.title("Did these companies hit their own plan?")
st.markdown("Big companies make plans. Do they keep them? Each **plan** below is set against what **really happened**.")

f, companies = ui.flagged(), ui.load("companies")
done = f[f.status == "reported"]
n = done.flag.value_counts()
c = companies.set_index("ticker")
with st.container(horizontal=True):
    st.metric(":material/fact_check: Plans with a result", len(done), border=True)
    for k, text in (("green", "Inside the planned range, or slightly better"), ("blue", "Much better than planned"),
                    ("orange", "A little worse than planned"), ("red", "Much worse than planned")):
        st.metric(ui.BADGE[k], int(n.get(k, 0)), border=True, help=text)

problems = done[done.flag == "red"]
if len(problems):
    st.subheader(":material/flag: Needs a look")
for r in problems.itertuples():
    fy = c.fy_end_month[r.ticker]
    with st.container(border=True):
        st.markdown(ui.safe(f"{ui.BADGE['red']} · **{c['name'][r.ticker]}, {view.METRICS[r.metric]}, {view.when(r.period, fy)}**: "
                            f"planned {view.span(r.plan_low, r.plan_high, r.unit)}, got {view.amount(r.actual, r.unit)}"))
        why = ui.safe(r.reason) + f" [Source]({r.reason_source})" if isinstance(r.reason, str) else "No reason recorded yet."
        st.markdown(f"**Why:** {why}")
bars = view.latest_headline(f).assign(
    company=lambda d: d.ticker.map(c["name"]),
    what=lambda d: [f"{view.METRICS[r.metric]}, {view.when(r.period, c.fy_end_month[r.ticker])}" for r in d.itertuples()],
    plan_text=lambda d: [view.span(r.plan_low, r.plan_high, r.unit) for r in d.itertuples()],
    actual_text=lambda d: [view.amount(r.actual, r.unit) for r in d.itertuples()],
    label=lambda d: [f"{v:+.1f}%" for v in d.gap_pct],
    result=lambda d: [view.FLAGS[k].split(" ", 1)[1] for k in d.flag])
with st.container(border=True):
    st.subheader(":material/bar_chart: Latest result against the original plan, biggest gap first")
    tip = [alt.Tooltip("company", title="Company"), alt.Tooltip("what", title="Measure"), alt.Tooltip("plan_text", title="Original plan"),
           alt.Tooltip("actual_text", title="Actual"), alt.Tooltip("label", title="Gap"), alt.Tooltip("result", title="Result")]
    base = alt.Chart(bars).encode(
        y=alt.Y("company:N", sort=list(bars.company), title=None, axis=alt.Axis(labelLimit=200, labelFontSize=14)),
        x=alt.X("gap_pct:Q", title="% above or below plan", axis=alt.Axis(tickCount=6),
                scale=alt.Scale(domain=[min(0, bars.gap_pct.min() * 1.15), max(0, bars.gap_pct.max() * 1.15)])), tooltip=tip)
    colour = alt.Color("result:N", legend=alt.Legend(title=None, orient="top", columns=2),
                       scale=alt.Scale(domain=list(view.FLAG_COLOURS), range=list(view.FLAG_COLOURS.values())))
    chart = base.mark_bar(size=18, cornerRadiusEnd=4).encode(color=colour) + base.mark_text(align="left", dx=6, fontSize=14).encode(text="label:N")
    st.altair_chart(chart.properties(height=270), alt="Latest gap against plan for each company")
    st.markdown("\n".join(ui.safe(f"- **{b.company}**, {b.what}: planned {b.plan_text}, got {b.actual_text}") for b in bars.itertuples()))

st.subheader(":material/table_rows: Every plan")
wanted = st.pills("Show", list(view.FLAGS), selection_mode="multi", format_func=ui.BADGE.get, default=["red", "orange", "blue"])
show = f[f.flag.isin(wanted)] if wanted else f
show = show.assign(size=show.outside_pct.abs().fillna(show.outside.abs())).sort_values("size", ascending=False)
st.dataframe(view.table(show, companies), hide_index=True, column_config=ui.link_columns(), alt="Plans and results for all companies")
ui.export("plan_vs_actual.xlsx", {"Plan vs actual": view.table(f, companies), "Forecast": ui.load("forecast"),
                                  "Guidance": ui.load("guidance")}, "export_all")
