# MarketLab - Financial Market Data Management System

Coursework for **Database Management Systems (INT14167), PTIT**. Lecturer: Vũ Tiến Tài.
Team: Lương Minh Quân, Phùng Quốc Khánh Nam.

MarketLab stores end-of-day market data of HOSE and HNX shares in Microsoft SQL Server, keeps it consistent with
constraints and transactions, and offers it through a web application: browsing, import and export, automatic
synchronization, a database explorer and an SQL lab that runs the coursework objects for real.

This folder is the **current product**. `../v2`, `../sql` and the other top-level folders are earlier versions, kept
unchanged for history.

## Start it (Windows)

Requirements: Windows, SQL Server 2019 or later (tested on 17.0, Developer) with Windows authentication for an
account that may create a database, ODBC Driver 18, [uv](https://docs.astral.sh/uv/), Node.js 20+.

```powershell
pwsh -ExecutionPolicy Bypass -File .\Start-MarketLab.ps1
```

The script checks the dependencies and the server, creates or updates the database `MarketLab` (nothing is ever
dropped), loads reference data on first use, builds the interface if needed, starts the web application and the
synchronization worker, checks health and opens <http://127.0.0.1:8010>. Ctrl+C stops both. Options: `-Port`,
`-Database`, `-Server`, `-NoBrowser`, `-NoWorker`.

The first synchronization of an empty database is started from **Data Management > Synchronization** (or by the
worker). It downloads the history from 2023-01-01.

### Rebuild the data script from a fresh clone

`deliverables/sql/02_populate_genuine_data.sql` contains rows from the providers, whose redistribution rights are
not established, so Git does not track it. On a machine with network access, one command retrieves the same data
the application uses and writes the five SSMS scripts plus the import demo file:

```powershell
cd backend
uv sync --frozen
uv run python ..\scripts\bootstrap_real_data.py --database MarketLab
```

The command deploys the schema, loads industries/instruments/index snapshots from VNDIRECT, backfills daily bars
from DNSE starting at the dataset history date **2023-01-03**, then writes `deliverables\sql\01`–`05` and
`deliverables\demo\import_demo.csv`. It is safe to re-run: an existing database keeps its rows and only the
exports are rewritten. Add `--verify` to rebuild a disposable `MarketLab_t_*_sql` database with `sqlcmd` and
compare every exported table with the operational one. If a provider is unavailable the command fails and
leaves the stored data untouched; it never invents rows.

### SQL Server only (SSMS or sqlcmd)

`deliverables/sql/` rebuilds everything without Python:

| File | Content |
|---|---|
| `01_deploy_all.sql` | database, tables, constraints, indexes, functions, views, procedures, trigger, roles, query library |
| `02_populate_genuine_data.sql` | the stored provider data (generated locally, not tracked; see [data sources](docs/DATA_SOURCES.md)) |
| `03_business_queries.sql` | the 16 business queries |
| `04_objects_demo.sql` | views, procedures and functions |
| `05_integrity_transactions.sql` | constraint and transaction tests; every change is rolled back |


```powershell
sqlcmd -S localhost -E -C -b -I -f 65001 -i deliverables\sql\01_deploy_all.sql
sqlcmd -S localhost -E -C -b -I -f 65001 -i deliverables\sql\02_populate_genuine_data.sql
```

`01_deploy_all.sql` refuses to run if the database already exists.

## What is inside

```text
database/versioned     V001 tables, V002 indexes, V003 reference rows, V004 Vietnamese reference text (applied once, checksummed)
database/repeatable    functions, views, procedures, trigger, security, query library, descriptions
backend/marketlab      FastAPI + pyodbc application, sync worker, deployment
frontend               React + TypeScript (Vite)
tests                  pytest (units, database, ingestion, API, browser)
scripts                verification, SQL export, screenshots, ERDs, report and slide builders
docs                   normalization, traceability, comparison, data sources, ERDs
deliverables           report, slides, script, demo guide, SQL scripts, screenshots
evidence               results of the verification runs
```

## Security model and limits

* Every request runs as the database user `ml_reader` or `ml_operator` (`EXECUTE AS USER`), never with the
  deploying account's rights. The reader can only read; the operator can only stage rows and execute the listed
  procedures. All statements are parameterized; no interface accepts free SQL.
* The application has **no user accounts**. It listens on 127.0.0.1 only and is meant for one local user. Do not
  expose it to a network.
* The connection uses Windows authentication; no password is stored in the repository or sent to the browser.
* Data is end of day, never real time. A bar of the running session is not stored before 15:15 (UTC+7).

## Verify

```powershell
cd backend
uv run pytest                                              # units, database, ingestion, API, browser
cd ..\frontend; npm test; npx tsc --noEmit; cd ..\backend
uv run python ..\scripts\verify_live.py                    # running application against SQL Server and the provider
uv run python ..\scripts\export_sql.py --verify            # SQL scripts rebuild the same data
```

The tests create disposable databases named `MarketLab_t_*` and drop only those.

## Final documents

The application and the final documents (report, slides, speaking script, demo guide and handover notes) are in
Vietnamese; the engineering notes under `docs/` are in English.

| File in `deliverables/` | Content |
|---|---|
| `report/BaoCao_MarketLab.docx`, `.pdf` | Coursework report |
| `presentation/MarketLab_ThuyetTrinh.pptx`, `.pdf` | 27 slides, 14:20, no appendix |
| `presentation/KichBan_ThuyetTrinh.docx`, `.pdf` | Timed speaking script |
| `presentation/HuongDan_Demo.docx`, `.pdf` | Optional live demo and fallbacks |
| `handover/Handoff_*.docx`, `.pdf` | One study guide for each presenter |
| `sql/01`–`05` | Deployment, data, business queries, object demos, integrity and transactions |
| `demo/import_demo.csv` | File for the import demonstration (not in Git) |

Instructions for the examiner: [docs/HUONG_DAN_CHAY.md](docs/HUONG_DAN_CHAY.md). Submission package (contains
provider data, keep it private):

```powershell
uv run --no-project python scripts\make_package.py ..\..\submission\MarketLab_NopBai.zip
```

Rebuild the documents after a change (Word and PowerPoint installed; run `verify_live.py` and the tests first,
because the documents quote their results). From `backend`:

```powershell
uv run --with pillow python ..\scripts\build_docs.py
uv run python ..\scripts\deck_data.py
uv run --with pillow python ..\scripts\capture_screenshots.py
uv run --with python-pptx --with pillow python ..\scripts\build_deck_vi.py
pwsh -File ..\scripts\render_deck.ps1 -Pptx <deck.pptx> -Pdf <deck.pdf> -Png <folder for slide images>
uv run --with python-docx --with pillow python ..\scripts\build_handover.py <folder for slide images>
uv run --with python-docx --with pillow python ..\scripts\build_script.py
uv run --with python-docx --with pillow python ..\scripts\build_report.py
pwsh -File ..\scripts\export_pdf.ps1 -Path <document.docx>    # for each DOCX
```
