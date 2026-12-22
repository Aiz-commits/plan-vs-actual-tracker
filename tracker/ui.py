"""Pieces shared by the app pages."""
import altair as alt
import pandas as pd
import streamlit as st

from sqlalchemy.exc import SQLAlchemyError

from tracker import collect, db, flags, variance, view
from tracker.lang import t

GREY, BLUE, ORANGE = "#8a8a8a", "#257de0", "#f47230"
BADGE = {"red": ":red[:material/error:] Big miss", "orange": ":orange[:material/warning:] Small miss",
         "green": ":green[:material/check_circle:] On plan", "blue": ":blue[:material/arrow_circle_up:] Big beat",
         "none": ":gray[:material/schedule:] No result yet"}  # icons for the page; tables and Excel keep view.FLAGS


def badge(flag):
    icon, name = BADGE[flag].split("] ", 1)
    return f"{icon}] {t(name)}"


def choice(label, options, key, default, multi=False, **kwargs):
    """Buttons to pick from. One widget per language, because the names on the buttons change; the pick is kept."""
    saved = st.session_state.get(f"saved_{key}", default)
    widget = st.pills if multi else st.segmented_control
    kwargs |= dict(selection_mode="multi") if multi else dict(required=True)
    picked = widget(label, options, key=key + t("", "_fr"), default=saved, **kwargs)
    st.session_state[f"saved_{key}"] = picked
    return picked


@st.cache_data(ttl="10m", max_entries=1, show_spinner="Loading the figures")
def from_database():
    return db.read_all(db.engine())


def load(name):
    """From the database when one is set up, else from the files. Says so if the database fails."""
    if db.engine() is None or st.session_state.get("database_failed"):  # one failed try per page view is enough
        return db.typed(collect.load(name))
    try:
        return from_database()[name]
    except SQLAlchemyError as e:
        print(f"Database read failed for {name}: {type(e).__name__}")  # never the message: it can name the server
        st.session_state.database_failed = True
        st.warning(t("The database could not be reached, so this page shows the saved files. Your latest notes may be missing.",
                     "La base de données ne répond pas : cette page montre les fichiers enregistrés. Vos dernières notes peuvent manquer."))
        return db.typed(collect.load(name))


def save_note(ticker, period, metric, note):
    if db.engine() is not None:
        db.save_note(db.engine(), ticker, period, metric, note)
        from_database.clear()
        return
    path = collect.DATA / "variance_reasons.csv"
    reasons = db.typed(collect.load("variance_reasons"))
    hit = (reasons.ticker == ticker) & (reasons.period == period) & (reasons.metric == metric)
    reasons.loc[hit, "user_note"] = note
    reasons.to_csv(path, index=False)


def flagged():
    """Variance with flags, using the limits chosen in the sidebar."""
    return flags.apply(load("variance")[variance.COLUMNS], load("variance_reasons"),
                       st.session_state.limit_pct, st.session_state.limit_points)


def safe(text):
    """Stop Streamlit reading two dollar signs as a formula."""
    return text.replace("$", "\\$")


def pick_company():
    c = load("companies").set_index("ticker")
    ticker = choice(t("Company"), list(c.index), "company", "MSFT", format_func=lambda x: c["name"][x])
    return c.loc[ticker], ticker


def link_columns():
    return {t(k): st.column_config.LinkColumn(t(k), display_text=t("Open")) for k in ("Plan source", "Actual source")}


def axis_title(unit):
    return {"USD bn": t("$ billion", "milliards $"), "USD/share": t("$ per share", "$ par action"), "%": "%"}[unit]


def plan_chart(df, unit):
    """Grey bar = the original plan range, blue dot = the actual."""
    x = alt.X("label:N", sort=list(df.label), title=None, axis=alt.Axis(labelAngle=0, labelLimit=110))
    y = dict(title=axis_title(unit), scale=alt.Scale(zero=False))
    tip = [alt.Tooltip("label", title=t("Period")), alt.Tooltip("plan_text", title=t("Original plan")),
           alt.Tooltip("actual_text", title=t("Actual")), alt.Tooltip("gap_text", title=t("Gap"))]
    colour = alt.Color("kind:N", scale=alt.Scale(domain=[t("Original plan"), t("Actual")], range=[GREY, BLUE]),
                       legend=alt.Legend(title=None, orient="top", columns=2))
    plan = alt.Chart(df.assign(kind=t("Original plan")))
    wide = plan.mark_rule(strokeWidth=12, opacity=.55).encode(x=x, y=alt.Y("plan_low:Q", **y), y2="plan_high:Q", color=colour, tooltip=tip)
    line = plan.mark_tick(width=28, thickness=3).encode(x=x, y=alt.Y("plan:Q", **y), color=colour, tooltip=tip)
    dot = alt.Chart(df.assign(kind=t("Actual")).dropna(subset=["actual"])).mark_point(size=130, filled=True, opacity=1).encode(
        x=x, y=alt.Y("actual:Q", **y), color=colour, tooltip=tip)
    return (wide + line + dot).properties(height=320)


