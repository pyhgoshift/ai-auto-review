<#
  csv2xlsx.ps1 - Convert a UTF-8 CSV file to an .xlsx file. Works WITHOUT Microsoft Excel.
  First row = header (bold, frozen, filtered). All cells are written as text with word wrap.
  Usage: powershell -ExecutionPolicy Bypass -File csv2xlsx.ps1 -Path "C:\work\result.csv" [-Out "C:\work\result.xlsx"] [-SheetName "review"]
#>
param(
  [Parameter(Mandatory = $true)][string]$Path,
  [string]$Out = "",
  [string]$SheetName = "Sheet1",
  [int]$MaxColWidth = 60
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$full = (Resolve-Path -LiteralPath $Path).Path
if (-not $Out) { $Out = [IO.Path]::ChangeExtension($full, '.xlsx') }
$text = [IO.File]::ReadAllText($full, [Text.Encoding]::UTF8)
if ($text.Length -gt 0 -and $text[0] -eq [char]0xFEFF) { $text = $text.Substring(1) }

# --- RFC 4180 CSV parser (quoted fields may contain commas, quotes and line breaks) ---
$rows = New-Object Collections.Generic.List[object]
$row = New-Object Collections.Generic.List[string]
$sb = New-Object Text.StringBuilder
$inQ = $false; $i = 0; $n = $text.Length; $any = $false
while ($i -lt $n) {
  $ch = $text[$i]
  if ($inQ) {
    if ($ch -eq '"') {
      if ($i + 1 -lt $n -and $text[$i + 1] -eq '"') { [void]$sb.Append('"'); $i += 2; continue }
      $inQ = $false; $i++; continue
    }
    [void]$sb.Append($ch); $i++; continue
  }
  if ($ch -eq '"') { $inQ = $true; $any = $true; $i++; continue }
  if ($ch -eq ',') { $row.Add($sb.ToString()); [void]$sb.Clear(); $any = $true; $i++; continue }
  if ($ch -eq "`r") { $i++; continue }
  if ($ch -eq "`n") {
    if ($any -or $sb.Length -gt 0) { $row.Add($sb.ToString()); $rows.Add($row.ToArray()) }
    $row = New-Object Collections.Generic.List[string]; [void]$sb.Clear(); $any = $false; $i++; continue
  }
  [void]$sb.Append($ch); $any = $true; $i++
}
if ($any -or $sb.Length -gt 0) { $row.Add($sb.ToString()); $rows.Add($row.ToArray()) }
if ($rows.Count -eq 0) { throw 'CSV is empty.' }

function Esc([string]$s) {
  if ($null -eq $s) { return '' }
  $s = [regex]::Replace($s, '[\x00-\x08\x0B\x0C\x0E-\x1F]', '')   # characters not allowed in XML
  return [Security.SecurityElement]::Escape($s)
}
function Col-Name([int]$i) {
  $s = ''; $i++
  while ($i -gt 0) { $m = ($i - 1) % 26; $s = [char](65 + $m) + $s; $i = [int][math]::Floor(($i - 1) / 26) }
  return $s
}

$ncol = 0; foreach ($r in $rows) { if ($r.Length -gt $ncol) { $ncol = $r.Length } }
$widths = New-Object int[] $ncol
foreach ($r in $rows) {
  for ($c = 0; $c -lt $r.Length; $c++) {
    $len = 0
    foreach ($line in ($r[$c] -split "`n")) {
      $w = 0; foreach ($chr in $line.ToCharArray()) { if ([int]$chr -gt 0x2E80) { $w += 2 } else { $w += 1 } }
      if ($w -gt $len) { $len = $w }
    }
    if ($len -gt $widths[$c]) { $widths[$c] = $len }
  }
}

$sx = New-Object Text.StringBuilder
[void]$sx.Append('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">')
[void]$sx.Append('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>')
for ($c = 0; $c -lt $ncol; $c++) {
  $w = [math]::Min([math]::Max($widths[$c] + 2, 8), $MaxColWidth)
  [void]$sx.Append('<col min="' + ($c + 1) + '" max="' + ($c + 1) + '" width="' + $w + '" customWidth="1"/>')
}
[void]$sx.Append('</cols><sheetData>')
for ($r = 0; $r -lt $rows.Count; $r++) {
  $style = if ($r -eq 0) { '2' } else { '1' }
  [void]$sx.Append('<row r="' + ($r + 1) + '">')
  $cells = $rows[$r]
  for ($c = 0; $c -lt $cells.Length; $c++) {
    $ref = (Col-Name $c) + ($r + 1)
    [void]$sx.Append('<c r="' + $ref + '" t="inlineStr" s="' + $style + '"><is><t xml:space="preserve">' + (Esc $cells[$c]) + '</t></is></c>')
  }
  [void]$sx.Append('</row>')
}
[void]$sx.Append('</sheetData>')
if ($ncol -gt 0) { [void]$sx.Append('<autoFilter ref="A1:' + (Col-Name ($ncol - 1)) + $rows.Count + '"/>') }
[void]$sx.Append('</worksheet>')

$sheetEsc = Esc (($SheetName -replace '[\\/:*?\[\]]', '_'))
if ($sheetEsc.Length -gt 31) { $sheetEsc = $sheetEsc.Substring(0, 31) }
$parts = [ordered]@{
  '[Content_Types].xml' = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>'
  '_rels/.rels' = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
  'xl/workbook.xml' = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="' + $sheetEsc + '" sheetId="1" r:id="rId1"/></sheets><definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">' + "'" + $sheetEsc + "'" + '!$A$1:$' + (Col-Name ([math]::Max($ncol, 1) - 1)) + '$' + $rows.Count + '</definedName></definedNames></workbook>'
  'xl/_rels/workbook.xml.rels' = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'
  'xl/styles.xml' = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="10"/><name val="Malgun Gothic"/></font><font><b/><sz val="10"/><name val="Malgun Gothic"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFDDEBF7"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right><top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="49" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="49" fontId="1" fillId="2" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'
  'xl/worksheets/sheet1.xml' = $sx.ToString()
}

$tmp = $Out + '.tmp'
if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
$enc = New-Object Text.UTF8Encoding($false)
$fs = [IO.File]::Open($tmp, 'CreateNew')
$zip = New-Object IO.Compression.ZipArchive($fs, [IO.Compression.ZipArchiveMode]::Create)
try {
  foreach ($k in $parts.Keys) {
    $e = $zip.CreateEntry($k, [IO.Compression.CompressionLevel]::Optimal)
    $w = New-Object IO.StreamWriter($e.Open(), $enc)
    try { $w.Write($parts[$k]) } finally { $w.Close() }
  }
} finally { $zip.Dispose(); $fs.Dispose() }
Move-Item -LiteralPath $tmp -Destination $Out -Force
Write-Output ("OK  rows=" + $rows.Count + "  cols=" + $ncol + "  ->  " + $Out)
