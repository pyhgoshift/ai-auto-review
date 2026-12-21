# download-strata-bundle.ps1
# Builds ONE USB bundle for the air-gapped PC: Strata 0.2.32 desktop app + CUDA engine
# + Qwen4-35B-A3B Compact (v3) model files, laid out with the exact local names Strata expects.
#
# Run on the INTERNET PC (Windows 10/11, PowerShell 5.1 or 7):
#   powershell -ExecutionPolicy Bypass -File download-strata-bundle.ps1 -Root E:\STRATA-BUNDLE
# Re-run the same line to resume after any error (finished files are only re-checked).
#
# Run on the AIR-GAPPED PC (from the USB) to check the copy before installing:
#   powershell -ExecutionPolicy Bypass -File download-strata-bundle.ps1 -Root E:\STRATA-BUNDLE -VerifyOnly
#
# The USB stick must be exFAT or NTFS (one file is 15.3 GB; FAT32 stops at 4 GB).
# All sizes and SHA-256 values below were checked on 2026-12-15 against the GitHub release
# v0.2.32 SHA256SUMS.txt and the pins in Strata's code (terminal/strata_control/qwen4_family.py).

param(
    [string]$Root = "E:\STRATA-BUNDLE",
    [switch]$VerifyOnly,
    [switch]$NoBackupEngine
)

$ErrorActionPreference = 'Stop'
$GH = 'https://github.com/Niko1221/Strata/releases/download/v0.2.32'
$HF = 'https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/resolve/main'
$MD = '3-model\qwen4-35b-a3b'

$items = @(
    @{ Dir = '1-app';    Name = 'Strata-0.2.32-windows-x64-setup.exe';
       Url = "$GH/Strata-0.2.32-windows-x64-setup.exe"; Size = 104628401;
       Sha = '32939b4e6ebb3c161a0c6b0990d91df1ca2baf4a2109780c1bfc5967ee4ec4c2' },
    @{ Dir = '2-engine'; Name = 'strata-engine-0.1.81-windows-x86_64-cuda-cuda13.tar.gz';
       Url = "$GH/strata-engine-0.1.81-windows-x86_64-cuda-cuda13.tar.gz"; Size = 527247796;
       Sha = '9917b4fd51d591acfa1be04a80e4ca86bd31d6f40a4879c0ea57e0a895c0f8f7' },
    @{ Dir = '2-engine\backup-cuda12'; Name = 'strata-engine-0.1.81-windows-x86_64-cuda-cuda12.tar.gz'; Backup = $true;
       Url = "$GH/strata-engine-0.1.81-windows-x86_64-cuda-cuda12.tar.gz"; Size = 785444026;
       Sha = '21366b0043e3c5db3b2be4bd092bce36ed29319fbeb13a338629ce84b7d63bc3' },
    # Qwen4-35B-A3B runs on its own engine component (strata-q4-lite), installed by 5-q4-lite\install-q4-lite-engine.bat.
    @{ Dir = '5-q4-lite'; Name = 'strata-q4-lite-0.1.81-windows-x86_64-cuda-cuda13.tar.gz';
       Url = "$GH/strata-q4-lite-0.1.81-windows-x86_64-cuda-cuda13.tar.gz"; Size = 532192509;
       Sha = 'd2735355a69d77e145a6a6109ccf5323097e9350bc5b2a1cfee4fe9ca4056e0b' },
    @{ Dir = '5-q4-lite\backup-cuda12'; Name = 'strata-q4-lite-0.1.81-windows-x86_64-cuda-cuda12.tar.gz'; Backup = $true;
       Url = "$GH/strata-q4-lite-0.1.81-windows-x86_64-cuda-cuda12.tar.gz"; Size = 794059901;
       Sha = '2ee7a348d06d1cbd322b5cc9a5eb80dedfd295f35e7169c64ffd55394db75134' },
    @{ Dir = $MD; Name = 'Qwen4-35B-A3B-Compact.strata';
       Url = "$HF/Qwen4-35B-A3B-Compact-v3.strata"; Size = 15262613504;
       Sha = '8719b8a8062958b26345759020c6f72317ef1a1acd83df2387ca032cf226cbf7' },
    @{ Dir = $MD; Name = 'Qwen4-35B-A3B-PLE-Q4.gguf';
       Url = "$HF/Qwen4-35B-A3B-PLE-Q4.gguf"; Size = 11520226288;
       Sha = '2d98fe1c307fa80497dfc5e10ac47afddee0154a210f420431fe51831cda2c60' },
    @{ Dir = $MD; Name = 'Qwen4-35B-A3B-MTP.strata';
       Url = "$HF/Qwen4-35B-A3B-MTP-ptq-e45bb9529f2e.strata"; Size = 375226368;
       Sha = '33251c4b0d37c7f1daae070c85d27636310a097a7353f5595f6e9114a4632248' },
    @{ Dir = $MD; Name = 'Qwen4-35B-A3B-Vision.strata';
       Url = "$HF/Qwen4-35B-A3B-Vision.strata"; Size = 893190144;
       Sha = '950cf1924f70cc7022d77a8608e2530441c877c4668095571392ded39f2005b0' },
    @{ Dir = $MD; Name = 'Qwen4-35B-A3B-Loop.safetensors';
       Url = "$HF/Qwen4-35B-A3B-Loop.safetensors"; Size = 147355424;
       Sha = '072faae7c344eaa807fa19c0e6c2a1d87bec7503452f5403be75d05e2210b7f2' },
    @{ Dir = "$MD\tokenizer"; Name = 'tokenizer.json';
       Url = "$HF/tokenizer/tokenizer.json"; Size = 13305274;
       Sha = 'acfb8b5f1aefe5b6705cb33f4bd82e0525efcd6c26658f26a15397696983262e' },
    @{ Dir = "$MD\tokenizer"; Name = 'tokenizer_config.json';
       Url = "$HF/tokenizer/tokenizer_config.json"; Size = 8645;
       Sha = '316eca8075beddb07a7b31357de252d0a208b9e550d44ec723459e46c8dafda9' },
    @{ Dir = "$MD\tokenizer"; Name = 'chat_template.jinja';
       Url = "$HF/tokenizer/chat_template.jinja"; Size = 11897;
       Sha = '33d8fe1cbc49b3320af4afe54b00b9cb14dbf26745e2284fa601bbf46eb958e0' },
    @{ Dir = "$MD\tokenizer"; Name = 'generation_config.json';
       Url = "$HF/tokenizer/generation_config.json"; Size = 201;
       Sha = 'fd7aeda4b1c5c23c80381ab32a06bde66a1da9a0266a3ae75eff7395c83a09fc' },
    # Microsoft Visual C++ runtime: insurance only (not pinned, Microsoft updates it in place).
    @{ Dir = '4-extra'; Name = 'vc_redist.x64.exe'; Optional = $true;
       Url = 'https://aka.ms/vs/17/release/vc_redist.x64.exe'; Size = 0; Sha = ''},
    # Microsoft Edge WebView2 runtime (the Strata window needs it; Windows 11 normally has it). Insurance only, not pinned.
    @{ Dir = '4-extra'; Name = 'MicrosoftEdgeWebView2RuntimeInstallerX64.exe'; Optional = $true;
       Url = 'https://go.microsoft.com/fwlink/?linkid=2124701'; Size = 0; Sha = '' }
)

