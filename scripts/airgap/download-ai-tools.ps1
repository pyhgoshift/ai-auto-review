# download-ai-tools.ps1
# Adds the AI work tools to the USB bundle (folder 8-ai-tools). They work with the local Strata model now
# and with the GPU-server API later (only the connection address changes):
#   vscode\VSCodeUserSetup-x64.exe     VS Code, per-user installer (no admin)
#   vscode\extensions\*.vsix           Cline (AI agent), Marp (slides), Draw.io, Mermaid, Markmap, Korean UI
#   python\runtime\                    Python 3.13 (official NuGet package, includes pip)
#   python\wheels\*.whl                MarkItDown (Word/PPT/PDF/Excel -> text), openpyxl, python-docx,
#                                      python-pptx, pandas, matplotlib (Windows wheels, offline install)
#   pandoc\pandoc-*.zip                Markdown -> Word (company template)
#   drawio\draw.io-*-installer.exe     diagram app (WBS, org chart, process flow)
#   ganttproject\ganttproject-*.exe    schedule / WBS / Gantt (MS Project XML import/export)
#   winmerge\WinMerge-*-Setup.exe      compare document versions
#   buzz\Buzz-*-windows.exe            meeting recording -> text (Whisper)
#   buzz\cache\                        Whisper large-v3-turbo model for Buzz (about 1.6 GB)
#   INSTALL-AI-Tools.bat               double-click installer (runs install-ai-tools.ps1)
#   SHA256SUMS-tools.txt               hashes for the check on the air-gapped PC
#
# Run on the INTERNET PC (about 3 GB, 10-30 minutes):
#   powershell -ExecutionPolicy Bypass -File download-ai-tools.ps1 -Root F:\STRATA-BUNDLE
# Check the copy on the AIR-GAPPED PC:
#   powershell -ExecutionPolicy Bypass -File D:\STRATA-BUNDLE\download-ai-tools.ps1 -Root D:\STRATA-BUNDLE -VerifyOnly

param(
    [Parameter(Mandatory = $true)][string]$Root,
    [switch]$VerifyOnly,
    [switch]$SkipBuzzModel,
    [string]$PythonVersion = '3.13.17',
    [string]$PandocVersion = '3.15',
    [string]$DrawioVersion = '32.8.8',
    [string]$GanttVersion = '3.4.3400',
    [string]$WinMergeVersion = '2.16.60',
    [string]$BuzzVersion = '1.4.5',
    [string]$WhisperModel = 'large-v3-turbo',
    [string]$RepoRaw = 'https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$dst = Join-Path $Root '8-ai-tools'
$sums = Join-Path $dst 'SHA256SUMS-tools.txt'

function Get-Sha([string]$p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() }

if ($VerifyOnly) {
    if (-not (Test-Path -LiteralPath $sums)) { Write-Host "Missing $sums" -ForegroundColor Red; exit 1 }
    $bad = 0; $n = 0
    foreach ($line in Get-Content -LiteralPath $sums) {
        if (-not $line.Trim()) { continue }
        $h, $f = $line -split '  ', 2
        $p = Join-Path $dst $f
        $ok = (Test-Path -LiteralPath $p) -and ((Get-Sha $p) -eq $h)
        $n++
        if (-not $ok) { $bad++; Write-Host "[FAIL] $f" -ForegroundColor Red }
    }
    if ($bad -eq 0) { Write-Host "AI TOOLS FILES OK ($n files)" -ForegroundColor Green; exit 0 }
    Write-Host "AI TOOLS FILES BAD: $bad of $n. Copy 8-ai-tools again from the internet PC." -ForegroundColor Red; exit 1
}

function Ensure-Dir([string]$d) { if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Path $d | Out-Null } }
function Get-File([string]$url, [string]$out) {
    if (Test-Path -LiteralPath $out) { Write-Host "      (already there) $(Split-Path -Leaf $out)"; return }
    $tmp = "$out.part"
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $tmp
    Move-Item -LiteralPath $tmp -Destination $out -Force
}
function Test-ZipHasEntry([string]$zipPath, [string]$entry) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $z = [IO.Compression.ZipFile]::OpenRead($zipPath)
    try { return [bool]($z.Entries | Where-Object { $_.FullName -eq $entry }) } finally { $z.Dispose() }
}
function Read-ZipText([string]$zipPath, [string]$entry) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $z = [IO.Compression.ZipFile]::OpenRead($zipPath)
    try {
        $e = $z.Entries | Where-Object { $_.FullName -eq $entry } | Select-Object -First 1
        if (-not $e) { return $null }
        $sr = New-Object IO.StreamReader($e.Open(), [Text.Encoding]::UTF8)
        try { return $sr.ReadToEnd() } finally { $sr.Close() }
    } finally { $z.Dispose() }
}

Ensure-Dir $dst
$gh = 'https://github.com'

# 1) VS Code (per-user installer, latest stable; the version is read from the file)
Write-Host '[1/9] VS Code ...'
Ensure-Dir "$dst\vscode"; Ensure-Dir "$dst\vscode\extensions"
$vsc = "$dst\vscode\VSCodeUserSetup-x64.exe"
Get-File 'https://update.code.visualstudio.com/latest/win32-x64-user/stable' $vsc
$vscVer = (Get-Item -LiteralPath $vsc).VersionInfo.ProductVersion
Write-Host "      VS Code $vscVer"

