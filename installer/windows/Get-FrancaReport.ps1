#Requires -Version 5.1
<#
.SYNOPSIS
    Prints a short report on Franca for the M0 rehearsal (story E01-019), and copies it for the chat with Claude.

.DESCRIPTION
    The report has what can be read on this PC without help:
    - when Windows started, and the state of the scheduled task Franca
    - the version in .env, the answer of the health check, and the state, uptime and image of each container
    - the last result of the updater, the backup, the monthly restore test and a restore from a backup
    - the copies of the database that an update or a restore keeps
    - the checks on the health dashboard, and whether the heartbeat to healthchecks.io is sent

    The report changes nothing on the PC. It has no secrets: only the listed lines of .env are read, and any ping
    address, ntfy address, key, client secret or e-mail address that reaches the text is hidden before it is shown.
    The steps of the rehearsal are in docs/m0-rehearsal.md. Run it with Get-FrancaReport.cmd.
#>
[CmdletBinding()]
param(
    [string] $DistroName = 'Franca'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$FrancaDistro = $DistroName
$TaskName = 'Franca'
$Invariant = [Globalization.CultureInfo]::InvariantCulture

# The script that is run as root in the Franca system. It reads files and asks Docker and the bundle's loopback
# ports for their state. Each part of the output starts with a line ##name. A part that cannot be read is left empty.
$CollectScript = @'
bundle=/opt/franca
setting() { grep -E "^$1=" "$bundle/.env" 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -d "\"'"; }
project=$(setting COMPOSE_PROJECT_NAME); project=${project:-franca}
port=$(setting FRANCA_PORT); port=${port:-8080}
status_port=$(setting FRANCA_STATUS_PORT); status_port=${status_port:-8081}
volume() { docker volume inspect --format '{{.Mountpoint}}' "${project}_$1" 2>/dev/null; }
show() { if [ -f "$1" ]; then head -c 4000 "$1"; echo; fi; }
echo '##env'
grep -E '^(FRANCA_VERSION|FRANCA_[A-Z]+_IMAGE|COMPOSE_PROFILES)=' "$bundle/.env" 2>/dev/null
echo '##system'
echo "wsl-started=$(uptime -s 2>/dev/null)"
echo "docker=$(systemctl is-active docker 2>/dev/null)"
echo '##containers'
ids=$(docker ps -aq --filter "label=com.docker.compose.project=$project" --filter label=com.docker.compose.oneoff=False 2>/dev/null)
if [ -n "$ids" ]; then
    docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}|{{.State.Status}}|{{.State.StartedAt}}|{{.RestartCount}}|{{.Config.Image}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}' $ids 2>/dev/null
fi
echo '##health'
curl -sS -m 10 "http://127.0.0.1:$port/api/v1/health" 2>/dev/null; echo
echo '##checks'
curl -fsS -m 10 "http://127.0.0.1:$status_port/api/v1/endpoints/statuses?page=1&pageSize=1" 2>/dev/null; echo
echo '##updater'
show "$(volume updater-status)/updater.json"
backup_status=$(volume backup-status)
echo '##backup'
show "$backup_status/backup.json"
echo '##restore-test'
show "$backup_status/restore-test.json"
echo '##restore'
show "$backup_status/restore.json"
echo '##database-copies'
data=$(volume app-data)
if [ -n "$data" ]; then
    find "$data" -maxdepth 2 -type f -name 'franca-*.db' -printf '%P|%s|%T@\n' 2>/dev/null
fi
echo '##heartbeat'
status=$(docker ps -q --filter "label=com.docker.compose.project=$project" --filter label=com.docker.compose.service=status 2>/dev/null | head -n 1)
if [ -n "$status" ]; then
    docker logs -t "$status" 2>&1 | grep -E 'franca-status: (a heartbeat|the heartbeat)' | tail -n 50
fi
exit 0
'@

