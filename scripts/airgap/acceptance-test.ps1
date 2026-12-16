# acceptance-test.ps1
# Post-install acceptance test for the local LLM package, run on the customer PC with the customer
# watching. READ ONLY except for the report file it writes next to itself.
#
# Before running: open Strata, load the model (status "loaded"), start Ollama.
#   powershell -ExecutionPolicy Bypass -File acceptance-test.ps1
#
# Tests
#   T1 Strata API answers and lists the model
#   T2 Strata writes a Korean answer (speed measured)
#   T3 Ollama answers and has bge-m3
#   T4 bge-m3 turns text into a 1024-number vector (document search works)
#   T5 AnythingLLM is installed
#   T6 The PC cannot reach the internet (information only: proves nothing leaves the PC)

param(
    [string]$StrataBase = 'http://127.0.0.1:47831/v1',
    [string]$OllamaBase = 'http://127.0.0.1:11434',
    [string]$Model = 'qwen4-35b-a3b-compact',
    [string]$EmbedModel = 'bge-m3',
    [double]$MinTokPerSec = 10
)

$ErrorActionPreference = 'Continue'
$here = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$report = Join-Path $here ("acceptance-{0}.txt" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
$rows = New-Object System.Collections.ArrayList
function Rec([string]$id, [string]$name, [bool]$ok, [string]$detail) {
    [void]$rows.Add([pscustomobject]@{ Id = $id; Name = $name; Result = $(if ($ok) { 'PASS' } else { 'FAIL' }); Detail = $detail })
    Write-Host ("[{0}] {1} {2}: {3}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $id, $name, $detail) -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' })
}
function Info([string]$id, [string]$name, [string]$detail) {
    [void]$rows.Add([pscustomobject]@{ Id = $id; Name = $name; Result = 'INFO'; Detail = $detail })
    Write-Host ("[INFO] {0} {1}: {2}" -f $id, $name, $detail) -ForegroundColor Gray
}
function PostJson([string]$url, $obj, [int]$timeout) {
    $json = $obj | ConvertTo-Json -Depth 6 -Compress
    $bytes = [Text.Encoding]::UTF8.GetBytes($json)
    # Windows PowerShell 5.1 mis-decodes UTF-8 replies without a charset, so decode the raw bytes ourselves.
    $resp = Invoke-WebRequest -Uri $url -Method Post -Body $bytes -ContentType 'application/json; charset=utf-8' -TimeoutSec $timeout -UseBasicParsing
    [Text.Encoding]::UTF8.GetString($resp.RawContentStream.ToArray()) | ConvertFrom-Json
}

Write-Host "== Acceptance test  $(Get-Date) ==" -ForegroundColor Cyan

# T1
$modelOk = $false
try {
    $m = Invoke-RestMethod -Uri "$StrataBase/models" -TimeoutSec 15
    $ids = @($m.data | ForEach-Object { $_.id })
    $modelOk = $ids -contains $Model
    Rec 'T1' 'Strata API + model' $modelOk ("models: " + $(if ($ids.Count) { $ids -join ', ' } else { '(none - press Load in Strata)' }))
} catch { Rec 'T1' 'Strata API + model' $false "no answer at $StrataBase (is Strata open?) $($_.Exception.Message)" }

# T2  (Korean prompt built from code points so this file stays ASCII)
if ($modelOk) {
    $ko = -join ([char[]](0xB300,0xD55C,0xBBFC,0xAD6D,0xC758,0x20,0xC218,0xB3C4,0xB294,0x3F,0x20,0xD55C,0x20,0xBB38,0xC7A5,0xC73C,0xB85C,0x20,0xB2F5,0xD558,0xC138,0xC694,0x2E))
    $body = @{ model = $Model; messages = @(@{ role = 'user'; content = $ko }); max_tokens = 300; temperature = 0.2; reasoning_effort = 'low'; stream = $false }
    try {
        $sw = [Diagnostics.Stopwatch]::StartNew()
        $r = PostJson "$StrataBase/chat/completions" $body 300
        $sw.Stop()
        $text = [string]$r.choices[0].message.content
        $tok = [int]$r.usage.completion_tokens
        $sec = [math]::Round($sw.Elapsed.TotalSeconds, 1)
        $tps = [math]::Round($tok / [math]::Max($sw.Elapsed.TotalSeconds, 0.001), 1)
        $hasHangul = $text -match '[\uAC00-\uD7A3]'
        $hasSeoul = $text.Contains([string](-join ([char[]](0xC11C,0xC6B8))))
        Rec 'T2' 'Korean answer' ($hasHangul -and $hasSeoul) ("{0} tokens in {1}s; answer: {2}" -f $tok, $sec, ($text -replace '\s+', ' ').Trim())
        Rec 'T2b' 'Speed (end to end)' ($tps -ge $MinTokPerSec) ("{0} tokens/s (minimum {1}); includes prompt reading, so true writing speed is higher" -f $tps, $MinTokPerSec)
    } catch { Rec 'T2' 'Korean answer' $false $_.Exception.Message }
} else { Rec 'T2' 'Korean answer' $false 'skipped: model not loaded (T1)' }

# T3
$embedOk = $false
try {
    $t = Invoke-RestMethod -Uri "$OllamaBase/api/tags" -TimeoutSec 15
    $names = @($t.models | ForEach-Object { $_.name })
    $embedOk = @($names | Where-Object { $_ -like "$EmbedModel*" }).Count -gt 0
    Rec 'T3' 'Ollama + bge-m3' $embedOk ("models: " + ($names -join ', '))
} catch { Rec 'T3' 'Ollama + bge-m3' $false "no answer at $OllamaBase (start Ollama from the Start menu) $($_.Exception.Message)" }

# T4
if ($embedOk) {
    try {
        $e = PostJson "$OllamaBase/api/embed" @{ model = $EmbedModel; input = 'acceptance test' } 120
        $dim = @($e.embeddings[0]).Count
        Rec 'T4' 'Embedding (document search)' ($dim -eq 1024) "vector length $dim (expected 1024)"
    } catch { Rec 'T4' 'Embedding (document search)' $false $_.Exception.Message }
} else { Rec 'T4' 'Embedding (document search)' $false 'skipped: bge-m3 missing (T3)' }

# T5
$allm = @("$env:LOCALAPPDATA\Programs\AnythingLLM\AnythingLLM.exe", "$env:LOCALAPPDATA\Programs\anythingllm-desktop\AnythingLLM.exe",
          "$env:ProgramFiles\AnythingLLM\AnythingLLM.exe") | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
Rec 'T5' 'AnythingLLM installed' ([bool]$allm) $(if ($allm) { $allm } else { 'not found in the usual folders (check by hand if installed elsewhere)' })
Info 'T5b' 'AnythingLLM manual check' 'Ask one question about an uploaded document; the answer must show a source citation. Tick on the paper form.'

# T6
try {
    $tcp = New-Object Net.Sockets.TcpClient
    $iar = $tcp.BeginConnect('github.com', 443, $null, $null)
    $online = $iar.AsyncWaitHandle.WaitOne(4000) -and $tcp.Connected
    $tcp.Close()
} catch { $online = $false }
Info 'T6' 'Internet reachable' $(if ($online) { 'YES - this PC can reach the internet; tell the customer security officer' } else { 'no (as expected on an air-gapped PC)' })

# Summary
$fails = @($rows | Where-Object Result -eq 'FAIL').Count
$verdict = if ($fails) { 'NOT ACCEPTED' } else { 'ACCEPTED' }
Write-Host ''
Write-Host "== RESULT: $verdict  (FAIL $fails) ==" -ForegroundColor $(if ($fails) { 'Red' } else { 'Green' })
$lines = @('Acceptance test report', "Date: $(Get-Date -Format 'yyyy-MM-dd HH:mm')", "Strata: $StrataBase  model: $Model", "Ollama: $OllamaBase  embed: $EmbedModel", '')
$lines += $rows | ForEach-Object { "[{0}] {1} {2}: {3}" -f $_.Result, $_.Id, $_.Name, $_.Detail }
$lines += @('', "RESULT: $verdict  (FAIL $fails)", '', 'Vendor: ____________ (sign)    Customer: ____________ (sign)')
Set-Content -LiteralPath $report -Value $lines -Encoding UTF8
Write-Host "Report saved: $report"
