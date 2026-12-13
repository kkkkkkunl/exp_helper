param([Parameter(Mandatory)][string]$JobPath)
$ErrorActionPreference = 'Stop'
$jobData = Get-Content -LiteralPath $JobPath -Encoding UTF8 -Raw | ConvertFrom-Json
function Add-DeskTextBox($slide,$value,$x,$y,$width,$height,$size) {
    $shape = $slide.Shapes.AddTextbox(1,$x,$y,$width,$height)
    $shape.TextFrame.WordWrap = -1
    $shape.TextFrame.AutoSize = 0
    $shape.TextFrame.TextRange.Text = [string]$value
    $shape.TextFrame.TextRange.Font.Name = 'Microsoft YaHei'
    $shape.TextFrame.TextRange.Font.Size = $size
    $shape.TextFrame.TextRange.Font.Color.RGB = 5067811
    if ($shape.TextFrame.TextRange.BoundHeight -gt $height) { throw 'Text exceeds overview. Shorten the selected overview.' }
}
if ($jobData.format -eq 'pptx') {
    $app = New-Object -ComObject PowerPoint.Application
    $deck = $null
    try {
        $deck = $app.Presentations.Add(0)
        if ($jobData.template) { $deck.ApplyTemplate([string]$jobData.template) }
        $deck.PageSetup.SlideWidth = 960
        $deck.PageSetup.SlideHeight = 540
        $slide = $deck.Slides.Add(1,12)
        Add-DeskTextBox $slide $jobData.title 45 30 870 60 30
        Add-DeskTextBox $slide $jobData.identity 45 93 870 40 14
        Add-DeskTextBox $slide $jobData.purpose 45 152 870 115 19
        Add-DeskTextBox $slide $jobData.method 45 279 870 220 19
        foreach($result in $jobData.results) {
            $slide = $deck.Slides.Add($deck.Slides.Count+1,12)
            Add-DeskTextBox $slide $result.title 45 25 870 60 28
            if ($result.image) {
                $pic = $slide.Shapes.AddPicture([string]$result.image,0,-1,0,0,-1,-1)
                $pic.LockAspectRatio = -1
                if ($pic.Width -gt 850) { $pic.Width = 850 }
                if ($pic.Height -gt 380) { $pic.Height = 380 }
                $pic.Left = (960 - $pic.Width)/2
                $pic.Top = 90 + (380 - $pic.Height)/2
                Add-DeskTextBox $slide $result.caption 45 477 870 48 13
            } else {
                Add-DeskTextBox $slide $result.caption 45 120 870 360 19
            }
        }
        $deck.SaveAs([string]$jobData.output,24)
    } finally {
        if ($deck) { $deck.Saved = -1; $deck.Close() }
    }
} else {
    $word = New-Object -ComObject Word.Application
    $doc = $null
    try {
        $word.Visible = $false
        $word.DisplayAlerts = 0
        $doc = $word.Documents.Add()
        $doc.PageSetup.PaperSize = 7
        $doc.PageSetup.LeftMargin = 52
        $doc.PageSetup.RightMargin = 52
        $doc.PageSetup.TopMargin = 60
        $doc.PageSetup.BottomMargin = 60
        $doc.Sections.Item(1).Headers.Item(1).Range.Text = [string]$jobData.header
        $footer = $doc.Sections.Item(1).Footers.Item(1)
        $footer.Range.Text = [string]$jobData.footer
        $null = $footer.PageNumbers.Add(2,$true)
        $sel = $word.Selection
        foreach ($row in $jobData.blocks) {
            if ($row.kind -eq 'break') { $sel.InsertBreak(7); continue }
            if ($row.kind -eq 'table') {
                $table = $doc.Tables.Add($sel.Range,$row.rows.Count,$row.cols)
                $table.Borders.Enable = 1
                $table.Rows.Item(1).HeadingFormat = -1
                for ($r=0; $r -lt $row.rows.Count; $r++) {
                    for ($c=0; $c -lt $row.rows[$r].Count; $c++) {
                        $table.Cell($r+1,$c+1).Range.Text = [string]$row.rows[$r][$c]
                    }
                }
                $table.AutoFitBehavior(2)
                $null = $sel.EndKey(6)
                $sel.TypeParagraph()
            } elseif ($row.kind -eq 'image') {
                $img = $sel.InlineShapes.AddPicture([string]$row.path,$false,$true)
                $img.LockAspectRatio = -1
                if ($img.Width -gt 470) { $img.Width = 470 }
                if ($img.Height -gt 650) { $img.Height = 650 }
                $sel.TypeParagraph()
            } else {
                $sel.Font.Name = 'Microsoft YaHei'
                $sel.Font.Size = [int]$row.size
                $sel.Font.Bold = [int]$row.bold
                $sel.TypeText([string]$row.text)
                $sel.TypeParagraph()
            }
        }
        if ($jobData.format -eq 'pdf') {
            $doc.ExportAsFixedFormat([string]$jobData.output,17)
        } else { $doc.SaveAs2([string]$jobData.output,16) }
    } finally {
        if ($doc) { $doc.Close(0) }
        $word.Quit()
    }
}
