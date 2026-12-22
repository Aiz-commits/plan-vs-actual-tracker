import pandas as pd
import streamlit as st

from tracker import ui, view
from tracker.forecast import BEST_PCT, MODELS, WORST_PCT, forecast, history, outlook
from tracker.lang import num, t

NOTES = {
    ("NVDA", None): "Nvidia's current quarter has 14 weeks instead of 13. The forecast does not add the extra week, so the real figures could be higher.",
    ("AWK", "capital_investment"): "The company says its plan is on track. This forecast is higher because spending has grown faster than last year. It assumes no further acquisitions.",
    ("AWK", "adjusted_eps"): "The company recently raised the bottom of its range to $6.07, so it expects a stronger last quarter than this forecast does.",
}

st.title(t("Where will this year end?", "Où va finir cette année ?"))
c, ticker = ui.pick_company()
metric = ui.choice(t("Measure"), [m for tk, m in MODELS if tk == ticker], f"fc_{ticker}", view.HEADLINE[ticker], format_func=view.metric_name)
lower = metric in ("operating_expenses", "adjusted_expense")
left, right = st.columns(2)
HIGHER, LOWER = t("higher", "au-dessus"), t("lower", "en dessous")
best = left.slider(t("Best case: coming quarters are this much ", "Meilleur cas : les prochains trimestres sont ") + (LOWER if lower else HIGHER), 0.0, 30.0, BEST_PCT, 0.5, format="%.1f%%", key="best")
worst = right.slider(t("Worst case: coming quarters are this much ", "Pire cas : les prochains trimestres sont ") + (HIGHER if lower else LOWER), 0.0, 30.0, WORST_PCT, 0.5, format="%.1f%%", key="worst")

actuals = ui.load("actuals")
ahead = forecast(actuals, ui.load("actuals_sec"), ui.load("variance"), ui.load("backtest"), best, worst,
                 st.session_state.limit_pct, st.session_state.limit_points)
f = ahead[(ahead.ticker == ticker) & (ahead.metric == metric)]
r = f[f.plan_low.notna()].iloc[0]  # the period the company gave a plan for
unit, period = r.unit, view.when(r.period, c.fy_end_month)
row = st.columns([1.5, 1, 1, 1])
row[0].metric(f"{t('Original plan')}, {period}", view.span(r.plan_low, r.plan_high, unit), border=True)
for col, case, title in zip(row[1:], ("worst", "base", "best"), ("Worst case", "Base case", "Best case")):
    col.metric(t(title), view.amount(r[case], unit), border=True)
    col.caption(ui.badge(r[f"{case}_flag"]))

year = f[~f.period.str.contains("Q")].iloc[0]
if pd.isna(year.plan_low):
    st.markdown(ui.safe(t(f"**{view.when(year.period, c.fy_end_month)}:** {view.amount(year.worst, unit)} worst, {view.amount(year.base, unit)} base, "
                          f"{view.amount(year.best, unit)} best. {c['name']} gives no plan for the full year.",
                          f"**{view.when(year.period, c.fy_end_month)} :** pire cas {view.amount(year.worst, unit)}, base {view.amount(year.base, unit)}, "
                          f"meilleur cas {view.amount(year.best, unit)}. {c['name']} ne donne pas de plan pour l'année entière.")))
with st.container(border=True):
    st.subheader(":material/show_chart: " + t("Reported so far, and the forecast", "Déjà publié, et la prévision"))
    st.altair_chart(ui.scenario_chart(view.scenario_points(actuals, ahead, ticker, metric, c.fy_end_month), unit),
                    alt="Reported figures, forecast with best and worst cases, and the original plan")
    st.caption((t("Each point is one quarter.", "Chaque point est un trimestre.") if pd.isna(year.plan_low)
                else t("Each point is the total for the year so far.", "Chaque point est le total de l'année à ce jour."))
               + t(" The shaded area runs from the worst to the best case.", " La zone colorée va du pire au meilleur cas."))

further = outlook(actuals, ui.load("actuals_sec"), ui.load("companies").set_index("ticker").fy_end_month.to_dict(),
                  best, worst, variance=ui.load("variance"))
mine = further[(further.ticker == ticker) & (further.metric == metric)]
if len(mine):
    with st.container(border=True):
        st.subheader(":material/update: " + t("Estimate to the end of 2027", "Estimation jusqu'à fin 2027"))
        q = mine[mine.period.str.contains("Q")]
        first, final = f"{q.range_pct.iloc[0]:.0f}", f"{q.range_pct.iloc[-1]:.0f}"
        st.caption(t("An estimate, not a plan the company gave. It carries the same method forward. The further out, the less "
                     f"certain, so the range widens: ±{first}% at first, ±{final}% by the last quarter.",
                     "Une estimation, pas un plan donné par l'entreprise. Elle prolonge la même méthode. Plus on va loin, moins c'est "
                     f"sûr, donc la marge s'élargit : ±{first} % au début, ±{final} % au dernier trimestre."))
        pts = view.outlook_points(history(actuals, ui.load("actuals_sec"), ticker, metric), f[f.period.str.contains("Q")], mine, c.fy_end_month)
        st.altair_chart(ui.scenario_chart(pts, unit, plan_line=False), alt="Reported quarters, then the estimate to the end of 2027")
        table = pd.DataFrame({"Period": [view.when(p, c.fy_end_month) for p in mine.period],
                              "Worst case": [view.amount(v, unit) for v in mine.worst],
                              "Estimate": [view.amount(v, unit) for v in mine.base],
                              "Best case": [view.amount(v, unit) for v in mine.best],
                              "Company plan": [view.span(lo, hi, unit) if pd.notna(lo) else t("None given")
                                               for lo, hi in zip(mine.plan_low, mine.plan_high)]}).rename(columns=t)
        st.dataframe(table, hide_index=True, alt="Estimate for each quarter to the end of 2027")
        if ticker == "NVDA":
            st.warning(t("Nvidia has grown very fast lately, and this method assumes that pace carries on all year. "
                         "Treat these figures as an upper-end scenario, not an expectation.",
                         "Nvidia a grandi très vite récemment, et cette méthode suppose que ce rythme continue toute l'année. "
                         "Voyez ces chiffres comme un scénario haut, pas comme une attente."), icon=":material/warning:")

years, error = int(r.years_tested), num(f"{r.typical_error_pct:.1f}")
st.markdown(t(f"**How reliable is it?** In {years} past years, the same method was off by {error}% on average "
              "for this kind of period. That is a small test, so treat it as a rough guide.",
              f"**Est-ce fiable ?** Sur {years} années passées, la même méthode s'est trompée de {error} % en moyenne "
              "pour ce type de période. C'est un petit test : prenez-le comme un ordre de grandeur."))
for (tk, m), text in NOTES.items():
    if tk == ticker and m in (None, metric):
        st.info(ui.safe(t(text)), icon=":material/info:")
with st.expander(t("How the base case works", "Comment marche le cas de base")):
    st.write(t("It uses the same quarter last year and applies this year's growth so far, because this company's year is seasonal.",
               "Il prend le même trimestre de l'an dernier et applique la croissance de cette année, car l'activité de cette entreprise est saisonnière.")
             if r.method == "seasonal" else t("Each coming quarter grows at the average rate of the last four quarters.",
                                              "Chaque prochain trimestre grandit au rythme moyen des quatre derniers trimestres."))
