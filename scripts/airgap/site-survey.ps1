# site-survey.ps1
# Pre-sale / pre-install site survey for a customer PC (air-gapped Windows).
# READ ONLY: it changes nothing. It checks whether the PC can run the local LLM package
# (Strata + Qwen4-35B-A3B Compact + Ollama bge-m3 + AnythingLLM) and writes a report file
# next to this script.
#
#   powershell -ExecutionPolicy Bypass -File site-survey.ps1
#   powershell -ExecutionPolicy Bypass -File site-survey.ps1 -InstallDrive D
#
# Verdict: PASS (go), WARN (go, but read the notes), FAIL (do not sell/install as is).

param(
    [string]$InstallDrive = 'C',
    [int]$MinFreeGB = 80,
    [int]$MinRamGB = 32,
    [int]$MinVramGB = 8
)

$ErrorActionPreference = 'Continue'
$here = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$report = Join-Path $here ("site-survey-{0}.txt" -f $stamp)
$results = New-Object System.Collections.ArrayList

function Add-Result([string]$item, [string]$status, [string]$value, [string]$note) {
    [void]$results.Add([pscustomobject]@{ Item = $item; Status = $status; Value = $value; Note = $note })
    $color = switch ($status) { 'PASS' { 'Green' } 'WARN' { 'Yellow' } 'FAIL' { 'Red' } default { 'Gray' } }
    Write-Host ("[{0,-4}] {1,-22} {2}" -f $status, $item, $value) -ForegroundColor $color
    if ($note) { Write-Host ("       {0}" -f $note) -ForegroundColor DarkGray }
}

Write-Host "== Site survey  $(Get-Date) ==" -ForegroundColor Cyan

# 1. Windows
try {
    $os = Get-CimInstance Win32_OperatingSystem
    $build = [int]$os.BuildNumber
    $osText = "{0} (build {1})" -f $os.Caption, $os.BuildNumber
    if ($build -ge 22000) { Add-Result 'Windows' 'PASS' $osText '' }
    elseif ($build -ge 19045) { Add-Result 'Windows' 'WARN' $osText 'Windows 10 22H2 works but is out of Microsoft support. Customer must accept.' }
    else { Add-Result 'Windows' 'FAIL' $osText 'Need Windows 10 22H2 (19045) or Windows 11.' }
    if (-not [Environment]::Is64BitOperatingSystem) { Add-Result 'Windows 64-bit' 'FAIL' '32-bit' 'Need 64-bit Windows.' }
} catch { Add-Result 'Windows' 'WARN' 'unknown' $_.Exception.Message }

# 2. CPU
try {
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    $cpuText = "{0} ({1} cores / {2} threads)" -f $cpu.Name.Trim(), $cpu.NumberOfCores, $cpu.NumberOfLogicalProcessors
    if ($cpu.NumberOfCores -ge 8) { Add-Result 'CPU' 'PASS' $cpuText '' }
    else { Add-Result 'CPU' 'WARN' $cpuText 'Fewer than 8 cores: prompt reading and the RAM part of the model will be slower.' }
} catch { Add-Result 'CPU' 'WARN' 'unknown' $_.Exception.Message }

# 3. RAM
try {
    $ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
    if ($ramGB -ge 60) { Add-Result 'RAM' 'PASS' "$ramGB GB" 'Grade A: room for long documents and other apps.' }
    elseif ($ramGB -ge ($MinRamGB - 2)) { Add-Result 'RAM' 'PASS' "$ramGB GB" 'Grade B: works (reference PC). Close heavy apps while using the AI.' }
    else { Add-Result 'RAM' 'FAIL' "$ramGB GB" "Need $MinRamGB GB or more (model files are 28 GB). Quote a RAM upgrade first." }
} catch { Add-Result 'RAM' 'WARN' 'unknown' $_.Exception.Message }

