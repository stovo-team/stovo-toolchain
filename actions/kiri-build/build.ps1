$ErrorActionPreference = 'Stop'
if (-not $env:STOVO_KIRI_CLI -or -not $env:DOCKER_CONFIG) { throw 'Kiri and temporary registry credentials must be configured before this action.' }
$entries = @($env:WSLENV -split ':' | Where-Object { $_ -and ($_ -split '/')[0] -ine 'DOCKER_CONFIG' })
$env:WSLENV = (@($entries) + 'DOCKER_CONFIG/p') -join ':'
$forge = if ($env:STOVO_FORGE_MODE -eq 'kfg') { $env:STOVO_KFG_CLI } else { $env:STOVO_KIRI_CLI }
if (-not $forge) { throw 'The selected Forge executable is missing.' }
$arguments = @(if ($env:STOVO_FORGE_MODE -eq 'kfg') { 'build' } else { 'forge'; 'build' })
$arguments += @('--standalone', '--platform', $env:BUILD_PLATFORMS, '--file', $env:BUILD_DOCKERFILE)
foreach ($label in ($env:BUILD_LABELS -split "`n")) { if ($label.Trim()) { $arguments += @('--label', $label.Trim()) } }
foreach ($tag in ($env:BUILD_TAGS -split "`n")) { if ($tag.Trim()) { $arguments += @('--tag', $tag.Trim()) } }
$arguments += @('--push', $env:BUILD_CONTEXT)
$logFile = Join-Path $env:RUNNER_TEMP "kiri-forge-build-$env:GITHUB_RUN_ID-$env:GITHUB_RUN_ATTEMPT.log"
try {
  for ($attempt = 1; $attempt -le 3; $attempt++) {
    $previousPreference = $ErrorActionPreference
    try {
      $ErrorActionPreference = 'Continue'
      & $forge @arguments 2>&1 | Tee-Object -FilePath $logFile
      $exitCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previousPreference }
    if ($exitCode -eq 0) { exit 0 }
    $log = Get-Content -LiteralPath $logFile -Raw -ErrorAction SilentlyContinue
    if ($attempt -eq 3 -or $log -notmatch 'lookup ghcr\.io.*(no such host|temporary failure)|dial tcp.*lookup ghcr\.io') { throw "Kiri Forge failed with exit code $exitCode." }
    $delay = 15 * [math]::Pow(2, $attempt - 1)
    Write-Host "GHCR DNS lookup failed; retrying in ${delay}s."
    Start-Sleep -Seconds $delay
  }
} finally { Remove-Item -LiteralPath $logFile -Force -ErrorAction SilentlyContinue }
