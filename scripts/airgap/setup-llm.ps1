# One-shot online preparation of a local LLM PC that will then go fully offline.
#  1. surveys this PC (GPU/VRAM/driver, RAM, CPU, disk) and picks the models and settings that fit it
#  2. inventories what is already in $Root, resumes/finishes every download, verifies SHA256
#  3. installs the VC++ runtime, unpacks llama.cpp (CUDA + Vulkan fallback)
#  4. benchmarks every downloaded model with a real Korean prompt and writes start-AI.bat
#     pointing at the best model that is still fast enough on THIS PC
# Safe to re-run: finished work is skipped, partial downloads resume.
#
# Run:  powershell -ExecutionPolicy Bypass -File setup-llm.ps1 -Root E:\LLM
# ASCII only on purpose: Windows PowerShell 5.1 reads BOM-less scripts with the ANSI code page.

param(
  [string]$Root = 'E:\LLM',
  [ValidateSet('auto','yes','no')][string]$Big = 'auto',   # 22 GB MoE model: auto = only with 31+ GB RAM
  [int]$MinSpeed = 12                                        # tokens/s a model must reach to be recommended
)

$ErrorActionPreference = 'Continue'
$Rel = 'https://github.com/ggml-org/llama.cpp/releases/download/b9014'
$HF9 = 'https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/3885219b6810b007914f3a7950a8d1b469d598a5'
$report = New-Object System.Collections.Generic.List[string]
function Say($msg, $color = 'Gray') { Write-Host $msg -ForegroundColor $color; $report.Add($msg) }

New-Item -ItemType Directory -Force -Path $Root | Out-Null
Say "=== Local LLM setup  $(Get-Date -Format 'yyyy-MM-dd HH:mm')  Root: $Root ===" Cyan

# ---------------------------------------------------------------- 1. Survey this PC
Say "`n[1/9] PC survey"
$os  = Get-CimInstance Win32_OperatingSystem
$cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1)
$ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
$vol = Get-Volume -DriveLetter $Root.Substring(0,1)
$freeGB = [math]::Round($vol.SizeRemaining / 1GB)
Say "   OS    $($os.Caption) $($os.Version)"
Say "   CPU   $($cpu.Name.Trim()) ($($cpu.NumberOfCores) cores / $($cpu.NumberOfLogicalProcessors) threads)"
Say "   RAM   $ramGB GB"
Say "   Disk  $($Root.Substring(0,2)) $($vol.FileSystem), free $freeGB GB"
if ($vol.FileSystem -eq 'FAT32') { Say '   STOP: FAT32 cannot hold files over 4 GB. Use an NTFS or exFAT drive.' Red; return }

$vramGB = 0; $cudaOk = $false; $gpuName = ''
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  $q = (& nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits | Select-Object -First 1) -split ',\s*'
  $gpuName = $q[0]; $vramGB = [math]::Round([double]$q[1] / 1024)
  $cudaVer = [regex]::Match(((& nvidia-smi) -join "`n"), 'CUDA Version:\s*([0-9.]+)').Groups[1].Value
  Say "   GPU   $gpuName, VRAM $vramGB GB, driver $($q[2]) (CUDA $cudaVer)"
  if ($cudaVer -and [version]$cudaVer -ge [version]'12.4') { $cudaOk = $true }
  else { Say '   WARNING: driver too old for the CUDA 12.4 build. Update the NVIDIA driver NOW (nvidia.com, Studio driver) while online, then re-run.' Yellow }
} else {
  $other = (Get-CimInstance Win32_VideoController | ForEach-Object Name) -join '; '
  Say "   GPU   no NVIDIA driver found ($other). Vulkan engine will be used." Yellow
}

