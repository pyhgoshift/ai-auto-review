<#
  xlsx2csv.ps1 - Convert every sheet of an .xlsx file to UTF-8 CSV (with BOM).
  Works WITHOUT Microsoft Excel (reads the xlsx zip directly). Original file is never changed.
  Usage: powershell -ExecutionPolicy Bypass -File xlsx2csv.ps1 -Path "C:\work\req.xlsx" [-OutDir "C:\work"]
  Output: <name>__<sheet>.csv per sheet. Limits: formulas -> last saved value; dates -> Excel serial numbers;
          merged cells -> value only in the top-left cell.
#>
param(
  [Parameter(Mandatory = $true)][string]$Path,
  [string]$OutDir = ""
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$full = (Resolve-Path -LiteralPath $Path).Path
if (-not $OutDir) { $OutDir = Split-Path -Parent $full }
if (-not (Test-Path -LiteralPath $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }
$base = [IO.Path]::GetFileNameWithoutExtension($full)

function Read-Entry($zip, [string]$name) {
  $e = $zip.GetEntry($name)
  if (-not $e) { return $null }
  $sr = New-Object IO.StreamReader($e.Open(), [Text.Encoding]::UTF8)
  try { $t = $sr.ReadToEnd() } finally { $sr.Close() }
  $x = New-Object Xml.XmlDocument
  $x.PreserveWhitespace = $true
  $x.LoadXml($t)
  return $x
}
function Text-Of($node) {
  # concatenates all <t> under a node (handles rich text runs)
  $sb = New-Object Text.StringBuilder
  foreach ($t in $node.SelectNodes(".//*[local-name()='t']")) {
    $p = $t.ParentNode
    if ($p -and $p.LocalName -eq 'rPh') { continue }   # skip phonetic runs
    [void]$sb.Append($t.InnerText)
  }
  return $sb.ToString()
}
function Col-Index([string]$ref) {
  $letters = ($ref -replace '[0-9]', '').ToUpper()
  $n = 0
  foreach ($ch in $letters.ToCharArray()) { $n = $n * 26 + ([int][char]$ch - 64) }
  return $n - 1
}
function Csv-Field([string]$v) {
  if ($null -eq $v) { $v = '' }
  return '"' + $v.Replace('"', '""') + '"'
}

$fs = [IO.File]::Open($full, 'Open', 'Read', 'ReadWrite')   # works even while the file is open in Excel
$zip = New-Object IO.Compression.ZipArchive($fs, [IO.Compression.ZipArchiveMode]::Read)
try {
  $shared = New-Object Collections.Generic.List[string]
  $ss = Read-Entry $zip 'xl/sharedStrings.xml'
  if ($ss) { foreach ($si in $ss.DocumentElement.SelectNodes("*[local-name()='si']")) { $shared.Add((Text-Of $si)) } }

  $wb = Read-Entry $zip 'xl/workbook.xml'
  $rels = Read-Entry $zip 'xl/_rels/workbook.xml.rels'
  $relMap = @{}
  foreach ($r in $rels.DocumentElement.SelectNodes("*[local-name()='Relationship']")) { $relMap[$r.GetAttribute('Id')] = $r.GetAttribute('Target') }

  $rNs = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
  $written = @()
  foreach ($sh in $wb.SelectNodes("//*[local-name()='sheet']")) {
    $sheetName = $sh.GetAttribute('name')
    $target = $relMap[$sh.GetAttribute('id', $rNs)]
    if (-not $target) { continue }
    if ($target.StartsWith('/')) { $entry = $target.TrimStart('/') } else { $entry = 'xl/' + $target }
    $x = Read-Entry $zip $entry
    if (-not $x) { continue }

    $lines = New-Object Collections.Generic.List[string]
    $nextRow = 1
    foreach ($row in $x.SelectNodes("//*[local-name()='sheetData']/*[local-name()='row']")) {
      $rn = $row.GetAttribute('r')
      if ($rn) { $rn = [int]$rn; while ($nextRow -lt $rn) { $lines.Add(''); $nextRow++ } }
      $cells = @{}
      $max = -1; $auto = 0
      foreach ($c in $row.SelectNodes("*[local-name()='c']")) {
        $ref = $c.GetAttribute('r')
        if ($ref) { $ci = Col-Index $ref } else { $ci = $auto }
        $auto = $ci + 1
        $t = $c.GetAttribute('t')
        $vNode = $c.SelectSingleNode("*[local-name()='v']")
        $val = ''
        if ($t -eq 's' -and $vNode) { $val = $shared[[int]$vNode.InnerText] }
        elseif ($t -eq 'inlineStr') { $is = $c.SelectSingleNode("*[local-name()='is']"); if ($is) { $val = Text-Of $is } }
        elseif ($t -eq 'b' -and $vNode) { if ($vNode.InnerText -eq '1') { $val = 'TRUE' } else { $val = 'FALSE' } }
        elseif ($vNode) { $val = $vNode.InnerText }
        $cells[$ci] = $val
        if ($ci -gt $max) { $max = $ci }
      }
      $fields = for ($i = 0; $i -le $max; $i++) { Csv-Field $cells[$i] }
      $lines.Add(($fields -join ','))
      $nextRow++
    }
    while ($lines.Count -gt 0 -and $lines[$lines.Count - 1] -eq '') { $lines.RemoveAt($lines.Count - 1) }

    $safe = ($sheetName -replace '[\\/:*?"<>|]', '_')
    $out = Join-Path $OutDir ($base + '__' + $safe + '.csv')
    [IO.File]::WriteAllLines($out, $lines, (New-Object Text.UTF8Encoding($true)))
    $written += $out
    Write-Output ("OK  sheet '" + $sheetName + "'  rows=" + $lines.Count + "  ->  " + $out)
  }
  if ($written.Count -eq 0) { throw 'No sheets found in workbook.' }
} finally {
  $zip.Dispose(); $fs.Dispose()
}
