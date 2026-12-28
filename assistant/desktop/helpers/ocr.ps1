# Read the text in a PNG using Windows' built-in OCR engine.
# Offline, free, and about 100x faster than asking a vision model.
# Emits JSON: {"ok":true,"lines":[{"text":..,"x":..,"y":..,"w":..,"h":..}]}
param([Parameter(Mandatory=$true)][string]$Path,
      # When given, the JSON is written here as UTF-8 instead of to stdout.
      # Reading it from a file keeps a long result out of the console stream,
      # which has been seen to hand back a cut-short line.
      [string]$OutFile = "")
$ErrorActionPreference = "Stop"
try {
    # [System.WindowsRuntimeSystemExtensions] lives in this assembly and is NOT
    # loaded by default in Windows PowerShell 5.1; without it every WinRT await
    # below fails with "Unable to find type".
    Add-Type -AssemblyName System.Runtime.WindowsRuntime -ErrorAction SilentlyContinue
    $null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
    $null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
    $null = [Windows.Storage.StorageFile, Windows.Foundation, ContentType=WindowsRuntime]

    # WinRT returns IAsyncOperation; this unwraps it synchronously.
    function Await($op, $type) {
        $task = [System.WindowsRuntimeSystemExtensions].GetMethods() |
            Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
                           $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } |
            Select-Object -First 1
        $m = $task.MakeGenericMethod($type)
        $t = $m.Invoke($null, @($op))
        $t.Wait(20000) | Out-Null
        $t.Result
    }

    $file   = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec    = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp    = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])

    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    if (-not $engine) { throw "no OCR engine installed for your languages" }
    $res = Await ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])

    $lines = @()
    foreach ($ln in $res.Lines) {
        $words = $ln.Words
        if ($words.Count -eq 0) { continue }
        $x1 = ($words | ForEach-Object { $_.BoundingRect.X } | Measure-Object -Minimum).Minimum
        $y1 = ($words | ForEach-Object { $_.BoundingRect.Y } | Measure-Object -Minimum).Minimum
        $x2 = ($words | ForEach-Object { $_.BoundingRect.X + $_.BoundingRect.Width }  | Measure-Object -Maximum).Maximum
        $y2 = ($words | ForEach-Object { $_.BoundingRect.Y + $_.BoundingRect.Height } | Measure-Object -Maximum).Maximum
        $lines += [pscustomobject]@{
            text = $ln.Text
            x = [int]$x1; y = [int]$y1
            w = [int]($x2 - $x1); h = [int]($y2 - $y1)
        }
    }
    $json = @{ ok = $true; lines = $lines } | ConvertTo-Json -Depth 4 -Compress
    if ($OutFile) {
        [System.IO.File]::WriteAllText($OutFile, $json, (New-Object System.Text.UTF8Encoding $false))
    } else {
        $json
    }
} catch {
    $json = @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json -Compress
    if ($OutFile) {
        [System.IO.File]::WriteAllText($OutFile, $json, (New-Object System.Text.UTF8Encoding $false))
    } else {
        $json
    }
}
