param(
  [Parameter(Mandatory = $true)][string]$SourceRoot,
  [string]$Root = "C:\tv-fleet"
)

$ErrorActionPreference = "Stop"
$active = @("tv-01", "tv-02", "tv-05", "tv-06", "tv-07", "tv-08", "tv-09")

foreach ($dev in $active) {
  $src = Join-Path $SourceRoot $dev
  $dst = Join-Path (Join-Path $Root "content") $dev
  if (-not (Test-Path -LiteralPath $src)) { throw "Missing source directory: $src" }
  New-Item -ItemType Directory -Path $dst -Force | Out-Null
  & robocopy $src $dst /E /NFL /NDL /NJH /NJS /NP | Out-Null
  if ($LASTEXITCODE -gt 7) { throw "robocopy failed for $dev with code $LASTEXITCODE" }

  $media = Join-Path $dst "media"
  $mp4 = @(Get-ChildItem -LiteralPath $media -Filter *.mp4 -File -ErrorAction SilentlyContinue)
  if ($mp4.Count -lt 2) { throw "Less than two mp4 files in $media" }
  foreach ($name in @("playlist.m3u", "README.md", "convert.cmd", "black-start.cmd", "black-stop.cmd", "media\black.mp4")) {
    if (-not (Test-Path -LiteralPath (Join-Path $dst $name))) { throw "Missing $dev\$name" }
  }
  Write-Host "CONTENT_OK $dev mp4=$($mp4.Count)"
}

Write-Host "CONTENT_COPIED; state.json, logs and bin\ffmpeg were not copied"
