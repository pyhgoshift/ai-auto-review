# cleanup-old-llm.ps1
# Removes the OLD local-LLM pieces after Strata + Qwen4-35B-A3B is working, and keeps what the
# compromise setup still needs: AnythingLLM (document search) + Ollama with ONLY bge-m3 (embeddings).
#
# Default = CHECK ONLY: it changes nothing and prints the plan.  Add -Apply to carry it out.
#   powershell -ExecutionPolicy Bypass -File cleanup-old-llm.ps1
#   powershell -ExecutionPolicy Bypass -File cleanup-old-llm.ps1 -Apply
# Meant to be run by the local AI agent (Strata app agent in Manual mode, or Claude Code), with the
# person approving each command.  It never deletes bge-m3, AnythingLLM, Strata or the USB bundle.

param(
    [switch]$Apply,
    [string[]]$OldFolders = @('E:\LLM', 'C:\LLM', 'F:\LLM', 'F:\0-AI\0-LLM'),
    [string]$StrataUrl = 'http://127.0.0.1:47831/v1/models',
    [switch]$SkipStrataCheck,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$here = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$log = Join-Path $here ("cleanup-log-{0}.txt" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
function Log([string]$m) { Write-Host $m; Add-Content -LiteralPath $log -Value $m -Encoding UTF8 }

$keepModels   = @('bge-m3:latest')
$removeModels = @('qwen3.5-9b:latest', 'qwen3.6-35b-a3b:latest', 'exaone-3.5-7.8b:latest',
                  'gemma-4-26b-a4b:latest', 'qwen3-embedding-0.6b:latest')
$removeEnv    = @('OLLAMA_CONTEXT_LENGTH', 'OLLAMA_FLASH_ATTENTION', 'OLLAMA_KV_CACHE_TYPE')

$stop = $false
$planModels = @(); $planEnv = @(); $planFolders = @()

Log ("== Old LLM cleanup  {0}  mode: {1} ==" -f (Get-Date), $(if ($Apply) { 'APPLY' } else { 'CHECK ONLY (nothing is changed)' }))

# 1. The new setup must be running before anything old goes away.
if (-not $SkipStrataCheck) {
    try {
        $r = Invoke-RestMethod -Uri $StrataUrl -TimeoutSec 10
        $ids = @($r.data | ForEach-Object { $_.id }) -join ', '
        Log "[ok]   Strata answers at $StrataUrl : $ids"
    } catch {
        Log "[STOP] Strata does not answer at $StrataUrl. Open the Strata app and load Qwen4-35B-A3B first."
        $stop = $true
    }
}

# 2. AnythingLLM must already use Strata (Generic OpenAI) and bge-m3 for embeddings.
$envFile = Join-Path $env:APPDATA 'anythingllm-desktop\storage\.env'
if (Test-Path -LiteralPath $envFile) {
    $t = Get-Content -LiteralPath $envFile -Raw
    $prov = if ($t -match "(?m)^LLM_PROVIDER='?([^'\r\n]+)") { $Matches[1] } else { '?' }
    $embE = if ($t -match "(?m)^EMBEDDING_ENGINE='?([^'\r\n]+)") { $Matches[1] } else { '?' }
    $embM = if ($t -match "(?m)^EMBEDDING_MODEL_PREF='?([^'\r\n]+)") { $Matches[1] } else { '?' }
    Log "[info] AnythingLLM: LLM provider=$prov, embedder=$embE / $embM"
    if ($prov -eq 'ollama' -and -not $Force) {
        Log "[STOP] AnythingLLM still uses Ollama for chat. Switch it to Generic OpenAI (Strata) first."
        $stop = $true
    }
    if ($embE -ne 'ollama' -or $embM -notmatch '^bge-m3') {
        Log "[warn] The embedder is not Ollama bge-m3. Removing models will not touch it, but check document search afterwards."
    }
} else {
    Log "[warn] AnythingLLM settings file not found ($envFile). Check by hand: LLM = Generic OpenAI (Strata), embedder = Ollama bge-m3."
}
Log "[note] Each AnythingLLM workspace can have its own model. Any workspace still set to an Ollama chat model must be switched to the system default."

# 3. Ollama models: keep bge-m3, remove only the known old chat models.
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Log "[STOP] ollama command not found. Ollama must stay installed for bge-m3."
    $stop = $true
} else {
    $ErrorActionPreference = 'Continue'; $out = & ollama list 2>&1; $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE -ne 0) {
        Log "[STOP] 'ollama list' failed. Start Ollama (Start menu) and run this again."
        $stop = $true
    } else {
        $names = @()
        foreach ($line in ($out | Select-Object -Skip 1)) {
            $s = "$line".Trim()
            if ($s) { $names += ($s -split '\s+')[0] }
        }
        if ($names -notcontains 'bge-m3:latest') {
            Log "[STOP] bge-m3:latest is not in Ollama. Document search needs it; nothing will be removed."
            $stop = $true
        }
        foreach ($n in $names) {
            if ($keepModels -contains $n) { Log "[keep] Ollama model $n (embeddings for AnythingLLM)" }
            elseif ($removeModels -contains $n) { Log "[del]  Ollama model $n"; $planModels += $n }
            else { Log "[keep] Ollama model $n (not on the known list, left alone)" }
        }
    }
}

