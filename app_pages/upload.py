import altair as alt
import streamlit as st

from tracker import excel, ui, upload, view
from tracker.lang import t

st.title(t("Check your own budget", "Vérifiez votre propre budget"))
st.markdown(t("Fill in the template with your budget and actuals, then upload it. Leave **actual** empty for periods that have not happened yet. "
              "Your file is only used while this page is open. It is not saved.",
              "Remplissez le modèle avec votre budget et vos chiffres réels, puis déposez-le. Laissez **réel** vide pour les périodes à venir. "
              "Votre fichier ne sert que pendant que cette page est ouverte. Il n'est pas enregistré."))
with st.container(horizontal=True):
    ui.export("budget_template.xlsx", view.to_excel({"Budget": upload.template()}), "template_xlsx")
    st.download_button(t("Download as CSV", "Télécharger en CSV"), upload.template().to_csv(index=False).encode("utf-8-sig"), "budget_template.csv", "text/csv",
                       icon=":material/download:", on_click="ignore")
st.caption(t("Measures you can use: ", "Mesures possibles : ") + ", ".join(map(t, upload.ALLOWED)))

file = st.file_uploader(t("Your file", "Votre fichier"), type=["xlsx", "csv"], max_upload_size=2, key="own_file")
if file is None:
    st.stop()
try:
    raw = upload.read(file, file.name)
except Exception:  # any unreadable file gets the same plain message
    st.error(t("Save it again as .xlsx or .csv and try once more.", "Enregistrez-le à nouveau en .xlsx ou .csv et réessayez."),
             title=t("This file could not be read", "Ce fichier n'a pas pu être lu"))
    st.stop()
clean, problems = upload.check(raw)
if problems:
    st.error("\n".join(f"- {ui.safe(p)}" for p in problems[:20]), title=t(f"Fix {len(problems)} problem{'s' * (len(problems) > 1)} and upload again",
                     f"Corrigez {len(problems)} problème{'s' * (len(problems) > 1)} et déposez le fichier à nouveau"))
    st.stop()

out = upload.calculate(clean, st.session_state.limit_pct, st.session_state.limit_points)
n = out.flag.value_counts()
with st.container(horizontal=True):
    for k in ("green", "blue", "orange", "red"):
        st.metric(ui.badge(k), int(n.get(k, 0)), border=True)
options = list(out.metric.unique())
metric = st.segmented_control(t("Measure"), options, required=True, default=options[0], format_func=t, key=t("own_metric", "own_metric_fr"))
long = out[out.metric == metric].melt("period", ["budget", "actual"], "kind", "value").dropna()
long["kind"] = long.kind.str.capitalize().map(t)
st.altair_chart(alt.Chart(long).mark_bar(size=22, cornerRadiusEnd=4).encode(
    x=alt.X("period:N", title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("value:Q", title=t(metric)),
    xOffset=alt.XOffset("kind:N", sort=[t("Budget"), t("Actual")]),
    color=alt.Color("kind:N", legend=alt.Legend(title=None, orient="top", columns=2), scale=alt.Scale(domain=[t("Budget"), t("Actual")], range=[ui.GREY, ui.BLUE])),
    tooltip=[alt.Tooltip("period", title=t("Period")), alt.Tooltip("kind", title=t("Type")), alt.Tooltip("value", title=t("Amount"))],
).properties(height=300), alt=f"{metric}: budget and actual by quarter")
table = out[["metric", "period", "result", "budget", "actual", "gap", "gap_pct"]].rename(
    columns=dict(metric="Metric", period="Period", result="Result", budget="Budget", actual="Actual", gap="Gap", gap_pct="Gap %")).rename(columns=t)
table[t("Metric")] = table[t("Metric")].map(t)
st.dataframe(table, hide_index=True, alt="Your budget against actual", column_config={
    t("Gap"): st.column_config.NumberColumn(format="%.2f"), t("Gap %"): st.column_config.NumberColumn(format="%.1f%%")})
ui.export("budget_vs_actual.xlsx", excel.own_report(out), "export_upload")
