# Resume and verify the air-gapped LLM bundle downloads (Windows 10/11, PowerShell 5.1+).
# Usage: paste into PowerShell, or: powershell -ExecutionPolicy Bypass -File resume-download.ps1
# Re-run as many times as needed: complete files are skipped, partial files are resumed.

$Root    = 'F:\0-AI\0-LLM'
$OldRoot = 'F:\LLM'      # earlier partial downloads here are moved over and resumed
$WithBig = $false   # $true = also download Qwen3.6-35B-A3B (22 GB, only for PCs with 32 GB+ RAM)

$Items = @(
  @{ Dir='app';    Name='llama-b9014-bin-win-cuda-12.4-x64.zip';  Size=214361213;  Sha='';
     Url='https://github.com/ggml-org/llama.cpp/releases/download/b9014/llama-b9014-bin-win-cuda-12.4-x64.zip' },
  @{ Dir='app';    Name='cudart-llama-bin-win-cuda-12.4-x64.zip'; Size=391443627;  Sha='';
     Url='https://github.com/ggml-org/llama.cpp/releases/download/b9014/cudart-llama-bin-win-cuda-12.4-x64.zip' },
  @{ Dir='setup';  Name='vc_redist.x64.exe';                      Size=0;          Sha='';
     Url='https://aka.ms/vs/17/release/vc_redist.x64.exe' },
  @{ Dir='models'; Name='Qwen3.5-9B-Q4_K_M.gguf';                 Size=5680522464;
     Sha='03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8';
     Url='https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/3885219b6810b007914f3a7950a8d1b469d598a5/Qwen3.5-9B-Q4_K_M.gguf' }
)
if ($WithBig) {
  $Items += @{ Dir='models'; Name='Qwen3.6-35B-A3B-UD-Q4_K_M.gguf'; Size=22134528992;
     Sha='ac0e2c1189e055faa36eff361580e79c5bd6f8e76bffb4ce547f167d53e31a61';
     Url='https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/resolve/a483e9e6cbd595906af30beda3187c2663a1118c/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf' }
}

# FAT32 cannot hold files over 4 GB: a model download on FAT32 always stops at 4 GB.
$fs = (Get-Volume -DriveLetter $Root.Substring(0,1)).FileSystem
Write-Host "Drive $($Root.Substring(0,2)) file system: $fs"
if ($fs -eq 'FAT32') {
  Write-Host 'STOP: FAT32 cannot store the model (>4 GB). Use an NTFS/exFAT drive or reformat to exFAT.' -ForegroundColor Red
  return
}