# PowerShell ends each line it pipes to a program with a carriage return, which tr removes before sh reads the script.
$CollectCommand = @('-d', $FrancaDistro, '-u', 'root', '-e', 'sh', '-c', "tr -d '\r' | sh")

# The fields of each status file that go in the report, after the result and its time, with their labels.
$UpdaterFields = [ordered] @{ installed = 'installed'; latest = 'newest release'; lastSucceededAt = 'last success'; message = 'message' }
$BackupFields = [ordered] @{ snapshot = 'snapshot'; lastSucceededAt = 'last success'; message = 'message' }
$RestoreTestFields = [ordered] @{ lastPassedAt = 'last pass'; appVersion = 'app version on the copy'; message = 'message' }
$RestoreFields = [ordered] @{ sessionsEnded = 'sign-ins ended'; message = 'message' }
$MessageLimit = 300

function Split-CollectedText {
    <# The output of the collection script, as a dictionary from each part's name to its lines. Empty lines are left out. #>
    param([AllowEmptyCollection()] [AllowEmptyString()] [string[]] $Line = @())
    $sections = [ordered] @{}
    $name = $null
    foreach ($text in @($Line)) {
        if ($text -match '^##([a-z-]+)$') {
            $name = $Matches[1]
            $sections[$name] = [string[]] @()
        } elseif ($null -ne $name -and $text.Trim()) {
            $sections[$name] += $text
        }
    }
    return $sections
}

function Get-SectionLine {
    <# The lines of one part, or an empty list when the part is missing. #>
    param([Parameter(Mandatory)] [Collections.Specialized.OrderedDictionary] $Section, [Parameter(Mandatory)] [string] $Name)
    if ($Section.Contains($Name)) { return , [string[]] $Section[$Name] }
    return , [string[]] @()
}

function Select-BundleSetting {
    <# The lines of .env that the report uses: the version, the image names and the profiles. Others are dropped. #>
    param([AllowEmptyCollection()] [string[]] $Line = @())
    $setting = @{}
    foreach ($text in @($Line)) {
        if ($text -match '^(FRANCA_VERSION|FRANCA_[A-Z]+_IMAGE|COMPOSE_PROFILES)=(.*)$') {
            $setting[$Matches[1]] = $Matches[2].Trim().Trim('"', "'")
        }
    }
    return $setting
}

function Split-Field {
    <# A line split at a separator into exactly Count fields. Missing fields are empty, and the last field keeps the rest. #>
    param([AllowEmptyString()] [string] $Text, [Parameter(Mandatory)] [string] $Separator, [Parameter(Mandatory)] [int] $Count)
    $fields = [string[]] ($Text -split [regex]::Escape($Separator), $Count)
    return [string[]] ($fields + (@('') * ($Count - $fields.Count)))
}

function Get-Field {
    <# A field of an object from ConvertFrom-Json, or nothing when it has no such field. #>
    param($Object, [Parameter(Mandatory)] [string] $Name)
    if ($null -eq $Object) { return $null }
    $property = $Object.PSObject.Properties[$Name]
    if ($property) { return $property.Value }
    return $null
}

function ConvertFrom-DockerTime {
    <# A time as Docker writes it (2026-12-01T09:59:10.123456789Z), in UTC, or nothing for a container that never started. #>
    param([AllowEmptyString()] [string] $Text)
    if ($Text -notmatch '^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?Z$') { return $null }
    $styles = [Globalization.DateTimeStyles] 'AssumeUniversal, AdjustToUniversal'
    $time = [DateTime]::ParseExact($Matches[1], "yyyy-MM-dd'T'HH:mm:ss", $Invariant, $styles)
    if ($time.Year -lt 2000) { return $null }
    return $time
}

