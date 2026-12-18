# No elevation, login changes, remote publishing or policy changes.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$root = Join-Path (Split-Path -Parent $repo) 'MarketLab-Verification'
$run = Join-Path $root ((Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,6))
New-Item -ItemType Directory -Path $run | Out-Null
Set-Content -LiteralPath (Join-Path $root 'LATEST.txt') -Value $run -Encoding UTF8
Write-Host "Private evidence: $run"
Push-Location $repo
try {
    $env:PYTHONUTF8 = '1'
    $env:MARKETLAB_SQL_SERVER = 'localhost'
    $env:MARKETLAB_ODBC_DRIVER = 'ODBC Driver 18 for SQL Server'
    $env:MARKETLAB_STATIC_DIR = $null
    $env:VITE_API_BASE_URL = $null
    $env:UV_PYTHON = '3.14'
    $env:PYTHONPATH = $null
    $env:PYTHONOPTIMIZE = $null
    $env:MARKETLAB_SCRATCH_JOURNAL = Join-Path $run 'scratch.jsonl'
    foreach ($tool in 'python','git','sqlcmd','uv','npm.cmd','pandoc') {
        Get-Command $tool -ErrorAction Stop | Select-Object Name,Version | Out-File (Join-Path $run 'tools.txt') -Append
    }
    & python -X utf8 v2/scripts/verify_interactive.py $run
    if ($LASTEXITCODE -ne 0) { throw 'Verification incomplete. Read summary.json and logs.' }
} catch {
    $_ | Out-File (Join-Path $run 'launcher-error.txt')
    Write-Host "Incomplete. Evidence: $run"
    exit 1
} finally {
    Pop-Location
}