# 4. GPU / driver / CUDA
$cudaPkg = 'none'
$smi = $null
foreach ($p in @("$env:SystemRoot\System32\nvidia-smi.exe", "$env:ProgramFiles\NVIDIA Corporation\NVSMI\nvidia-smi.exe")) {
    if (Test-Path -LiteralPath $p) { $smi = $p; break }
}
if (-not $smi) { $c = Get-Command nvidia-smi -ErrorAction SilentlyContinue; if ($c) { $smi = $c.Source } }
if ($smi) {
    $q = & $smi --query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits 2>$null
    $head = (& $smi 2>$null) -join "`n"
    $cuda = 0.0
    if ($head -match 'CUDA Version:\s*([0-9]+\.[0-9]+)') { $cuda = [double]$Matches[1] }
    $first = @($q)[0]
    if ($first) {
        $parts = $first -split ',\s*'
        $gpuName = $parts[0]; $vramGB = [math]::Round([double]$parts[1] / 1024, 1); $drv = $parts[2]
        $gpuText = "$gpuName, $vramGB GB VRAM"
        if ($vramGB -ge 15) { Add-Result 'GPU' 'PASS' $gpuText 'Grade A: faster than the reference PC.' }
        elseif ($vramGB -ge ($MinVramGB - 0.5)) { Add-Result 'GPU' 'PASS' $gpuText 'Grade B: reference PC class (RTX 4060 8 GB measured about 34 tokens/s).' }
        else { Add-Result 'GPU' 'FAIL' $gpuText "Need an NVIDIA GPU with $MinVramGB GB VRAM or more." }
        if ($cuda -ge 13) { $cudaPkg = 'cuda13'; Add-Result 'Driver / CUDA' 'PASS' "driver $drv, CUDA $cuda" 'Use the cuda13 engine packages.' }
        elseif ($cuda -ge 12) { $cudaPkg = 'cuda12'; Add-Result 'Driver / CUDA' 'WARN' "driver $drv, CUDA $cuda" 'Use the cuda12 (backup) engine packages, or bring a newer NVIDIA driver on the USB.' }
        else { Add-Result 'Driver / CUDA' 'FAIL' "driver $drv, CUDA $cuda" 'Driver too old. Bring a current NVIDIA Studio/Game driver installer on the USB.' }
        if (@($q).Count -gt 1) { Add-Result 'GPU count' 'INFO' "$(@($q).Count) GPUs" 'Only the first GPU is assumed in the sizing.' }
    } else { Add-Result 'GPU' 'FAIL' 'nvidia-smi gave no data' 'Reinstall the NVIDIA driver, then run again.' }
} else {
    $vc = (Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }) -join '; '
    Add-Result 'GPU' 'FAIL' $vc 'No NVIDIA driver/GPU found. CPU-only is too slow for this package.'
}

# 5. Disk
try {
    $d = Get-PSDrive -Name $InstallDrive -ErrorAction Stop
    $freeGB = [math]::Round($d.Free / 1GB, 0)
    if ($freeGB -ge $MinFreeGB) { Add-Result "Disk ${InstallDrive}: free" 'PASS' "$freeGB GB" '' }
    elseif ($freeGB -ge 50) { Add-Result "Disk ${InstallDrive}: free" 'WARN' "$freeGB GB" "Installs, but below the $MinFreeGB GB margin for documents and updates." }
    else { Add-Result "Disk ${InstallDrive}: free" 'FAIL' "$freeGB GB" 'Need at least 50 GB free (model 28 GB + apps + copy space).' }
} catch { Add-Result "Disk ${InstallDrive}:" 'FAIL' 'not found' $_.Exception.Message }
try {
    $sys = Get-PhysicalDisk -ErrorAction Stop | Select-Object -First 3 | ForEach-Object { "{0} {1}" -f $_.MediaType, $_.FriendlyName }
    $hasHdd = @(Get-PhysicalDisk -ErrorAction Stop | Where-Object { $_.MediaType -eq 'HDD' }).Count -gt 0
    if ($hasHdd) { Add-Result 'Disk type' 'WARN' ($sys -join '; ') 'An HDD is present. Install on the SSD: loading the model from HDD takes minutes.' }
    else { Add-Result 'Disk type' 'PASS' ($sys -join '; ') '' }
} catch { Add-Result 'Disk type' 'INFO' 'unknown' '' }