function ConvertTo-UtcTime {
    <# A time from a status file, a log or Windows, in UTC, or nothing when it cannot be read. #>
    param($Value)
    if ($Value -is [DateTime]) { return $Value.ToUniversalTime() }
    if ($Value -is [DateTimeOffset]) { return $Value.UtcDateTime }
    $text = [string] $Value
    $docker = ConvertFrom-DockerTime -Text $text
    if ($null -ne $docker) { return $docker }
    $parsed = [DateTimeOffset]::MinValue
    if ($text -match '^\d{4}-\d\d-\d\d' -and [DateTimeOffset]::TryParse($text, $Invariant, [Globalization.DateTimeStyles]::AssumeUniversal, [ref] $parsed)) {
        return $parsed.UtcDateTime
    }
    return $null
}

function Format-UtcTime {
    param($Value)
    $time = ConvertTo-UtcTime -Value $Value
    if ($null -eq $time) { return 'unknown' }
    return $time.ToString('yyyy-MM-dd HH:mm', $Invariant) + ' UTC'
}

function Format-Duration {
    param([Parameter(Mandatory)] [TimeSpan] $Span)
    if ($Span.TotalMinutes -lt 1) { return 'less than a minute' }
    $days = [int] [Math]::Floor($Span.TotalDays)
    if ($days -gt 0) { return "$days d $($Span.Hours) h $($Span.Minutes) min" }
    if ($Span.Hours -gt 0) { return "$($Span.Hours) h $($Span.Minutes) min" }
    return "$($Span.Minutes) min"
}

function Format-ImageName {
    <# An image as its name and the first 12 characters of its digest, such as franca-app@sha256:1a2b3c4d5e6f. #>
    param([AllowEmptyString()] [string] $Image)
    $name = ($Image -split '/')[-1]
    if ($name -match '^(.+)@sha256:([0-9a-f]{12})[0-9a-f]*$') { return "$($Matches[1])@sha256:$($Matches[2])" }
    return $name
}

function Format-ContainerLine {
    <#
    One line for each container: its state, how long it has run, its restarts and its image. When the image is not the
    one that .env names, both are given. A new updater or backup image is used from the next start of the bundle.
    #>
    param(
        [AllowEmptyCollection()] [string[]] $Line = @(),
        [Parameter(Mandatory)] [hashtable] $Setting,
        [Parameter(Mandatory)] [DateTime] $Now
    )
    $lines = @(foreach ($text in @($Line)) {
            $service, $state, $started, $restarts, $image, $health = Split-Field -Text $text -Separator '|' -Count 6
            $described = if ($health) { "$state ($health)" } else { $state }
            $since = ConvertFrom-DockerTime -Text $started
            if ($state -eq 'running' -and $null -ne $since) {
                $described += ", up $(Format-Duration -Span ($Now - $since)) since $(Format-UtcTime -Value $since)"
            }
            $described += ", restarts $restarts, $(Format-ImageName -Image $image)"
            $key = 'FRANCA_' + $service.ToUpperInvariant().Replace('-', '_') + '_IMAGE'
            if ($Setting.ContainsKey($key) -and $Setting[$key] -ne $image) {
                $described += ", .env names $(Format-ImageName -Image $Setting[$key])"
            }
            "  ${service}: $described"
        })
    if ($lines.Count -eq 0) { return '  No Franca containers were found.' }
    return $lines
}

function Format-StatusValue {
    param($Value)
    if ($Value -is [DateTime] -or ([string] $Value) -match '^\d{4}-\d\d-\d\dT\d\d:\d\d') { return Format-UtcTime -Value $Value }
    $text = ([string] $Value) -replace '\s+', ' '
    if ($text.Length -gt $MessageLimit) { return $text.Substring(0, $MessageLimit) + '...' }
    return $text
}