# ---------------------------------------------------------------- 2. Pick a profile
$wantBig = ($Big -eq 'yes') -or ($Big -eq 'auto' -and $ramGB -ge 31)
if (-not $cudaOk -or $vramGB -lt 6) { $tier = 'A'; $ctx = 8192;  $moeCpu = 40 }
elseif ($vramGB -lt 12)            { $tier = 'B'; $ctx = 16384; $moeCpu = 40 }
elseif ($vramGB -lt 20)            { $tier = 'C'; $ctx = 65536; $moeCpu = 22 }
else                               { $tier = 'D'; $ctx = 32768; $moeCpu = 8 }
$engine = if ($cudaOk) { 'cuda' } else { 'vulkan' }
$want27 = ($tier -eq 'D')
Say "`n[2/9] Profile $tier  (engine: $engine, context: $ctx)"
switch ($tier) {
  'A' { Say '   Small/no NVIDIA GPU: Qwen3.5-4B main, 9B kept for quality (slower).' }
  'B' { Say '   6-11 GB VRAM (e.g. RTX 4060 8 GB): Qwen3.5-9B fully on GPU.' }
  'C' { Say '   12-19 GB VRAM: Qwen3.5-9B with long context.' }
  'D' { Say '   20 GB+ VRAM: Qwen3.6-27B on GPU, 9B as fast option.' }
}
Say ("   Qwen3.6-35B-A3B (22 GB MoE): " + $(if ($wantBig) { "yes (RAM $ramGB GB)" } else { 'skipped, needs 32 GB RAM (force with -Big yes)' }))

# ---------------------------------------------------------------- 3. Inventory
Say "`n[3/9] Files already in $Root"
$before = Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction SilentlyContinue
if ($before) { $before | ForEach-Object { Say ("   {0,10:N0} MB  {1}" -f ($_.Length/1MB), $_.FullName.Substring($Root.Length + 1)) } } else { Say '   (empty)' }

# ---------------------------------------------------------------- 4. Download list
$Items = @(
  @{ Dir='downloads'; Name='llama-b9014-bin-win-cuda-12.4-x64.zip';  Size=214361213; Sha=''; Url="$Rel/llama-b9014-bin-win-cuda-12.4-x64.zip";  Why='engine (NVIDIA CUDA)' },
  @{ Dir='downloads'; Name='cudart-llama-bin-win-cuda-12.4-x64.zip'; Size=391443627; Sha=''; Url="$Rel/cudart-llama-bin-win-cuda-12.4-x64.zip"; Why='CUDA runtime DLLs' },
  @{ Dir='downloads'; Name='llama-b9014-bin-win-vulkan-x64.zip';     Size=33541404;  Sha=''; Url="$Rel/llama-b9014-bin-win-vulkan-x64.zip";     Why='fallback engine' },
  @{ Dir='downloads'; Name='vc_redist.x64.exe';                      Size=0;         Sha=''; Url='https://aka.ms/vs/17/release/vc_redist.x64.exe'; Why='Visual C++ runtime' },
  @{ Dir='models'; Name='Qwen3.5-9B-Q4_K_M.gguf'; Size=5680522464; Sha='03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8'; Url="$HF9/Qwen3.5-9B-Q4_K_M.gguf"; Why='main model' },
  @{ Dir='models'; Name='Qwen3.5-9B-mmproj-F16.gguf'; Src='mmproj-F16.gguf'; Size=918166080; Sha='f70dc3509053962b0d0d3ee8a7eacebf5d60aa560cad78254ae8698516ae029f'; Url="$HF9/mmproj-F16.gguf"; Why='image input for 9B' },
  @{ Dir='models'; Name='Qwen3.5-4B-Q4_K_M.gguf'; Size=2740937888; Sha='00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4'; Url='https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523/Qwen3.5-4B-Q4_K_M.gguf'; Why='light model' }
)
if ($want27) {
  $Items += @{ Dir='models'; Name='Qwen3.6-27B-UD-Q4_K_XL.gguf'; Size=17612564704; Sha='ff6941ded525b34eb159496762c29dd0ec6e71dc31b74d57e75d871a03eec259'; Url='https://huggingface.co/unsloth/Qwen3.6-27B-GGUF/resolve/82d411acf4a06cfb8d9b073a5211bf410bfc29bf/Qwen3.6-27B-UD-Q4_K_XL.gguf'; Why='27B dense (20 GB+ VRAM)' }
}
if ($wantBig) {
  $Items += @{ Dir='models'; Name='Qwen3.6-35B-A3B-UD-Q4_K_M.gguf'; Size=22134528992; Sha='ac0e2c1189e055faa36eff361580e79c5bd6f8e76bffb4ce547f167d53e31a61'; Url='https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/resolve/a483e9e6cbd595906af30beda3187c2663a1118c/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf'; Why='35B MoE (RAM 32 GB+)' }
}
$sum = 0; foreach ($i in $Items) { $sum += $i.Size }
$totalGB = [math]::Ceiling($sum / 1GB) + 2
Say "   Bundle needs about $totalGB GB on disk in total."