# 6. Runtimes
function Get-RegValue($path, $name) { try { (Get-ItemProperty -LiteralPath $path -ErrorAction Stop).$name } catch { $null } }
$wv = $null
foreach ($k in @('HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
                 'HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}')) {
    $v = Get-RegValue $k 'pv'; if ($v -and $v -ne '0.0.0.0') { $wv = $v; break }
}
if ($wv) { Add-Result 'WebView2' 'PASS' $wv '' } else { Add-Result 'WebView2' 'WARN' 'missing' 'Install from the USB (4-extra) before Strata.' }
$vcv = Get-RegValue 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' 'Version'
if ($vcv) { Add-Result 'VC++ runtime x64' 'PASS' $vcv '' } else { Add-Result 'VC++ runtime x64' 'WARN' 'missing' 'Install vc_redist.x64.exe from the USB (needs admin).' }

# 7. Existing software / ports
$found = @()
if (Test-Path "$env:LOCALAPPDATA\Programs\Strata") { $found += 'Strata' }
if ((Get-Command ollama -ErrorAction SilentlyContinue) -or (Test-Path "$env:LOCALAPPDATA\Programs\Ollama")) { $found += 'Ollama' }
if ((Test-Path "$env:LOCALAPPDATA\Programs\AnythingLLM") -or (Test-Path "$env:LOCALAPPDATA\Programs\anythingllm-desktop")) { $found += 'AnythingLLM' }
if (Get-Command lms -ErrorAction SilentlyContinue) { $found += 'LM Studio' }
if ($found.Count) { Add-Result 'Already installed' 'INFO' ($found -join ', ') 'Plan an upgrade/cleanup step; keep existing user data.' }
else { Add-Result 'Already installed' 'INFO' 'none' 'Clean install.' }
foreach ($port in 47831, 11434, 3001) {
    $l = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($l) {
        $pn = (Get-Process -Id ($l | Select-Object -First 1).OwningProcess -ErrorAction SilentlyContinue).ProcessName
        Add-Result "Port $port" 'INFO' "in use by $pn" 'Fine if it is our own app; otherwise resolve the clash.'
    }
}

# 8. Account / policy / security software
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) { Add-Result 'Admin rights' 'PASS' 'yes (this window)' '' }
else { Add-Result 'Admin rights' 'WARN' 'no (this window)' 'Apps install per user, but VC++/WebView2/driver need an admin. Book the customer IT admin for install day.' }
Add-Result 'Execution policy' 'INFO' ((Get-ExecutionPolicy) -as [string]) 'Scripts are run with -ExecutionPolicy Bypass; check group policy does not block it.'
try {
    $av = Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction Stop | ForEach-Object { $_.displayName }
    Add-Result 'Security software' 'INFO' ($av -join ', ') 'Unknown .exe/.dll from USB may be blocked or quarantined. Ask IT for a whitelist (hash list is in the bundle).'
} catch { Add-Result 'Security software' 'INFO' 'unknown (server OS or no access)' '' }
$usbBlock = Get-RegValue 'HKLM:\SYSTEM\CurrentControlSet\Services\USBSTOR' 'Start'
if ($usbBlock -eq 4) { Add-Result 'USB storage' 'WARN' 'disabled by policy' 'Arrange the approved transfer route (secure USB, data diode, CD) before install day.' }

# 9. Verdict
$fail = @($results | Where-Object Status -eq 'FAIL').Count
$warn = @($results | Where-Object Status -eq 'WARN').Count
$verdict = if ($fail) { 'FAIL' } elseif ($warn) { 'WARN' } else { 'PASS' }
Write-Host ''
Write-Host ("== VERDICT: {0}   (FAIL {1}, WARN {2})   engine package: {3} ==" -f $verdict, $fail, $warn, $cudaPkg) -ForegroundColor $(if ($fail) { 'Red' } elseif ($warn) { 'Yellow' } else { 'Green' })

$lines = @("Site survey report", "Date: $(Get-Date -Format 'yyyy-MM-dd HH:mm')", "Script: site-survey.ps1", "")
$lines += $results | ForEach-Object { "[{0}] {1}: {2}{3}" -f $_.Status, $_.Item, $_.Value, $(if ($_.Note) { "  -- $($_.Note)" } else { '' }) }
$lines += @('', "VERDICT: $verdict  (FAIL $fail, WARN $warn)", "Engine package to bring: $cudaPkg", '',
            'Checked by (vendor): ____________   Confirmed by (customer IT): ____________')
Set-Content -LiteralPath $report -Value $lines -Encoding UTF8
Write-Host "Report saved: $report"
