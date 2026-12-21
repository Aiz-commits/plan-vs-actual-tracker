import io

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from tracker import ui, upload, view
from tracker.collect import load
from tracker.flags import apply
from tracker.variance import COLUMNS


def app(page="overview"):
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
    if page != "overview":
        at.switch_page(f"app_pages/{page}.py").run()
    assert not at.exception
    return at


@pytest.mark.parametrize("period,month,text", [
    ("FY2027Q2", 6, "Oct–Dec 2026"), ("FY2027Q1", 6, "Jul–Sep 2026"), ("FY2026Q4", 6, "Apr–Jun 2026"),
    ("FY2027Q3", 1, "Aug–Oct 2026"), ("FY2027Q4", 1, "Nov–Jan 2027"), ("FY2026Q1", 1, "Feb–Apr 2025"),
    ("FY2026Q4", 12, "Oct–Dec 2026"), ("FY2026", 12, "2026"), ("FY2027", 6, "Year to Jun 2027"),
])
def test_period_names(period, month, text):
    assert view.when(period, month) == text


def test_overview_counts_and_order():
    m = {x.label: x.value for x in app().metric}
    assert m == {":material/fact_check: Plans with a result": "34", ui.BADGE["green"]: "25", ui.BADGE["blue"]: "5", ui.BADGE["orange"]: "3", ui.BADGE["red"]: "1"}
    top = view.latest_headline(apply(load("variance")[COLUMNS], load("variance_reasons")))
    assert list(top.ticker) == ["NVDA", "MSFT", "JPM", "AWK"]


def test_changing_the_limit_changes_the_flags():
    at = app()
    at.number_input(key="limit_pct").set_value(2.0).run()
    assert {x.label: x.value for x in at.metric}[ui.BADGE["red"]] == "2"  # American Water's 3% underspend joins


@pytest.mark.parametrize("page,key", [("company", "metric_"), ("forecast", "fc_")])
@pytest.mark.parametrize("ticker", ["MSFT", "NVDA", "JPM", "AWK"])
def test_every_company_and_measure_renders(page, key, ticker):
    at = app(page)
    at.segmented_control(key="company").set_value(ticker).run()
    for option in load("variance").query("ticker == @ticker").metric.unique():
        if page == "company" or option not in ("gross_margin", "azure_growth_cc"):
            at.segmented_control(key=key + ticker).set_value(option).run()
            assert not at.exception and len(at.metric) == 4


def test_company_numbers_jpm():
    at = app("company")
    at.segmented_control(key="company").set_value("JPM").run()
    assert [x.value for x in at.metric] == ["≈$103.0B", "$78.2B", "76%", "$106.2B"]


def test_slider_moves_the_worst_case_only():
    at = app("forecast")
    before = [x.value for x in at.metric]
    at.slider(key="worst").set_value(20.0).run()
    after = [x.value for x in at.metric]
    assert (before[1], after[1]) == ("$86.7B", "$77.1B")  # 96.34 x 0.9, then x 0.8
    assert before[0] == after[0] and before[2:] == after[2:]


def test_forecast_page_follows_the_sidebar_limits():
    at = app("forecast")
    assert ui.BADGE["red"] in [x.value for x in at.caption]
    at.number_input(key="limit_pct").set_value(20.0).run()
    assert ui.BADGE["red"] not in [x.value for x in at.caption]


@pytest.mark.parametrize("low,high,unit,text", [
    (96.0, 97.1, "USD bn", "$96.0–97.1B"), (6.02, 6.12, "USD/share", "$6.02–6.12"), (49, 50, "%", "49.0–50.0%"), (103, 103, "USD bn", "≈$103.0B"),
])
def test_plan_ranges_have_one_dollar_sign(low, high, unit, text):
    assert view.span(low, high, unit) == text


def test_excel_export_opens_with_all_sheets():
    book = pd.read_excel(io.BytesIO(view.to_excel({"A": load("forecast"), "B": load("guidance")})), sheet_name=None)
    assert list(book) == ["A", "B"] and len(book["B"]) == len(load("guidance"))


def test_template_passes_its_own_checks_and_flags_by_hand():
    clean, problems = upload.check(upload.read(io.BytesIO(view.to_excel({"Budget": upload.TEMPLATE})), "t.xlsx"))
    assert problems == []
    r = upload.calculate(clean, 5, 1).set_index(["metric", "period"])
    assert r.loc[("Revenue", "2026-Q2")].gap_pct == pytest.approx(-6.3636, abs=1e-3)  # 103 vs 110
    assert r.flag.to_dict() == {
        ("Revenue", "2026-Q1"): "green", ("Revenue", "2026-Q2"): "red", ("Revenue", "2026-Q3"): "none",
        ("Operating expenses", "2026-Q1"): "orange", ("Operating expenses", "2026-Q2"): "red", ("Operating expenses", "2026-Q3"): "none",
        ("Gross margin %", "2026-Q1"): "blue", ("Gross margin %", "2026-Q2"): "orange", ("Gross margin %", "2026-Q3"): "none"}


@pytest.mark.parametrize("rows,message", [
    ([["2026-Q1", "Revenue", 10, 9], ["2026-Q3", "Revenue", 10, 9]], "Revenue: 2026-Q2 is missing"),
    ([["2025-Q4", "Revenue", 10, 9], ["2026-Q2", "Revenue", 10, 9]], "Revenue: 2026-Q1 is missing"),
    ([["2026-Q1", "Sales", 10, 9]], "Row 2: unknown metric"),
    ([["2026-Q1", "Revenue", 10, -9]], "Row 2: Revenue cannot be negative"),
    ([["2026-Q1", "Revenue", -10, 9]], "Row 2: budget must be above zero"),
    ([["2026-Q1", "Revenue", None, 9]], "Row 2: budget is empty"),
    ([["2026-Q1", "Revenue", "ten", 9]], "Row 2: budget is not a number"),
    ([["Jan 2026", "Revenue", 10, 9]], "Row 2: period should look like 2026-Q1"),
    ([["2026-Q1", "Revenue", 10, 9]] * 2, "Row 3: the same period and metric appear twice"),
])
def test_bad_files_are_explained(rows, message):
    clean, problems = upload.check(pd.DataFrame(rows, columns=upload.COLUMNS))
    assert clean is None and any(p.startswith(message) for p in problems), problems