# ---------------------------------------------------------------- 5. Download / resume / verify
Say "`n[4/9] Downloading (finished files skipped, partial files resume)"
$fail = @()
foreach ($i in $Items) {
  $dir = Join-Path $Root $i.Dir
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  $dst = Join-Path $dir $i.Name
  if (-not (Test-Path -LiteralPath $dst)) {
    $base = @($i.Name); if ($i.Src) { $base += $i.Src }
    $names = foreach ($b in $base) { $b; "$b.crdownload"; "$b.part"; "$b.partial"; "$b.download"; "$b.tmp" }
    $found = Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction SilentlyContinue |
             Where-Object { $names -contains $_.Name } | Sort-Object Length -Descending | Select-Object -First 1
    if ($found) { Say "   reuse $($found.FullName.Substring($Root.Length + 1)) -> $($i.Dir)\$($i.Name)"; Move-Item -LiteralPath $found.FullName -Destination $dst }
  }
  $len = 0; if (Test-Path -LiteralPath $dst) { $len = (Get-Item -LiteralPath $dst).Length }
  if ($i.Size -gt 0 -and $len -gt $i.Size) { Remove-Item -LiteralPath $dst; $len = 0 }
  if ($i.Size -eq 0 -and $len -gt 0 -and $len -lt 1MB) { Remove-Item -LiteralPath $dst; $len = 0 }
  $need = if ($i.Size -gt 0) { $len -lt $i.Size } else { $len -eq 0 }
  for ($try = 1; $need -and $try -le 3; $try++) {
    Write-Host ("   GET {0} ({1}) have {2:N0} MB" -f $i.Name, $i.Why, ($len/1MB)) -ForegroundColor Cyan
    $resume = @(); if ($len -gt 0) { $resume = @('-C', '-') }
    & curl.exe -L --fail --retry 10 --retry-delay 5 --retry-all-errors @resume -o $dst $i.Url
    $len = 0; if (Test-Path -LiteralPath $dst) { $len = (Get-Item -LiteralPath $dst).Length }
    $need = if ($i.Size -gt 0) { $len -lt $i.Size } else { $len -eq 0 }
  }
  if ($need) { Say "   FAIL download: $($i.Name)" Red; $fail += $i.Name; continue }
  if ($i.Size -gt 0 -and $len -ne $i.Size) { Say "   FAIL size: $($i.Name) $len / $($i.Size)" Red; $fail += $i.Name; continue }
  if ($i.Sha) {
    Write-Host "   checking SHA256 of $($i.Name) ..."
    if ((Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash -ne $i.Sha) {
      Say "   FAIL hash: $($i.Name) (deleted; re-run to download again)" Red; Remove-Item -LiteralPath $dst; $fail += $i.Name; continue
    }
  }
  Say "   OK  $($i.Dir)\$($i.Name)" Green
}
if ($fail.Count -gt 0) { Say "`nNOT DONE: $($fail -join ', ').  Run the same command again; it resumes." Yellow; $report | Set-Content (Join-Path $Root 'SETUP-REPORT.txt') -Encoding UTF8; return }

# ---------------------------------------------------------------- 6. VC++ runtime
Say "`n[5/9] Visual C++ runtime (a Windows admin prompt may appear: click Yes)"
try {
  $vc = Start-Process -FilePath (Join-Path $Root 'downloads\vc_redist.x64.exe') -ArgumentList '/install','/quiet','/norestart' -Verb RunAs -Wait -PassThru
  if ($vc.ExitCode -in 0, 1638, 3010) { Say "   OK (code $($vc.ExitCode))" Green } else { Say "   WARNING: code $($vc.ExitCode); run downloads\vc_redist.x64.exe by hand." Yellow }
} catch { Say '   WARNING: admin prompt declined; run downloads\vc_redist.x64.exe by hand.' Yellow }

# ---------------------------------------------------------------- 7. Unpack engines
Say "`n[6/9] Unpacking llama.cpp"
$cudaDir = Join-Path $Root 'app\cuda'; $vkDir = Join-Path $Root 'app\vulkan'
foreach ($p in @(@{z='llama-b9014-bin-win-cuda-12.4-x64.zip';d=$cudaDir}, @{z='cudart-llama-bin-win-cuda-12.4-x64.zip';d=$cudaDir}, @{z='llama-b9014-bin-win-vulkan-x64.zip';d=$vkDir})) {
  Expand-Archive -LiteralPath (Join-Path $Root "downloads\$($p.z)") -DestinationPath $p.d -Force
}
foreach ($d in $cudaDir, $vkDir) {
  $exe = Get-ChildItem -LiteralPath $d -Recurse -Filter llama-server.exe | Select-Object -First 1
  if ($exe -and $exe.DirectoryName -ne $d) { Get-ChildItem -LiteralPath $exe.DirectoryName | Move-Item -Destination $d -Force }
  Get-ChildItem -LiteralPath $d -Recurse | Unblock-File
}
$engDir = if ($engine -eq 'cuda') { $cudaDir } else { $vkDir }
$engExe = Join-Path $engDir 'llama-server.exe'
if (-not (Test-Path $engExe)) { Say '   FAIL: llama-server.exe missing after unpacking.' Red; return }
$dev = (& $engExe --list-devices 2>&1) -join "`n"
if ($engine -eq 'cuda' -and $dev -notmatch 'CUDA0') {
  Say "   WARNING: CUDA device not detected; switching to Vulkan.`n$dev" Yellow
  $engine = 'vulkan'; $engDir = $vkDir; $engExe = Join-Path $vkDir 'llama-server.exe'
}
Say "   OK  engine $engine" Green

# ---------------------------------------------------------------- 8. Benchmark every model on this PC
Say "`n[7/9] Benchmark on this PC (same Korean question to each model)"
$Models = @(@(
  @{ Key='27B';  Rank=4; File='Qwen3.6-27B-UD-Q4_K_XL.gguf';    Args="-ngl 99 -c $ctx" },
  @{ Key='35B';  Rank=3; File='Qwen3.6-35B-A3B-UD-Q4_K_M.gguf'; Args="-ngl 99 --n-cpu-moe $moeCpu -c $ctx" },
  @{ Key='9B';   Rank=2; File='Qwen3.5-9B-Q4_K_M.gguf';         Args="-ngl 99 -c $ctx" },
  @{ Key='4B';   Rank=1; File='Qwen3.5-4B-Q4_K_M.gguf';         Args="-ngl 99 -c $ctx" }
) | Where-Object { Test-Path (Join-Path $Root "models\$($_.File)") })

# "What is the capital of Korea? Answer in one sentence." (built from code points to keep this file ASCII)
$question = [char[]]@(0xD55C,0xAD6D,0xC758,0x20,0xC218,0xB3C4,0xB294,0x20,0xC5B4,0xB514,0xC778,0xAC00,0xC694,0x3F,0x20,0xD55C,0x20,0xBB38,0xC7A5,0xC73C,0xB85C,0x20,0xB2F5,0xD574,0xC918) -join ''
foreach ($m in $Models) {
  $log = Join-Path $Root "test-$($m.Key).log"
  $argList = @('-m', "`"$(Join-Path $Root "models\$($m.File)")`"") + ($m.Args -split ' ') + @('--reasoning','off','--host','127.0.0.1','--port','8091')
  $srv = Start-Process -FilePath $engExe -WorkingDirectory $engDir -PassThru -NoNewWindow -RedirectStandardError $log -RedirectStandardOutput "$log.out" -ArgumentList $argList
  $ready = $false
  for ($s = 0; $s -lt 300 -and -not $srv.HasExited; $s += 3) {
    Start-Sleep 3
    try { if ((Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8091/health).StatusCode -eq 200) { $ready = $true; break } } catch {}
  }
  $m.Tps = 0
  if ($ready) {
    $body = @{ messages = @(@{ role = 'user'; content = $question }); max_tokens = 128 } | ConvertTo-Json -Depth 4
    try {
      $sw = [Diagnostics.Stopwatch]::StartNew()
      $r = Invoke-WebRequest -UseBasicParsing -Method Post -Uri http://127.0.0.1:8091/v1/chat/completions -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 300
      $j = [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json
      $sw.Stop()
      $tps = if ($j.timings) { $j.timings.predicted_per_second } else { $j.usage.completion_tokens / [math]::Max($sw.Elapsed.TotalSeconds, 0.1) }
      $m.Tps = [math]::Round($tps, 1)
      Say ("   {0,-4} {1,6} tok/s" -f $m.Key, $m.Tps) $(if ($m.Tps -ge $MinSpeed) { 'Green' } else { 'Yellow' })
      Write-Host "        $($j.choices[0].message.content)"
    } catch { Say "   $($m.Key): request failed ($($_.Exception.Message))" Yellow }
  } else { Say "   $($m.Key): did not start (likely out of memory). See $log" Yellow }
  if (-not $srv.HasExited) { Stop-Process -Id $srv.Id -Force; Start-Sleep 2 }
}
$best = $Models | Where-Object { $_.Tps -ge $MinSpeed } | Sort-Object { $_.Rank } -Descending | Select-Object -First 1
if (-not $best) { $best = $Models | Sort-Object { $_.Tps } -Descending | Select-Object -First 1 }

# ---------------------------------------------------------------- 9. Launchers (relative paths: the folder can be moved)
Say "`n[8/9] Writing launchers"
function Write-Bat($name, $eng, $file, $args2) {
  $txt = "@echo off`r`ncd /d `"%~dp0app\$eng`"`r`necho Open http://127.0.0.1:8080 when 'server is listening' appears. Closing this window stops the AI.`r`nllama-server.exe -m `"%~dp0models\$file`" $args2 --reasoning off --host 127.0.0.1 --port 8080`r`npause`r`n"
  [IO.File]::WriteAllText((Join-Path $Root $name), $txt, (New-Object Text.ASCIIEncoding))
  Say "   $name"
}
foreach ($m in $Models) { Write-Bat "start-$($m.Key).bat" $engine $m.File $m.Args }
Write-Bat 'start-9B-image.bat'  $engine  'Qwen3.5-9B-Q4_K_M.gguf' "--mmproj `"%~dp0models\Qwen3.5-9B-mmproj-F16.gguf`" -ngl 99 -c $ctx"
Write-Bat 'start-9B-vulkan.bat' 'vulkan' 'Qwen3.5-9B-Q4_K_M.gguf' "-ngl 99 -c $ctx"
if ($best) {
  Write-Bat 'start-AI.bat' $engine $best.File $best.Args
  Say "   RECOMMENDED for this PC: $($best.Key) ($($best.Tps) tok/s) -> start-AI.bat" Green
}

# ---------------------------------------------------------------- 10. Checksums + report
Say "`n[9/9] Writing SHA256SUMS.txt and SETUP-REPORT.txt"
Push-Location $Root
Get-ChildItem -Recurse -File | Where-Object { $_.Name -notin 'SHA256SUMS.txt','SETUP-REPORT.txt' -and $_.Extension -notin '.log','.out' } |
  ForEach-Object { '{0}  {1}' -f (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash, $_.FullName.Substring($Root.Length + 1) } |
  Set-Content -Path 'SHA256SUMS.txt' -Encoding ASCII
Pop-Location
Say "`nALL DONE. Daily use: double-click $Root\start-AI.bat, then open http://127.0.0.1:8080" Green
$report | Set-Content -Path (Join-Path $Root 'SETUP-REPORT.txt') -Encoding UTF8