# 2) Extensions (.vsix) from the Visual Studio Marketplace, latest versions downloaded the same day as VS Code
Write-Host '[2/9] VS Code extensions ...'
$exts = @(
    'saoudrizwan.claude-dev',          # Cline: AI agent (reads/writes files in the open folder)
    'marp-team.marp-vscode',           # Marp: Markdown -> slides (PPTX/PDF)
    'hediet.vscode-drawio',            # Draw.io inside VS Code
    'bierner.markdown-mermaid',        # Mermaid diagrams (Gantt, flow) in Markdown preview
    'gera2ld.markmap-vscode',          # Markmap: Markdown -> mind map
    'MS-CEINTL.vscode-language-pack-ko' # Korean user interface
)
$gal = 'https://marketplace.visualstudio.com/_apis/public/gallery/publishers'
$extInfo = @()
foreach ($id in $exts) {
    $pub, $name = $id.Split('.', 2)
    $out = "$dst\vscode\extensions\$id.vsix"
    if (-not (Test-Path -LiteralPath $out)) {
        $tmp = "$out.part"
        $got = $false
        foreach ($u in @("$gal/$pub/vsextensions/$name/latest/vspackage?targetPlatform=win32-x64", "$gal/$pub/vsextensions/$name/latest/vspackage")) {
            try { Invoke-WebRequest -UseBasicParsing -Uri $u -OutFile $tmp; $got = $true; break } catch { }
        }
        if (-not $got) { throw "Could not download extension $id" }
        # The marketplace may send the package gzip-compressed: unpack it so the .vsix is a plain zip
        $b = [IO.File]::ReadAllBytes($tmp)
        if ($b.Length -gt 2 -and $b[0] -eq 0x1F -and $b[1] -eq 0x8B) {
            $in = New-Object IO.MemoryStream(, $b)
            $gz = New-Object IO.Compression.GZipStream($in, [IO.Compression.CompressionMode]::Decompress)
            $ms = New-Object IO.MemoryStream
            $gz.CopyTo($ms); $gz.Close()
            [IO.File]::WriteAllBytes($tmp, $ms.ToArray())
        }
        Move-Item -LiteralPath $tmp -Destination $out -Force
    }
    if (-not (Test-ZipHasEntry $out 'extension/package.json')) { throw "$id.vsix is not a valid extension package. Delete it and run again." }
    $pj = (Read-ZipText $out 'extension/package.json') | ConvertFrom-Json
    $deps = @($pj.extensionDependencies) | Where-Object { $_ }
    foreach ($d in $deps) { if ($exts -notcontains $d) { Write-Host "      WARNING: $id needs $d, which is not in the list" -ForegroundColor Yellow } }
    Write-Host ("      {0} {1}  (needs VS Code {2})" -f $id, $pj.version, $pj.engines.vscode)
    $extInfo += "$id $($pj.version) engines=$($pj.engines.vscode)"
}

# 3) Python (official NuGet package: full CPython with pip) + wheels for offline install
Write-Host "[3/9] Python $PythonVersion and document libraries ..."
Ensure-Dir "$dst\python"; Ensure-Dir "$dst\python\wheels"
$nupkg = "$dst\python\python.$PythonVersion.nupkg"
Get-File "https://api.nuget.org/v3-flatcontainer/python/$PythonVersion/python.$PythonVersion.nupkg" $nupkg
$rt = "$dst\python\runtime"
if (-not (Test-Path -LiteralPath "$rt\python.exe")) {
    $x = "$dst\python\_x"
    if (Test-Path -LiteralPath $x) { Remove-Item -LiteralPath $x -Recurse -Force }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($nupkg, $x)
    Move-Item -LiteralPath "$x\tools" -Destination $rt
    Remove-Item -LiteralPath $x -Recurse -Force
}
Remove-Item -LiteralPath $nupkg -Force
$req = @('markitdown[docx,pptx,xlsx,xls,pdf]', 'openpyxl', 'python-docx', 'python-pptx', 'pandas', 'matplotlib')
Set-Content -LiteralPath "$dst\python\requirements.txt" -Value $req -Encoding ASCII
& "$rt\python.exe" -m pip download --disable-pip-version-check -q -d "$dst\python\wheels" --only-binary=:all: -r "$dst\python\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw 'pip download failed' }
Write-Host ("      {0} wheel files" -f (Get-ChildItem "$dst\python\wheels" -Filter *.whl).Count)

# 4) Pandoc
Write-Host "[4/9] Pandoc $PandocVersion ..."
Ensure-Dir "$dst\pandoc"
Get-File "$gh/jgm/pandoc/releases/download/$PandocVersion/pandoc-$PandocVersion-windows-x86_64.zip" "$dst\pandoc\pandoc-$PandocVersion-windows-x86_64.zip"

