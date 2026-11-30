# Refund Review Demo

A local web app for reviewing failed refund transactions. Upload a transaction export (CSV or Excel), preview what will be imported, then track, filter and export the errors, in English or Arabic.

Built with **FastAPI**, **SQLAlchemy** and **React + TypeScript**, with an automated test suite.

## Features

- **Safe import:** every upload is previewed first, showing new, duplicate and excluded rows and data-quality warnings. Nothing is saved until you confirm.
- **Incremental imports:** re-uploading an export adds only new records and extra duplicate occurrences, so the same file can be imported again safely.
- **Error routing:** refund errors are split into **Priority Errors** (one configurable response code) and **Other Errors** (grouped by code).
- **Dashboard:** totals, errors by response code, priority vs other, and a 12-month trend.
- **Excel exports:** one workbook for priority errors and one per-code workbook for the rest, with highlighted rows and consistent `DD/MM/YYYY` dates.
- **Batch history:** review or delete any imported batch.
- **Bilingual:** full English/Arabic interface with right-to-left layout and a guided tour.
- **Privacy by design:** runs on your machine only, and the repository contains no real data.

## Run locally

Requirements: Python 3.11+ and Node.js 22.12+ with npm. Commands below use `python`; on systems where that command is unavailable, use `python3`.

Create an isolated environment from this folder:

```sh
python -m venv .venv
```

Install the Python package using that environment:

```sh
# macOS / Linux
.venv/bin/python -m pip install -e ".[test]"

# Windows (Command Prompt)
.venv\Scripts\python.exe -m pip install -e ".[test]"
```

Build the frontend:

```sh
cd frontend
npm ci
npm run build
cd ..
```

Initialize an empty local database, then start the API and built interface:

```sh
# macOS / Linux
.venv/bin/python -m app.init_db
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Windows (Command Prompt)
.venv\Scripts\python.exe -m app.init_db
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/>. API documentation is at `/docs`. Stop the server with Ctrl+C. The database and preview uploads are generated under the ignored `data/` directory. Schema initialization never imports sample records automatically.

This is a local demonstration, with no user authentication or shared-host setup. Use fictional data when demonstrating it.

## Generate demo input

From the repository root:

```sh
python scripts/generate_demo.py
```

This creates `samples/generated/demo_transactions.csv` with 20 fictional rows. It is ignored by Git and is not included in the source release. Choose **Upload Data** in the app, select this generated CSV, review the preview and confirm it.

All order IDs and retrieval references in that generated file carry `DEMO-` prefixes. The file deliberately includes approved and non-refund examples to demonstrate exclusion counts.

## Rules and configuration

- Source files need the seven transaction columns produced by the sample generator. Identifiers are kept as text.
- Only `Refund` transactions are reviewed (ignoring case and spaces). Approved rows are excluded first; blank and other types are counted as exclusions.
- Rows whose response code exactly matches the **priority code** go to Priority Errors; all other codes go to Other Errors, one Excel sheet per code. Variants such as `091` are not treated as the priority code.
- Incremental imports compare record content and duplicate counts; extra duplicate occurrences are kept.
- Records with an unknown date are excluded. Incomplete older records are excluded, and recent incomplete identifiers produce warnings.
- Historical four-column Excel workbooks can also be imported as previous records.
- Charts count records, not amounts.

The review policy is set with environment variables before starting the server:

| Variable | Default | Meaning |
|---|---|---|
| `PRIORITY_CODE` | `91` (example) | Response code routed to Priority Errors. Set it to the code your process escalates. |
| `REVIEW_DAYS` | `mon,wed,fri` (example) | Weekdays a review batch runs; each run covers the days since the previous run day. |
| `APP_TIMEZONE` | `UTC` | Timezone for batch dates and export timestamps. |
| `DATABASE_URL` | local SQLite in `data/` | Database location. |

The rules live in `backend/app/domain/` (`policy.py` for the settings above). The in-app guide is available at `/guide` after the frontend is built.

## Tests

Use the Python executable from your virtual environment:

```sh
python -m pytest -q
```

Tests generate all input files and databases in temporary directories. No operational examples are required.

## Before uploading or committing

Run the source privacy check:

```sh
python scripts/privacy_check.py
```

For a local check against additional private names or domains, create a JSON list **outside this repository**, then pass its path using `--private-terms`. The checker reports only relative filenames and categories, never matching text or the terms themselves. Never add that private list to Git.

Read [PRIVACY.md](PRIVACY.md), review `git status` and `git diff --cached`, and upload only this sanitized repository. Do not add the working application folder, runtime data, previous delivery archives or generated files. The ignore rules and checker help prevent accidental inclusion; review still matters when adding new files.

## Structure

- `backend/app/`: API, persistence, import and export logic.
- `backend/migrations/`: schema definitions and migrations; no transaction data.
- `frontend/src/`: bilingual interface source and generic vector artwork.
- `frontend/public/`: generic import guide.
- `tests/`: synthetic regression tests.
- `scripts/`: sample generation and source auditing.

Copyright JAM. All rights reserved. This copy does not add an open-source license.