# The setup guide (Korean) is copied into the bundle so it travels with the files.
$guideUrl = 'https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/docs/airgap-llm/strata-qwen4-setup.md'
$cleanupUrl = 'https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap/cleanup-old-llm.ps1'

function Test-Item($path, $it) {
    if (-not (Test-Path -LiteralPath $path)) { return 'MISSING' }
    $len = (Get-Item -LiteralPath $path).Length
    if ($it.Size -gt 0 -and $len -ne $it.Size) { return "SIZE $len (want $($it.Size))" }
    if ($it.Sha) {
        $h = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower()
        if ($h -ne $it.Sha) { return "SHA256 MISMATCH" }
    }
    return 'OK'
}

if ($NoBackupEngine) { $items = @($items | Where-Object { -not $_.Backup }) }

New-Item -ItemType Directory -Force -Path $Root | Out-Null
$drive = (Get-Item -LiteralPath $Root).PSDrive
$needBytes = [int64]0
foreach ($it in $items) { $needBytes += [int64]$it.Size }
Write-Host ("Bundle folder : {0}" -f $Root)
Write-Host ("Bundle size   : {0:N1} GB" -f ($needBytes / 1e9))
if ($drive -and -not $VerifyOnly) {
    $free = [int64]$drive.Free
    Write-Host ("Free on {0}:    : {1:N1} GB" -f $drive.Name, ($free / 1e9))
}

