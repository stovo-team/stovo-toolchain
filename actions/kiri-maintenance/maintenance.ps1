$ErrorActionPreference = 'Stop'

$cacheLimitGb = 0.0
if (-not [double]::TryParse($env:FORGE_CACHE_LIMIT_GB, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$cacheLimitGb) -or $cacheLimitGb -le 0) {
  throw 'Forge cache limit must be a positive number of decimal GB.'
}
if ($env:DOCKER_STALE_AFTER -notmatch '^[1-9]\d*[smhdw]$') {
  throw 'Docker stale age must use a positive duration such as 24h.'
}

$docker = Get-Command docker.exe -ErrorAction SilentlyContinue
if ($docker) {
  & $docker.Source info | Out-Host
  if ($LASTEXITCODE -ne 0) { throw 'Docker is unavailable; no Docker cleanup was attempted.' }

  & $docker.Source system df
  if ($LASTEXITCODE -ne 0) { throw 'Could not read Docker disk usage.' }
  & $docker.Source builder prune --all --force --filter "until=$env:DOCKER_STALE_AFTER"
  if ($LASTEXITCODE -ne 0) { throw 'Docker builder cache cleanup failed.' }
  & $docker.Source container prune --force --filter "until=$env:DOCKER_STALE_AFTER"
  if ($LASTEXITCODE -ne 0) { throw 'Stopped Docker container cleanup failed.' }
  & $docker.Source image prune --all --force
  if ($LASTEXITCODE -ne 0) { throw 'Unused Docker image cleanup failed.' }

  & $docker.Source system df
  if ($LASTEXITCODE -ne 0) { throw 'Could not report Docker disk usage after cleanup.' }
} else {
  Write-Host 'Docker CLI is unavailable; skipping Docker cleanup.'
}

$kiriPath = $env:STOVO_KIRI_CLI
$kfgPath = $env:STOVO_KFG_CLI
if (-not $kiriPath -or -not (Test-Path -LiteralPath $kiriPath)) {
  $kiriPath = (Get-Command kiri.exe -ErrorAction SilentlyContinue).Source
}
if (-not $kfgPath -or -not (Test-Path -LiteralPath $kfgPath)) {
  $kfgPath = (Get-Command kfg.exe -ErrorAction SilentlyContinue).Source
}
$runnerTemp = $env:RUNNER_TEMP
while ($runnerTemp -and $runnerTemp -notmatch '^[A-Za-z]:\\Users\\[^\\]+$') {
  $parent = Split-Path -Parent $runnerTemp
  if (-not $parent -or $parent -eq $runnerTemp) { $runnerTemp = $null; break }
  $runnerTemp = $parent
}
$searchRoots = @($env:LOCALAPPDATA, [Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData))
if ($runnerTemp) { $searchRoots += (Join-Path $runnerTemp 'AppData\Local') }
foreach ($root in ($searchRoots | Where-Object { $_ } | Select-Object -Unique)) {
  $bin = Join-Path $root 'Kiri\bin'
  if (-not $kiriPath -and (Test-Path (Join-Path $bin 'kiri.exe'))) { $kiriPath = Join-Path $bin 'kiri.exe' }
  if (-not $kfgPath -and (Test-Path (Join-Path $bin 'kfg.exe'))) { $kfgPath = Join-Path $bin 'kfg.exe' }
}
$kiri = $kiriPath
$kfg = $kfgPath
if (-not $kiri) {
  Write-Host 'Kiri CLI is unavailable; skipping Kiri Forge and virtual disk cleanup.'
  exit 0
}

$forge = if ($kfg) { $kfg.Source } else { $kiri.Source }
$duArguments = if ($kfg) { @('du') } else { @('forge', 'du') }
$duOutput = (& $forge @duArguments 2>&1 | Out-String)
if ($LASTEXITCODE -ne 0) { throw 'Could not inspect Kiri Forge disk usage.' }
Write-Host $duOutput

# Parse only a line mentioning cache; unknown CLI output must never trigger a full purge.
$cacheMatch = [regex]::Match($duOutput, '(?im)^.*cache.*?([0-9]+(?:\.[0-9]+)?)\s*(B|KB|MB|GB|TB|KiB|MiB|GiB|TiB)\b.*$')
if (-not $cacheMatch.Success) {
  Write-Warning 'Kiri Forge cache size could not be parsed; keeping its cache.'
} else {
  $size = [double]::Parse($cacheMatch.Groups[1].Value, [Globalization.CultureInfo]::InvariantCulture)
  $unit = $cacheMatch.Groups[2].Value.ToUpperInvariant()
  $bytesPerUnit = @{ B = 1; KB = 1e3; MB = 1e6; GB = 1e9; TB = 1e12; KIB = 1KB; MIB = 1MB; GIB = 1GB; TIB = 1TB }
  $cacheBytes = $size * $bytesPerUnit[$unit]
  $cacheGb = $cacheBytes / 1e9
  Write-Host ("Kiri Forge build cache: {0:N2} GB" -f $cacheGb)
  if ($cacheGb -gt $cacheLimitGb) {
    Write-Host "Kiri Forge build cache exceeds $cacheLimitGb GB; clearing the full cache."
    if ($kfg) { & $kfg prune -a }
    else { & $kiri forge prune -a }
  } else {
    if ($kfg) { & $kfg prune }
    else { & $kiri forge prune }
  }
  if ($LASTEXITCODE -ne 0) { throw 'Kiri Forge prune failed.' }
}

& $kiri storage reclaim
if ($LASTEXITCODE -ne 0) { throw 'Kiri virtual disk reclaim failed.' }