$fail = @()
foreach ($i in $Items) {
  $dir = Join-Path $Root $i.Dir
  New-Item -ItemType Directory -Force -Path $dir | Out-Null
  $dst = Join-Path $dir $i.Name

  # Pick up a copy or browser partial (.crdownload/.part/.partial) saved elsewhere under the root or the old folder.
  if (-not (Test-Path -LiteralPath $dst)) {
    $names = @($i.Name, "$($i.Name).crdownload", "$($i.Name).part", "$($i.Name).partial", "$($i.Name).download")
    $found = Get-ChildItem -LiteralPath (@($Root, $OldRoot) | Where-Object { Test-Path -LiteralPath $_ }) -Recurse -File -ErrorAction SilentlyContinue |
             Where-Object { $names -contains $_.Name } | Sort-Object Length -Descending | Select-Object -First 1
    if ($found) { Write-Host "Found $($found.FullName) -> moving into $($i.Dir)\"; Move-Item -LiteralPath $found.FullName -Destination $dst }
  }

  $len = 0; if (Test-Path -LiteralPath $dst) { $len = (Get-Item -LiteralPath $dst).Length }
  if ($i.Size -gt 0 -and $len -gt $i.Size) { Write-Host "Oversized, restarting: $($i.Name)"; Remove-Item -LiteralPath $dst; $len = 0 }
  if ($i.Size -eq 0 -and $len -lt 1MB -and $len -gt 0) { Remove-Item -LiteralPath $dst; $len = 0 }

  $need = if ($i.Size -gt 0) { $len -lt $i.Size } else { $len -eq 0 }
  if ($need) {
    Write-Host ("DOWNLOADING {0}  (have {1:N0} MB)" -f $i.Name, ($len/1MB)) -ForegroundColor Cyan
    $resume = @(); if ($len -gt 0) { $resume = @('-C', '-') }
    & curl.exe -L --fail --retry 10 --retry-delay 5 --retry-all-errors @resume -o $dst $i.Url
    if ($LASTEXITCODE -ne 0) { Write-Host "Download error ($LASTEXITCODE): $($i.Name). Re-run this script to resume." -ForegroundColor Red; $fail += $i.Name; continue }
  }

  $len = (Get-Item -LiteralPath $dst).Length
  if ($i.Size -gt 0 -and $len -ne $i.Size) { Write-Host "SIZE MISMATCH $($i.Name): $len / $($i.Size)" -ForegroundColor Red; $fail += $i.Name; continue }
  if ($i.Sha) {
    Write-Host "Checking SHA256 of $($i.Name) (takes about a minute)..."
    $h = (Get-FileHash -LiteralPath $dst -Algorithm SHA256).Hash
    if ($h -ne $i.Sha) { Write-Host "HASH MISMATCH, deleting: $($i.Name). Re-run to download again." -ForegroundColor Red; Remove-Item -LiteralPath $dst; $fail += $i.Name; continue }
  }
  Write-Host "OK  $($i.Dir)\$($i.Name)" -ForegroundColor Green
}

# Launcher files (ASCII only, so code pages cannot break them). Paths target C:\LLM on the air-gapped PC.
$bat9 = "@echo off`r`ncd /d C:\LLM\app`r`necho Open http://127.0.0.1:8080 in the browser when 'server is listening' appears. Closing this window stops the AI.`r`nllama-server.exe -m C:\LLM\models\Qwen3.5-9B-Q4_K_M.gguf -ngl 99 -c 16384 --reasoning off --host 127.0.0.1 --port 8080`r`npause`r`n"
[IO.File]::WriteAllText((Join-Path $Root 'start-9B.bat'), $bat9, (New-Object Text.ASCIIEncoding))
if ($WithBig) {
  $bat35 = "@echo off`r`ncd /d C:\LLM\app`r`nllama-server.exe -m C:\LLM\models\Qwen3.6-35B-A3B-UD-Q4_K_M.gguf -ngl 99 --n-cpu-moe 40 -c 16384 --reasoning off --host 127.0.0.1 --port 8080`r`npause`r`n"
  [IO.File]::WriteAllText((Join-Path $Root 'start-35B.bat'), $bat35, (New-Object Text.ASCIIEncoding))
}

if ($fail.Count -gt 0) {
  Write-Host "`nNOT DONE: $($fail -join ', ')  -> run this script again." -ForegroundColor Yellow
  return
}

# Checksum list for the transfer paperwork and for verification on the air-gapped PC.
Push-Location $Root
Get-ChildItem -Recurse -File | Where-Object { $_.Name -ne 'SHA256SUMS.txt' -and $_.Name -notlike '*.crdownload' } |
  ForEach-Object { '{0}  {1}' -f (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash, $_.FullName.Substring($Root.Length + 1) } |
  Set-Content -Path 'SHA256SUMS.txt' -Encoding ASCII
Pop-Location
Write-Host "`nALL DONE. Bundle ready in $Root (copy the whole folder to C:\LLM on the air-gapped PC)." -ForegroundColor Green
Get-ChildItem -LiteralPath $Root -Recurse -File | Select-Object @{n='File';e={$_.FullName}}, @{n='MB';e={[math]::Round($_.Length/1MB)}} | Format-Table -AutoSize