# 5) draw.io desktop
Write-Host "[5/9] draw.io $DrawioVersion ..."
Ensure-Dir "$dst\drawio"
Get-File "$gh/jgraph/drawio-desktop/releases/download/v$DrawioVersion/draw.io-$DrawioVersion-windows-installer.exe" "$dst\drawio\draw.io-$DrawioVersion-windows-installer.exe"

# 6) GanttProject
Write-Host "[6/9] GanttProject $GanttVersion ..."
Ensure-Dir "$dst\ganttproject"
Get-File "$gh/bardsoftware/ganttproject/releases/download/ganttproject-$GanttVersion/ganttproject-$GanttVersion.exe" "$dst\ganttproject\ganttproject-$GanttVersion.exe"

# 7) WinMerge (per-user setup)
Write-Host "[7/9] WinMerge $WinMergeVersion ..."
Ensure-Dir "$dst\winmerge"
Get-File "$gh/WinMerge/winmerge/releases/download/v$WinMergeVersion/WinMerge-$WinMergeVersion-x64-PerUser-Setup.exe" "$dst\winmerge\WinMerge-$WinMergeVersion-x64-PerUser-Setup.exe"

# 8) Buzz + Whisper model (laid out exactly as Buzz's own model cache, so Buzz finds it offline)
Write-Host "[8/9] Buzz $BuzzVersion and Whisper model ..."
Ensure-Dir "$dst\buzz"
Get-File "$gh/chidiwilliams/buzz/releases/download/v$BuzzVersion/Buzz-$BuzzVersion-windows.exe" "$dst\buzz\Buzz-$BuzzVersion-windows.exe"
if (-not $SkipBuzzModel) {
    $hfLib = "$dst\python\_hf"
    & "$rt\python.exe" -m pip install --disable-pip-version-check -q --target $hfLib huggingface_hub
    if ($LASTEXITCODE -ne 0) { throw 'could not install huggingface_hub for the model download' }
    $cache = "$dst\buzz\cache"
    Ensure-Dir $cache
    $env:PYTHONPATH = $hfLib
    $env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
    $env:HF_HUB_DISABLE_SYMLINKS = '1'
    $env:HF_HUB_DISABLE_XET = '1'      # plain HTTPS from huggingface.co (company proxies often block the Xet host)
    $py = "import huggingface_hub as h; p=h.snapshot_download(repo_id='ggerganov/whisper.cpp', allow_patterns=['ggml-$WhisperModel.bin'], cache_dir=r'$cache'); print(p)"
    & "$rt\python.exe" -c $py
    if ($LASTEXITCODE -ne 0) { throw 'Whisper model download failed' }
    Remove-Item Env:PYTHONPATH
    Remove-Item -LiteralPath $hfLib -Recurse -Force
    $bin = Get-ChildItem -LiteralPath $cache -Recurse -Filter "ggml-$WhisperModel.bin" | Select-Object -First 1
    if (-not $bin) { throw "ggml-$WhisperModel.bin not found in $cache" }
    if ($bin.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'The model was stored as a link, not a file. Run again in a normal (non-OneDrive) folder.' }
    Write-Host ("      model {0:N0} MB" -f ($bin.Length / 1MB))
}

# 9) Installer script, versions and hash list
Write-Host '[9/9] Installer and hashes ...'
Invoke-WebRequest -UseBasicParsing -Uri "$RepoRaw/install-ai-tools.ps1" -OutFile "$dst\install-ai-tools.ps1"
Invoke-WebRequest -UseBasicParsing -Uri "$RepoRaw/INSTALL-AI-Tools.bat" -OutFile "$dst\INSTALL-AI-Tools.bat"
Invoke-WebRequest -UseBasicParsing -Uri "$RepoRaw/download-ai-tools.ps1" -OutFile (Join-Path $Root 'download-ai-tools.ps1')
$ver = @("downloaded $(Get-Date -Format 'yyyy-MM-dd HH:mm')", "VS Code $vscVer") + $extInfo + @(
    "Python $PythonVersion", "Pandoc $PandocVersion", "draw.io $DrawioVersion", "GanttProject $GanttVersion",
    "WinMerge $WinMergeVersion", "Buzz $BuzzVersion", "Whisper model ggml-$WhisperModel")
Set-Content -LiteralPath "$dst\VERSIONS.txt" -Value $ver -Encoding ASCII
$lines = New-Object Collections.Generic.List[string]
Get-ChildItem -LiteralPath $dst -Recurse -File | Where-Object { $_.Name -ne 'SHA256SUMS-tools.txt' } | Sort-Object FullName | ForEach-Object {
    $lines.Add((Get-Sha $_.FullName) + '  ' + $_.FullName.Substring($dst.Length).TrimStart('\'))
}
[IO.File]::WriteAllLines($sums, $lines)
$size = (Get-ChildItem -LiteralPath $dst -Recurse -File | Measure-Object Length -Sum).Sum / 1GB
Write-Host ''
Write-Host ("DONE. 8-ai-tools is ready: {0} files, {1:N2} GB." -f $lines.Count, $size) -ForegroundColor Green
Write-Host 'Air-gapped PC: run  D:\STRATA-BUNDLE\8-ai-tools\install-ai-tools.ps1'