# 4. User environment variables left over from the Ollama tuning and the old Claude Code link.
foreach ($n in $removeEnv) {
    $v = [Environment]::GetEnvironmentVariable($n, 'User')
    if ($null -ne $v) { Log "[del]  user variable $n=$v"; $planEnv += $n }
}
$base = [Environment]::GetEnvironmentVariable('ANTHROPIC_BASE_URL', 'User')
if ($base -and $base -match ':11434') {
    foreach ($k in [Environment]::GetEnvironmentVariables('User').Keys) {
        if ("$k" -like 'ANTHROPIC_*') { Log "[del]  user variable $k (old Claude Code -> Ollama link)"; $planEnv += "$k" }
    }
} elseif ($base) {
    Log "[keep] user variable ANTHROPIC_BASE_URL=$base (does not point at Ollama)"
}

# 5. Old download folders (llama.cpp, GGUF files from the earlier guides).
foreach ($f in $OldFolders) {
    if (-not (Test-Path -LiteralPath $f -PathType Container)) { continue }
    $full = (Resolve-Path -LiteralPath $f).Path.TrimEnd('\')
    $depth = ($full -split '\\').Count
    if ($depth -lt 2 -or $full -match '(?i)strata|anythingllm|\\\.ollama|\\Windows|\\Program Files|\\Users$') {
        Log "[skip] $full (protected path)"; continue
    }
    $bytes = (Get-ChildItem -LiteralPath $full -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    Log ("[del]  folder {0}  ({1:N1} GB)" -f $full, ($bytes / 1e9))
    $planFolders += $full
}

Log ("Plan: {0} model(s), {1} variable(s), {2} folder(s)." -f $planModels.Count, $planEnv.Count, $planFolders.Count)
if ($stop) { Log "Stopped before changing anything. Fix the [STOP] lines and run again."; Log "Log: $log"; exit 1 }
if (-not $Apply) { Log "CHECK ONLY. Nothing was changed. To carry out this plan, run the same command with -Apply."; Log "Log: $log"; exit 0 }

# ---- APPLY ----
$fail = 0
foreach ($n in $planModels) {
    # PS 5.1: with ErrorActionPreference=Stop, ollama's stderr lines become terminating errors; read them as text.
    $ErrorActionPreference = 'Continue'
    & ollama rm $n 2>&1 | ForEach-Object { Log "       $_" }
    $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE -eq 0) { Log "[done] removed model $n" } else { Log "[FAIL] could not remove model $n"; $fail++ }
}
foreach ($n in $planEnv) {
    [Environment]::SetEnvironmentVariable($n, $null, 'User')
    Log "[done] removed user variable $n"
}
foreach ($f in $planFolders) {
    try { Remove-Item -LiteralPath $f -Recurse -Force; Log "[done] deleted folder $f" }
    catch { Log "[FAIL] could not delete $f : $($_.Exception.Message)"; $fail++ }
}
Log "--- After ---"
$ErrorActionPreference = 'Continue'
& ollama list 2>&1 | ForEach-Object { Log "       $_" }
$ErrorActionPreference = 'Stop'
Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -gt 0 } | ForEach-Object {
    Log ("       drive {0}: free {1:N1} GB" -f $_.Name, ($_.Free / 1e9))
}
if ($fail -eq 0) { Log "Cleanup finished. Restart Ollama once (tray icon > Quit, then start it) so the removed variables stop applying." }
else { Log "$fail step(s) failed; see the lines marked [FAIL]." ; Log "Log: $log"; exit 2 }
Log "Log: $log"
