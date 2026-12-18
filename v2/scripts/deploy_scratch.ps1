<#
 Deploy v2/sql/all_in_one.sql into a UNIQUELY NAMED scratch database (never MarketLabV2_Demo, never a database you did not create here).
 Usage:  pwsh v2/scripts/deploy_scratch.ps1 -Name MarketLabV2_scratch1 [-Server localhost] [-Drop]
 -Drop  first drops that scratch database, but ONLY if its name starts with MarketLabV2_ and it carries MarketLabSchema=2.0.
#>
param([Parameter(Mandatory)][string]$Name,[string]$Server='localhost',[switch]$Drop,[string]$Sql)
$ErrorActionPreference='Stop'
if($Name -notmatch '^MarketLabV2_[A-Za-z0-9_]{1,60}$'){ throw "Unsafe/forbidden database name: $Name" }
if($Name -eq 'MarketLabV2_Demo'){ throw 'Refusing to use the demo database name for scratch work.' }
$root=Resolve-Path (Join-Path $PSScriptRoot '..\..')
if(-not $Sql){ $Sql=Join-Path $root 'v2\sql\all_in_one.sql' }
if($Drop){
  $q="SET NOCOUNT ON; IF DB_ID(N'$Name') IS NOT NULL AND EXISTS(SELECT 1 FROM [$Name].sys.extended_properties WHERE class=0 AND name=N'MarketLabSchema' AND CONVERT(nvarchar(20),value)=N'2.0') BEGIN ALTER DATABASE [$Name] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [$Name]; PRINT 'dropped'; END"
  sqlcmd -S $Server -E -C -b -Q $q
}
$tmp=Join-Path ([IO.Path]::GetTempPath()) ("aio_$Name.sql")
$text=[IO.File]::ReadAllText($Sql).Replace('MarketLabV2_Demo',$Name)
[IO.File]::WriteAllText($tmp,$text,(New-Object Text.UTF8Encoding($true)))
sqlcmd -S $Server -E -C -I -b -f 65001 -W -s '|' -i $tmp
$code=$LASTEXITCODE; Remove-Item $tmp -ErrorAction SilentlyContinue
exit $code
