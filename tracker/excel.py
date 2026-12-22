"""Excel downloads that look finished: a summary first, then the detail, styled and filterable."""
import datetime as dt
import io

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from tracker import view
from tracker.lang import french, t

INK, MUTED, LINE, HEAD = "1D1D1F", "6E6E73", "E3E3E8", "1D1D1F"
FLAG_FILL = {"red": "DC3C3D", "orange": "F18A59", "green": "0AAC23", "blue": "257DE0"}  # the app's colours
FLAG_TEXT = {"red": "FFFFFF", "orange": "1D1D1F", "green": "FFFFFF", "blue": "FFFFFF"}
NUMBER = {"USD bn": '"$"#,##0.0##"B"', "USD/share": '"$"#,##0.00', "%": '0.0##"%"'}
GAP = {"USD bn": '+"$"#,##0.0##"B";-"$"#,##0.0##"B";"$"0"B"', "USD/share": '+"$"0.00;-"$"0.00;"$"0.00',
       "%": '+0.0##" pts";-0.0##" pts";0" pts"'}
NUMBER_FR = {"USD bn": '#,##0.0##" Md$"', "USD/share": '#,##0.00" $"', "%": '0.0##" %"'}
GAP_FR = {"USD bn": '+#,##0.0##" Md$";-#,##0.0##" Md$";0" Md$"', "USD/share": '+0.00" $";-0.00" $";0.00" $"', "%": GAP["%"]}
PCT = '+0.0"%";-0.0"%";0.0"%"'
THIN = Side(style="thin", color=LINE)


def _number(unit):
    return (NUMBER_FR if french() else NUMBER)[unit]


def _today():
    return f"{dt.date.today():%d/%m/%Y}" if french() else f"{dt.date.today():%d %B %Y}"


def _empty(v):
    return v is None or (not isinstance(v, str) and pd.isna(v))


def _header(ws, row, names):
    for i, name in enumerate(names, 1):
        c = ws.cell(row, i, t(name))
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=HEAD)
        c.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 30


