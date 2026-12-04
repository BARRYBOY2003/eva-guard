# Finish the report and the slide deck with Microsoft Office (Windows only).
#
#   report/rapport.docx      -> table of contents filled, fonts embedded, report/rapport.pdf
#   report/presentation.pptx -> fonts embedded (Poppins), report/presentation.pdf
#
# Run after scripts/build_report.py and scripts/build_slides.py:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts/export_docs.ps1
#
# -Log <file> writes a timestamp after each Office step (useful if Word or
# PowerPoint stalls in the background).
param([switch]$SkipReport, [switch]$SkipSlides, [string]$Log = "")

$ErrorActionPreference = "Stop"
# Paths handed to Office COM must be plain [string]s. A Join-Path result is a
# PSObject-wrapped string: SaveAs2 / SaveAs then receive it as an IDispatch and
# Word and PowerShell spin forever calling each other.
[string]$report = Join-Path (Split-Path -Parent $PSScriptRoot) "report"

function Write-Step([string]$msg) {
    if ($Log) { "$(Get-Date -Format HH:mm:ss) $msg" | Out-File -Append -Encoding utf8 $Log }
}

function Get-Bgr([string]$hex) {
    # Office COM colours are 0x00BBGGRR
    $r = [Convert]::ToInt32($hex.Substring(1, 2), 16)
    $g = [Convert]::ToInt32($hex.Substring(3, 2), 16)
    $b = [Convert]::ToInt32($hex.Substring(5, 2), 16)
    return $r + 256 * $g + 65536 * $b
}

$failed = $false

if (-not $SkipReport) {
    [string]$docx = Join-Path $report "rapport.docx"
    [string]$pdf = Join-Path $report "rapport.pdf"
    $pages = 0
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    Write-Step "word started"
    try {
        # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles
        $doc = $word.Documents.Open($docx, $false, $false, $false)
        Write-Step "report opened"
        # TOC 1 / TOC 2 (wdStyleTOC1 = -20, wdStyleTOC2 = -21), language-independent
        $toc1 = $doc.Styles.Item(-20)
        $toc1.Font.Name = "Segoe UI Semibold"
        $toc1.Font.Size = 10.5
        $toc1.Font.Color = Get-Bgr "#0F1417"
        $toc1.ParagraphFormat.SpaceBefore = 7
        $toc1.ParagraphFormat.SpaceAfter = 2
        $toc2 = $doc.Styles.Item(-21)
        $toc2.Font.Name = "Segoe UI"
        $toc2.Font.Size = 9.5
        $toc2.Font.Color = Get-Bgr "#5B6770"
        $toc2.ParagraphFormat.SpaceBefore = 0
        $toc2.ParagraphFormat.SpaceAfter = 1
        for ($i = 1; $i -le $doc.TablesOfContents.Count; $i++) { $doc.TablesOfContents.Item($i).Update() }
        $doc.Fields.Update() | Out-Null
        Write-Step "toc and fields updated"
        $doc.EmbedTrueTypeFonts = $true
        $doc.Save()
        Write-Step "report saved"
        $pages = $doc.ComputeStatistics(2)   # wdStatisticPages
        Write-Step "report paginated: $pages pages"
        # wdFormatPDF = 17 (ExportAsFixedFormat with bookmark options can hang headless)
        $doc.SaveAs2($pdf, 17)
        Write-Step "report pdf written"
        $doc.Close(0)
    } catch {
        $failed = $true
        Write-Step "report error: $_"
        Write-Warning "rapport : $_"
    } finally {
        $word.Quit()
        [System.Runtime.Interopservices.Marshal]::ReleaseComObject($word) | Out-Null
        Write-Step "word closed"
    }
    if (-not $failed) { "rapport : $pages pages -> $pdf" }
}

if (-not $SkipSlides) {
    [string]$pptx = Join-Path $report "presentation.pptx"
    [string]$pdf = Join-Path $report "presentation.pdf"
    # SaveAs onto the deck's own open path is silently ignored, so the copy with
    # embedded fonts goes to a temporary file that replaces the deck once closed
    [string]$tmp = Join-Path $report "presentation.embed.pptx"
    $slides = 0
    $app = New-Object -ComObject PowerPoint.Application
    Write-Step "powerpoint started"
    try {
        # FileName, ReadOnly, Untitled, WithWindow
        $pres = $app.Presentations.Open($pptx, $false, $false, $false)
        Write-Step "deck opened"
        $slides = $pres.Slides.Count
        $pres.SaveAs($tmp, 24, -1)       # ppSaveAsOpenXMLPresentation, embed TrueType fonts
        Write-Step "deck saved with fonts"
        $pres.SaveAs($pdf, 32)           # ppSaveAsPDF
        Write-Step "deck pdf written"
        $pres.Close()
        Move-Item -Force $tmp $pptx
        Write-Step "deck replaced"
    } catch {
        $failed = $true
        Write-Step "deck error: $_"
        Write-Warning "presentation : $_"
    } finally {
        $app.Quit()
        [System.Runtime.Interopservices.Marshal]::ReleaseComObject($app) | Out-Null
        Write-Step "powerpoint closed"
    }
    if (-not $SkipSlides -and $slides -gt 0 -and -not $failed) { "presentation : $slides slides -> $pdf" }
}

if ($failed) { exit 1 }
