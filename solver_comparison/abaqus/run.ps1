# Runs the 12 Abaqus jobs with a progress bar, then draws the images and writes ABAQUS_OUTPUT.zip.
# Finished jobs are skipped on a restart. Log files are deleted after each job.
param([string]$Abaqus = 'abaqus', [switch]$NoWindow)
$inv  = [Globalization.CultureInfo]::InvariantCulture
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$work = Join-Path $root 'work'
$zip  = Join-Path $root 'ABAQUS_OUTPUT.zip'

# A click in the window would pause the output (QuickEdit). Switch that off for this window only.
try {
    $k = Add-Type -Name ConsoleMode -Namespace Win32 -PassThru -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern IntPtr GetStdHandle(int n);
[DllImport("kernel32.dll")] public static extern bool GetConsoleMode(IntPtr h, out uint m);
[DllImport("kernel32.dll")] public static extern bool SetConsoleMode(IntPtr h, uint m);
'@
    $h = $k::GetStdHandle(-10); $m = [uint32]0
    if ($k::GetConsoleMode($h, [ref]$m)) { $null = $k::SetConsoleMode($h, [uint32](([int64]$m -bor 0xC0) - 0x40)) }
} catch { }

$clock = [Diagnostics.Stopwatch]::StartNew()
$startShare = 0.0

function Show-Bar([double]$share, [string]$text) {
    $share = [Math]::Max(0.0, [Math]::Min(1.0, $share))
    $left = ''
    $gain = $share - $script:startShare
    if ($gain -gt 0.03 -and $share -lt 1) {
        $sec = $clock.Elapsed.TotalSeconds * (1 - $share) / $gain
        $left = if ($sec -lt 60) { 'under 1 min left' } else { 'about {0} min left' -f [Math]::Ceiling($sec / 60) }
    }
    $pct = [int][Math]::Floor(100 * $share + 1e-9)
    $bar = ('#' * [int][Math]::Floor(30 * $share + 1e-9)).PadRight(30, '.')
    $line = '[{0}] {1,3}%  {2}  {3}' -f $bar, $pct, $text, $left
    Write-Host ("`r" + $line.PadRight(78).Substring(0, 78)) -NoNewline
    try { $Host.UI.RawUI.WindowTitle = "$pct% - Abaqus" } catch { }
}

function Start-Abaqus([string]$arguments, [string]$outFile) {
    $i = New-Object Diagnostics.ProcessStartInfo
    $i.FileName = Join-Path $env:SystemRoot 'System32\cmd.exe'
    $i.Arguments = '/d /s /c "call "' + $Abaqus + '" ' + $arguments + ' > "' + $outFile + '" 2>&1 < nul"'
    $i.WorkingDirectory = $work
    $i.UseShellExecute = $false
    return [Diagnostics.Process]::Start($i)
}

function Read-Shared([string]$path) {
    # The solver may still be writing to the file.
    if (-not [IO.File]::Exists($path)) { return '' }
    try {
        $s = New-Object IO.FileStream($path, 'Open', 'Read', 'ReadWrite, Delete')
        $r = New-Object IO.StreamReader($s)
        try { return $r.ReadToEnd() } finally { $r.Dispose() }
    } catch { return '' }
}

function Get-LoadShare([string]$case) {
    # Column 7 of the status file is the total time, which runs from 0 to 1.
    $t = 0.0
    foreach ($line in (Read-Shared (Join-Path $work "$case.sta")) -split "`n") {
        $q = @($line.Trim() -split '\s+'); $x = 0.0
        if ($q.Count -ge 9 -and $q[0] -match '^\d+$' -and [double]::TryParse($q[6], 'Float', $inv, [ref]$x)) { $t = $x }
    }
    return [Math]::Min(1.0, $t)
}

function Test-Done([string]$case) {
    return [IO.File]::Exists((Join-Path $work "$case.odb")) -and
           (Read-Shared (Join-Path $work "$case.sta")).Contains('COMPLETED SUCCESSFULLY')
}

function Clear-Job([string]$case, $keep) {
    foreach ($f in [IO.Directory]::GetFiles($work, "$case.*")) {
        if ($keep -notcontains [IO.Path]::GetExtension($f)) { try { [IO.File]::Delete($f) } catch { } }
    }
}