def _flag(cell, flag):
    cell.value = view.flag_name(flag)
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
        values = [c["name"][r.ticker], view.metric_name(r.metric), view.when(r.period, c.fy_end_month[r.ticker]), None,
                  r.plan_low, r.plan_high, r.actual if done else None, r.gap if done else None,
                  r.gap_pct if done and r.unit != "%" else None,
                  None, None, t(r.reason) if isinstance(r.reason, str) else None]
        for j, v in enumerate(values, 1):
            ws.cell(i, j, None if _empty(v) else v)
        _flag(ws.cell(i, 4), r.flag)
        for j in (5, 6, 7):
            ws.cell(i, j).number_format = _number(r.unit)
        ws.cell(i, 8).number_format, ws.cell(i, 9).number_format = (GAP_FR if french() else GAP)[r.unit], PCT
        for j, url in ((10, r.plan_source), (11, r.actual_source)):
            if isinstance(url, str) and url:
                ws.cell(i, j, t("Open")).hyperlink = url
                ws.cell(i, j).font = Font(color="0066CC", underline="single")
        if not done:
            ws.cell(i, 7, t("Year in progress" if "part year" in str(r.status) else "Not reported yet")).font = Font(color=MUTED)
            ws.cell(i, 7).alignment = Alignment(horizontal="right")
    _widths(ws, [20, 22, 16, 13, 12, 12, 17, 13, 10, 12, 13, 90])
    _table(ws, 1, len(rows) + 1, len(names))
    for i in range(2, len(rows) + 2):  # long reasons wrap, so they stay inside the table on screen and in print
        reason = ws.cell(i, 12)
        reason.alignment = Alignment(indent=1, vertical="top", wrap_text=True)
        if reason.value and len(reason.value) > 80:
            ws.row_dimensions[i].height = 15 * -(-len(reason.value) // 80)


def _summary(ws, flagged, companies):
    c = companies.set_index("ticker")
    c = c[c.index.isin(flagged.ticker)]
    done = flagged[flagged.status == "reported"]
    n = done.flag.value_counts()
    kept = int(n.get("green", 0) + n.get("blue", 0))
    ws["A1"] = t("Plan vs actual tracker", "Suivi du plan et du réel")
    ws["A1"].font = Font(size=20, bold=True, color=INK)
    ws["A2"] = t("Each company's own plan (its guidance to investors) set against what it later reported.",
                 "Le plan de chaque entreprise (ses prévisions aux investisseurs) comparé à ce qu'elle a publié ensuite.")
    ws["A2"].font = Font(size=11, color=MUTED)
    ws["A4"] = t(f"{kept} of {len(done)} plans met or beaten", f"{kept} plans sur {len(done)} atteints ou dépassés")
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
    for i, tk in enumerate(c.index, top + 1):
        mine = done[done.ticker == tk].flag.value_counts()
        ws.cell(i, 1, c["name"][tk]).font = Font(bold=True, color=INK)
        ws.cell(i, 2, int(mine.sum()))
        for j, k in enumerate(["green", "blue", "orange", "red"], 3):
            ws.cell(i, j, int(mine.get(k, 0)))
        for j in range(2, 7):
            ws.cell(i, j).alignment = Alignment(horizontal="center")
        if tk in latest.index:
            r = latest.loc[tk]
            ws.cell(i, 7, f"{view.metric_name(r.metric)}, {view.when(r.period, c.fy_end_month[tk])}")
            _flag(ws.cell(i, 8), r.flag)
            ws.cell(i, 9, r.gap_pct).number_format = PCT
        for j in range(1, len(names) + 1):
            ws.cell(i, j).border = Border(bottom=THIN)
    note = top + len(c) + 2
    ws.cell(note, 1, t("Sources: plans are each company's own guidance (press releases and earnings calls); "
                       "results come from its filings with the SEC (EDGAR).",
                       "Sources : les plans sont les prévisions de chaque entreprise (communiqués et appels de résultats) ; "
                       "les résultats viennent de ses documents déposés à la SEC (EDGAR).")).font = Font(italic=True, color=MUTED)
    ws.cell(note + 1, 1, t(f"Downloaded {_today()}. Green: on plan. Blue: big beat. Orange: small miss. Red: big miss.",
                           f"Téléchargé le {_today()}. Vert : dans le plan. Bleu : bien mieux. Orange : petit écart. Rouge : gros écart.")).font = Font(italic=True, color=MUTED)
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
    ws["A1"] = t("Forecast and estimate to the end of 2027", "Prévision et estimation jusqu'à fin 2027")
    ws["A1"].font = Font(size=16, bold=True, color=INK)
    ws["A2"] = t("This year: the tested forecast. Later periods: an estimate that carries the same method forward, "
                "with a range that widens the further out it goes. Neither is a company plan.",
                 "Cette année : la prévision testée. Ensuite : une estimation avec la même méthode, dont la marge "
                 "s'élargit avec le temps. Aucune des deux n'est un plan de l'entreprise.")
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
        kind = t(r.kind) + (t(", full year", ", année entière") if whole_year else "")
        values = [c["name"][r.ticker], view.metric_name(r.metric), view.when(r.period, c.fy_end_month[r.ticker]), kind,
                  r.worst, r.base, r.best, r.range_pct / 100 if not _empty(r.range_pct) else None, r.plan_low, r.plan_high]
        for j, v in enumerate(values, 1):
            ws.cell(i, j, None if _empty(v) else v)
        for j in (5, 6, 7, 9, 10):
            ws.cell(i, j).number_format = _number(r.unit)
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
    wb.active.title = t("Summary")
    _summary(wb.active, flagged, companies)
    _detail(wb.create_sheet(t("Plan vs actual")), flagged, companies)
    if ahead is not None:
        _forecast(wb.create_sheet(t("Forecast")), ahead, further, companies)
    for name, df in (extra or {}).items():
        _plain(wb.create_sheet(t(name)), df)
    for ws in wb:
        _printable(ws)
    return _bytes(wb)


def tables(sheets):
    """{sheet name: DataFrame} -> a styled workbook, one table per sheet, header in row 1."""
    wb = Workbook()
    wb.remove(wb.active)
    for name, df in sheets.items():
        _plain(wb.create_sheet(t(name)), df)
    for ws in wb:
        _printable(ws)
    return _bytes(wb)


def _printable(ws):
    """Landscape A4, one page wide, header repeated on each page."""
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0


def own_report(out):
    """The user's own budget (from upload.calculate): a summary, then every line with its coloured result."""
    order = ["green", "blue", "orange", "red"]
    done, wb = out[out.flag.isin(order)], Workbook()
    ws, detail = wb.active, wb.create_sheet(t("Budget vs actual"))
    ws.title = t("Summary")
    good = int(done.flag.isin(["green", "blue"]).sum())
    for cell, text, font in (("A1", t("Budget vs actual"), Font(size=20, bold=True, color=INK)),
                             ("A3", t(f"{good} of {len(done)} results on plan or better", f"{good} résultats sur {len(done)} dans le plan ou mieux"), Font(size=16, bold=True, color=INK))):
        ws[cell], ws[cell].font = text, font
    ws["A2"] = t(f"Your own budget set against your actuals. Downloaded {_today()}.",
                 f"Votre budget comparé à vos chiffres réels. Téléchargé le {_today()}.")
    ws["A2"].font = Font(size=11, color=MUTED)
    for j, k in enumerate(order, 1):
        _flag(ws.cell(5, j), k)
        ws.cell(6, j, int((done.flag == k).sum())).font = Font(size=16, bold=True, color=INK)
        ws.cell(6, j).alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[6].height = 28
    _header(ws, 8, ["Measure", "On plan", "Big beat", "Small miss", "Big miss", "No result yet"])
    for j in range(2, 7):
        ws.cell(8, j).alignment = Alignment(horizontal="center", vertical="center")
    row = 8
    for metric, g in out.groupby("metric", sort=False):
        row += 1
        ws.cell(row, 1, t(metric)).font = Font(bold=True, color=INK)
        for j, n in enumerate([int((g.flag == k).sum()) for k in order] + [int((~g.flag.isin(order)).sum())], 2):
            ws.cell(row, j, n).alignment = Alignment(horizontal="center")
        for j in range(1, 7):
            ws.cell(row, j).border = Border(bottom=THIN)
    ws.cell(row + 2, 1, t("Limits for a big gap are the ones set in the app when you downloaded this file.",
                               "Les limites d'un gros écart sont celles choisies dans l'application au moment du téléchargement.")).font = Font(italic=True, color=MUTED)
    _widths(ws, [24, 16, 16, 16, 16, 24])  # "Pas encore de résultat" needs the wide last column
    ws.sheet_view.showGridLines = False
    _printable(ws)

    _header(detail, 1, ["Measure", "Period", "Result", "Budget", "Actual", "Gap", "Gap %"])
    for i, r in enumerate(out.itertuples(), 2):
        for j, v in enumerate([t(r.metric), r.period, None, r.budget, r.actual, r.gap, r.gap_pct], 1):
            detail.cell(i, j, None if _empty(v) else v)
        _flag(detail.cell(i, 3), r.flag)
        for j in (4, 5):
            detail.cell(i, j).number_format = "#,##0.00"
        detail.cell(i, 6).number_format, detail.cell(i, 7).number_format = "+#,##0.00;-#,##0.00;0.00", PCT
    for j in range(4, 8):
        detail.cell(1, j).alignment = Alignment(horizontal="right", vertical="center")
    _widths(detail, [24, 12, 16, 15, 15, 15, 11])
    _table(detail, 1, len(out) + 1, 7)
    detail.print_title_rows = "1:1"
    _printable(detail)
    return _bytes(wb)
