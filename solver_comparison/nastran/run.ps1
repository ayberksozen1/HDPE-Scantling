# Runs the 12 SOL 401 jobs and writes NASTRAN_RESULTS.csv (table) and
# NASTRAN_FIELDS.zip (.op2 files with displacements and stresses of the whole model).
# Log files are deleted as soon as each job ends. The "work" folder keeps only finished results
# until all 12 jobs are done, then it is deleted too.
param([string]$Nastran = '', [switch]$NoWindow)
$inv  = [Globalization.CultureInfo]::InvariantCulture
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$work = Join-Path $root 'work'
$csv  = Join-Path $root 'NASTRAN_RESULTS.csv'
$zip  = Join-Path $root 'NASTRAN_FIELDS.zip'

function Read-Centre($case) {
    # SET 1 of the deck lists the bottom, mid-thickness and top node at the panel centre.
    foreach ($line in [IO.File]::ReadLines((Join-Path $root "models\$case.dat"))) {
        if ($line -match '^SET 1 = ([\d,]+)') { return @($Matches[1].Split(',') | ForEach-Object { [int]$_ }) }
    }
}

function Read-Punch($path, $nodes) {
    # Last displacement block of the punch file, centre nodes only.
    $wanted = '^\s*(' + ($nodes -join '|') + ')\s+G\s'
    $time = $null; $blockTime = $null; $block = @{}; $on = $false
    foreach ($line in [IO.File]::ReadAllLines($path)) {
        if ($line.StartsWith('$')) {
            if ($line -match '^\$TIME\s*=\s*([-+.\dEe]+)') { $time = [double]::Parse($Matches[1], $inv); $blockTime = $time }
            if ($line.StartsWith('$DISPLACEMENTS')) { $block = @{}; $on = $true }
            elseif ($line -match '^\$(SPCF|OLOAD|ELEMENT|STRESS|STRAIN|EIGEN)') { $on = $false }
            continue
        }
        if ($on -and $line -match $wanted) {
            $q = @($line -split '\s+' | Where-Object { $_ })
            $block[[int]$q[0]] = -[double]::Parse($q[4], $inv)
        }
    }
    if ($block.Count -ne 3) { return $null }
    $w = @($block.Keys | Sort-Object | ForEach-Object { $block[$_] })
    return @{ w = $w; time = $blockTime }
}

function Read-Fatal($path) {
    if (-not (Test-Path -LiteralPath $path)) { return 'no output from Nastran' }
    $l = [IO.File]::ReadAllLines($path)
    for ($i = 0; $i -lt $l.Count; $i++) {
        if ($l[$i].Contains('FATAL MESSAGE')) {
            $last = [Math]::Min($i + 3, $l.Count - 1)
            $text = (($l[$i..$last] -join ' ') -replace '[",*]', ' ' -replace '\s+', ' ').Trim()
            return $text
        }
    }
    return ''
}

function Invoke-Job($exe, $case) {
    Copy-Item -LiteralPath (Join-Path $root "models\$case.dat") -Destination $work -Force
    $i = New-Object Diagnostics.ProcessStartInfo
    $i.FileName = $exe
    $i.Arguments = "$case.dat scr=yes old=no news=no sdir=."
    $i.WorkingDirectory = $work
    $i.UseShellExecute = $false
    $i.RedirectStandardOutput = $true
    $i.RedirectStandardError = $true
    $p = [Diagnostics.Process]::Start($i)
    $err = $p.StandardError.ReadToEndAsync()
    $null = $p.StandardOutput.ReadToEnd()
    $p.WaitForExit()
}

function Clear-Job($case, $keep) {
    foreach ($f in [IO.Directory]::GetFiles($work, "$case.*")) {
        if ($keep -notcontains [IO.Path]::GetExtension($f)) { [IO.File]::Delete($f) }
    }
}

function Get-Result($case) {
    $pch = Join-Path $work "$case.pch"
    $f06 = Join-Path $work "$case.f06"
    $fatal = ''
    if ([IO.File]::Exists($f06) -or -not [IO.File]::Exists($pch)) { $fatal = Read-Fatal $f06 }
    if ($fatal) { return @{ status = "FAILED: $fatal" } }
    if (-not (Test-Path -LiteralPath $pch)) { return @{ status = 'FAILED: no result file' } }
    $r = Read-Punch $pch (Read-Centre $case)
    if ($null -eq $r) { return @{ status = 'FAILED: result file not readable' } }
    if ($null -eq $r.time) { $r.status = 'CHECK: final load not confirmed' }
    elseif ([Math]::Abs($r.time - 1.0) -gt 1e-6) { $r.status = 'CHECK: stopped at load ' + $r.time.ToString('0.###', $inv) }
    else { $r.status = 'OK' }
    return $r
}

