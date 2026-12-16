import shutil

import pandas as pd
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable
from streamlit.testing.v1 import AppTest

from tracker import collect, db

NOTE = "note_NVDA_FY2026Q1_gross_margin"


@pytest.fixture
def frames():
    return {name: db.typed(collect.load(name)) for name in db.KEYS}


@pytest.fixture
def url(tmp_path):
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


def company_page():
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
    at.switch_page("app_pages/company.py").run()
    at.segmented_control(key="company").set_value("NVDA").run()
    assert not at.exception
    return at


def note(frame):
    return frame.set_index(db.KEY).user_note[("NVDA", "FY2026Q1", "gross_margin")]


def test_every_table_reads_back_the_same_and_a_second_copy_is_safe(frames, url):
    eng = create_engine(url)
    db.copy(frames, eng)
    assert db.differences(frames, eng) == []
    db.copy(frames, eng)
    assert db.differences(frames, eng) == []


def test_a_wrong_number_in_the_database_is_noticed(frames, url):
    eng = create_engine(url)
    db.copy(frames, eng)
    with eng.begin() as con:
        con.execute(text("update guidance set low = low + 1 where row_no = 3"))
    assert db.differences(frames, eng) == ["guidance"]


def test_notes_survive_a_new_copy(frames, url):
    eng = create_engine(url)
    db.copy(frames, eng)
    db.save_note(eng, "NVDA", "FY2026Q1", "gross_margin", "Keep me")
    db.copy(frames, eng)
    assert note(db.read("variance_reasons", eng)) == "Keep me"
    with pytest.raises(LookupError):
        db.save_note(eng, "NVDA", "FY1999", "gross_margin", "x")


def test_a_failed_copy_leaves_the_old_data(frames, url):
    eng = create_engine(url)
    db.copy(frames, eng)
    broken = {**frames, "guidance": pd.concat([frames["guidance"], frames["guidance"].head(1)])}  # same key twice
    with pytest.raises(Exception):
        db.copy(broken, eng)
    assert len(db.read("companies", eng)) == 4


def test_neon_address_uses_the_installed_driver(frames):
    eng = db.connect("postgresql://u:p@example.invalid/neondb?sslmode=require&channel_binding=require")
    assert eng.url.drivername == "postgresql+psycopg" and eng.url.query["sslmode"] == "require"
    sql = str(CreateTable(db.schema(frames).tables["guidance"]).compile(dialect=postgresql.dialect()))
    assert "PRIMARY KEY (ticker, period, metric, basis, date_given)" in sql and "low FLOAT(53)" in sql


def test_app_reads_and_saves_in_the_database(frames, url, settings):
    eng = create_engine(url)
    db.copy(frames, eng)
    before = (collect.DATA / "variance_reasons.csv").read_bytes()
    settings.update(DATABASE_URL=url, EDIT_NOTES="yes")
    at = company_page()
    at.text_input(key=NOTE).set_value("Ask about H20, again")
    at.button[0].click().run()
    assert not at.exception and not at.warning and not at.error
    assert note(db.read("variance_reasons", eng)) == "Ask about H20, again"
    assert (collect.DATA / "variance_reasons.csv").read_bytes() == before
    settings["EDIT_NOTES"] = ""
    visitor = company_page()
    assert not visitor.text_input and not visitor.button
    assert "Note: Ask about H20, again" in [c.value for c in visitor.caption]


def test_unreachable_database_shows_the_files_after_one_try(settings, url, monkeypatch):
    settings.update(DATABASE_URL=url)  # an empty database: every table is missing
    tries, real = [], db.read_all
    monkeypatch.setattr(db, "read_all", lambda eng: tries.append(1) or real(eng))
    at = company_page()
    assert len(at.warning) == 1 and len(at.metric) == 4
    tries.clear()
    at.run()
    assert len(tries) == 1 and len(at.warning) == 1


def test_saving_a_note_in_the_files_keeps_everything_else(tmp_path, monkeypatch, settings):
    folder = shutil.copytree(collect.DATA, tmp_path / "data")
    monkeypatch.setattr(collect, "DATA", folder)
    settings["EDIT_NOTES"] = "yes"
    before = collect.load("variance_reasons")
    at = company_page()
    at.text_input(key=NOTE).set_value("Ask about H20, again")
    at.button[0].click().run()
    assert not at.exception
    after = collect.load("variance_reasons")
    assert after.user_note.dropna().to_list() == ["Ask about H20, again"]
    pd.testing.assert_frame_equal(before.drop(columns="user_note"), after.drop(columns="user_note"))
