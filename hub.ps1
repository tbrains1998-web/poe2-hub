# Opens the PoE2 Hub, builds the monster lists from the game files and gets the newest patch notes from poe2db.
# The open page picks both up by itself.
param([switch]$NoOpen)
$here = $PSScriptRoot
$status = "$here\status.js"
$log = "$here\update\log.txt"
if (-not (Test-Path -LiteralPath "$here\monsters.js")) { Copy-Item -LiteralPath "$here\update\seed\monsters.js" "$here\monsters.js" -ErrorAction SilentlyContinue }
Remove-Item -LiteralPath $status -ErrorAction SilentlyContinue
if (-not $NoOpen) {
    $page = ([Uri]"$here\index.html").AbsoluteUri
    $edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
    if (Test-Path -LiteralPath $edge) { Start-Process $edge "--profile-directory=Default --app=$page" } else { Start-Process $page }
}

# Monster lists. Python can be there as "python" or only as "py".
$env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONDONTWRITEBYTECODE = '1'
$problem = 'Python did not run. Install Python 3.10 or newer from python.org'
foreach ($python in 'python', 'py') {
    $global:LASTEXITCODE = -1
    try { & $python -X utf8 "$here\update\update.py" 2>&1 | ForEach-Object { "$_" } | Out-File -LiteralPath $log -Encoding utf8 } catch { continue }
    if (Test-Path -LiteralPath $status) { break }
    if ($LASTEXITCODE -eq 1) { $problem = 'the update stopped with an error, see update/log.txt'; break }
}
if (-not (Test-Path -LiteralPath $status)) { [IO.File]::WriteAllText($status, "window.STATUS={made:'',error:'$problem'};") }

# Patch notes. A version that can not be loaded keeps its saved text.
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = 'Tls12'
$notes = "$here\patches.js"
$saved = @{}
try { ([IO.File]::ReadAllLines($notes)[0] -replace '^window\.PATCHES=', '' -replace ';$', '' | ConvertFrom-Json) | ForEach-Object { $saved[$_.version] = $_.html } } catch { }
try {
    $web = New-Object Net.WebClient
    $web.Encoding = [Text.Encoding]::UTF8
    $front = $web.DownloadString('https://poe2db.tw/us/')
    $names = [regex]::Matches($front, 'href="/us/Version_([0-9][^"]*)"') | ForEach-Object { $_.Groups[1].Value } | Select-Object -Unique -First 8
    $list = @(foreach ($n in $names) {
        $text = $saved[$n]
        try {
            $m = [regex]::Match($web.DownloadString("https://poe2db.tw/us/Version_$n"), '(?s)<div id="markContent">(.*?)</div>')
            if ($m.Success) { $text = $m.Groups[1].Value }
        } catch { }
        if ($text) { @{ version = $n; html = $text } }
    })
    if ($list.Count) {
        $js = 'window.PATCHES=' + (ConvertTo-Json $list -Compress) + ";`nwindow.PATCHES_DATE='" + (Get-Date).ToString('yyyy-MM-dd HH:mm') + "';"
        [IO.File]::WriteAllText($notes, $js, (New-Object Text.UTF8Encoding $false))
    }
} catch { }  # offline or the site changed: the page keeps the last saved notes and shows their date
