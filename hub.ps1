# Opens the PoE2 Hub, builds the monster lists from the game files and gets the newest patch notes from poe2db.
# The open page picks both up by itself. While the page is open this keeps running, for its Update button.
param([switch]$NoOpen)
$here = $PSScriptRoot
$status = "$here\status.js"
$log = "$here\update\log.txt"
if (-not (Test-Path -LiteralPath "$here\monsters.js")) { Copy-Item -LiteralPath "$here\update\seed\monsters.js" "$here\monsters.js" -ErrorAction SilentlyContinue }
Remove-Item -LiteralPath $status -ErrorAction SilentlyContinue

# The Update button asks for an update on this address. Only this PC can reach it, and only a page that knows the key is answered.
$local = "$here\local.js"
$key = [guid]::NewGuid().ToString('N')
$server = $null
foreach ($try in 1..5) {
    $port = Get-Random -Minimum 20000 -Maximum 40000
    $server = New-Object Net.HttpListener
    $server.Prefixes.Add("http://127.0.0.1:$port/")
    try { $server.Start(); break } catch { $server = $null }
}
if ($server) { [IO.File]::WriteAllText($local, "window.LOCAL='http://127.0.0.1:$port/$key';") } else { Remove-Item -LiteralPath $local -ErrorAction SilentlyContinue }

if (-not $NoOpen) {
    $page = ([Uri]"$here\index.html").AbsoluteUri
    $edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
    if (Test-Path -LiteralPath $edge) { Start-Process $edge "--profile-directory=Default --app=$page" } else { Start-Process $page }
}

# Python can be there as "python" or only as "py".
function Update-Lists($more) {
    $env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONDONTWRITEBYTECODE = '1'
    $problem = 'Python did not run. Install Python 3.10 or newer from python.org'
    Remove-Item -LiteralPath $status -ErrorAction SilentlyContinue
    foreach ($python in 'python', 'py') {
        $global:LASTEXITCODE = -1
        try { & $python -X utf8 "$here\update\update.py" @more 2>&1 | ForEach-Object { "$_" } | Out-File -LiteralPath $log -Encoding utf8 } catch { continue }
        if (Test-Path -LiteralPath $status) { break }
        if ($LASTEXITCODE -eq 1) { $problem = 'the update stopped with an error, see update/log.txt'; break }
    }
    if (-not (Test-Path -LiteralPath $status)) { [IO.File]::WriteAllText($status, "window.STATUS={made:'',error:'$problem'};") }
}

# A version that can not be loaded keeps its saved text.
function Update-Notes {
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
        $read = 0
        $list = @(foreach ($n in $names) {
            $text = $saved[$n]
            try {
                $m = [regex]::Match($web.DownloadString("https://poe2db.tw/us/Version_$n"), '(?s)<div id="markContent">(.*?)</div>')
                if ($m.Success) { $text = $m.Groups[1].Value; $read++ }
            } catch { }
            if ($text) { @{ version = $n; html = $text } }
        })
        if ($read) {
            $js = 'window.PATCHES=' + (ConvertTo-Json $list -Compress) + ";`nwindow.PATCHES_DATE='" + (Get-Date).ToString('yyyy-MM-dd HH:mm') + "';"
            [IO.File]::WriteAllText($notes, $js, (New-Object Text.UTF8Encoding $false))
        }
        return $read -gt 0 -and $read -eq @($names).Count
    } catch { return $false }  # offline or the site changed: the page keeps the last saved notes and shows their date
}

Update-Lists @()
$null = Update-Notes
if (-not $server) { exit }

# Wait for the button until the hub window is closed, or until the hub is opened again: that one has its own address.
$window = Add-Type -Name Window -Namespace Hub -PassThru -MemberDefinition '[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string kind, string title);'
$seen = Get-Date
$next = $server.BeginGetContext($null, $null)
while ($true) {
    if ($next.AsyncWaitHandle.WaitOne(5000)) {
        $ask = $server.EndGetContext($next)
        $ask.Response.AddHeader('Access-Control-Allow-Origin', 'null')
        if ($ask.Request.Url.AbsolutePath -eq "/$key") {
            Update-Lists @('--now')
            $kept = @(Get-Content -LiteralPath $log -Encoding UTF8 | Where-Object { $_ -like '*kept the saved*' } | ForEach-Object { @{ spectres = 'Spectre Wiki'; beasts = 'Spectre Wiki'; bosses = 'poe2db bosses' }[($_ -split ' ')[3]] })
            if (-not (Update-Notes)) { $kept += 'poe2db patch notes' }
            $bytes = [Text.Encoding]::UTF8.GetBytes(($kept | Select-Object -Unique) -join ', ')
        } else { $ask.Response.StatusCode = 404; $bytes = [byte[]]@() }
        try { $ask.Response.OutputStream.Write($bytes, 0, $bytes.Length); $ask.Response.Close() } catch { }  # the page was closed meanwhile
        $next = $server.BeginGetContext($null, $null)
        $seen = Get-Date
    }
    if ($window::FindWindow([NullString]::Value, 'PoE2 Hub') -ne [IntPtr]::Zero) { $seen = Get-Date }
    $mine = try { [IO.File]::ReadAllText($local).Contains($key) } catch { $false }
    if (-not $mine -or ((Get-Date) - $seen).TotalSeconds -gt 60) { break }
}
$server.Stop()
if ($mine) { Remove-Item -LiteralPath $local -ErrorAction SilentlyContinue }
