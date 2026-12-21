# download-rag-addon.ps1
# Adds the document-search parts to the USB bundle, for a customer PC that has none of them yet:
#   6-rag\OllamaSetup.exe            Ollama installer (runs the bge-m3 embedding model)
#   6-rag\AnythingLLMDesktop.exe     AnythingLLM desktop installer (documents + chat UI)
#   6-rag\ollama-models\...          bge-m3 exactly as Ollama stores it (manifest + blobs)
#   6-rag\INSTALL-RAG.bat           double-click installer for the air-gapped PC (runs install-rag.ps1)
#   6-rag\SHA256SUMS-rag.txt         hashes of everything above, for the check on the air-gapped PC
#
# Run on the INTERNET PC (vendor side). bge-m3 is taken from this PC's own Ollama, so install
# Ollama here first (the same OllamaSetup.exe works) - the script runs "ollama pull bge-m3" itself.
#   powershell -ExecutionPolicy Bypass -File download-rag-addon.ps1 -Root F:\STRATA-BUNDLE
# On the AIR-GAPPED PC, check the copy:
#   powershell -ExecutionPolicy Bypass -File D:\STRATA-BUNDLE\download-rag-addon.ps1 -Root D:\STRATA-BUNDLE -VerifyOnly
#
# The installers are the vendors' "latest" builds; their hashes are recorded at download time.
# Note the versions in the delivery record (right-click the .exe > Properties > Details).

param(
    [Parameter(Mandatory = $true)][string]$Root,
    [switch]$VerifyOnly,
    [string]$EmbedModel = 'bge-m3',
    [string]$OllamaUrl = 'https://github.com/ollama/ollama/releases/latest/download/OllamaSetup.exe',
    [string]$AnythingUrl = 'https://cdn.anythingllm.com/latest/AnythingLLMDesktop.exe',
    [string]$RepoRaw = 'https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap'
)

$ErrorActionPreference = 'Stop'
$rag = Join-Path $Root '6-rag'
$sums = Join-Path $rag 'SHA256SUMS-rag.txt'

function Get-Sha([string]$p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() }

if ($VerifyOnly) {
    if (-not (Test-Path -LiteralPath $sums)) { Write-Host "Missing $sums" -ForegroundColor Red; exit 1 }
    $bad = 0
    foreach ($line in Get-Content -LiteralPath $sums) {
        if (-not $line.Trim()) { continue }
        $h, $f = $line -split '  ', 2
        $p = Join-Path $rag $f
        $ok = (Test-Path -LiteralPath $p) -and ((Get-Sha $p) -eq $h)
        if (-not $ok) { $bad++ }
        Write-Host ("[{0}] {1}" -f $(if ($ok) { 'OK  ' } else { 'FAIL' }), $f) -ForegroundColor $(if ($ok) { 'Gray' } else { 'Red' })
    }
    if ($bad) { Write-Host "$bad file(s) missing or wrong." -ForegroundColor Red; exit 1 }
    Write-Host 'RAG ADD-ON FILES OK' -ForegroundColor Green; exit 0
}

New-Item -ItemType Directory -Force -Path $rag | Out-Null
$curl = Join-Path $env:SystemRoot 'System32\curl.exe'
foreach ($d in @(@{ Url = $OllamaUrl; Name = 'OllamaSetup.exe' }, @{ Url = $AnythingUrl; Name = 'AnythingLLMDesktop.exe' })) {
    $dst = Join-Path $rag $d.Name
    Write-Host "Downloading $($d.Name) ..."
    & $curl -L --fail --retry 5 --retry-delay 10 -o $dst $d.Url
    if ($LASTEXITCODE -ne 0) { throw "download failed: $($d.Url)" }
}

# bge-m3 from this PC's Ollama store
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollama) { throw 'Ollama is not installed on this internet PC. Run 6-rag\OllamaSetup.exe here, then run this script again.' }
$ErrorActionPreference = 'Continue'
& ollama pull $EmbedModel
$pullExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($pullExit -ne 0) { throw "ollama pull $EmbedModel failed" }

$store = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $env:USERPROFILE '.ollama\models' }
$manRel = "manifests\registry.ollama.ai\library\$EmbedModel\latest"
$man = Join-Path $store $manRel
if (-not (Test-Path -LiteralPath $man)) { throw "manifest not found: $man" }
$out = Join-Path $rag 'ollama-models'
if (Test-Path -LiteralPath $out) { Remove-Item -LiteralPath $out -Recurse -Force }
New-Item -ItemType Directory -Force -Path (Join-Path $out (Split-Path $manRel)) | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $out 'blobs') | Out-Null
Copy-Item -LiteralPath $man -Destination (Join-Path $out $manRel)
$j = Get-Content -LiteralPath $man -Raw | ConvertFrom-Json
$digests = @($j.config.digest) + @($j.layers | ForEach-Object { $_.digest })
foreach ($dg in $digests) {
    $blob = Join-Path $store ('blobs\' + ($dg -replace ':', '-'))
    Copy-Item -LiteralPath $blob -Destination (Join-Path $out 'blobs')
    if ((Get-Sha $blob) -ne ($dg -replace '^sha256:', '')) { throw "blob hash mismatch: $blob" }
}

# hash list (paths relative to 6-rag)
$lines = Get-ChildItem -LiteralPath $rag -Recurse -File | Where-Object { $_.Name -ne 'SHA256SUMS-rag.txt' } | ForEach-Object {
    '{0}  {1}' -f (Get-Sha $_.FullName), $_.FullName.Substring($rag.Length + 1)
}
$lines | Set-Content -LiteralPath $sums -Encoding ASCII
$self = Join-Path (Resolve-Path -LiteralPath $Root).Path 'download-rag-addon.ps1'
if ($PSCommandPath -and ($PSCommandPath -ne $self)) { Copy-Item -LiteralPath $PSCommandPath -Destination $self -Force }
foreach ($f in 'install-rag.ps1', 'INSTALL-RAG.bat') { Invoke-WebRequest -UseBasicParsing -Uri "$RepoRaw/$f" -OutFile (Join-Path $rag $f) }
$lines | ForEach-Object { Write-Host $_ }
Write-Host 'RAG ADD-ON READY' -ForegroundColor Green
