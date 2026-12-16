"""Neon Postgres: python -m tracker.db copies the files in data/ to the database and checks the copy."""
import os
import sys
import tomllib
from functools import lru_cache
from pathlib import Path

import pandas as pd
from sqlalchemy import Column, Float, Integer, MetaData, Table, Text, create_engine, func, text
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import make_url

from tracker.collect import load
from tracker.match import KEY

SECRETS = Path(__file__).parent.parent / ".streamlit" / "secrets.toml"
INTEGERS = {"cik", "fy_end_month", "fiscal_year", "quarters_known"}
NUMBERS = {
    "low", "high", "value", "plan_low", "plan_high", "plan", "actual", "gap", "gap_pct", "outside", "outside_pct",
    "share_of_plan_pct", "latest_low", "latest_high", "plan_change", "reported_so_far", "base", "best", "worst",
    "typical_error_pct", "years_tested", "base_gap_pct", "forecast", "year_error_pct", "next_quarter_error_pct",
}
KEYS = {  # table -> primary key. Columns and their order come from the file's header.
    "companies": ["ticker"], "guidance": [*KEY, "basis", "date_given"], "actuals": KEY, "actuals_sec": KEY,
    "variance": KEY, "forecast": KEY, "backtest": ["ticker", "metric", "fiscal_year", "quarters_known"],
    "variance_reasons": KEY,
}


def setting(name):
    """From the environment (where Streamlit hosting puts secrets), else from .streamlit/secrets.toml."""
    if name in os.environ:
        return os.environ[name]
    return str(tomllib.loads(SECRETS.read_text(encoding="utf-8")).get(name, "")) if SECRETS.exists() else ""


def can_edit_notes():
    return setting("EDIT_NOTES").lower() in ("yes", "true", "1")


@lru_cache
def connect(url):
    url = make_url(url.strip())
    if url.get_backend_name() != "postgresql":
        return create_engine(url)
    # Neon sleeps when idle, so test each connection first. Its pooler does not keep prepared statements reliably.
    return create_engine(url.set(drivername="postgresql+psycopg"), pool_pre_ping=True,
                         connect_args={"prepare_threshold": None, "connect_timeout": 15})


def engine():
    """None when no database is set up, so the app uses the files."""
    url = setting("DATABASE_URL")
    return connect(url) if url.strip() else None


def kind(column):
    return Integer if column in INTEGERS else Float(53) if column in NUMBERS else Text


def schema(frames):
    meta = MetaData()
    for name, df in frames.items():
        Table(name, meta, Column("row_no", Integer, nullable=False),
              *(Column(c, kind(c), primary_key=c in KEYS[name]) for c in df.columns))
    return meta


def typed(df):
    """The same column types whether a table came from a file or from the database."""
    return df.astype({c: "int64" if c in INTEGERS else "float64" if c in NUMBERS else "str" for c in df.columns})


def read_all(eng, names=tuple(KEYS)):
    """Every table over one connection, one query each: a round trip to Neon can take a quarter of a second."""
    with eng.connect().execution_options(isolation_level="AUTOCOMMIT") as con:
        found = {n: con.execute(text(f"select * from {n} order by row_no")) for n in names}
        return {n: typed(pd.DataFrame(r.fetchall(), columns=list(r.keys())).drop(columns="row_no")) for n, r in found.items()}


def read(name, eng):
    return read_all(eng, [name])[name]


def rows(df):
    out = df.astype(object).where(df.notna(), None)
    return [{"row_no": i, **r} for i, r in enumerate(out.to_dict("records"))]


def copy(frames, eng):
    """Replace every table in one transaction, except that notes already in the database are kept."""
    meta = schema(frames)
    reasons = meta.tables["variance_reasons"]
    with eng.begin() as con:
        meta.create_all(con)
        for table in meta.sorted_tables:
            if table is not reasons:
                con.execute(table.delete())
                con.execute(table.insert(), rows(frames[table.name]))
        insert = (postgresql if eng.dialect.name == "postgresql" else sqlite).insert(reasons)
        new = {c.name: insert.excluded[c.name] for c in reasons.c if c.name not in KEYS["variance_reasons"]}
        new["user_note"] = func.coalesce(reasons.c.user_note, insert.excluded.user_note)
        con.execute(insert.on_conflict_do_update(index_elements=KEYS["variance_reasons"], set_=new), rows(frames["variance_reasons"]))


def save_note(eng, ticker, period, metric, note):
    with eng.begin() as con:
        done = con.execute(text("update variance_reasons set user_note = :note where ticker = :t and period = :p and metric = :m"),
                           {"note": note, "t": ticker, "p": period, "m": metric})
        if done.rowcount != 1:
            raise LookupError(f"No reason row for {ticker} {period} {metric}")


def differences(frames, eng):
    """Tables that do not read back exactly as the files. Notes may differ, because the database keeps its own."""
    bad, stored = [], read_all(eng)
    for name, df in frames.items():
        a, b = typed(df), stored[name]
        if name == "variance_reasons":
            b = b.merge(a[KEY], on=KEY)
            a, b = a.drop(columns="user_note"), b.drop(columns="user_note")
        if not a.equals(b):
            bad.append(name)
    return bad


def main():
    eng = engine()
    if eng is None:
        sys.exit(f"No database set. Put your Neon connection string in {SECRETS} as DATABASE_URL.")
    frames = {name: typed(load(name)) for name in KEYS}
    copy(frames, eng)
    for name, df in frames.items():
        print(f"{name}: {len(df)} rows")
    bad = differences(frames, eng)
    if bad:
        sys.exit(f"DOES NOT MATCH THE FILES: {', '.join(bad)}")
    print("Read back and checked: the database matches the files")


if __name__ == "__main__":
    main()