function Format-StatusFile {
    <# One line from a status file of the updater or the backup: the result, its time, and the fields given. #>
    param(
        [Parameter(Mandatory)] [string] $Title,
        [AllowEmptyCollection()] [string[]] $Line = @(),
        [Parameter(Mandatory)] [Collections.Specialized.OrderedDictionary] $Field
    )
    $json = (@($Line) -join "`n").Trim()
    if (-not $json) { return "${Title}: none yet" }
    try { $status = $json | ConvertFrom-Json } catch { return "${Title}: the status file could not be read" }
    $first = [string] (Get-Field -Object $status -Name 'result')
    foreach ($timeField in @('checkedAt', 'testedAt', 'at')) {
        $time = Get-Field -Object $status -Name $timeField
        if ($null -ne $time) { $first += " at $(Format-UtcTime -Value $time)"; break }
    }
    $parts = @($first)
    foreach ($key in $Field.Keys) {
        $value = Get-Field -Object $status -Name $key
        if ($null -ne $value -and ([string] $value) -ne '') { $parts += "$($Field[$key]) $(Format-StatusValue -Value $value)" }
    }
    return "${Title}: " + ($parts -join '; ')
}

function Format-DatabaseCopy {
    <# The copies of the database in the app's volume (path|bytes|seconds since 1970), with their size and time. #>
    param([AllowEmptyCollection()] [string[]] $Line = @())
    $lines = @(foreach ($text in @($Line)) {
            $path, $bytes, $seconds = Split-Field -Text $text -Separator '|' -Count 3
            try {
                $size = ([double]::Parse($bytes, $Invariant) / 1MB).ToString('0.0', $Invariant) + ' MB'
                $time = [DateTimeOffset]::FromUnixTimeSeconds([int64] [Math]::Floor([double]::Parse($seconds, $Invariant))).UtcDateTime
                "  $path, $size, $(Format-UtcTime -Value $time)"
            } catch {
                # A line that cannot be read does not stop the report.
                "  $path, size and time unknown"
            }
        })
    if ($lines.Count -eq 0) { return '  none' }
    return $lines
}

function Format-HealthAnswer {
    param([AllowEmptyCollection()] [AllowEmptyString()] [string[]] $Line = @())
    $json = (@($Line) -join "`n").Trim()
    if (-not $json) { return 'no answer' }
    try { $answer = $json | ConvertFrom-Json } catch { return 'an answer that could not be read' }
    return "$(Get-Field -Object $answer -Name 'status'), version $(Get-Field -Object $answer -Name 'version')"
}

function Format-CheckSummary {
    <# How many checks on the health dashboard pass, with the names of the ones that fail or have no result yet. #>
    param([AllowEmptyCollection()] [AllowEmptyString()] [string[]] $Line = @())
    $json = (@($Line) -join "`n").Trim()
    if (-not $json) { return 'the dashboard did not answer' }
    try { $endpoints = $json | ConvertFrom-Json } catch { return 'the dashboard gave an answer that could not be read' }
    $passing = 0
    $failing = @()
    $waiting = @()
    $count = 0
    foreach ($endpoint in $endpoints) {
        $count++
        $name = "$(Get-Field -Object $endpoint -Name 'group')/$(Get-Field -Object $endpoint -Name 'name')"
        $results = @(Get-Field -Object $endpoint -Name 'results' | Where-Object { $null -ne $_ })
        if ($results.Count -eq 0) { $waiting += $name }
        elseif ((Get-Field -Object $results[-1] -Name 'success') -eq $true) { $passing++ }
        else { $failing += $name }
    }
    $text = "$passing of $count pass."
    if ($failing.Count) { $text += " Failing: $($failing -join ', ')." }
    if ($waiting.Count) { $text += " No result yet: $($waiting -join ', ')." }
    return $text
}

