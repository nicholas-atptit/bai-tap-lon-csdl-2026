<#
.SYNOPSIS
  Starts MarketLab with one command: checks dependencies and SQL Server, applies database scripts safely,
  loads reference data if the database is new, builds the interface if needed, starts the web server and the
  synchronization worker, verifies health and opens the browser. Press Ctrl+C to stop both processes.

.EXAMPLE
  pwsh -ExecutionPolicy Bypass -File .\Start-MarketLab.ps1
#>
[CmdletBinding()]
param(
    [int]$Port = 8010,
    [string]$Database = 'MarketLab',
    [string]$Server = 'localhost',
    [switch]$NoBrowser,
    [switch]$NoWorker
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$logs = Join-Path $root 'logs'
$url = "http://127.0.0.1:$Port"

function Step($text) { Write-Host "==> $text" -ForegroundColor Cyan }
function Stop-Tree($process) {
    # Only the two processes started below (and their children) are stopped.
    if ($process -and -not $process.HasExited) { & taskkill.exe /PID $process.Id /T /F *> $null }
}
function Get-Health {
    try { return Invoke-RestMethod "$url/api/health" -TimeoutSec 3 } catch { return $null }
}
function Invoke-Cli {
    & $script:python -m marketlab @args
    if ($LASTEXITCODE -ne 0) { throw "marketlab $($args -join ' ') failed (exit $LASTEXITCODE). See the message above." }
}

Step 'Checking dependencies'
foreach ($tool in 'uv', 'npm') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "'$tool' was not found. Install uv (https://docs.astral.sh/uv/) and Node.js 20 or newer."
    }
}
if (-not (Get-OdbcDriver -Name 'ODBC Driver 18 for SQL Server' -ErrorAction SilentlyContinue)) {
    throw 'ODBC Driver 18 for SQL Server is not installed.'
}

$running = Get-Health
if ($running) {
    if ($running.database -ne $Database) { throw "Port $Port already serves database '$($running.database)'. Stop it or choose -Port." }
    Write-Host "MarketLab is already running at $url"
    if (-not $NoBrowser) { Start-Process $url }
    return
}
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
    throw "Port $Port is used by another program. Choose another one with -Port."
}

Step 'Preparing the Python environment'
Push-Location $backend
try {
    & uv sync --frozen --quiet
    if ($LASTEXITCODE -ne 0) { throw 'uv sync failed.' }
    $python = Join-Path $backend '.venv\Scripts\python.exe'
    $env:MARKETLAB_SQL_SERVER = $Server
    $env:MARKETLAB_DB = $Database
    $env:PYTHONUTF8 = '1'

    Step "Checking SQL Server '$Server'"
    $state = Invoke-Cli check | ConvertFrom-Json
    Write-Host "    SQL Server $($state.version); database $Database $(if ($state.exists) { 'exists' } else { 'will be created' })"

    Step 'Applying database scripts'
    Invoke-Cli deploy
    if ($state.instruments -eq 0) {
        Step 'Loading instruments, industries and index lists from the providers'
        try { Invoke-Cli load-reference }
        catch { Write-Warning 'Reference data could not be downloaded. The application will start empty; run this script again when online.' }
    }

    Step 'Checking the web interface build'
    $built = Join-Path $frontend 'dist\index.html'
    $sources = Get-ChildItem (Join-Path $frontend 'src'), (Join-Path $frontend 'public'), (Join-Path $frontend 'index.html') -Recurse -File
    if (-not (Test-Path $built) -or ($sources | Where-Object LastWriteTime -gt (Get-Item $built).LastWriteTime)) {
        Push-Location $frontend
        try {
            if (-not (Test-Path 'node_modules')) { & npm.cmd ci --no-audit --no-fund; if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' } }
            & npm.cmd run build
            if ($LASTEXITCODE -ne 0) { throw 'The interface build failed.' }
        }
        finally { Pop-Location }
    }

    New-Item -ItemType Directory -Force $logs | Out-Null
    $web = $null
    $worker = $null
    try {
        Step "Starting the application on $url"
        $web = Start-Process $python -ArgumentList '-m', 'marketlab', 'serve', '--port', $Port -WorkingDirectory $backend `
            -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs "web-$Port.out.log") -RedirectStandardError (Join-Path $logs "web-$Port.log")
        $health = $null
        foreach ($attempt in 1..60) {
            Start-Sleep -Milliseconds 500
            if ($web.HasExited) { break }
            $health = Get-Health
            if ($health) { break }
        }
        if (-not $health) { throw "The application did not become healthy. See $logs\web-$Port.log" }
        Write-Host "    Healthy: database $($health.database), latest session $($health.freshness.LastSession)"

        if (-not $NoWorker) {
            Step 'Starting automatic synchronization'
            $worker = Start-Process $python -ArgumentList '-m', 'marketlab', 'worker' -WorkingDirectory $backend `
                -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs "worker-$Port.out.log") -RedirectStandardError (Join-Path $logs "worker-$Port.log")
        }
        if (-not $NoBrowser) { Start-Process $url }
        Write-Host "`nMarketLab is running at $url   (Ctrl+C to stop)" -ForegroundColor Green
        while (-not $web.HasExited) {
            Start-Sleep -Seconds 2
            if ($worker -and $worker.HasExited) {
                Write-Warning "The synchronization worker stopped. See $logs\worker-$Port.log"
                $worker = $null
            }
        }
        Write-Warning "The web server stopped. See $logs\web-$Port.log"
    }
    finally {
        Stop-Tree $worker
        Stop-Tree $web
    }
}
finally { Pop-Location }
