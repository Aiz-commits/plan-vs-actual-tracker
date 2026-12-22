import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from tracker import db, excel, ui, view
from tracker.lang import t

st.title(t("One company: plan against result", "Une entreprise : le plan face au résultat"))
c, ticker = ui.pick_company()
f = ui.flagged()
f = f[f.ticker == ticker]
metric = ui.choice(t("Measure"), list(f.metric.unique()), f"metric_{ticker}", view.HEADLINE[ticker], format_func=view.metric_name)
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
    row[1].metric(t("Actual so far", "Réel à ce jour"), view.amount(now.actual, unit), border=True, height="stretch")
    row[2].metric(t("Share of plan reached", "Part du plan atteinte"), f"{now.share_of_plan_pct:.0f}" + t("%", " %"), border=True, height="stretch",
                  help=t("A year in progress has no gap yet, only the part of the plan already reached",
                         "Une année en cours n'a pas encore d'écart, seulement la part du plan déjà atteinte"))
else:
    row[1].metric(f"{t('Actual')}, {name(last.period)}", view.amount(last.actual, unit), border=True, height="stretch")
    row[2].metric(f"{t('Gap')}, {name(last.period)}", view.gap_text(last.gap, last.gap_pct, unit), border=True, height="stretch")
row[3].metric(f"{t('Forecast')}, {name(now.period)}", view.amount(fc.base.iloc[0], unit) if len(fc) else t("Not forecast", "Pas de prévision"), border=True, height="stretch")
if now.plan_change:
    st.caption(ui.safe(t("The company has since updated this plan to ", "L'entreprise a depuis modifié ce plan : ")
                       + f"{view.span(now.latest_low, now.latest_high, unit)} ({now.latest_date})."))

with st.container(border=True):
    if yearly:
        st.subheader(":material/show_chart: " + t("How the year is building towards the plan", "Comment l'année avance vers le plan"))
        pts = view.scenario_points(ui.load("actuals"), ahead, ticker, metric, c.fy_end_month)
        st.altair_chart(ui.scenario_chart(pts, unit), alt="Running total for the year against the original plan")
        st.caption(t("Each point is the total for the year so far. The shaded area runs from the worst to the best case.",
                     "Chaque point est le total de l'année à ce jour. La zone colorée va du pire au meilleur cas."))
    else:
        st.subheader(":material/show_chart: " + t("Plan and actual, quarter by quarter", "Plan et réel, trimestre par trimestre"))
        d = m.assign(label=m.period.map(name), plan_text=[view.span(r.plan_low, r.plan_high, unit) for r in m.itertuples()],
                     actual_text=[view.amount(r.actual, unit) for r in m.itertuples()],
                     gap_text=[view.gap_text(r.gap, r.gap_pct, unit) for r in m.itertuples()])
        st.altair_chart(ui.plan_chart(d, unit), alt="Plan range and actual for each quarter")

st.subheader(":material/table_rows: " + t(f"All {c['name']} plans", f"Tous les plans de {c['name']}"))
table = view.table(f.sort_values(["metric", "period"], ascending=[True, False]), ui.load("companies")).drop(columns=t("Company"))
st.dataframe(table, hide_index=True, column_config=ui.link_columns(), alt=f"All {c['name']} plans and results")
ui.export(f"{ticker}_plan_vs_actual.xlsx", excel.report(f, ui.load("companies"), None, ahead[ahead.ticker == ticker],
                       ui.outlook().query("ticker == @ticker")),
          "export_one")

big = f[f.flag.isin(["red", "blue"])]
if len(big):
    st.subheader(":material/lightbulb: " + t("Why the big gaps happened", "Pourquoi ces gros écarts"))
for r in big.itertuples():
    with st.container(border=True):
        st.markdown(f"{ui.badge(r.flag)}{t(':', ' :')} **{view.metric_name(r.metric)}, {name(r.period)}**")
        if not isinstance(r.reason, str):
            st.write(t("No reason recorded yet."))
            continue
        st.markdown(ui.safe(t(r.reason)) + f" [Source]({r.reason_source})")
        old = r.user_note if isinstance(r.user_note, str) else ""
        if not db.can_edit_notes():
            if old:
                st.caption(t("Note: ", "Note : ") + ui.safe(old))
            continue
        key = f"note_{r.ticker}_{r.period}_{r.metric}"
        with st.form(key + "_form", border=False):
            note = st.text_input(t("Your note", "Votre note"), old, key=key, max_chars=500)
            if st.form_submit_button(t("Save note", "Enregistrer la note")) and note != old:
                try:
                    ui.save_note(r.ticker, r.period, r.metric, note)
                    st.toast(t("Note saved", "Note enregistrée"))
                except (SQLAlchemyError, LookupError):
                    st.error(t("The note was not saved, because the database did not accept it. Try again.",
                               "La note n'a pas été enregistrée : la base de données l'a refusée. Réessayez."))
