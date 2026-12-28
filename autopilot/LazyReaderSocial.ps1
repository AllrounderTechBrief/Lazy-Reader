# Lazy Reader Social Autopilot - runs from Windows Task Scheduler, no AI needed.
# 1) New videos in the "Ready to post" folder are uploaded to GitHub (public link).
# 2) Every connected Buffer channel is kept filled 2 weeks ahead from the video library.
param([switch]$DryRun)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Here   = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppDir = if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'LazyReaderSocial' } else { Join-Path $Here '.state' }
$Cloud = [bool]$env:GITHUB_ACTIONS
New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
$LogFile   = Join-Path $Here 'log.txt'
$StateFile = if ($env:LRS_STATE) { $env:LRS_STATE } else { Join-Path $AppDir 'state.json' }
$Utf8 = New-Object System.Text.UTF8Encoding($false)

function Log([string]$m) {
    $line = (Get-Date -Format 'yyyy-MM-dd HH:mm') + '  ' + $m
    Write-Host $line
    [IO.File]::AppendAllText($LogFile, $line + "`r`n", $Utf8)
}
function ReadJson([string]$path) { ConvertFrom-Json ([IO.File]::ReadAllText($path, $Utf8)) }
function ToHash($o) {
    if ($null -eq $o) { return $null }
    if ($o -is [System.Collections.IDictionary]) { return $o }
    if ($o -is [string] -or $o -is [ValueType]) { return $o }
    if ($o -is [System.Collections.IEnumerable]) { $a = @(); foreach ($i in $o) { $a += ,(ToHash $i) }; return ,$a }
    $h = @{}; foreach ($p in $o.PSObject.Properties) { $h[$p.Name] = ToHash $p.Value }; return $h
}
function ToJson($o) { ConvertTo-Json -InputObject $o -Depth 30 -Compress }
function Secret([string]$name) {
    if ($name -eq 'buffer' -and $env:BUFFER_API_KEY) { return $env:BUFFER_API_KEY }
    if ($name -eq 'github' -and $env:GH_KEY) { return $env:GH_KEY }
    $f = Join-Path $AppDir ($name + '.key')
    if (-not (Test-Path $f)) { throw "Missing $name key. Run Setup.bat first." }
    $ss = ConvertTo-SecureString ([IO.File]::ReadAllText($f).Trim())
    $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($ss)
    try { [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}

$Cfg = ReadJson $(if ($env:LRS_CONFIG) { $env:LRS_CONFIG } else { Join-Path $Here 'config.json' })

# ---------- Buffer ----------
function Buf([string]$query, $vars) {
    $body = @{ query = $query }
    if ($vars) { $body.variables = $vars }
    $bytes = $Utf8.GetBytes((ToJson $body))
    $r = Invoke-RestMethod -Method Post -Uri 'https://api.buffer.com' -Body $bytes `
        -ContentType 'application/json; charset=utf-8' -Headers @{ Authorization = 'Bearer ' + $script:BufKey }
    if ($r.errors) { throw ('Buffer: ' + (($r.errors | ForEach-Object { $_.message }) -join '; ')) }
    return $r.data
}
function Q([string]$s) { '"' + ($s -replace '\\', '\\' -replace '"', '\"') + '"' }

# ---------- GitHub ----------
function Gh([string]$method, [string]$path, [string]$json) {
    $u = "https://api.github.com/repos/$($Cfg.repoOwner)/$($Cfg.repoName)/$path"
    $h = @{ Authorization = 'Bearer ' + $script:GhKey; Accept = 'application/vnd.github+json'; 'User-Agent' = 'LazyReaderSocial' }
    if ($json) { return Invoke-RestMethod -Method $method -Uri $u -Headers $h -Body $Utf8.GetBytes($json) -ContentType 'application/json; charset=utf-8' -TimeoutSec 3600 }
    return Invoke-RestMethod -Method $method -Uri $u -Headers $h
}
function GetLibrary {
    $r = Gh GET ("contents/videos.json?ref=" + $Cfg.branch) $null
    $txt = $Utf8.GetString([Convert]::FromBase64String(($r.content -replace '\s', '')))
    return ToHash (ConvertFrom-Json $txt)
}

# ---------- video facts from Windows ----------
function VideoInfo([string]$path) {
    $res = @{ seconds = 0; vertical = $true }
    try {
        $sh = New-Object -ComObject Shell.Application
        $dir = $sh.Namespace((Split-Path $path)); $item = $dir.ParseName((Split-Path $path -Leaf))
        $idx = @{}
        for ($i = 0; $i -lt 330; $i++) { $n = $dir.GetDetailsOf($null, $i); if ($n) { $idx[$n] = $i } }
        $len = if ($idx.ContainsKey('Length')) { $dir.GetDetailsOf($item, $idx['Length']) } else { '' }
        if ($len -match '(\d+):(\d+):(\d+)') { $res.seconds = [int]$matches[1] * 3600 + [int]$matches[2] * 60 + [int]$matches[3] }
        $w = if ($idx.ContainsKey('Frame width')) { $dir.GetDetailsOf($item, $idx['Frame width']) } else { '' }
        $hgt = if ($idx.ContainsKey('Frame height')) { $dir.GetDetailsOf($item, $idx['Frame height']) } else { '' }
        $w = [int]($w -replace '\D', '0'); $hgt = [int]($hgt -replace '\D', '0')
        if ($w -gt 0 -and $hgt -gt 0) { $res.vertical = ($hgt -ge $w) }
    } catch { Log ("  (could not read video details: " + $_.Exception.Message + ")") }
    return $res
}
function LangOf([string]$name) {
    $n = $name.ToLower()
    if ($n -match '(^|[^a-z])(gu|guj|gujarati)([^a-z]|$)') { return 'gu' }
    if ($n -match '(^|[^a-z])(hi|hin|hindi)([^a-z]|$)') { return 'hi' }
    return 'en'
}
function Slug([string]$name, [string]$lang, $taken) {
    $b = [IO.Path]::GetFileNameWithoutExtension($name).ToLower() -replace '[^a-z0-9]+', '-'
    $b = $b.Trim('-'); if ($b.Length -gt 50) { $b = $b.Substring(0, 50).Trim('-') }
    if (-not $b.StartsWith($lang + '-')) { $b = $lang + '-' + $b }
    $s = $b + '.mp4'; $k = 2
    while ($taken -contains $s) { $s = $b + '-' + $k + '.mp4'; $k++ }
    return $s
}

# ---------- state ----------
$State = @{ uploaded = @{}; channels = @{} }
if (Test-Path $StateFile) { $State = ToHash (ReadJson $StateFile) }
if (-not $State.uploaded) { $State.uploaded = @{} }
if (-not $State.channels) { $State.channels = @{} }
function SaveState { if (-not $DryRun) { [IO.File]::WriteAllText($StateFile, (ToJson $State), $Utf8) } }

# ---------- run ----------
$lock = Join-Path $AppDir 'run.lock'
if ((Test-Path $lock) -and ((Get-Date) - (Get-Item $lock).LastWriteTime).TotalHours -lt 2) { Log 'Another run is busy - skipped.'; exit 0 }
Set-Content $lock (Get-Date)
try {
    Log ('===== Run started' + $(if ($DryRun) { ' (TEST ONLY - nothing is posted)' } else { '' }) + ' =====')
    $script:BufKey = Secret 'buffer'
    $script:GhKey  = Secret 'github'
    $Lib = GetLibrary
    $files = @($Lib.videos | ForEach-Object { $_.file })

    # 1) upload new videos from the Ready folder (PC only)
    $ready = $Cfg.readyFolder
    if ($Cloud) { $ready = Join-Path $AppDir 'none' }
    New-Item -ItemType Directory -Force -Path $ready | Out-Null
    $newOnes = @()
    foreach ($f in Get-ChildItem -Path $ready -File | Where-Object { $_.Extension -ieq '.mp4' }) {
        $key = $f.Name + '|' + $f.Length
        if ($State.uploaded.ContainsKey($key)) { continue }
        if ($f.Length -gt 95MB) { Log ("SKIPPED (over 95 MB): " + $f.Name); $State.uploaded[$key] = 'too-large'; continue }
        $info = VideoInfo $f.FullName
        $lang = LangOf $f.Name
        $slug = Slug $f.Name $lang $files
        $title = $null; $cap = $null
        $side = [IO.Path]::ChangeExtension($f.FullName, '.txt')
        if (Test-Path $side) {
            $lines = [IO.File]::ReadAllLines($side, $Utf8) | Where-Object { $_.Trim() }
            if ($lines.Count -ge 1) { $title = $lines[0].Trim() }
            if ($lines.Count -ge 2) { $cap = ($lines[1..($lines.Count - 1)] -join "`n").Trim() }
        }
        $bank = @($Lib.captionBank[$lang])
        $pick = $bank[(Get-Random -Maximum $bank.Count)]
        if (-not $title) { $title = $pick.title }
        if (-not $cap) { $cap = $pick.caption }
        $tags = @{ en = '#TextToSpeech #ReadAloud #LazyReader'; hi = '#Hindi #HindiTextToSpeech #TextToSpeech #LazyReader'; gu = '#Gujarati #GujaratiTextToSpeech #TextToSpeech #LazyReader' }[$lang]
        $entry = @{ file = $slug; lang = $lang; seconds = $info.seconds; vertical = $info.vertical; aiPeople = $false; aiVoice = $true
                    titles = @($title); captions = @($cap); hashtags = $tags; added = (Get-Date -Format 'yyyy-MM-dd'); source = $f.Name }
        $newOnes += ,@{ entry = $entry; path = $f.FullName; key = $key }
        $files += $slug
        Log ("NEW video: " + $f.Name + " -> " + $slug + " (" + $lang + ", " + $info.seconds + " s, " + $(if ($info.vertical) { 'vertical' } else { 'landscape' }) + ")")
    }
    if ($newOnes.Count -gt 0 -and -not $DryRun) {
        $ref = Gh GET ("git/ref/heads/" + $Cfg.branch) $null
        $parent = $ref.object.sha
        $baseTree = (Gh GET ("git/commits/" + $parent) $null).tree.sha
        $tree = @()
        foreach ($n in $newOnes) {
            $b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes($n.path))
            $blob = Gh POST 'git/blobs' ('{"content":"' + $b64 + '","encoding":"base64"}')
            $b64 = $null
            $tree += ,@{ path = 'videos/' + $n.entry.file; mode = '100644'; type = 'blob'; sha = $blob.sha }
            $Lib.videos = @($Lib.videos) + ,$n.entry
        }
        $libJson = ConvertTo-Json -InputObject $Lib -Depth 30
        $lb = Gh POST 'git/blobs' (ToJson @{ content = [Convert]::ToBase64String($Utf8.GetBytes($libJson)); encoding = 'base64' })
        $tree += ,@{ path = 'videos.json'; mode = '100644'; type = 'blob'; sha = $lb.sha }
        $t = Gh POST 'git/trees' (ToJson @{ base_tree = $baseTree; tree = $tree })
        $c = Gh POST 'git/commits' (ToJson @{ message = ('Add ' + $newOnes.Count + ' promo video(s) from Ready to post'); tree = $t.sha; parents = @($parent) })
        Gh PATCH ("git/refs/heads/" + $Cfg.branch) (ToJson @{ sha = $c.sha }) | Out-Null
        foreach ($n in $newOnes) { $State.uploaded[$n.key] = $n.entry.file; $n.entry.new = $true }
        SaveState
        Log ("Uploaded " + $newOnes.Count + " video(s) to GitHub.")
        foreach ($n in $newOnes) {   # wait until the public link works
            $u = $Lib.rawBase + $n.entry.file
            for ($i = 0; $i -lt 20; $i++) { try { Invoke-WebRequest -Uri $u -Method Head -UseBasicParsing | Out-Null; break } catch { Start-Sleep 15 } }
        }
    }

    # 2) keep every Buffer channel filled (done in the cloud by GitHub Actions unless postFromPC is true)
    if (-not $Cloud -and -not $Cfg.postFromPC) { Log 'Posting is handled by GitHub (cloud). PC upload done.'; Log '===== Run finished ====='; return }
    $org = (Buf 'query { account { organizations { id name } } }' $null).account.organizations[0]
    $chs = (Buf ('query { channels(input: { organizationId: ' + (Q $org.id) + ' }) { id name displayName service isQueuePaused } }') $null).channels
    try { $tz = [TimeZoneInfo]::FindSystemTimeZoneById($Cfg.timeZone) } catch { $tz = [TimeZoneInfo]::FindSystemTimeZoneById('Europe/London') }
    $nowUtc = (Get-Date).ToUniversalTime()
    $skip = @('pinterest', 'googlebusiness', 'startpage', 'substack')
    $skipNames = @($Cfg.skipChannels | Where-Object { $_ } | ForEach-Object { ([string]$_).ToLower() })
    foreach ($ch in $chs) {
        $svc = ([string]$ch.service).ToLower()
        $label = $svc + ' "' + $(if ($ch.displayName) { $ch.displayName } else { $ch.name }) + '"'
        $chText = ([string]$ch.name + ' ' + [string]$ch.displayName).ToLower()
        $byName = @($skipNames | Where-Object { $chText.Contains($_) }).Count -gt 0
        if ($skip -contains $svc -or $ch.isQueuePaused -or $byName) { Log ("Skipping " + $label); continue }
        $pq = 'query { posts(input: { organizationId: ' + (Q $org.id) + ', filter: { channelIds: [' + (Q $ch.id) + '] }, sort: [{ field: dueAt, direction: desc }] }) { edges { node { id status dueAt } } } }'
        $nodes = @((Buf $pq $null).posts.edges | ForEach-Object { $_.node })
        $sched = @($nodes | Where-Object { $_.status -eq 'scheduled' -and $_.dueAt })
        $busy = @($sched | ForEach-Object { ([DateTime]::Parse($_.dueAt)).ToUniversalTime() })
        $count = $sched.Count
        $slot = if ($Cfg.slots.PSObject.Properties.Name -contains $svc) { $Cfg.slots.$svc } else { $Cfg.slots.default }
        $days = @($slot.days | Where-Object { $_ }); $langs = @($slot.langs | Where-Object { $_ })
        Log ($label + ": " + $count + " queued")
        if (-not $State.channels.ContainsKey($ch.id)) {
            $seed = @()
            if ($Cfg.seedPosted -and ($Cfg.seedPosted.PSObject.Properties.Name -contains $ch.id)) { $seed = @($Cfg.seedPosted.($ch.id)) }
            $State.channels[$ch.id] = @{ posted = $seed }
        }
        $cst = $State.channels[$ch.id]
        $hh = [int]($slot.time.Split(':')[0]); $mm = [int]($slot.time.Split(':')[1])
        $todayLocal = [TimeZoneInfo]::ConvertTimeFromUtc($nowUtc, $tz).Date
        for ($d = 0; $d -le [int]$Cfg.lookaheadDays -and $count -lt [int]$Cfg.keepAhead -and $count -lt [int]$Cfg.maxQueue; $d++) {
            $day = $todayLocal.AddDays($d)
            if ($days -notcontains $day.DayOfWeek.ToString()) { continue }
            $local = New-Object DateTime ($day.Year, $day.Month, $day.Day, $hh, $mm, 0, [DateTimeKind]::Unspecified)
            $utc = [TimeZoneInfo]::ConvertTimeToUtc($local, $tz)
            if ($utc -lt $nowUtc.AddMinutes(30)) { continue }
            if (@($busy | Where-Object { [Math]::Abs(($_ - $utc).TotalMinutes) -lt 90 }).Count -gt 0) { continue }
            # choose video: new first, then the one this channel posted least recently
            $cands = @($Lib.videos | Where-Object { ($_.vertical -or $svc -in @('youtube', 'twitter', 'facebook', 'linkedin', 'threads', 'bluesky', 'mastodon')) -and ($langs.Count -eq 0 -or $langs -contains $_.lang) })
            if ($cands.Count -eq 0) { break }
            $posted = @($cst.posted)
            $v = $cands | Where-Object { $posted -notcontains $_.file } | Select-Object -First 1
            if (-not $v) {
                $v = $cands | Sort-Object { $f = $_.file; $last = -1; for ($i = 0; $i -lt $posted.Count; $i++) { if ($posted[$i] -eq $f) { $last = $i } }; $last } | Select-Object -First 1
            }
            $n = @($posted | Where-Object { $_ -eq $v.file }).Count
            $title = @($v.titles)[$n % @($v.titles).Count]
            $cap = @($v.captions)[$n % @($v.captions).Count]
            $isShort = ($v.vertical -and [int]$v.seconds -le 180)
            $foot = $Lib.footer; if ($v.aiVoice) { $foot += "`n" + $Lib.aiVoiceLine }
            $long = $cap + "`n`n" + $foot + "`n`n" + $(if ($isShort -and $svc -eq 'youtube') { '#Shorts ' } else { '' }) + $v.hashtags
            $shortText = $title + ' - free on lazyreader.thestreamic.in #TextToSpeech #LazyReader (AI voice)'
            if ($shortText.Length -gt 270) { $shortText = $shortText.Substring(0, 270) }
            $text = if ($svc -in @('twitter', 'bluesky', 'mastodon')) { $shortText } else { $long }
            $meta = @{}
            if ($svc -eq 'youtube') {
                $yt = $title; if ($isShort -and ($yt.Length + 8) -le 100) { $yt += ' #Shorts' }
                if ($yt.Length -gt 100) { $yt = $yt.Substring(0, 100) }
                $meta.youtube = @{ title = $yt; categoryId = '28'; type = $(if ($isShort) { 'short' } else { 'regularVideo' }); privacy = 'public'; madeForKids = $false }
            }
            elseif ($svc -eq 'instagram') { $meta.instagram = @{ type = 'reel'; shouldShareToFeed = $true } }
            elseif ($svc -eq 'facebook') { $meta.facebook = @{ type = 'reel' } }
            elseif ($svc -eq 'tiktok') { $tt = $title; if ($tt.Length -gt 80) { $tt = $tt.Substring(0, 80) }; $meta.tiktok = @{ title = $tt } }
            $pin = @{ channelId = $ch.id; schedulingType = 'automatic'; mode = 'customScheduled'; dueAt = $utc.ToString("yyyy-MM-dd'T'HH:mm:ss'.000Z'")
                        text = $text; assets = @(@{ video = @{ url = ($Lib.rawBase + $v.file) } }) }
            if ($meta.Count -gt 0) { $pin.metadata = $meta }
            $when = $local.ToString('ddd dd MMM HH:mm')
            if ($DryRun) { Log ("  would schedule " + $when + ": " + $v.file + " | " + $title); $count++; $busy += $utc; continue }
            try {
                $m = 'mutation CreatePost($input: CreatePostInput!) { createPost(input: $input) { __typename ... on PostActionSuccess { post { id dueAt } } ... on MutationError { message } } }'
                $r = (Buf $m @{ input = $pin }).createPost
                if ($r.post) {
                    Log ("  scheduled " + $when + ": " + $v.file + " | " + $title)
                    $cst.posted = @($cst.posted) + $v.file; $count++; $busy += $utc; SaveState
                } else { Log ("  FAILED " + $when + " " + $v.file + ": " + $r.message); break }
            } catch { Log ("  FAILED " + $when + " " + $v.file + ": " + $_.Exception.Message); break }
        }
    }
    Log '===== Run finished ====='
} catch {
    Log ('ERROR: ' + $_.Exception.Message)
    exit 1
} finally { Remove-Item $lock -ErrorAction SilentlyContinue }
