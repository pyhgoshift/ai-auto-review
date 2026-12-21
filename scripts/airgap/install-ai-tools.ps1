# install-ai-tools.ps1  -  run on the AIR-GAPPED PC as the normal user (no admin needed for the automatic part)
#   powershell -ExecutionPolicy Bypass -File D:\STRATA-BUNDLE\8-ai-tools\install-ai-tools.ps1
# Automatic:  file check, VS Code + extensions + offline settings, Python + document libraries,
#             Pandoc, WinMerge, draw.io, Buzz model files.
# Opens the installer window (click through): GanttProject, Buzz.
# Re-running is safe: finished steps are repeated or skipped.
# Install location: asks for a drive (Enter = C:). Or give it:  -InstallRoot E:\AI-Programs
#   Programs, Python, Pandoc and the Whisper model go there. Settings stay in the user profile on C: (small).

param([switch]$SkipInteractive, [string]$InstallRoot)

$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$defaultProgs = Join-Path $env:LOCALAPPDATA 'Programs'
if (-not $InstallRoot) {
    Write-Host ''
    Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Free } | ForEach-Object { Write-Host ("  {0}:  free {1:N1} GB" -f $_.Name, ($_.Free / 1GB)) }
    Write-Host '  About 5 GB is needed.'
    $d = Read-Host 'Install to which drive? Type a letter (for example E) and Enter, or just Enter for C'
    $d = ($d.Trim().TrimEnd(':', '\')).ToUpper()
    if ($d -and $d -ne 'C') { $InstallRoot = "${d}:\AI-Programs" }
}
if ($InstallRoot) {
    if (-not (Test-Path -LiteralPath ([IO.Path]::GetPathRoot($InstallRoot)))) { throw "Drive of $InstallRoot not found" }
    New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
    $progs = $InstallRoot
} else { $progs = $defaultProgs }
Write-Host "  Installing to $progs" -ForegroundColor Cyan
$report = New-Object Collections.Generic.List[string]
function Step($n, $t) { Write-Host ''; Write-Host "[$n/9] $t" -ForegroundColor Cyan }
function Ok($t) { Write-Host "  OK   $t" -ForegroundColor Green; $report.Add("OK    $t") }
function Warn($t) { Write-Host "  WARN $t" -ForegroundColor Yellow; $report.Add("WARN  $t") }
function Add-UserPath([string]$dir) {
    $p = [Environment]::GetEnvironmentVariable('Path', 'User'); if (-not $p) { $p = '' }
    if (($p -split ';') -notcontains $dir) { [Environment]::SetEnvironmentVariable('Path', ($p.TrimEnd(';') + ';' + $dir).TrimStart(';'), 'User') }
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = $env:Path + ';' + $dir }
}
# Run a program without letting its warnings on stderr stop the script (Windows PowerShell 5.1 turns them into errors)
function Invoke-Quiet([scriptblock]$cmd) {
    $eap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $out = & $cmd 2>&1 | ForEach-Object { "$_" }; return ,@($out) } finally { $ErrorActionPreference = $eap }
}
function First([string]$pattern) { Get-ChildItem -Path $pattern -ErrorAction SilentlyContinue | Select-Object -First 1 }

