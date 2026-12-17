"""Excel downloads that look finished: a summary first, then the detail, styled and filterable."""
import datetime as dt
import io

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from tracker import view

INK, MUTED, LINE, HEAD = "1D1D1F", "6E6E73", "E3E3E8", "1D1D1F"
FLAG_FILL = {"red": "DC3C3D", "orange": "F18A59", "green": "0AAC23", "blue": "257DE0"}  # the app's colours
FLAG_TEXT = {"red": "FFFFFF", "orange": "1D1D1F", "green": "FFFFFF", "blue": "FFFFFF"}
FLAG_NAME = {k: v.split(" ", 1)[1] for k, v in view.FLAGS.items()}  # "Big miss", without the emoji
NUMBER = {"USD bn": '"$"#,##0.0##"B"', "USD/share": '"$"#,##0.00', "%": '0.0##"%"'}
GAP = {"USD bn": '+"$"#,##0.0##"B";-"$"#,##0.0##"B";"$"0"B"', "USD/share": '+"$"0.00;-"$"0.00;"$"0.00',
       "%": '+0.0##" pts";-0.0##" pts";0" pts"'}
PCT = '+0.0"%";-0.0"%";0.0"%"'
SOURCE = ("Sources: plans are each company's own guidance (press releases and earnings calls); "
          "results come from its filings with the SEC (EDGAR).")
THIN = Side(style="thin", color=LINE)


def _empty(v):
    return v is None or (not isinstance(v, str) and pd.isna(v))


def _header(ws, row, names):
    for i, name in enumerate(names, 1):
        c = ws.cell(row, i, name)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=HEAD)
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 30


def _flag(cell, flag):
    cell.value = FLAG_NAME[flag]
    if flag in FLAG_FILL:
        cell.fill = PatternFill("solid", fgColor=FLAG_FILL[flag])
        cell.font = Font(bold=True, color=FLAG_TEXT[flag])
    else:
        cell.font = Font(color=MUTED)
    cell.alignment = Alignment(horizontal="center", vertical="top")


def _widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def _table(ws, first_row, last_row, last_col):
    """Light row lines, filters and a frozen header for a table whose header is first_row."""
    for row in ws.iter_rows(min_row=first_row + 1, max_row=last_row, max_col=last_col):
        for c in row:
            c.border = Border(bottom=THIN)
            if c.alignment.horizontal is None:
                c.alignment = Alignment(vertical="top", wrap_text=isinstance(c.value, str) and len(c.value) > 40)
    ws.auto_filter.ref = f"A{first_row}:{get_column_letter(last_col)}{max(last_row, first_row)}"
    ws.freeze_panes = f"A{first_row + 1}"
    ws.sheet_view.showGridLines = False


def _detail(ws, flagged, companies):
    c = companies.set_index("ticker")
    names = ["Company", "Measure", "Period", "Result", "Plan (low)", "Plan (high)", "Actual", "Gap", "Gap %",
             "Plan source", "Actual source", "Reason given"]
    _header(ws, 1, names)
    rows = flagged.sort_values(["ticker", "metric", "period"])
    for i, r in enumerate(rows.itertuples(), 2):
        done = r.status == "reported"
        values = [c["name"][r.ticker], view.METRICS[r.metric], view.when(r.period, c.fy_end_month[r.ticker]), None,
                  r.plan_low, r.plan_high, r.actual if done else None, r.gap if done else None,
                  r.gap_pct if done and r.unit != "%" else None,
                  None, None, r.reason if isinstance(r.reason, str) else None]
        for j, v in enumerate(values, 1):
            ws.cell(i, j, None if _empty(v) else v)
        _flag(ws.cell(i, 4), r.flag)
        for j in (5, 6, 7):
            ws.cell(i, j).number_format = NUMBER[r.unit]
        ws.cell(i, 8).number_format, ws.cell(i, 9).number_format = GAP[r.unit], PCT
        for j, url in ((10, r.plan_source), (11, r.actual_source)):
            if isinstance(url, str) and url:
                ws.cell(i, j, "Open").hyperlink = url
                ws.cell(i, j).font = Font(color="0066CC", underline="single")
        if not done:
            ws.cell(i, 7, "Year in progress" if "part year" in str(r.status) else "Not reported yet").font = Font(color=MUTED)
            ws.cell(i, 7).alignment = Alignment(horizontal="right")
    _widths(ws, [20, 22, 16, 13, 12, 12, 17, 13, 10, 12, 13, 90])
    _table(ws, 1, len(rows) + 1, len(names))
    for i in range(2, len(rows) + 2):  # no wrap: one line per row, the reason runs on to the right
        ws.cell(i, 12).alignment = Alignment(indent=1, vertical="top")


