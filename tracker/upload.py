"""Check and calculate a company's own budget and actuals file."""
import re

import pandas as pd

from tracker.flags import flag
from tracker.lang import WORDS, french, t
from tracker.view import flag_text

COLUMNS = ["period", "metric", "budget", "actual"]
# name in the file -> (metric the flags know, is it already in %, may the actual be negative)
ALLOWED = {
    "Revenue": ("revenue", False, False),
    "Operating expenses": ("operating_expenses", False, False),
    "Net interest income": ("net_interest_income", False, True),
    "Capital spending": ("capital_investment", False, False),
    "EPS": ("adjusted_eps", False, True),
    "Gross margin %": ("gross_margin", True, True),
}
TEMPLATE = pd.DataFrame([
    ["2026-Q1", "Revenue", 100, 104], ["2026-Q2", "Revenue", 110, 103], ["2026-Q3", "Revenue", 115, None],
    ["2026-Q1", "Operating expenses", 60, 61], ["2026-Q2", "Operating expenses", 62, 70], ["2026-Q3", "Operating expenses", 63, None],
    ["2026-Q1", "Gross margin %", 40, 41.5], ["2026-Q2", "Gross margin %", 40, 39.4], ["2026-Q3", "Gross margin %", 41, None],
], columns=COLUMNS)
COLUMNS_FR = {"période": "period", "periode": "period", "mesure": "metric", "réel": "actual", "reel": "actual"}  # accepted too


def column(name):
    return t(name, {"period": "période", "metric": "mesure", "actual": "réel"}.get(name, name))


def template():
    """The template in the chosen language; check() reads both."""
    return TEMPLATE.assign(metric=TEMPLATE.metric.map(t)).rename(columns=column) if french() else TEMPLATE


def read(file, name):
    return pd.read_csv(file) if name.lower().endswith(".csv") else pd.read_excel(file)


def check(raw):
    """(clean table, list of problems). Row numbers match the spreadsheet, where row 1 is the header."""
    df = raw.rename(columns=lambda c: str(c).strip().lower()).rename(columns=COLUMNS_FR).dropna(how="all")
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        return None, [t("Missing column: ", "Colonne manquante : ") + column(c) for c in missing]
    if df.empty:
        return None, [t("The file has no rows", "Le fichier est vide")]
    df, problems = df[COLUMNS].copy(), []
    names = {k.lower(): k for k in ALLOWED} | {WORDS[k].lower(): k for k in ALLOWED}
    df["period"] = df.period.astype(str).str.strip().str.upper().str.replace(r"-T([1-4])$", r"-Q\1", regex=True)  # T1: the French Q1
    df["metric"] = df.metric.astype(str).str.strip().map(lambda m: names.get(m.lower(), m))
    typed = df[["budget", "actual"]].notna()
    for col in ("budget", "actual"):
        number = pd.to_numeric(df[col], errors="coerce")
        df[col] = number.where(number.abs() != float("inf"))
    for i, r in df.iterrows():
        row = t("Row", "Ligne") + f" {i + 2}" + t(": ", " : ")
        if not re.fullmatch(r"\d{4}-Q[1-4]", r.period):
            problems.append(row + t("period should look like 2026-Q1", "la période doit ressembler à 2026-Q1"))
        for col in ("budget", "actual"):
            if typed.loc[i, col] and pd.isna(r[col]):
                problems.append(row + column(col) + t(" is not a number", " n'est pas un nombre"))
        if not typed.loc[i, "budget"]:
            problems.append(row + t("budget is empty", "le budget est vide"))
        elif r.budget <= 0:
            problems.append(row + t("budget must be above zero", "le budget doit être supérieur à zéro"))
        if r.metric not in ALLOWED:
            problems.append(row + t("unknown metric. Use one of: ", "mesure inconnue. Utilisez : ") + ", ".join(map(t, ALLOWED)))
        elif r.actual < 0 and not ALLOWED[r.metric][2]:
            problems.append(row + t(r.metric) + t(" cannot be negative", " ne peut pas être négatif"))
    problems += [t(f"Row {i + 2}: the same period and metric appear twice", f"Ligne {i + 2} : la même période et la même mesure apparaissent deux fois")
                 for i in df.index[df.duplicated(["period", "metric"])]]
    if not problems:
        for metric, g in df.groupby("metric"):
            have = {int(p[:4]) * 4 + int(p[-1]) - 1 for p in g.period}
            problems += [t(metric) + t(": ", " : ") + f"{k // 4}-Q{k % 4 + 1}" + t(" is missing", " manque") for k in range(min(have), max(have)) if k not in have]
    return (None, problems) if problems else (df.sort_values(["metric", "period"], ignore_index=True), [])


def calculate(df, limit_pct, limit_points):
    out = df.copy()
    is_pct = out.metric.map(lambda m: ALLOWED[m][1])
    out["gap"] = out.actual - out.budget
    out["gap_pct"] = out.gap / out.budget * 100
    out["flag"] = [flag(ALLOWED[m][0], "%" if p else "", g, gp, limit_pct, limit_points)
                   for m, p, g, gp in zip(out.metric, is_pct, out.gap, out.gap_pct)]
    out["gap_pct"] = out.gap_pct.mask(is_pct)  # already in %, so the gap is in points
    return out.assign(result=out.flag.map(flag_text))
