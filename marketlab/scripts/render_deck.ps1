# Render a deck with the installed PowerPoint: a PDF, and optionally one PNG per slide for inspection.
param([Parameter(Mandatory)][string]$Pptx, [Parameter(Mandatory)][string]$Pdf, [string]$Png)
$ErrorActionPreference = 'Stop'
$full = (Resolve-Path $Pptx).Path
$pdfPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Pdf)
$app = New-Object -ComObject PowerPoint.Application
$deck = $app.Presentations.Open($full, $true, $false, $false)
try {
    $deck.SaveAs($pdfPath, 32)
    if ($Png) {
        New-Item -ItemType Directory -Force $Png | Out-Null
        foreach ($slide in $deck.Slides) { $slide.Export((Join-Path (Resolve-Path $Png).Path ('slide-{0:d2}.png' -f $slide.SlideIndex)), 'PNG', 1600, 900) }
    }
    "slides=$($deck.Slides.Count)"
}
finally {
    $deck.Close()
    if ($app.Presentations.Count -eq 0) { $app.Quit() }
}