def _summary(ws, flagged, companies):
    c = companies.set_index("ticker")
    c = c[c.index.isin(flagged.ticker)]
    done = flagged[flagged.status == "reported"]
    n = done.flag.value_counts()
    kept = int(n.get("green", 0) + n.get("blue", 0))
    ws["A1"] = "Plan vs actual tracker"
    ws["A1"].font = Font(size=20, bold=True, color=INK)
    ws["A2"] = "Each company's own plan (its guidance to investors) set against what it later reported."
    ws["A2"].font = Font(size=11, color=MUTED)
    ws["A4"] = f"{kept} of {len(done)} plans met or beaten"
    ws["A4"].font = Font(size=16, bold=True, color=INK)
    for j, k in enumerate(["green", "blue", "orange", "red"], 1):
        _flag(ws.cell(6, j), k)
        ws.cell(7, j, int(n.get(k, 0))).font = Font(size=14, bold=True, color=INK)
        ws.cell(7, j).alignment = Alignment(horizontal="center")

    names = ["Company", "Plans with a result", "On plan", "Big beat", "Small miss", "Big miss",
             "Latest main result", "Result", "Gap"]
    top = 9
    _header(ws, top, names)
    latest = view.latest_headline(flagged).set_index("ticker")
    for i, t in enumerate(c.index, top + 1):
        mine = done[done.ticker == t].flag.value_counts()
        ws.cell(i, 1, c["name"][t]).font = Font(bold=True, color=INK)
        ws.cell(i, 2, int(mine.sum()))
        for j, k in enumerate(["green", "blue", "orange", "red"], 3):
            ws.cell(i, j, int(mine.get(k, 0)))
        for j in range(2, 7):
            ws.cell(i, j).alignment = Alignment(horizontal="center")
        if t in latest.index:
            r = latest.loc[t]
            ws.cell(i, 7, f"{view.METRICS[r.metric]}, {view.when(r.period, c.fy_end_month[t])}")
            _flag(ws.cell(i, 8), r.flag)
            ws.cell(i, 9, r.gap_pct).number_format = PCT
        for j in range(1, len(names) + 1):
            ws.cell(i, j).border = Border(bottom=THIN)
    note = top + len(c) + 2
    ws.cell(note, 1, SOURCE).font = Font(italic=True, color=MUTED)
    ws.cell(note + 1, 1, f"Downloaded {dt.date.today():%d %B %Y}. "
                         "Green: on plan. Blue: big beat. Orange: small miss. Red: big miss.").font = Font(italic=True, color=MUTED)
    _widths(ws, [24, 18, 11, 11, 12, 11, 32, 14, 10])
    ws.sheet_view.showGridLines = False


def _plain(ws, df):
    """Any other table: styled header, filters, frozen top row, sensible widths."""
    _header(ws, 1, [str(x) for x in df.columns])
    for i, row in enumerate(df.itertuples(index=False), 2):
        for j, v in enumerate(row, 1):
            ws.cell(i, j, None if _empty(v) else v)
    for j, col in enumerate(df.columns, 1):
        longest = max([len(str(col))] + [len(str(v)) for v in df[col].dropna()])
        ws.column_dimensions[get_column_letter(j)].width = min(max(longest + 2, 10), 60)
        if pd.api.types.is_float_dtype(df[col]):
            for i in range(2, len(df) + 2):
                ws.cell(i, j).number_format = "#,##0.00##"
    _table(ws, 1, len(df) + 1, len(df.columns))


def _forecast(ws, ahead, further, companies):
    """This year's forecast, then the estimate to the end of 2027, in one readable table."""
    c = companies.set_index("ticker")
    names = ["Company", "Measure", "Period", "Type", "Worst case", "Base case", "Best case", "Range (±)",
             "Company plan (low)", "Company plan (high)"]
    ws["A1"] = "Forecast and estimate to the end of 2027"
    ws["A1"].font = Font(size=16, bold=True, color=INK)
    ws["A2"] = ("This year: the tested forecast. Later periods: an estimate that carries the same method forward, "
                "with a range that widens the further out it goes. Neither is a company plan.")
    ws["A2"].font = Font(italic=True, color=MUTED)
    top = 4
    _header(ws, top, names)
    parts = [ahead.assign(kind="Forecast, this year", range_pct=None)]
    if further is not None and len(further):
        parts.append(further.assign(kind="Estimate"))
    rows = pd.concat(parts, ignore_index=True)
    rows["order"] = rows.ticker.map({t: i for i, t in enumerate(c.index)})
    rows = rows.sort_values(["order", "metric"], kind="stable")
    for i, r in enumerate(rows.itertuples(), top + 1):
        whole_year = "Q" not in r.period
        kind = r.kind + (", full year" if whole_year else "")
        values = [c["name"][r.ticker], view.METRICS[r.metric], view.when(r.period, c.fy_end_month[r.ticker]), kind,
                  r.worst, r.base, r.best, r.range_pct / 100 if not _empty(r.range_pct) else None, r.plan_low, r.plan_high]
        for j, v in enumerate(values, 1):
            ws.cell(i, j, None if _empty(v) else v)
        for j in (5, 6, 7, 9, 10):
            ws.cell(i, j).number_format = NUMBER[r.unit]
        ws.cell(i, 8).number_format = "0%"
        ws.cell(i, 6).font = Font(bold=True, color=INK)
        if r.kind == "Estimate":
            ws.cell(i, 4).font = Font(italic=True, color="B35A1F")
        if whole_year:
            for j in range(1, len(names) + 1):
                ws.cell(i, j).fill = PatternFill("solid", fgColor="F5F5F7")
    _widths(ws, [20, 22, 16, 26, 13, 13, 13, 11, 18, 18])
    _table(ws, top, top + len(rows), len(names))


def _bytes(wb):
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def report(flagged, companies, extra=None, ahead=None, further=None):
    """Summary, every plan against its result, the forecast (when given), then any extra tables {sheet name: DataFrame}."""
    wb = Workbook()
    wb.active.title = "Summary"
    _summary(wb.active, flagged, companies)
    _detail(wb.create_sheet("Plan vs actual"), flagged, companies)
    if ahead is not None:
        _forecast(wb.create_sheet("Forecast"), ahead, further, companies)
    for name, df in (extra or {}).items():
        _plain(wb.create_sheet(name), df)
    return _bytes(wb)


def tables(sheets):
    """{sheet name: DataFrame} -> a styled workbook, one table per sheet, header in row 1."""
    wb = Workbook()
    wb.remove(wb.active)
    for name, df in sheets.items():
        _plain(wb.create_sheet(name), df)
    return _bytes(wb)
