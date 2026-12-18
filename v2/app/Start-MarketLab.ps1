$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
$dist = Join-Path $PSScriptRoot 'frontend\dist'
if (!(Test-Path $python) -or !(Test-Path (Join-Path $dist 'index.html'))) { throw 'Prepare Python and build React first. See app/README.md.' }
$previous = $env:MARKETLAB_STATIC_DIR, $env:MARKETLAB_DB, $env:MARKETLAB_SQL_SERVER
try {
    $env:MARKETLAB_STATIC_DIR = $dist
    $env:MARKETLAB_DB = 'MarketLabV2_Demo'
    $env:MARKETLAB_SQL_SERVER = 'localhost'
    & sqlcmd -S localhost -E -C -b -l 5 -d MarketLabV2_Demo -Q "SET NOCOUNT ON; IF NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0 AND name='MarketLabDeployState' AND CONVERT(nvarchar(20),value)='COMPLETE') THROW 52900,'Deploy core first',1; EXECUTE AS USER='ml_app_reader'; SELECT * FROM api.vw_Overview; REVERT; EXECUTE AS USER='ml_app_operator'; SELECT TOP(0) * FROM api.vw_ImportBatch; REVERT;"
    if ($LASTEXITCODE) { throw 'SQL preflight failed' }
    Write-Host 'http://127.0.0.1:8000/  -  Ctrl+C to stop both UI and API'
    & $python -m uvicorn marketlab_api.main:create_app --app-dir "$PSScriptRoot\backend" --factory --host 127.0.0.1 --port 8000 --no-access-log
    if ($LASTEXITCODE) { throw 'Uvicorn exited' }
} finally {
    $env:MARKETLAB_STATIC_DIR, $env:MARKETLAB_DB, $env:MARKETLAB_SQL_SERVER = $previous
}
