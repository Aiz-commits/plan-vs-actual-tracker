import altair as alt
import streamlit as st

from tracker import ui, upload, view

st.title("Check your own budget")
st.markdown("Fill in the template with your budget and actuals, then upload it. Leave **actual** empty for periods that have not happened yet. "
            "Your file is only used while this page is open. It is not saved.")
with st.container(horizontal=True):
    ui.export("budget_template.xlsx", view.to_excel({"Budget": upload.TEMPLATE}), "template_xlsx")
    st.download_button("Download as CSV", upload.TEMPLATE.to_csv(index=False), "budget_template.csv", "text/csv",
                       icon=":material/download:", on_click="ignore")
st.caption("Measures you can use: " + ", ".join(upload.ALLOWED))

file = st.file_uploader("Your file", type=["xlsx", "csv"], max_upload_size=2, key="own_file")
if file is None:
    st.stop()
try:
    raw = upload.read(file, file.name)
except Exception:  # any unreadable file gets the same plain message
    st.error("Save it again as .xlsx or .csv and try once more.", title="This file could not be read")
    st.stop()
clean, problems = upload.check(raw)
if problems:
    st.error("\n".join(f"- {ui.safe(p)}" for p in problems[:20]), title=f"Fix {len(problems)} problem{'s' * (len(problems) > 1)} and upload again")
    st.stop()

out = upload.calculate(clean, st.session_state.limit_pct, st.session_state.limit_points)
n = out.flag.value_counts()
with st.container(horizontal=True):
    for k in ("green", "blue", "orange", "red"):
        st.metric(ui.BADGE[k], int(n.get(k, 0)), border=True)
options = list(out.metric.unique())
metric = st.segmented_control("Measure", options, required=True, default=options[0])
long = out[out.metric == metric].melt("period", ["budget", "actual"], "kind", "value").dropna()
long["kind"] = long.kind.str.capitalize()
st.altair_chart(alt.Chart(long).mark_bar(size=22, cornerRadiusEnd=4).encode(
    x=alt.X("period:N", title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("value:Q", title=metric),
    xOffset=alt.XOffset("kind:N", sort=["Budget", "Actual"]),
    color=alt.Color("kind:N", legend=alt.Legend(title=None, orient="top", columns=2), scale=alt.Scale(domain=["Budget", "Actual"], range=[ui.GREY, ui.BLUE])),
    tooltip=[alt.Tooltip("period", title="Period"), alt.Tooltip("kind", title="Type"), alt.Tooltip("value", title="Amount")],
).properties(height=300), alt=f"{metric}: budget and actual by quarter")
table = out[["metric", "period", "result", "budget", "actual", "gap", "gap_pct"]].rename(
    columns=dict(metric="Metric", period="Period", result="Result", budget="Budget", actual="Actual", gap="Gap", gap_pct="Gap %"))
st.dataframe(table, hide_index=True, alt="Your budget against actual", column_config={
    "Gap": st.column_config.NumberColumn(format="%.2f"), "Gap %": st.column_config.NumberColumn(format="%.1f%%")})
ui.export("budget_vs_actual.xlsx", view.to_excel({"Budget vs actual": table}), "export_upload")