Step 1 'Checking files'
$sums = Join-Path $src 'SHA256SUMS-tools.txt'
if (-not (Test-Path -LiteralPath $sums)) { throw "Missing $sums" }
$bad = 0
foreach ($line in Get-Content -LiteralPath $sums) {
    if (-not $line.Trim()) { continue }
    $h, $f = $line -split '  ', 2
    if ($f -in @('install-ai-tools.ps1', 'INSTALL-AI-Tools.bat')) { continue }   # the installer may be replaced by a newer copy
    $p = Join-Path $src $f
    if (-not (Test-Path -LiteralPath $p) -or (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() -ne $h) { Write-Host "  FAIL $f" -ForegroundColor Red; $bad++ }
}
if ($bad -gt 0) { throw "$bad file(s) damaged or missing. Copy 8-ai-tools again from the internet PC." }
Get-ChildItem -LiteralPath $src -Recurse -File | ForEach-Object { Unblock-File -LiteralPath $_.FullName -ErrorAction SilentlyContinue }
Ok 'all files match SHA256SUMS-tools.txt'

Step 2 'VS Code'
$vsDir = Join-Path $progs 'Microsoft VS Code'
$code = Join-Path $vsDir 'bin\code.cmd'
if (-not (Test-Path -LiteralPath $code)) {
    # Use a VS Code that is already installed anywhere (per user, all users, or on PATH) instead of adding a second one
    $found = @(
        (Join-Path $defaultProgs 'Microsoft VS Code\bin\code.cmd'),
        (Join-Path $env:ProgramFiles 'Microsoft VS Code\bin\code.cmd'),
        (Join-Path ${env:ProgramFiles(x86)} 'Microsoft VS Code\bin\code.cmd'),
        (Get-Command code.cmd -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source)
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
    if ($found) { $code = $found; Ok "VS Code already installed, using it ($found)" }
}
if (-not (Test-Path -LiteralPath $code)) {
    $p = Start-Process -FilePath (Join-Path $src 'vscode\VSCodeUserSetup-x64.exe') -ArgumentList '/VERYSILENT', '/NORESTART', "/DIR=`"$vsDir`"", '/MERGETASKS=!runcode,addcontextmenufiles,addcontextmenufolders,addtopath' -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "VS Code installer returned $($p.ExitCode)" }
}
if (-not (Test-Path -LiteralPath $code)) { throw "VS Code not found at $code after install" }
Ok "VS Code installed ($code)"

Step 3 'VS Code offline settings'
$userDir = Join-Path $env:APPDATA 'Code\User'
if (-not (Test-Path -LiteralPath $userDir)) { New-Item -ItemType Directory -Path $userDir | Out-Null }
$set = Join-Path $userDir 'settings.json'
$offline = [ordered]@{
    'update.mode' = 'none'; 'update.showReleaseNotes' = $false
    'extensions.autoUpdate' = $false; 'extensions.autoCheckUpdates' = $false; 'extensions.ignoreRecommendations' = $true
    'telemetry.telemetryLevel' = 'off'; 'workbench.enableExperiments' = $false; 'workbench.settings.enableNaturalLanguageSearch' = $false
    'npm.fetchOnlinePackageInfo' = $false; 'git.autofetch' = $false; 'workbench.startupEditor' = 'none'
    'markdown.marp.enableHtml' = $false
}
if (Test-Path -LiteralPath $set) {
    try {
        $cur = Get-Content -LiteralPath $set -Raw -Encoding UTF8 | ConvertFrom-Json
        Copy-Item -LiteralPath $set -Destination "$set.bak-$(Get-Date -Format yyyyMMdd-HHmmss)"
        $h = [ordered]@{}; foreach ($pp in $cur.PSObject.Properties) { $h[$pp.Name] = $pp.Value }
        foreach ($k in $offline.Keys) { $h[$k] = $offline[$k] }
        $offline = $h
    } catch { Warn "existing settings.json could not be read (comments?). Left as is; add the offline settings by hand."; $offline = $null }
}
if ($offline) { [IO.File]::WriteAllText($set, ($offline | ConvertTo-Json -Depth 10), (New-Object Text.UTF8Encoding($false))); Ok 'updates, telemetry and online lookups turned off' }
$argv = Join-Path $env:USERPROFILE '.vscode\argv.json'
if (-not (Test-Path -LiteralPath $argv)) {
    New-Item -ItemType Directory -Path (Split-Path $argv) -Force | Out-Null
    [IO.File]::WriteAllText($argv, "{`n  `"locale`": `"ko`"`n}`n", (New-Object Text.UTF8Encoding($false)))
    Ok 'Korean user interface selected'
} else {
    $txt = [IO.File]::ReadAllText($argv)
    if ($txt -match '"locale"') { Ok "Korean UI: argv.json already has a locale (left as is)" }
    else {
        Copy-Item -LiteralPath $argv -Destination "$argv.bak-$(Get-Date -Format yyyyMMdd-HHmmss)"
        $i = $txt.IndexOf('{')
        if ($i -ge 0) {
            [IO.File]::WriteAllText($argv, $txt.Substring(0, $i + 1) + "`n`t`"locale`": `"ko`"," + $txt.Substring($i + 1), (New-Object Text.UTF8Encoding($false)))
            Ok 'Korean user interface selected (added to existing argv.json)'
        } else { Warn "$argv could not be read: to get the Korean UI, add  `"locale`": `"ko`"  to it" }
    }
}

Step 4 'VS Code extensions'
foreach ($v in Get-ChildItem -LiteralPath (Join-Path $src 'vscode\extensions') -Filter *.vsix | Sort-Object Name) {
    $null = Invoke-Quiet { & $code --install-extension $v.FullName --force }
    if ($LASTEXITCODE -eq 0) { Ok "extension $($v.BaseName)" } else { Warn "extension $($v.BaseName) failed (exit $LASTEXITCODE)" }
}

