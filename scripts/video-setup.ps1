# Voices, hearing and skills for the video engine: about 900 MB to download, 1.2 GB on the disk.
#   powershell -ExecutionPolicy Bypass -File scripts\video-setup.ps1 [-Force]
# Skills that are there already are left alone, unless you add -Force.
param([switch]$Force)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$root = Split-Path $PSScriptRoot -Parent
$models = Join-Path $root "models"

function Get-Model($url, $to) {
    if (Test-Path $to) { return }
    New-Item -ItemType Directory -Force -Path (Split-Path $to) | Out-Null
    Write-Host "Fetching $(Split-Path $to -Leaf)..." -ForegroundColor Cyan
    & curl.exe -L --fail --retry 3 -o "$to.part" $url
    if ($LASTEXITCODE -ne 0) { throw "could not fetch $url" }
    Move-Item "$to.part" $to
}
function Get-Pack($url, $dir, $has) {
    if (Test-Path (Join-Path $dir $has)) { return }
    $tmp = Join-Path $models "pack.tar.bz2"
    Get-Model $url $tmp
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    & "$env:SystemRoot\System32\tar.exe" -xjf $tmp -C $dir --strip-components=1
    if ($LASTEXITCODE -ne 0) { throw "could not unpack $url" }
    Remove-Item $tmp
}
# the narrator (Kokoro 1.0, Apache-2.0)
$k = "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main"
Get-Model "$k/onnx/model.onnx"  "$models\kokoro-v1\model.onnx"
Get-Model "$k/tokenizer.json"   "$models\kokoro-v1\tokenizer.json"
foreach ($v in "am_fenrir", "af_sarah", "am_eric", "am_puck", "af_heart") { Get-Model "$k/voices/$v.bin" "$models\kokoro-v1\voices\$v.bin" }
$s = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
Get-Pack "$s/tts-models/kokoro-int8-en-v0_19.tar.bz2" "$models\kokoro" "voices.bin"
# the ear: hears you, the narrator and songs (Parakeet, CC-BY-4.0)
Get-Pack "$s/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2" "$models\speech\parakeet" "encoder.int8.onnx"
Get-Model "$s/asr-models/silero_vad.onnx" "$models\vad\silero_vad.onnx"
# Jan's speaking voice (Piper)
$p = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium"
Get-Model "$p/en_US-amy-medium.onnx"      "$models\piper\en_US-amy-medium.onnx"
Get-Model "$p/en_US-amy-medium.onnx.json" "$models\piper\en_US-amy-medium.onnx.json"

foreach ($to in (Join-Path $HOME ".claude\skills"), (Join-Path $HOME ".gemini\config\skills")) {   # Claude Code and Antigravity
    New-Item -ItemType Directory -Force -Path $to | Out-Null
    foreach ($d in Get-ChildItem (Join-Path $root "video-skills") -Directory) {
        $there = Join-Path $to $d.Name
        if (Test-Path $there) { if (-not $Force) { continue }; Remove-Item $there -Recurse -Force }
        Copy-Item $d.FullName $there -Recurse
    }
    Write-Host "Skills are in $to" -ForegroundColor Green
}
foreach ($c in "ffmpeg", "node") { if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { Write-Host "Still missing: $c (see docs\VIDEO.md)" -ForegroundColor Yellow } }
Write-Host "Done." -ForegroundColor Green
