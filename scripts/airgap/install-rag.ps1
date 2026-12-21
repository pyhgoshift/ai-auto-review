# install-rag.ps1  -  run on the AIR-GAPPED PC (double-click INSTALL-RAG.bat next to it)
# Installs the document-search parts from 6-rag: Ollama, the bge-m3 embedding model, AnythingLLM.
#   1. checks every file against SHA256SUMS-rag.txt
#   2. opens the Ollama installer (click through)
#   3. copies bge-m3 into Ollama's model folder (no internet needed)
#   4. opens the AnythingLLM installer (click through)
#   5. checks that Ollama lists bge-m3
# AnythingLLM's settings (Strata + bge-m3) are set by hand afterwards: see the install guide.

$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
function Step($n, $t) { Write-Host ''; Write-Host "[$n/5] $t" -ForegroundColor Cyan }

Step 1 'Checking files'
$sums = Join-Path $src 'SHA256SUMS-rag.txt'
if (-not (Test-Path -LiteralPath $sums)) { throw "Missing $sums" }
$bad = 0
foreach ($line in Get-Content -LiteralPath $sums) {
    if (-not $line.Trim()) { continue }
    $h, $f = $line -split '  ', 2
    $p = Join-Path $src $f
    if (-not (Test-Path -LiteralPath $p) -or (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() -ne $h) { Write-Host "  FAIL $f" -ForegroundColor Red; $bad++ }
}
if ($bad -gt 0) { throw "$bad file(s) damaged or missing. Copy 6-rag again from the internet PC." }
Get-ChildItem -LiteralPath $src -Recurse -File | ForEach-Object { Unblock-File -LiteralPath $_.FullName -ErrorAction SilentlyContinue }
Write-Host '  all files OK' -ForegroundColor Green

Step 2 'Ollama'
$ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if (Test-Path -LiteralPath $ollama) { Write-Host '  already installed' -ForegroundColor Green }
else {
    Write-Host '  The Ollama installer opens: press Install and wait until it closes.' -ForegroundColor Yellow
    Start-Process -FilePath (Join-Path $src 'OllamaSetup.exe') -Wait
}

Step 3 'bge-m3 model'
$store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User')
if (-not $store) { $store = Join-Path $env:USERPROFILE '.ollama\models' }
New-Item -ItemType Directory -Path $store -Force | Out-Null
& robocopy.exe (Join-Path $src 'ollama-models') $store /E /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "copying bge-m3 failed (robocopy $LASTEXITCODE)" }
Write-Host "  copied to $store" -ForegroundColor Green

Step 4 'AnythingLLM'
$any = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'Programs') -Filter 'AnythingLLM*.exe' -Recurse -Depth 2 -ErrorAction SilentlyContinue | Select-Object -First 1
if ($any) { Write-Host '  already installed' -ForegroundColor Green }
else {
    Write-Host '  The AnythingLLM installer opens: choose "Only for me" if asked, then Install.' -ForegroundColor Yellow
    Start-Process -FilePath (Join-Path $src 'AnythingLLMDesktop.exe') -Wait
}

Step 5 'Check'
if (-not (Test-Path -LiteralPath $ollama)) { $c = Get-Command ollama.exe -ErrorAction SilentlyContinue; if ($c) { $ollama = $c.Source } }
if (Test-Path -LiteralPath $ollama) {
    if (-not (Get-Process -Name 'ollama*' -ErrorAction SilentlyContinue)) {
        $app = Join-Path (Split-Path $ollama) 'ollama app.exe'
        if (Test-Path -LiteralPath $app) { Start-Process -FilePath $app } else { Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden }
        Start-Sleep -Seconds 8
    }
    $ErrorActionPreference = 'Continue'   # PS 5.1: stderr from a redirected program would otherwise stop the script
    $list = (& $ollama list 2>&1 | ForEach-Object { "$_" }) -join "`n"
    $ErrorActionPreference = 'Stop'
    if ($list -match 'bge-m3') { Write-Host '  OK: Ollama lists bge-m3' -ForegroundColor Green }
    else { Write-Host "  WARN: bge-m3 not listed. Restart Ollama (tray icon > Quit, start again) and run this again.`n$list" -ForegroundColor Yellow }
} else { Write-Host '  WARN: Ollama not found. Run OllamaSetup.exe by hand, then this again.' -ForegroundColor Yellow }

Write-Host ''
Write-Host 'DONE. Next: set AnythingLLM to Strata + bge-m3 (see the install guide).' -ForegroundColor Green
