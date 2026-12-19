#requires -Version 5.1
<#
Starts the complete MarketLab workstation:
  1. checks SQL Server and the deployed database (core + api layer + workstation layer);
  2. starts the background synchronization worker (one process, scheduled per app.SyncSettings);
  3. starts the API, which also serves the built React bundle from app/frontend/dist;
  4. waits for /v1/health and opens the default Windows browser.
Ctrl+C stops the API and the worker. SQL Server keeps running.
#>
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
$dist = Join-Path $PSScriptRoot 'frontend\dist'
$backend = Join-Path $PSScriptRoot 'backend'
$db = 'MarketLabV2_Demo'
$server = 'localhost'

if (!(Test-Path $python)) { throw 'Backend Python environment missing. See app/README.md.' }
if (!(Test-Path (Join-Path $dist 'index.html'))) { throw 'Frontend bundle missing: run npm.cmd run build in app/frontend. See app/README.md.' }

Write-Host 'Checking SQL Server and the installed layers...'
& sqlcmd -S $server -E -C -b -l 5 -d $db -Q "SET NOCOUNT ON;
IF NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0 AND name='MarketLabDeployState' AND CONVERT(nvarchar(20),value)='COMPLETE') THROW 52900,'Deploy the core first: v2/sql/all_in_one.sql',1;
IF NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0 AND name='MarketLabApiLayer') THROW 52901,'Install v2/app/sql/10_api_layer.sql',1;
IF NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class=0 AND name='MarketLabWorkstation') THROW 52902,'Install v2/app/sql/20, 21 and 22 in order',1;
EXECUTE AS USER='ml_app_reader'; SELECT TOP(1) PriceObservations FROM app.vw_Dashboard; REVERT;
EXECUTE AS USER='ml_app_operator'; SELECT TOP(0) * FROM app.ImportPreview; REVERT;"
if ($LASTEXITCODE) { throw 'SQL preflight failed. Deploy the scripts listed above, then run this script again.' }

$previous = $env:MARKETLAB_STATIC_DIR, $env:MARKETLAB_DB, $env:MARKETLAB_SQL_SERVER, $env:PYTHONPATH
try {
    $env:MARKETLAB_STATIC_DIR = $dist
    $env:MARKETLAB_DB = $db
    $env:MARKETLAB_SQL_SERVER = $server
    $env:PYTHONPATH = $backend

    $worker = Start-Process -FilePath $python -ArgumentList '-m', 'marketlab_api.worker' -WorkingDirectory $backend -PassThru -WindowStyle Hidden
    Write-Host ("Synchronization worker started (pid {0})." -f $worker.Id)

    $api = Start-Process -FilePath $python -ArgumentList '-m', 'uvicorn', 'marketlab_api.main:create_app', '--factory', '--host', '127.0.0.1', '--port', '8000', '--no-access-log' -WorkingDirectory $backend -PassThru -WindowStyle Hidden
    Write-Host ("API started (pid {0})." -f $api.Id)

    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/v1/health' -TimeoutSec 2
            if ($health.status -eq 'ok') { $ready = $true; break }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) { throw 'The API did not become healthy on http://127.0.0.1:8000/v1/health' }

    Write-Host ''
    Write-Host 'MarketLab is running at http://127.0.0.1:8000/'
    Write-Host 'Close this window or press Ctrl+C to stop the API and the worker.'
    Start-Process 'http://127.0.0.1:8000/'

    try { Wait-Process -Id $api.Id } finally {
        if ($worker -and -not $worker.HasExited) { Stop-Process -Id $worker.Id -Force -ErrorAction SilentlyContinue }
    }
} finally {
    $env:MARKETLAB_STATIC_DIR, $env:MARKETLAB_DB, $env:MARKETLAB_SQL_SERVER, $env:PYTHONPATH = $previous
}
