import streamlit as st

from tracker import ui

st.set_page_config(page_title="Plan vs actual tracker", page_icon=":material/target:", layout="wide")
st.session_state.setdefault("limit_pct", 5.0)
st.session_state.setdefault("limit_points", 1.0)

page = st.navigation([
    st.Page("app_pages/overview.py", title="Overview", icon=":material/dashboard:", default=True),
    st.Page("app_pages/company.py", title="Company", icon=":material/domain:"),
    st.Page("app_pages/forecast.py", title="Forecast", icon=":material/trending_up:"),
    st.Page("app_pages/upload.py", title="Your own data", icon=":material/upload_file:"),
], position="top")

with st.sidebar:
    st.subheader("What counts as a big gap?")
    st.number_input("Money and EPS: more than this % outside the plan", 0.0, 100.0, step=0.5, key="limit_pct")
    st.number_input("Margins and growth: more than this many points", 0.0, 50.0, step=0.5, key="limit_points")

st.session_state.database_failed = False  # try again on each page view
ui.style()
page.run()
ui.footer()
