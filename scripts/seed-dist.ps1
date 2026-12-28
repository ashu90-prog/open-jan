# Re-seed the frozen build's runtime files.
# PyInstaller rebuilds wipe dist/assistant/, so config/, models/ and the web UI
# must be copied back in afterwards. Run this after every `pyinstaller` build.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$dist = Join-Path $root "dist\assistant"
if (-not (Test-Path $dist)) { Write-Error "no build at $dist"; exit 1 }

New-Item -ItemType Directory -Force -Path "$dist\config","$dist\models\piper" | Out-Null
Copy-Item "$root\config\config.yaml"  "$dist\config\" -Force
Copy-Item "$root\config\agents.yaml"  "$dist\config\" -Force
if (Test-Path "$root\config\presets")    { Copy-Item "$root\config\presets" "$dist\config\" -Recurse -Force }
if (Test-Path "$root\config\secrets.env"){ Copy-Item "$root\config\secrets.env" "$dist\config\" -Force }
if (Test-Path "$root\config\vocabulary.txt"){ Copy-Item "$root\config\vocabulary.txt" "$dist\config\" -Force }
Get-ChildItem "$root\models\piper\*.onnx*" -ErrorAction SilentlyContinue |
    Copy-Item -Destination "$dist\models\piper\" -Force
# The Vosk speech model is a folder, and the frozen build looks for it under
# its own root, so it has to be copied across too.
if (Test-Path "$root\models\vosk") {
    New-Item -ItemType Directory -Force -Path "$dist\models\vosk" | Out-Null
    Copy-Item "$root\models\vosk\*" "$dist\models\vosk\" -Recurse -Force
}
# Speech models are ~660 MB, so they are hard-linked: one copy on disk, two names.
foreach ($m in "vad","speech\parakeet") {
    if (Test-Path "$root\models\$m") {
        New-Item -ItemType Directory -Force -Path "$dist\models\$m" | Out-Null
        Get-ChildItem "$root\models\$m" -File | ForEach-Object {
            $to = "$dist\models\$m\$($_.Name)"
            if (-not (Test-Path $to)) {
                try { New-Item -ItemType HardLink -Path $to -Target $_.FullName -ErrorAction Stop | Out-Null }
                catch { Copy-Item $_.FullName $to }
            }
        }
    }
}
# The web UI lives inside the bundle; refresh it so UI edits show without a rebuild.
$web = "$dist\_internal\assistant\ui\web"
if (Test-Path $web) { Copy-Item "$root\assistant\ui\web\*" $web -Force }
Write-Host "dist re-seeded: config, models, web UI" -ForegroundColor Green

# The natural speaking voice (Kokoro, Apache 2.0).
if (Test-Path "$root\models\kokoro") {
    New-Item -ItemType Directory -Force -Path "$dist\models\kokoro" | Out-Null
    Copy-Item "$root\models\kokoro\*" "$dist\models\kokoro\" -Force
}
# The livelier narrators of the reels, hard-linked: one copy on disk, two names.
foreach ($m in 'kokoro-v1','kokoro-v1\voices') {
    if (Test-Path "$root\models\$m") {
        New-Item -ItemType Directory -Force -Path "$dist\models\$m" | Out-Null
        Get-ChildItem "$root\models\$m" -File | ForEach-Object {
            $to = "$dist\models\$m\$($_.Name)"
            if (-not (Test-Path $to)) { New-Item -ItemType HardLink -Path $to -Target $_.FullName | Out-Null }
        }
    }
}