function Format-HeartbeatLog {
    <#
    Whether the heartbeat to healthchecks.io is sent, from the status container's log: the last start of the heartbeat,
    and the sends that failed since then. The log has no ping address. Whether healthchecks.io received the heartbeats
    is shown on the check's page there.
    #>
    param([AllowEmptyCollection()] [string[]] $Line = @())
    $started = $null
    $every = ''
    $off = $null
    $failures = 0
    $lastFailure = $null
    foreach ($text in @($Line)) {
        $stamp, $message = Split-Field -Text $text -Separator ' ' -Count 2
        if ($message -match 'a heartbeat is sent to healthchecks\.io every (\d+) seconds') {
            $started = ConvertTo-UtcTime -Value $stamp
            $every = $Matches[1]
            $off = $null
            $failures = 0
            $lastFailure = $null
        } elseif ($message -match 'the heartbeat is off: (.*)$') {
            $off = $Matches[1]
            $started = $null
        } elseif ($message -match 'could not be sent' -and $null -ne $started) {
            $failures++
            $lastFailure = ConvertTo-UtcTime -Value $stamp
        }
    }
    if ($null -ne $off) { return "off ($off)" }
    if ($null -eq $started) { return 'no heartbeat in the status log (no ping address was given, or the status container is not running)' }
    $text = "on since $(Format-UtcTime -Value $started) (every $every seconds); failed sends since then: $failures"
    if ($null -ne $lastFailure) { $text += ", the last at $(Format-UtcTime -Value $lastFailure)" }
    return $text
}

function Format-TaskResult {
    <# The last result of a scheduled task, in words. 267009 (0x41301) means the task is running. #>
    param([Parameter(Mandatory)] [int64] $Code)
    switch ($Code) {
        267009 { return 'running' }
        267011 { return 'has not run yet' }
        0 { return 'finished without an error' }
        default { return 'error code 0x' + $Code.ToString('X8', $Invariant) }
    }
}

function Protect-ReportText {
    <#
    Hides ping addresses, ntfy addresses with their topic, Tailscale keys, Google client secrets and e-mail addresses,
    in case one reached the text.
    #>
    param([AllowEmptyCollection()] [AllowEmptyString()] [string[]] $Line = @())
    $patterns = @(
        '(https?://)?hc-ping\.com/\S+',
        '(https?://)?ntfy\.sh/\S+',
        'tskey-\S+',
        'GOCSPX-\S+',
        '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
    )
    return @(foreach ($text in @($Line)) {
            foreach ($pattern in $patterns) { $text = $text -replace $pattern, '[hidden]' }
            $text
        })
}

function New-FrancaReport {
    <# The report's lines, from the output of the collection script and the facts from Windows. #>
    param(
        [AllowEmptyCollection()] [AllowEmptyString()] [string[]] $Collected = @(),
        [Parameter(Mandatory)] [hashtable] $Windows,
        [Parameter(Mandatory)] [DateTime] $Now
    )
    $section = Split-CollectedText -Line $Collected
    $setting = Select-BundleSetting -Line (Get-SectionLine -Section $section -Name 'env')
    $system = @{}
    foreach ($text in (Get-SectionLine -Section $section -Name 'system')) {
        $name, $value = Split-Field -Text $text -Separator '=' -Count 2
        $system[$name] = $value
    }
    $report = @("Franca report, $(Format-UtcTime -Value $Now)")
    $report += "Windows started: $(Format-UtcTime -Value $Windows['WindowsStarted'])"
    if ($Windows['TaskState']) {
        $result = if ($null -ne $Windows['TaskResult']) { Format-TaskResult -Code $Windows['TaskResult'] } else { 'no result' }
        $report += "Scheduled task ${TaskName}: $($Windows['TaskState']), last started $(Format-UtcTime -Value $Windows['TaskLastRun']), $result"
    } else {
        $report += "Scheduled task ${TaskName}: not found"
    }
    $report += "Franca system started: $($system['wsl-started']); Docker: $($system['docker'])"
    $report += "Version in .env: $($setting['FRANCA_VERSION']); health check: $(Format-HealthAnswer -Line (Get-SectionLine -Section $section -Name 'health'))"
    $containers = Get-SectionLine -Section $section -Name 'containers'
    $report += 'Containers:'
    $report += Format-ContainerLine -Line $containers -Setting $setting -Now $Now
    $report += "Containers started after Windows started: $(Test-ContainerStart -Container $containers -WindowsStarted $Windows['WindowsStarted'])"
    $report += Format-StatusFile -Title 'Last update' -Line (Get-SectionLine -Section $section -Name 'updater') -Field $UpdaterFields
    $report += Format-StatusFile -Title 'Last backup' -Line (Get-SectionLine -Section $section -Name 'backup') -Field $BackupFields
    $report += Format-StatusFile -Title 'Last restore test' -Line (Get-SectionLine -Section $section -Name 'restore-test') -Field $RestoreTestFields
    $report += Format-StatusFile -Title 'Last restore from a backup' -Line (Get-SectionLine -Section $section -Name 'restore') -Field $RestoreFields
    $report += 'Copies of the database (from updates and restores):'
    $report += Format-DatabaseCopy -Line (Get-SectionLine -Section $section -Name 'database-copies')
    $report += "Checks on the dashboard: $(Format-CheckSummary -Line (Get-SectionLine -Section $section -Name 'checks'))"
    $report += "Heartbeat: $(Format-HeartbeatLog -Line (Get-SectionLine -Section $section -Name 'heartbeat'))"
    return Protect-ReportText -Line $report
}