def test_missing_columns_empty_file_and_loss():
    assert upload.check(pd.DataFrame({"period": ["2026-Q1"]}))[1] == ["Missing column: metric", "Missing column: budget", "Missing column: actual"]
    assert upload.check(pd.DataFrame(columns=upload.COLUMNS))[1] == ["The file has no rows"]
    assert upload.check(pd.DataFrame([["2026-Q1", "eps", 1, -0.5]], columns=upload.COLUMNS))[1] == []


def test_upload_page_accepts_the_template_and_explains_a_bad_file():
    at = app("upload")
    at.file_uploader(key="own_file").set_value(("b.csv", upload.TEMPLATE.to_csv(index=False).encode(), "text/csv")).run()
    assert not at.exception and [x.value for x in at.metric] == ["1", "1", "2", "2"]
    at.file_uploader(key="own_file").set_value(("b.csv", b"period,metric,budget,actual\n2026-Q1,Sales,1,1\n", "text/csv")).run()
    assert not at.exception and "unknown metric" in at.error[0].value


def test_excel_report_summary_first_and_numbers_kept():
    from openpyxl import load_workbook
    from tracker import excel
    f = apply(load("variance")[COLUMNS], load("variance_reasons"), 5, 1)
    book = load_workbook(io.BytesIO(excel.report(f, load("companies"), None, load("forecast"))))
    assert book.sheetnames == ["Summary", "Plan vs actual", "Forecast"]
    s, d = book["Summary"], book["Plan vs actual"]
    assert s["A4"].value == "30 of 34 plans met or beaten"
    assert [s.cell(7, j).value for j in range(1, 5)] == [25, 5, 3, 1]
    assert d.freeze_panes == "A2" and d.auto_filter.ref.startswith("A1:")
    rows = {(r[0], r[1], r[2]): r for r in d.iter_rows(min_row=2, values_only=True)}
    nvda = rows[("Nvidia", "Gross margin", "Feb–Apr 2025")]
    assert nvda[3] == "Big miss" and nvda[4:7] == (70.1, 71.1, 60.52)
    red = [c for c in d["D"][1:] if c.value == "Big miss"]
    assert len(red) == 1 and red[0].fill.fgColor.rgb.endswith("DC3C3D")
    assert len(rows) == len(f)


def test_own_data_report_opens_on_a_summary_and_keeps_every_number():
    from openpyxl import load_workbook

    from tracker import excel
    clean, _ = upload.check(upload.TEMPLATE)
    out = upload.calculate(clean, 5.0, 1.0)
    book = load_workbook(io.BytesIO(excel.own_report(out)))
    assert book.sheetnames == ["Summary", "Budget vs actual"] and book.active.title == "Summary"
    first, sheet = book["Summary"], book["Budget vs actual"]
    assert first["A3"].value == "2 of 6 results on plan or better"
    assert [c.value for c in first[5]][:4] == ["On plan", "Big beat", "Small miss", "Big miss"]
    assert [c.value for c in first[6]][:4] == [int((out.flag == k).sum()) for k in ("green", "blue", "orange", "red")]
    assert [c.value for c in sheet[1]] == ["Measure", "Period", "Result", "Budget", "Actual", "Gap", "Gap %"]
    for row, r in zip(sheet.iter_rows(min_row=2, values_only=True), out.itertuples(), strict=True):
        assert row[0] == r.metric and row[3] == r.budget
        assert row[4] == (None if pd.isna(r.actual) else r.actual) and row[5] == (None if pd.isna(r.gap) else r.gap)
    assert sheet["C2"].fill.fill_type == "solid" and sheet.freeze_panes == "A2" and sheet.page_setup.fitToWidth == 1


def test_own_data_report_works_with_no_rows():
    from tracker import excel
    out = upload.calculate(upload.check(upload.TEMPLATE)[0], 5.0, 1.0)
    assert excel.own_report(out.iloc[:0])  # an empty table still gives a file


def test_every_report_sheet_prints_one_page_wide():
    from openpyxl import load_workbook

    from tracker import excel
    f = apply(load("variance")[COLUMNS], load("variance_reasons"), 5, 1)
    book = load_workbook(io.BytesIO(excel.report(f, load("companies"), None, load("forecast"))))
    for ws in book:
        assert ws.sheet_properties.pageSetUpPr.fitToPage and ws.page_setup.fitToWidth == 1, ws.title
        assert ws.page_setup.orientation == "landscape" and ws.page_setup.fitToHeight == 0


def test_long_reasons_wrap_inside_the_table():
    from openpyxl import load_workbook

    from tracker import excel
    f = apply(load("variance")[COLUMNS], load("variance_reasons"), 5, 1)
    ws = load_workbook(io.BytesIO(excel.report(f, load("companies"))))["Plan vs actual"]
    width = ws.column_dimensions["L"].width
    long = [c for c in ws["L"][1:] if c.value and len(c.value) > width]
    assert long
    for c in long:
        assert c.alignment.wrap_text and ws.row_dimensions[c.row].height >= 15 * -(-len(c.value) // width)
