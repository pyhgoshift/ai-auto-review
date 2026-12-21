# install-opencode.ps1  -  run on the AIR-GAPPED PC (normal user; no admin needed)
#   powershell -ExecutionPolicy Bypass -File D:\STRATA-BUNDLE\7-opencode\install-opencode.ps1
# What it does:
#   1. checks every file against SHA256SUMS-opencode.txt
#   2. copies opencode.exe to %LOCALAPPDATA%\Programs\opencode-local and adds it to the user PATH
#   3. copies the settings to %USERPROFILE%\.config\opencode (an existing opencode.json is backed up)
#   4. sets the offline switches (no update check, no model-list download, no language-server download)
#   5. creates the work folder Documents\AI-Work and a desktop shortcut "AI-Work (OpenCode)"
#   6. checks that Strata answers on 127.0.0.1:47831

$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$app = Join-Path $env:LOCALAPPDATA 'Programs\opencode-local'
$cfg = Join-Path $env:USERPROFILE '.config\opencode'
$work = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'AI-Work'

function Step($n, $t) { Write-Host ''; Write-Host "[$n/6] $t" -ForegroundColor Cyan }

Step 1 'Checking files'
$sums = Join-Path $src 'SHA256SUMS-opencode.txt'
if (-not (Test-Path -LiteralPath $sums)) { throw "Missing $sums" }
$bad = 0
foreach ($line in Get-Content -LiteralPath $sums) {
    if (-not $line.Trim()) { continue }
    $h, $f = $line -split '  ', 2
    if ($f -in @('install-opencode.ps1', 'INSTALL-OpenCode.bat')) { continue }   # the installer may be replaced by a newer copy
    $p = Join-Path $src $f
    if (-not (Test-Path -LiteralPath $p) -or (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() -ne $h) {
        Write-Host "  FAIL $f" -ForegroundColor Red; $bad++
    }
}
if ($bad -gt 0) { throw "$bad file(s) damaged or missing. Copy 7-opencode again from the internet PC." }
Write-Host '  all files OK'

Step 2 'Installing opencode.exe'
$running = Get-Process -Name opencode -ErrorAction SilentlyContinue
if ($running) { throw 'OpenCode is running. Close every OpenCode window and run this again.' }
if (-not (Test-Path -LiteralPath $app)) { New-Item -ItemType Directory -Path $app | Out-Null }
Get-ChildItem -LiteralPath $src -Recurse -File | ForEach-Object { Unblock-File -LiteralPath $_.FullName -ErrorAction SilentlyContinue }
Copy-Item -LiteralPath (Join-Path $src 'bin\opencode.exe') -Destination (Join-Path $app 'opencode.exe') -Force
Copy-Item -LiteralPath (Join-Path $src 'LICENSE-opencode.txt') -Destination $app -Force
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not $userPath) { $userPath = '' }
if (($userPath -split ';') -notcontains $app) {
    [Environment]::SetEnvironmentVariable('Path', ($userPath.TrimEnd(';') + ';' + $app).TrimStart(';'), 'User')
    Write-Host "  added to user PATH: $app"
}
$env:Path = $env:Path + ';' + $app

Step 3 'Copying settings'
foreach ($d in @($cfg, "$cfg\commands", "$cfg\tools")) { if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Path $d | Out-Null } }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
foreach ($f in @('opencode.json', 'AGENTS.md')) {
    $t = Join-Path $cfg $f
    if (Test-Path -LiteralPath $t) { Copy-Item -LiteralPath $t -Destination "$t.bak-$stamp" -Force; Write-Host "  backup: $t.bak-$stamp" }
    Copy-Item -LiteralPath (Join-Path $src "config\$f") -Destination $t -Force
}
Copy-Item -Path (Join-Path $src 'config\commands\*') -Destination "$cfg\commands" -Force
Copy-Item -Path (Join-Path $src 'config\tools\*') -Destination "$cfg\tools" -Force
Write-Host "  settings: $cfg"

Step 4 'Offline switches'
foreach ($v in @('OPENCODE_DISABLE_AUTOUPDATE', 'OPENCODE_DISABLE_MODELS_FETCH', 'OPENCODE_DISABLE_LSP_DOWNLOAD')) {
    [Environment]::SetEnvironmentVariable($v, '1', 'User')
    Set-Item -Path "Env:$v" -Value '1'
    Write-Host "  $v=1"
}
# Own history database: an opencode.db left by another OpenCode version stops startup
# ("Database is not empty and has no session table").
[Environment]::SetEnvironmentVariable('OPENCODE_DB', 'opencode-airgap.db', 'User')
$env:OPENCODE_DB = 'opencode-airgap.db'
Write-Host '  OPENCODE_DB=opencode-airgap.db'

Step 5 'Work folder and desktop shortcut'
if (-not (Test-Path -LiteralPath $work)) { New-Item -ItemType Directory -Path $work | Out-Null }
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'AI-Work (OpenCode).lnk'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($lnk)
$s.TargetPath = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
$s.Arguments = '-NoExit -NoLogo -Command "& ''' + (Join-Path $app 'opencode.exe') + '''"'
$s.WorkingDirectory = $work
$s.Description = 'OpenCode in Documents\AI-Work (local Strata model)'
$s.Save()
Write-Host "  work folder: $work"
Write-Host "  shortcut:    $lnk"

Step 6 'Checking Strata (127.0.0.1:47831)'
try {
    $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:47831/v1/models' -TimeoutSec 5
    if ($r.Content -match 'qwen4-35b-a3b-compact') { Write-Host '  Strata OK, model qwen4-35b-a3b-compact is listed' -ForegroundColor Green }
    else { Write-Host '  Strata answers but qwen4-35b-a3b-compact is not listed: load the model in Strata first.' -ForegroundColor Yellow }
} catch {
    Write-Host '  Strata is not answering. Start Strata and load the model before using OpenCode.' -ForegroundColor Yellow
}
$ErrorActionPreference = 'Continue'   # PS 5.1: any stderr line from a redirected program would otherwise stop the script
$ver = (& (Join-Path $app 'opencode.exe') --version 2>$null) | Select-Object -First 1
$ErrorActionPreference = 'Stop'
Write-Host ''
Write-Host "INSTALLED. OpenCode $ver" -ForegroundColor Green
Write-Host 'Use: put files in Documents\AI-Work, double-click "AI-Work (OpenCode)" on the desktop.'
Write-Host 'Requirements review: type  /req-review <file>.xlsx'
