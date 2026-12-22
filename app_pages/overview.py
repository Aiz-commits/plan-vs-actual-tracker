import altair as alt
import streamlit as st

from tracker import excel, ui, view
from tracker.lang import num, t

st.title(t("Did these companies hit their own plan?", "Ces entreprises ont-elles tenu leur propre plan ?"))
st.markdown(t("Big companies make plans. Do they keep them? Each **plan** below is set against what **really happened**.",
              "Les grandes entreprises font des plans. Les tiennent-elles ? Chaque **plan** est comparé à ce qui s'est **vraiment passé**."))

f, companies = ui.flagged(), ui.load("companies")
done = f[f.status == "reported"]
n = done.flag.value_counts()
c = companies.set_index("ticker")
with st.container(horizontal=True):
    st.metric(":material/fact_check: " + t("Plans with a result"), len(done), border=True)
    for k, text in (("green", t("Inside the planned range, or slightly better", "Dans la fourchette prévue, ou un peu mieux")), ("blue", t("Much better than planned", "Bien mieux que prévu")),
                    ("orange", t("A little worse than planned", "Un peu moins bien que prévu")), ("red", t("Much worse than planned", "Bien moins bien que prévu"))):
        st.metric(ui.badge(k), int(n.get(k, 0)), border=True, help=text)

problems = done[done.flag == "red"]
if len(problems):
    st.subheader(":material/flag: " + t("Needs a look", "À regarder"))
for r in problems.itertuples():
    fy = c.fy_end_month[r.ticker]
    with st.container(border=True):
        st.markdown(ui.safe(f"{ui.badge('red')} · **{c['name'][r.ticker]}, {view.metric_name(r.metric)}, {view.when(r.period, fy)}**: "
                            f"{t('planned', 'prévu')} {view.span(r.plan_low, r.plan_high, r.unit)}, {t('got', 'obtenu')} {view.amount(r.actual, r.unit)}"))
        why = ui.safe(t(r.reason)) + f" [Source]({r.reason_source})" if isinstance(r.reason, str) else t("No reason recorded yet.")
        st.markdown(t("**Why:** ", "**Pourquoi :** ") + why)
bars = view.latest_headline(f).assign(
    company=lambda d: d.ticker.map(c["name"]),
    what=lambda d: [f"{view.metric_name(r.metric)}, {view.when(r.period, c.fy_end_month[r.ticker])}" for r in d.itertuples()],
    plan_text=lambda d: [view.span(r.plan_low, r.plan_high, r.unit) for r in d.itertuples()],
    actual_text=lambda d: [view.amount(r.actual, r.unit) for r in d.itertuples()],
    label=lambda d: [num(f"{v:+.1f}") + t("%", " %") for v in d.gap_pct],
    result=lambda d: [view.flag_name(k) for k in d.flag])
with st.container(border=True):
    st.subheader(":material/bar_chart: " + t("Latest result against the original plan, biggest gap first",
                                              "Dernier résultat face au plan d'origine, plus gros écart d'abord"))
    tip = [alt.Tooltip("company", title=t("Company")), alt.Tooltip("what", title=t("Measure")), alt.Tooltip("plan_text", title=t("Original plan")),
           alt.Tooltip("actual_text", title=t("Actual")), alt.Tooltip("label", title=t("Gap")), alt.Tooltip("result", title=t("Result"))]
    base = alt.Chart(bars).encode(
        y=alt.Y("company:N", sort=list(bars.company), title=None, axis=alt.Axis(labelLimit=200, labelFontSize=14)),
        x=alt.X("gap_pct:Q", title=t("% above or below plan", "% au-dessus ou en dessous du plan"), axis=alt.Axis(tickCount=6),
                scale=alt.Scale(domain=[min(0, bars.gap_pct.min() * 1.15), max(0, bars.gap_pct.max() * 1.15)])), tooltip=tip)
    colour = alt.Color("result:N", legend=alt.Legend(title=None, orient="top", columns=2),
                       scale=alt.Scale(domain=[t(x) for x in view.FLAG_COLOURS], range=list(view.FLAG_COLOURS.values())))
    chart = base.mark_bar(size=18, cornerRadiusEnd=4).encode(color=colour) + base.mark_text(align="left", dx=6, fontSize=14).encode(text="label:N")
    st.altair_chart(chart.properties(height=270), alt="Latest gap against plan for each company")
    st.markdown("\n".join(ui.safe(f"- **{b.company}**, {b.what}: {t('planned', 'prévu')} {b.plan_text}, {t('got', 'obtenu')} {b.actual_text}") for b in bars.itertuples()))

st.subheader(":material/table_rows: " + t("Every plan", "Tous les plans"))
wanted = ui.choice(t("Show", "Afficher"), list(view.FLAGS), "shown_flags", ["red", "orange", "blue"], multi=True, format_func=ui.badge)
show = f[f.flag.isin(wanted)] if wanted else f
show = show.assign(size=show.outside_pct.abs().fillna(show.outside.abs())).sort_values("size", ascending=False)
st.dataframe(view.table(show, companies), hide_index=True, column_config=ui.link_columns(), alt="Plans and results for all companies")
ui.export("plan_vs_actual.xlsx", excel.report(f, companies, {"Guidance": ui.load("guidance")}, ui.load("forecast"), ui.outlook()),
          "export_all")