function Test-ContainerStart {
    <# yes when each running container started after Windows did, which is the case after a restart of the PC. #>
    param([AllowEmptyCollection()] [string[]] $Container = @(), $WindowsStarted)
    $boot = ConvertTo-UtcTime -Value $WindowsStarted
    $starts = @(foreach ($text in @($Container)) {
            $fields = $text -split '\|'
            if ($fields.Count -ge 3 -and $fields[1] -eq 'running') { ConvertFrom-DockerTime -Text $fields[2] }
        }) | Where-Object { $null -ne $_ }
    if ($null -eq $boot -or @($starts).Count -eq 0) { return 'unknown' }
    if (@($starts | Where-Object { $_ -lt $boot }).Count -gt 0) { return 'no' }
    return 'yes'
}

function Get-WindowsFact {
    <# When Windows started, and the state of the scheduled task that starts Franca. A fact that cannot be read is left out. #>
    $facts = @{}
    try {
        $facts['WindowsStarted'] = (Get-CimInstance -ClassName Win32_OperatingSystem).LastBootUpTime.ToUniversalTime()
    } catch {
        Write-Verbose "The start time of Windows could not be read: $($_.Exception.Message)"
    }
    try {
        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction Stop
        $info = Get-ScheduledTaskInfo -TaskName $TaskName -ErrorAction Stop
        $facts['TaskState'] = [string] $task.State
        $facts['TaskLastRun'] = $info.LastRunTime.ToUniversalTime()
        $facts['TaskResult'] = [int64] $info.LastTaskResult
    } catch {
        Write-Verbose "The scheduled task could not be read: $($_.Exception.Message)"
    }
    return $facts
}

function Invoke-FrancaCollect {
    <# Runs the collection script as root in the Franca system and returns its output. #>
    $output = $CollectScript | & wsl.exe @CollectCommand
    if ($LASTEXITCODE -ne 0) { throw "The Franca system did not answer (wsl.exe exit code $LASTEXITCODE)." }
    return @($output)
}

function Show-FrancaReport {
    Write-Host 'Reading the state of Franca. This takes up to a minute.'
    $report = New-FrancaReport -Collected (Invoke-FrancaCollect) -Windows (Get-WindowsFact) -Now ([DateTime]::UtcNow)
    Write-Host ''
    foreach ($text in $report) { Write-Host $text }
    Write-Host ''
    try {
        Set-Clipboard -Value ($report -join "`r`n")
        Write-Host 'The report is copied. Paste it into the chat with Claude.' -ForegroundColor Green
    } catch {
        Write-Host 'The report could not be copied. Select it with the mouse and press Enter to copy it.'
        Write-Host 'Then paste it into the chat with Claude.'
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    try {
        Show-FrancaReport
    } catch {
        Write-Host ''
        Write-Host "The report stopped: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host 'Copy this message into the chat with Claude.'
        exit 1
    }
}
