# Plan vs actual tracker

Companies tell investors what to expect, then report what happened months later. The two numbers sit in different
documents, so it is hard to see who keeps their word. This app puts them side by side for Microsoft, Nvidia, JPMorgan Chase
and American Water, and shows where each year is heading.

As of December 2026, 34 of the 45 plans collected have a final result: 25 were on plan, 5 were big beats, 3 were small misses
and 1 was a big miss (Nvidia's gross margin in February to April 2025, after a $4.5 billion charge on chips for China).

- **Budget**: the company's own first published guidance for the period, each with a source link and the quoted wording.
- **Actual**: what it later reported, from SEC EDGAR or its own results release.
- **Forecast**: base, best and worst case for the current year, with sliders.
- **Your own data**: upload a budget in the template and get the same check.

Built with Python, pandas, Streamlit, Altair, Neon Postgres and pytest. This is a portfolio project, not investment advice.

## Run it

It works without a database: with no connection set, the app reads the files in `data/`.

```
pip install -r requirements.txt
streamlit run streamlit_app.py --server.address localhost   # open the app, on this computer only
python -m tracker.collect                  # download SEC figures and rebuild the match report
python -m tracker.collect --check-sources  # also re-read every source page and confirm the quoted wording
python -m tracker.db                       # copy the files to Neon and check the copy
python -m pytest
```

## Data

| File in `data/` | What it holds | Edited by |
|---|---|---|
| `guidance.csv` | Each guidance item: low, high, date, source link, quoted wording | hand |
| `actuals_release.csv` | Figures the SEC data feed lacks, read from the company's release | hand |
| `actuals_sec.csv` | Figures from SEC EDGAR | script |
| `actuals.csv` | Actuals on the same definition as the guidance | script |
| `variance_reasons.csv` | The company's reason for each big gap, its source, and your own `user_note` | hand |
| `variance.csv` | Gap between the original plan and the actual, with flag and reason | script |
| `forecast.csv` | Base, best and worst case for the current fiscal year, next to the original plan | script |
| `backtest.csv` | How far off the same method was in past years | script |
| `match_report.csv` | Guidance next to its actual, and how they were matched | script |

## How it works

The budget is the first guidance a company gave for a period; later updates sit beside it. The gap is measured from the
middle of that range. Metrics already in % show the gap in points. A year in progress shows the share of plan reached, not a gap.

The app has four pages: overview, company, forecast with sliders, and your own data. Your own file needs the columns
`period` (like `2026-Q1`), `metric`, `budget` and `actual`; the page offers a template and lists every problem it finds.
Uploaded files are not saved. 

Flags: **green** on plan or slightly better, **orange** a small miss, **red** a big miss, **blue** a big beat. "Big" means
more than 5% outside the original range, or more than 1 point for metrics already in %. Change them in the app's
sidebar, or for good with `LIMIT_PCT` and `LIMIT_POINTS` in `tracker/flags.py`. The program lists any red or blue flag that has no reason yet.

Forecast: the base case continues the average growth of the last four quarters. American Water is seasonal, so it uses the
same quarter last year times this year's growth, and assumes no further acquisitions. Best and worst change only the
quarters still to come (+5% and -10%; for costs -5% and +10%). Metrics in % are not forecast. Nvidia's extra week in
`FY2027Q4` is not adjusted for. Only two or three past years could be tested, so read the typical errors as a rough guide.

Periods are fiscal: Microsoft's year ends in June, Nvidia's in late January, so `FY2027Q2` is Oct to Dec 2026 for
Microsoft. `YTD3` means the first three quarters. A missing fourth quarter is the full year minus nine months.

SEC asks callers to identify themselves. Set `SEC_USER_AGENT` to add your own contact address.

## Settings

Put these in `.streamlit/secrets.toml`, which Git ignores, or in the hosting site's secrets:

- `DATABASE_URL`: the Neon connection string. Empty means the app uses the files.
- `EDIT_NOTES = "yes"`: allows editing notes. Leave it out of the online app, so visitors can only read them.

Run `python -m tracker.db` after each `python -m tracker.collect`. It replaces every table in one step but keeps notes
saved in the database. Each table has the same columns as its file.
