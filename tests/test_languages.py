import io
import re

import pandas as pd
import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from tracker import excel, lang, upload, view
from tracker.collect import load
from tracker.flags import apply
from tracker.forecast import MODELS
from tracker.variance import COLUMNS

ENGLISH = re.compile(r"\b(the|and|this|from|for|worst|best|gap|actual|year|quarter|plan range|miss|beat|measure|none|open|revenue)\b", re.I)


@pytest.fixture
def french(monkeypatch):
    monkeypatch.setattr(lang, "french", lambda: True)
    monkeypatch.setattr(view, "french", lambda: True)
    monkeypatch.setattr(upload, "french", lambda: True)
    monkeypatch.setattr(excel, "french", lambda: True)


def app(page="overview", language="Français"):
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
    at.segmented_control(key="language").set_value(language).run()
    if page != "overview":
        at.switch_page(f"app_pages/{page}.py").run()
    assert not at.exception, at.exception
    return at


def shown(at):
    out = []
    for kind in ("title", "subheader", "markdown", "caption", "info", "warning", "error"):
        out += [str(e.value) for e in getattr(at, kind)]
    for m in at.metric:
        out += [m.label, m.value]
    for kind in ("button", "slider", "number_input", "text_input"):
        out += [w.label for w in getattr(at, kind)]
    for d in at.dataframe:
        out += [str(c) for c in d.value.columns] + [str(v) for v in d.value.astype(str).to_numpy().ravel() if not str(v).startswith("http")]
    text = re.sub(r"\]\(http[^)]*\)|:material/\w+:|\[Source|https?://\S+", " ", " | ".join(out))
    return text


@pytest.mark.parametrize("ticker", ["MSFT", "NVDA", "JPM", "AWK"])
@pytest.mark.parametrize("page,key", [("company", "metric_"), ("forecast", "fc_")])
def test_no_english_left_on_the_french_pages(page, key, ticker):
    at = app(page)
    at.segmented_control(key="company_fr").set_value(ticker).run()
    metrics = [m for tk, m in MODELS if tk == ticker] if page == "forecast" else list(load("variance").query("ticker == @ticker").metric.unique())
    for metric in metrics:
        at.segmented_control(key=f"{key}{ticker}_fr").set_value(metric).run()
        assert not at.exception, at.exception
        assert not ENGLISH.findall(shown(at)), shown(at)


@pytest.mark.parametrize("page", ["overview", "upload"])
def test_no_english_left_on_the_other_french_pages(page):
    text = shown(app(page))
    assert not ENGLISH.findall(text.replace("Vera", "")), text


def test_the_pick_is_kept_when_the_language_changes():
    at = app("company", "English")
    at.segmented_control(key="company").set_value("JPM").run()
    at.segmented_control(key="language").set_value("Français").run()
    assert not at.exception and [x.value for x in at.metric] == ["≈103,0 Md$", "78,2 Md$", "76 %", "106,2 Md$"]


def test_first_language_follows_the_browser():
    assert [lang.default_language(x) for x in ("fr-FR", "ar-MA", "en-US", None)] == ["Français", "Français", "English", "English"]


def test_french_dates_and_amounts(french):
    assert view.when("FY2027Q2", 6) == "oct.–déc. 2026" and view.when("FY2027", 6) == "Exercice à juin 2027"
    assert view.span(96.0, 97.1, "USD bn") == "96,0–97,1 Md$" and view.span(6.02, 6.12, "USD/share") == "6,02–6,12 $"
    assert view.span(49, 50, "%") == "49,0–50,0 %" and view.gap_text(1, 3.456, "USD bn") == "+3,5 %"


def test_every_reason_has_a_french_text():
    reasons = load("variance_reasons").reason.dropna()
    assert len(reasons) and all(r in lang.WORDS for r in reasons)


def test_french_template_goes_through_and_gives_a_french_report(french):
    t = upload.template()
    assert list(t.columns) == ["période", "mesure", "budget", "réel"]
    for name, data in (("t.xlsx", view.to_excel({"Budget": t})), ("t.csv", t.to_csv(index=False).encode("utf-8-sig"))):
        clean, problems = upload.check(upload.read(io.BytesIO(data), name))
        assert problems == [] and set(clean.metric) == {"Revenue", "Operating expenses", "Gross margin %"}
    clean, problems = upload.check(pd.DataFrame([["2026-T1", "BPA", 1, 2]], columns=t.columns))
    assert problems == [] and clean.period[0] == "2026-Q1"
    book = load_workbook(io.BytesIO(excel.own_report(upload.calculate(upload.check(t)[0], 5, 1))))
    assert book.sheetnames == ["Résumé", "Budget et réel"] and book["Résumé"]["A3"].value == "2 résultats sur 6 dans le plan ou mieux"


def test_french_excel_report(french):
    f = apply(load("variance")[COLUMNS], load("variance_reasons"), 5, 1)
    book = load_workbook(io.BytesIO(excel.report(f, load("companies"), None, load("forecast"))))
    assert book.sheetnames == ["Résumé", "Plan et réel", "Prévision"] and book["Résumé"]["A4"].value == "30 plans sur 34 atteints ou dépassés"
    text = " | ".join(str(c.value) for ws in book for row in ws.iter_rows() for c in row if isinstance(c.value, str))
    assert not ENGLISH.findall(text), ENGLISH.findall(text)