Step 5 'Python and document libraries'
$py = Join-Path $progs 'ai-python'
if (-not (Test-Path -LiteralPath "$py\python.exe")) { Copy-Item -LiteralPath (Join-Path $src 'python\runtime') -Destination $py -Recurse }
$pipOut = Invoke-Quiet { & "$py\python.exe" -m pip install --disable-pip-version-check -q --no-index --find-links (Join-Path $src 'python\wheels') -r (Join-Path $src 'python\requirements.txt') }
if ($LASTEXITCODE -ne 0) { $pipOut | Select-Object -Last 15 | ForEach-Object { Write-Host "  $_" } }
if ($LASTEXITCODE -ne 0) { throw 'pip install from the USB wheels failed' }
Add-UserPath $py; Add-UserPath "$py\Scripts"
$ver = (Invoke-Quiet { & "$py\python.exe" -c "import markitdown, openpyxl, docx, pptx, pandas, matplotlib, sys; print(sys.version.split()[0])" }) | Select-Object -Last 1
Ok "Python $ver with markitdown, openpyxl, python-docx, python-pptx, pandas, matplotlib ($py)"

Step 6 'Pandoc'
$pz = First (Join-Path $src 'pandoc\pandoc-*-windows-x86_64.zip')
$pd = Join-Path $progs 'pandoc'
if (Test-Path -LiteralPath $pd) { Remove-Item -LiteralPath $pd -Recurse -Force }
$tmp = Join-Path $env:TEMP 'pandoc-x'; if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
Expand-Archive -LiteralPath $pz.FullName -DestinationPath $tmp
Move-Item -LiteralPath (First "$tmp\pandoc-*").FullName -Destination $pd
Remove-Item -LiteralPath $tmp -Recurse -Force
Add-UserPath $pd
Ok ("Pandoc " + ((& "$pd\pandoc.exe" --version | Select-Object -First 1) -replace '^pandoc\s+', ''))

Step 7 'WinMerge and draw.io (silent, per user)'
$wm = First (Join-Path $src 'winmerge\WinMerge-*-PerUser-Setup.exe')
$p = Start-Process -FilePath $wm.FullName -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-', "/DIR=`"$(Join-Path $progs 'WinMerge')`"" -Wait -PassThru
if ($p.ExitCode -eq 0) { Ok 'WinMerge' } else { Warn "WinMerge installer returned $($p.ExitCode): run $($wm.Name) by hand" }
$dio = First (Join-Path $src 'drawio\draw.io-*-windows-installer.exe')
$dioArgs = '/S'; if ($InstallRoot) { $dioArgs = "/S /D=$(Join-Path $progs 'draw.io')" }   # /D= must be last and unquoted
$p = Start-Process -FilePath $dio.FullName -ArgumentList $dioArgs -Wait -PassThru
if ($p.ExitCode -eq 0) { Ok 'draw.io' } else { Warn "draw.io installer returned $($p.ExitCode): run $($dio.Name) by hand" }

Step 8 'Buzz model files'
$cacheSrc = Join-Path $src 'buzz\cache'
$cacheDst = Join-Path $env:LOCALAPPDATA 'Buzz\Buzz\Cache'
if ($InstallRoot) {
    $cacheDst = Join-Path $progs 'Buzz-models'
    [Environment]::SetEnvironmentVariable('BUZZ_MODEL_ROOT', $cacheDst, 'User')   # Buzz reads its models from here
}
if (Test-Path -LiteralPath $cacheSrc) {
    New-Item -ItemType Directory -Path $cacheDst -Force | Out-Null
    & robocopy.exe $cacheSrc $cacheDst /E /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { Warn "copying the Whisper model failed (robocopy $LASTEXITCODE)" } else { Ok "Whisper model copied to $cacheDst" }
} else { Warn 'buzz\cache not on the USB: Buzz will have no speech model' }

Step 9 'Installers that need clicks'
if ($SkipInteractive) { Warn 'skipped GanttProject and Buzz installers (-SkipInteractive)' }
else {
    foreach ($pat in @('ganttproject\ganttproject-*.exe', 'buzz\Buzz-*-windows.exe')) {
        $f = First (Join-Path $src $pat)
        Write-Host "  Opening $($f.Name): finish its window (choose 'for me only' if asked). This script waits." -ForegroundColor Yellow
        if ($InstallRoot) { Write-Host "  When it asks for a folder, change the drive to: $progs" -ForegroundColor Yellow }
        $p = Start-Process -FilePath $f.FullName -Wait -PassThru
        if ($p.ExitCode -eq 0) { Ok $f.BaseName } else { Warn "$($f.Name) returned $($p.ExitCode) (cancelled or needs an administrator)" }
    }
}

$log = Join-Path $env:USERPROFILE ("ai-tools-install-" + (Get-Date -Format yyyyMMdd-HHmmss) + '.txt')
Set-Content -LiteralPath $log -Value $report -Encoding UTF8
Write-Host ''
$w = @($report | Where-Object { $_ -like 'WARN*' }).Count
if ($w -eq 0) { Write-Host 'INSTALLED. All steps OK.' -ForegroundColor Green } else { Write-Host "INSTALLED with $w warning(s). See above." -ForegroundColor Yellow }
Write-Host "Report: $log"
Write-Host 'Close this window and open a new one so the PATH changes apply.'
