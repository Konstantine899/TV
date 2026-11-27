param([string]$Root = "C:\tv-fleet")

$ErrorActionPreference = "Stop"
$archive = "$Root\tools\ffmpeg-release-essentials.zip"
$expectedArchive = "B9BBBB3ACECE000CBEEC994F856649354E52C773807841E78908374B24D658FD"
$expectedFfmpeg = "ED8F66CB877087A96F5BBB40A2944F0E764F2AD8870D5CB647360D912E62BC07"
$expectedFfprobe = "DF0199F606FAA88E9AD192732A7C3987ACFB647663534C297772E17730611A08"

$actualArchive = (Get-FileHash -Algorithm SHA256 -LiteralPath $archive).Hash
if ($actualArchive -ne $expectedArchive) { throw "FFmpeg archive SHA256 mismatch: $actualArchive" }

$tmp = Join-Path $env:TEMP ("tv-fleet-ffmpeg-" + [guid]::NewGuid().ToString("N"))
Expand-Archive -LiteralPath $archive -DestinationPath $tmp -Force
$source = Get-ChildItem -Path $tmp -Recurse -File | Where-Object { $_.Name -in @("ffmpeg.exe", "ffprobe.exe") }
if ($source.Count -ne 2) { throw "Expected ffmpeg.exe and ffprobe.exe in archive" }

$dest = "$Root\bin\ffmpeg"
New-Item -ItemType Directory -Path $dest -Force | Out-Null
foreach ($file in $source) {
  $target = Join-Path $dest $file.Name
  Copy-Item -LiteralPath $file.FullName -Destination $target -Force
  $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $target).Hash
  $expected = if ($file.Name -eq "ffmpeg.exe") { $expectedFfmpeg } else { $expectedFfprobe }
  if ($hash -ne $expected) { throw "$($file.Name) SHA256 mismatch: $hash" }
  Write-Host "OK $target $hash"
}

Remove-Item -LiteralPath $tmp -Recurse -Force
Write-Host "FFMPEG_INSTALLED locally; PATH not changed; bin\ffmpeg remains ignored by Git"