if ($Nastran) { $installs = @($Nastran) }
else {
    $installs = @(Get-ChildItem -Path (Join-Path $env:ProgramFiles 'Siemens') -Filter nastran.exe -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.Directory.Name -eq 'bin' } | ForEach-Object { $_.FullName })
}
if (-not $installs.Count) {
    Write-Host 'nastran.exe was not found. Write its path in RUN_NASTRAN.bat.'
    exit 1
}
if (-not (Test-Path -LiteralPath $work)) { New-Item -ItemType Directory -Path $work | Out-Null }

$cases = @(Import-Csv -LiteralPath (Join-Path $root 'reference.csv'))
$out = @{}; $exe = $null
foreach ($c in $cases) {                       # jobs finished in an earlier run
    if (Test-Path -LiteralPath (Join-Path $work "$($c.case).pch")) {
        $r = Get-Result $c.case
        if ($r.status -eq 'OK') { $out[$c.case] = $r }
    }
}
$todo = @($cases | Where-Object { -not $out.ContainsKey($_.case) })
$n = $cases.Count - $todo.Count
foreach ($c in $todo) {
    $n++
    Write-Host ("[{0}/{1}] {2} ... " -f $n, $cases.Count, $c.case) -NoNewline
    if ($exe) { Invoke-Job $exe $c.case; $r = Get-Result $c.case; Clear-Job $c.case '.pch', '.op2' }
    else {
        foreach ($e in $installs) {            # the first job also picks a working installation
            Invoke-Job $e $c.case; $r = Get-Result $c.case; Clear-Job $c.case '.pch', '.op2'
            if (-not $r.status.StartsWith('FAILED')) { $exe = $e; break }
        }
    }
    if ($r.status -ne 'OK') { Clear-Job $c.case @() }
    $out[$c.case] = $r
    Write-Host $r.status
    if (-not $exe) { Write-Host 'The first job failed, so the others were not started.'; break }
}

$rows = @('case,s_mm,t_mm,p_kPa,w_bottom_mm,w_mid_mm,w_top_mm,w_mid_study_mm,difference_pct,status')
foreach ($c in $cases) {
    $v = @('', '', '', ''); $status = 'NOT RUN'
    if ($out.ContainsKey($c.case)) {
        $r = $out[$c.case]; $status = $r.status
        if ($r.w) {
            $ref = [double]::Parse($c.w_mid_study_mm, $inv)
            $v = @($r.w | ForEach-Object { $_.ToString('0.000000', $inv) })
            $v += (100 * ($r.w[1] / $ref - 1)).ToString('0.000', $inv)
        }
    }
    $rows += (@($c.case, $c.s_mm, $c.t_mm, $c.p_kPa, $v[0], $v[1], $v[2], $c.w_mid_study_mm, $v[3], $status) -join ',')
}
[IO.File]::WriteAllLines($csv, [string[]]$rows)

$done = @($cases | Where-Object { $out.ContainsKey($_.case) -and $out[$_.case].status -eq 'OK' } | ForEach-Object { $_.case })
$ok = $done.Count
$packed = $true
if ($ok) {
    Write-Host 'Packing field results ...'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.File]::Delete($zip)
    $a = [IO.Compression.ZipFile]::Open($zip, 'Create')
    try {
        foreach ($c in $done) {
            $op2 = Join-Path $work "$c.op2"
            if ([IO.File]::Exists($op2)) { $null = [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($a, $op2, "$c.op2") }
            else { $packed = $false; Write-Host "$c has no .op2 file." }
        }
    } finally { $a.Dispose() }
}
if (($ok -eq $cases.Count -and $packed) -or -not [IO.Directory]::GetFiles($work).Count) { [IO.Directory]::Delete($work, $true) }
Write-Host ''
Write-Host "$ok of $($cases.Count) jobs OK. Results: $csv"
Write-Host "Field results: $zip"
if (-not $NoWindow) { Start-Process explorer.exe "/select,`"$csv`"" }