function Get-Reason([string]$case) {
    foreach ($e in 'dat', 'msg', 'out', 'log') {
        $l = @((Read-Shared (Join-Path $work "$case.$e")) -split "`n" | Where-Object { $_ -match 'error' } | Select-Object -First 3)
        if ($l.Count) { return ($l | ForEach-Object { $_.Trim() }) -join ' | ' }
    }
    return 'no message from Abaqus'
}

if (-not [IO.Directory]::Exists($work)) { $null = [IO.Directory]::CreateDirectory($work) }
$cases = @(Import-Csv -LiteralPath (Join-Path $root 'reference.csv'))
$total = 0.0; foreach ($c in $cases) { $total += [double]::Parse($c.s_mm, $inv) }   # job size grows with the spacing
$jobs = 0.90; $done = 0.0; $n = 0; $failed = @()
foreach ($c in $cases) { if (Test-Done $c.case) { $startShare += $jobs * [double]::Parse($c.s_mm, $inv) / $total } }

Write-Host 'HDPE panels, 12 Abaqus jobs. You can minimise this window.'
Write-Host ''
foreach ($c in $cases) {
    $n++; $w = $jobs * [double]::Parse($c.s_mm, $inv) / $total
    $text = '{0}/{1} {2}' -f $n, $cases.Count, $c.case
    if (-not (Test-Done $c.case)) {
        Clear-Job $c.case @()
        [IO.File]::Copy((Join-Path $root "models\$($c.case).inp"), (Join-Path $work "$($c.case).inp"), $true)
        Show-Bar $done $text
        $p = Start-Abaqus "job=$($c.case) input=$($c.case).inp cpus=1 interactive ask_delete=OFF" "$($c.case).out"
        while (-not $p.WaitForExit(1000)) { Show-Bar ($done + 0.98 * $w * (Get-LoadShare $c.case)) $text }
        if (Test-Done $c.case) { Clear-Job $c.case '.odb', '.sta' }
        else {
            $failed += $c.case
            Write-Host ''; Write-Host "$($c.case) failed: $(Get-Reason $c.case)"
            Clear-Job $c.case @()
            if ($n -eq 1) { Write-Host 'The first job failed, so the others were not started.'; exit 1 }
        }
    }
    $done += $w
    Show-Bar $done $text
}

$images = Join-Path $root 'ABAQUS_IMAGES'
$p = Start-Abaqus 'viewer noGUI=../make_images.py' 'images.out'
while (-not $p.WaitForExit(1000)) {
    $k = if ([IO.Directory]::Exists($images)) { [IO.Directory]::GetFiles($images, '*.png').Count } else { 0 }
    Show-Bar (0.90 + 0.05 * [Math]::Min(1, $k / (3.0 * $cases.Count))) 'Drawing images'
}
foreach ($f in [IO.Directory]::GetFiles($work)) {
    if ('.odb', '.sta' -notcontains [IO.Path]::GetExtension($f)) { try { [IO.File]::Delete($f) } catch { } }
}

if ([IO.File]::Exists($zip)) { [IO.File]::Delete($zip) }
Show-Bar 0.95 'Reading results'
$i = New-Object Diagnostics.ProcessStartInfo
$i.FileName = Join-Path $env:SystemRoot 'System32\cmd.exe'
$i.Arguments = '/d /s /c "call "' + $Abaqus + '" python read_results.py 2>&1"'
$i.WorkingDirectory = $root; $i.UseShellExecute = $false; $i.RedirectStandardOutput = $true
$p = [Diagnostics.Process]::Start($i); $k = 0; $last = @()
while ($null -ne ($line = $p.StandardOutput.ReadLine())) {
    if ($line -match '^P\d_') { $k++; Show-Bar (0.95 + 0.05 * $k / ($cases.Count + 1)) 'Reading results' }
    if ($line.Trim()) { $last = @($last + $line)[-3..-1] }
}
$p.WaitForExit()
if (-not [IO.File]::Exists($zip)) {
    Write-Host ''; Write-Host 'The result file was not written:'; $last | ForEach-Object { Write-Host $_ }
    exit 1
}
Show-Bar 1.0 'Finished'
Write-Host ''; Write-Host ''
if ($failed.Count) { Write-Host "Failed jobs: $($failed -join ', '). Start again to repeat only these." }
Write-Host "Send this file: $zip"
if (-not $NoWindow) { Start-Process explorer.exe "/select,`"$zip`"" }