def scenario_chart(df, unit, plan_line=True):
    """Reported line, forecast line, best-to-worst band and the original plan."""
    x = alt.X("label:N", sort=list(df.label), title=None, axis=alt.Axis(labelAngle=0, labelLimit=110))
    y = dict(title=axis_title(unit), scale=alt.Scale(zero=False))
    long = df.melt(["label", "order"], ["reported", "base"], "kind", "value").dropna(subset=["value"])
    long["kind"] = long.kind.map({"reported": t("Reported"), "base": t("Forecast") if plan_line else t("Estimate")})
    period = alt.Tooltip("label", title=t("Period"))
    kinds = [t("Reported"), t("Forecast"), t("Original plan")] if plan_line else [t("Reported"), t("Estimate")]
    colour = alt.Color("kind:N", legend=alt.Legend(title=None, orient="top", columns=2),
                       scale=alt.Scale(domain=kinds, range=[BLUE, ORANGE, GREY][:len(kinds)]))
    band = alt.Chart(df.dropna(subset=["best"])).mark_area(color=ORANGE, opacity=.15).encode(
        x=x, y=alt.Y("worst:Q", **y), y2="best:Q",
        tooltip=[period, alt.Tooltip("worst", title=t("Worst case"), format=",.2f"), alt.Tooltip("best", title=t("Best case"), format=",.2f")])
    lines = alt.Chart(long).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70, filled=True)).encode(
        x=x, y=alt.Y("value:Q", **y), color=colour, order="order:Q",
        tooltip=[period, alt.Tooltip("kind", title=t("Type")), alt.Tooltip("value", title=t("Amount"), format=",.2f")])
    if not plan_line:
        return (band + lines).properties(height=340)
    plan = alt.Chart(df.dropna(subset=["plan_low"]).assign(kind=t("Original plan"), mid=lambda d: (d.plan_low + d.plan_high) / 2))
    tip = [period, alt.Tooltip("plan_low", title=t("Plan from"), format=",.2f"), alt.Tooltip("plan_high", title=t("Plan to"), format=",.2f")]
    if df.plan_low.notna().sum() > 1:  # yearly plan: one dashed line across the chart
        mark = plan.mark_line(strokeDash=[6, 4], strokeWidth=1.5).encode(x=x, y=alt.Y("mid:Q", **y), color=colour, order="order:Q", tooltip=tip)
    else:
        mark = (plan.mark_rule(strokeWidth=12, opacity=.6).encode(x=x, y=alt.Y("plan_low:Q", **y), y2="plan_high:Q", color=colour, tooltip=tip)
                + plan.mark_tick(width=44, thickness=3).encode(x=x, y=alt.Y("mid:Q", **y), color=colour, tooltip=tip))
    return (band + mark + lines).properties(height=340)


STYLE = """<style>
.foot {margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #e3e3e8; font-size: .85rem; color: #6e6e73}
</style>"""


def style():
    st.html(STYLE)


def footer():
    text = t("Plans come from each company's own guidance. Results come from its filings with the SEC. "
             "Green means on plan, orange a small miss, red a big miss, blue a big beat.",
             "Les plans viennent des prévisions publiées par chaque entreprise. Les résultats viennent de ses documents déposés à la SEC. "
             "Vert : dans le plan. Orange : petit écart. Rouge : gros écart. Bleu : bien mieux que prévu.")
    st.html(f'<div class="foot">{text}</div>')


def outlook():
    """The estimate to the end of 2027, with the default best and worst cases."""
    from tracker import forecast
    return forecast.outlook(load("actuals"), load("actuals_sec"), load("companies").set_index("ticker").fy_end_month.to_dict(),
                            variance=load("variance"))


def export(name, data, key):
    """data: the bytes of a workbook, from tracker.excel."""
    st.download_button(t("Download as Excel"), data, file_name=name, icon=":material/download:", key=key,
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")