if (-not $VerifyOnly) {
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (-not (Test-Path $curl)) { throw "curl.exe not found (needs Windows 10 1803 or newer)" }
    foreach ($it in $items) {
        $dir = Join-Path $Root $it.Dir
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        $dst = Join-Path $dir $it.Name
        $part = "$dst.part"
        if ((Test-Item $dst $it) -eq 'OK') { Write-Host "[skip] $($it.Name) already OK"; continue }
        if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
        Write-Host "[get ] $($it.Name)"
        $ok = $false
        for ($try = 1; $try -le 5 -and -not $ok; $try++) {
            & $curl -L --fail --retry 5 --retry-delay 10 --connect-timeout 30 -C - -o $part $it.Url
            if ($LASTEXITCODE -eq 0) { $ok = $true }
            elseif ($LASTEXITCODE -eq 33) { Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue }
            else { Write-Host "  curl exit $LASTEXITCODE, retry $try/5 in 15 s"; Start-Sleep -Seconds 15 }
        }
        if (-not $ok) {
            if ($it.Optional) { Write-Host "  [warn] optional file failed, continuing"; continue }
            throw "Download failed: $($it.Name). Run the script again to resume."
        }
        Move-Item -LiteralPath $part -Destination $dst -Force
        $r = Test-Item $dst $it
        if ($r -ne 'OK') {
            Remove-Item -LiteralPath $dst -Force
            throw "$($it.Name): $r. The bad file was deleted; run the script again."
        }
        Write-Host "  OK"
    }
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $guideUrl -OutFile (Join-Path $Root 'README-strata-qwen4-setup.md')
    } catch { Write-Host "[warn] could not fetch the setup guide; copy it from the repo by hand" }
    try {
        Invoke-WebRequest -UseBasicParsing -Uri ($guideUrl -replace 'strata-qwen4-setup.md$', 'strata-checklist.md') -OutFile (Join-Path $Root 'CHECKLIST-strata.md')
    } catch { Write-Host "[warn] could not fetch the checklist" }
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $cleanupUrl -OutFile (Join-Path $Root 'cleanup-old-llm.ps1')
    } catch { Write-Host "[warn] could not fetch cleanup-old-llm.ps1; copy it from the repo by hand" }
    try {
        New-Item -ItemType Directory -Force -Path (Join-Path $Root '5-q4-lite') | Out-Null
        Invoke-WebRequest -UseBasicParsing -Uri ($cleanupUrl -replace 'cleanup-old-llm.ps1$', 'install-q4-lite-engine.bat') -OutFile (Join-Path $Root '5-q4-lite\install-q4-lite-engine.bat')
    } catch { Write-Host "[warn] could not fetch install-q4-lite-engine.bat; copy it from the repo by hand" }
    foreach ($tool in 'site-survey.ps1', 'acceptance-test.ps1', 'TEST-AI.bat') {
        try {
            New-Item -ItemType Directory -Force -Path (Join-Path $Root 'tools') | Out-Null
            Invoke-WebRequest -UseBasicParsing -Uri ($cleanupUrl -replace 'cleanup-old-llm.ps1$', $tool) -OutFile (Join-Path $Root "tools\$tool")
        } catch { Write-Host "[warn] could not fetch $tool; copy it from the repo by hand" }
    }
    $self = Join-Path (Resolve-Path -LiteralPath $Root).Path 'download-strata-bundle.ps1'
    if ($PSCommandPath -and ($PSCommandPath -ne $self)) { Copy-Item -LiteralPath $PSCommandPath -Destination $self -Force }
}

# Final check (also the -VerifyOnly mode on the air-gapped PC)
Write-Host ""
Write-Host "=== Checking every file (large files take a few minutes) ==="
$bad = 0
$lines = @()
foreach ($it in $items) {
    $dst = Join-Path (Join-Path $Root $it.Dir) $it.Name
    $r = Test-Item $dst $it
    if ($r -ne 'OK' -and -not $it.Optional) { $bad++ }
    $tag = if ($r -eq 'OK') { 'OK  ' } elseif ($it.Optional) { 'opt ' } else { 'FAIL' }
    Write-Host ("[{0}] {1}\{2}  {3}" -f $tag, $it.Dir, $it.Name, $(if ($r -eq 'OK') { '' } else { $r }))
    if ($it.Sha) { $lines += ("{0}  {1}\{2}" -f $it.Sha, $it.Dir, $it.Name) }
}
if (-not $VerifyOnly) { $lines | Set-Content -Encoding ASCII -Path (Join-Path $Root 'SHA256SUMS.txt') }
Write-Host ""
if ($bad -eq 0) { Write-Host "ALL REQUIRED FILES OK. The bundle is ready." -ForegroundColor Green }
else { Write-Host "$bad required file(s) missing or wrong. Do not carry this bundle yet." -ForegroundColor Red; exit 1 }
