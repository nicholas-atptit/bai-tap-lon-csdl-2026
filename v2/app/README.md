# MarketLab — run the workstation locally

One-time preparation from the repository root: SQL Server (Windows integrated authentication), ODBC
Driver 18, `sqlcmd`, `uv`, Python 3.14 x64, Node and npm; Microsoft Edge or Chrome for the browser
tests. Offline preparation needs the package cache.

~~~powershell
# 1. Database: core, API layer, workstation layer (in this order; every script is re-runnable)
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\sql\all_in_one.sql
if ($LASTEXITCODE) { throw 'core' }
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\app\sql\10_api_layer.sql
if ($LASTEXITCODE) { throw 'api' }
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\app\sql\20_workstation_schema.sql
if ($LASTEXITCODE) { throw 'workstation schema' }
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\app\sql\21_workstation_api.sql
if ($LASTEXITCODE) { throw 'workstation api' }
sqlcmd -S localhost -E -C -I -b -f 65001 -i v2\app\sql\22_workstation_seed.sql
if ($LASTEXITCODE) { throw 'workstation seed' }

# 2. Backend environment and frontend bundle
uv venv --python 3.14 v2/app/backend/.venv
uv pip sync --require-hashes --python v2/app/backend/.venv/Scripts/python.exe v2/app/backend/requirements.lock
uv pip install --python v2/app/backend/.venv/Scripts/python.exe openpyxl
npm.cmd --prefix v2/app/frontend ci --no-audit --no-fund
npm.cmd --prefix v2/app/frontend run build

# 3. Start everything: preflight, synchronization worker, API, then open the browser
.\v2\app\Start-MarketLab.ps1
~~~

`Start-MarketLab.ps1` checks the three installed layers, starts the background synchronization worker
and the API (which also serves the built React bundle), waits for `/v1/health` and opens
http://127.0.0.1:8000/ in the default browser. Ctrl+C, or closing the window, stops the API and the
worker; SQL Server keeps running. No Internet access is required to start, and `VITE_API_BASE_URL`
must stay empty when building.

If Windows policy blocks the `.ps1` file, run the two processes directly after checking the database
in SSMS:

~~~powershell
$env:MARKETLAB_STATIC_DIR = (Resolve-Path v2/app/frontend/dist).Path
$env:MARKETLAB_DB = 'MarketLabV2_Demo'
$env:MARKETLAB_SQL_SERVER = 'localhost'
Push-Location v2/app/backend
.\.venv\Scripts\python.exe -m marketlab_api.worker
Start-Process powershell -ArgumentList '-NoExit', '-Command', 'cd v2/app/backend; .\.venv\Scripts\python.exe -m uvicorn marketlab_api.main:create_app --factory --host 127.0.0.1 --port 8000'
~~~

## Synchronization

The worker polls `app.vw_SyncStatus` every 30 seconds and synchronizes a dataset when its interval has
elapsed (`app.SyncSettings.IntervalMinutes`, 5–1440). Settings are changed on the Synchronization
screen, which also offers **Synchronize now** (fetch sessions newer than the last stored session) and
**Re-run backfill** (re-request the whole window; identical rows are skipped by the import procedure).
A run can also be triggered by `POST /v1/workstation/sync/now` with `{"mode":"MANUAL"}` or `"BACKFILL"`.
Provider: VNDIRECT public API v4 — no API key, no credentials. Observations are stored with
`RightsStatus = PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED`; model runs are blocked on such datasets.

## Accounts and rights

Separate the deploy account from the runtime account. The Windows account that runs the service needs
`CONNECT` on `MarketLabV2_Demo` and `IMPERSONATE` on the two `WITHOUT LOGIN` users `ml_app_reader`
(member of `ml_research_analyst`) and `ml_app_operator` (member of `ml_data_operator`). Grant those two
permissions on the users individually rather than `db_owner`. The third role, `ml_examiner_readonly`,
is for SSMS. A session rolls back any open transaction and `REVERT`s before closing; connection pooling
is disabled before the first connection.

HTTP has no authentication: any local process that can reach the API can request an import. Bind the
API to loopback only, never expose the port, and use the simulator data for any shared demonstration.
Uploads are limited to 5 MiB and 50,000 rows after multipart parsing; the whole request is not capped
before it is received. See [UI → SQL map](../docs/UI_TO_SQL_MAP.md),
[requirement traceability](../docs/REQUIREMENT_TRACEABILITY.md) and the
[demo guide](../docs/DEMO_GUIDE.md).

## Tests and evidence

```powershell
uv run --no-project --with pyodbc python v2\tests\run_suite.py                 # all suites (includes t_workstation)
uv run --no-project --with pyodbc python v2\tests\run_suite.py --only t_workstation
```

Tests create and drop scratch databases named `MarketLabV2_t_<timestamp>_<tag>`; nothing else is
touched. Run `python v2/scripts/clone_repro.py` from a clean tree; the record is written to
`v2/evidence/runs/clone_repro.json` (the test account needs permission to create temporary databases).
Run `python v2/scripts/build_release_manifest.py --verify` to compare SHA-256 values.
