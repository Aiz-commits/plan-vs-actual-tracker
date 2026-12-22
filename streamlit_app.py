import streamlit as st

from tracker import ui
from tracker.lang import choose_language, t

st.set_page_config(page_title="Plan vs actual tracker", page_icon=":material/target:", layout="wide")
st.session_state.setdefault("limit_pct", 5.0)
st.session_state.setdefault("limit_points", 1.0)

choose_language()
page = st.navigation([
    st.Page("app_pages/overview.py", title=t("Overview"), icon=":material/dashboard:", default=True),
    st.Page("app_pages/company.py", title=t("Company"), icon=":material/domain:"),
    st.Page("app_pages/forecast.py", title=t("Forecast"), icon=":material/trending_up:"),
    st.Page("app_pages/upload.py", title=t("Your own data"), icon=":material/upload_file:"),
], position="top")

with st.sidebar:
    st.subheader(t("What counts as a big gap?", "À partir de quand un écart est gros ?"))
    st.number_input(t("Money and EPS: more than this % outside the plan", "Montants et BPA : plus de ce % hors du plan"), 0.0, 100.0, step=0.5, key="limit_pct")
    st.number_input(t("Margins and growth: more than this many points", "Marges et croissance : plus de ce nombre de points"), 0.0, 50.0, step=0.5, key="limit_points")

st.session_state.database_failed = False  # try again on each page view
ui.style()
page.run()
ui.footer()
