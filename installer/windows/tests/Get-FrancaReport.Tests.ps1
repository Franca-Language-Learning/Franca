# Tests for the parts of the M0 rehearsal report that do not need Windows (story E01-019). Run with Pester 5:
#   pwsh -c "Invoke-Pester installer/windows/tests"
BeforeAll {
    . (Join-Path $PSScriptRoot '..' 'Get-FrancaReport.ps1')

    # What the collection script prints in the Franca system, with made-up values. The ping address and the e-mail
    # address are planted, to check that they do not reach the report.
    $script:Collected = @(
        '##env'
        'FRANCA_VERSION=0.1.1'
        'FRANCA_APP_IMAGE=ghcr.io/franca-language-learning/franca-app@sha256:1111111111111111111111111111111111111111111111111111111111111111'
        'FRANCA_UPDATER_IMAGE=ghcr.io/franca-language-learning/franca-updater@sha256:2222222222222222222222222222222222222222222222222222222222222222'
        'FRANCA_OWNER_EMAIL=owner@example.org'
        'COMPOSE_PROFILES=updates,backups,tailnet,monitoring'
        '##system'
        'wsl-started=2026-12-01 09:58:30'
        'docker=active'
        '##containers'
        'app|running|2026-12-01T09:59:10.123456789Z|0|ghcr.io/franca-language-learning/franca-app@sha256:1111111111111111111111111111111111111111111111111111111111111111|healthy'
        'updater|running|2026-12-01T09:59:12.5Z|1|ghcr.io/franca-language-learning/franca-updater@sha256:3333333333333333333333333333333333333333333333333333333333333333|'
        '##health'
        '{"status":"ok","version":"v0.1.1"}'
        '##checks'
        '[{"name":"App","group":"Franca","key":"franca_app","results":[{"success":true}]},{"name":"Tailscale","group":"Franca","key":"franca_tailscale","results":[{"success":false}]},{"name":"Update","group":"Nightly","key":"nightly_update","results":[]}]'
        '##updater'
        '{"result": "installed", "checkedAt": "2026-12-01T09:40:05+00:00", "installed": "0.1.1", "latest": "0.1.1", "message": "Installed 0.1.1; snapshot /data/snapshots/franca-20261201T094005Z-before-0.1.1.db", "lastSucceededAt": "2026-12-01T09:40:05+00:00"}'
        '##backup'
        '{"result": "backed-up", "at": "2026-12-01T09:45:00+00:00", "snapshot": "a1b2c3d4", "lastSucceededAt": "2026-12-01T09:45:00+00:00", "message": "The database was backed up"}'
        '##restore-test'
        '##restore'
        '{"result": "restored", "at": "2026-12-01T09:50:00+00:00", "sessionsEnded": "2", "message": "The latest backup was put in place"}'
        '##database-copies'
        'franca-before-restore-20261201T095000Z.db|2097152|1796118600.0000000000'
        'snapshots/franca-20261201T094005Z-before-0.1.1.db|1048576|1796118005.0000000000'
        '##heartbeat'
        '2026-12-01T09:59:20.000000000Z franca-status: a heartbeat is sent to healthchecks.io every 300 seconds'
        '2026-12-01T10:04:21.000000000Z franca-status: the heartbeat to healthchecks.io could not be sent https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b'
    )
    $script:Now = [DateTime]::new(2026, 12, 1, 10, 15, 0, [DateTimeKind]::Utc)
}

Describe 'Split-CollectedText' {
    It 'gives the lines of each section by its name' {
        $sections = Split-CollectedText -Line $script:Collected
        $sections['system'] | Should -Be @('wsl-started=2026-12-01 09:58:30', 'docker=active')
        $sections['restore-test'].Count | Should -Be 0
    }
    It 'leaves out lines before the first section' {
        $sections = Split-CollectedText -Line @('noise', '##env', 'FRANCA_VERSION=1.0.0')
        @($sections.Keys) | Should -Be @('env')
    }
}

Describe 'Select-BundleSetting' {
    It 'keeps the version, the image names and the profiles' {
        $setting = Select-BundleSetting -Line @('FRANCA_VERSION=0.1.1', 'COMPOSE_PROFILES=updates', 'FRANCA_APP_IMAGE=x@sha256:1')
        $setting['FRANCA_VERSION'] | Should -Be '0.1.1'
        $setting['COMPOSE_PROFILES'] | Should -Be 'updates'
        $setting['FRANCA_APP_IMAGE'] | Should -Be 'x@sha256:1'
    }
    It 'drops every other line of .env, such as the e-mail address and the Google client id' {
        $setting = Select-BundleSetting -Line @('FRANCA_OWNER_EMAIL=owner@example.org', 'FRANCA_GOOGLE_CLIENT_ID=1-a.apps.googleusercontent.com')
        $setting.Count | Should -Be 0
    }
}

Describe 'Times and durations' {
    It 'reads the times that Docker writes, with nine digits after the second' {
        $time = ConvertFrom-DockerTime -Text '2026-12-01T09:59:10.123456789Z'
        $time.Kind | Should -Be 'Utc'
        $time.ToString('yyyy-MM-dd HH:mm:ss') | Should -Be '2026-12-01 09:59:10'
    }
    It 'gives nothing for a container that has not started' {
        ConvertFrom-DockerTime -Text '0001-01-01T00:00:00Z' | Should -BeNullOrEmpty
    }
    It 'writes a time from a status file in UTC' {
        Format-UtcTime -Value '2026-12-01T10:40:05+01:00' | Should -Be '2026-12-01 09:40 UTC'
    }
    It 'writes a time that ConvertFrom-Json has read as a date in UTC' {
        Format-UtcTime -Value ([DateTimeOffset]::Parse('2026-12-01T09:40:05+00:00').LocalDateTime) | Should -Be '2026-12-01 09:40 UTC'
    }
    It 'writes durations in days, hours and minutes' {
        Format-Duration -Span ([TimeSpan]::FromSeconds(40)) | Should -Be 'less than a minute'
        Format-Duration -Span ([TimeSpan]::FromMinutes(62)) | Should -Be '1 h 2 min'
        Format-Duration -Span ([TimeSpan]::FromHours(51)) | Should -Be '2 d 3 h 0 min'
    }
}

Describe 'Format-ImageName' {
    It 'shortens an image to its name and the start of its digest' {
        $image = 'ghcr.io/franca-language-learning/franca-app@sha256:1111111111111111111111111111111111111111111111111111111111111111'
        Format-ImageName -Image $image | Should -Be 'franca-app@sha256:111111111111'
    }
    It 'keeps a tag' {
        Format-ImageName -Image 'franca/app:0.1.0-dev' | Should -Be 'app:0.1.0-dev'
    }
}

Describe 'Format-ContainerLine' {
    BeforeAll {
        $script:Sections = Split-CollectedText -Line $script:Collected
        $script:Lines = Format-ContainerLine -Line $script:Sections['containers'] -Setting (Select-BundleSetting -Line $script:Sections['env']) -Now $script:Now
    }
    It 'gives the state, the time since the start and the image of each container' {
        $script:Lines[0] | Should -Be '  app: running (healthy), up 15 min since 2026-12-01 09:59 UTC, restarts 0, franca-app@sha256:111111111111'
    }
    It 'says when the running image is not the one in .env' {
        $script:Lines[1] | Should -BeLike '*franca-updater@sha256:333333333333, .env names franca-updater@sha256:222222222222'
    }
    It 'says when there are no containers' {
        Format-ContainerLine -Line @() -Setting @{} -Now $script:Now | Should -Be '  No Franca containers were found.'
    }
}

Describe 'Format-StatusFile' {
    It 'gives the fields of the updater status file' {
        $sections = Split-CollectedText -Line $script:Collected
        $text = Format-StatusFile -Title 'Last update' -Line $sections['updater'] -Field $UpdaterFields
        $text | Should -BeLike 'Last update: installed at 2026-12-01 09:40 UTC; installed 0.1.1; newest release 0.1.1; *'
        $text | Should -BeLike '*message Installed 0.1.1; snapshot /data/snapshots/*'
    }
    It 'says when there is no result yet' {
        Format-StatusFile -Title 'Last restore test' -Line @() -Field $RestoreTestFields | Should -Be 'Last restore test: none yet'
    }
    It 'says when the file cannot be read' {
        Format-StatusFile -Title 'Last backup' -Line @('{not json') -Field $BackupFields | Should -Be 'Last backup: the status file could not be read'
    }
}

Describe 'Format-DatabaseCopy' {
    It 'lists the copies of the database with their size and time' {
        $lines = Format-DatabaseCopy -Line @('snapshots/franca-x.db|1048576|1796118005.5')
        $lines | Should -Be @('  snapshots/franca-x.db, 1.0 MB, 2026-12-01 09:40 UTC')
    }
    It 'says when there are none' {
        Format-DatabaseCopy -Line @() | Should -Be '  none'
    }
    It 'gives the name of a copy whose size or time cannot be read, and goes on with the others' {
        $lines = Format-DatabaseCopy -Line @('snapshots/franca-odd.db||', 'snapshots/franca-x.db|1048576|1796118005.5')
        $lines | Should -Be @('  snapshots/franca-odd.db, size and time unknown', '  snapshots/franca-x.db, 1.0 MB, 2026-12-01 09:40 UTC')
    }
}

Describe 'Format-HealthAnswer' {
    It 'gives the status and version of the app' {
        Format-HealthAnswer -Line @('{"status":"ok","version":"v0.1.1"}') | Should -Be 'ok, version v0.1.1'
    }
    It 'says when the app did not answer' {
        Format-HealthAnswer -Line @('') | Should -Be 'no answer'
    }
}

Describe 'Format-CheckSummary' {
    It 'counts the checks that pass and names the ones that fail or have no result' {
        $sections = Split-CollectedText -Line $script:Collected
        Format-CheckSummary -Line $sections['checks'] | Should -Be '1 of 3 pass. Failing: Franca/Tailscale. No result yet: Nightly/Update.'
    }
    It 'says when the dashboard did not answer' {
        Format-CheckSummary -Line @() | Should -Be 'the dashboard did not answer'
    }
}

Describe 'Format-HeartbeatLog' {
    It 'gives the start of the heartbeat and the failed sends since then' {
        $sections = Split-CollectedText -Line $script:Collected
        Format-HeartbeatLog -Line $sections['heartbeat'] |
            Should -Be 'on since 2026-12-01 09:59 UTC (every 300 seconds); failed sends since then: 1, the last at 2026-12-01 10:04 UTC'
    }
    It 'counts only the failures after the last start' {
        $log = @(
            '2026-11-30T08:00:00Z franca-status: a heartbeat is sent to healthchecks.io every 300 seconds'
            '2026-11-30T09:00:00Z franca-status: the heartbeat to healthchecks.io could not be sent'
            '2026-12-01T09:59:20Z franca-status: a heartbeat is sent to healthchecks.io every 300 seconds'
        )
        Format-HeartbeatLog -Line $log | Should -Be 'on since 2026-12-01 09:59 UTC (every 300 seconds); failed sends since then: 0'
    }
    It 'says why the heartbeat is off' {
        Format-HeartbeatLog -Line @('2026-12-01T09:59:20Z franca-status: the heartbeat is off: the healthchecks.io ping address is not a plain web address') |
            Should -Be 'off (the healthchecks.io ping address is not a plain web address)'
    }
    It 'says when there is no heartbeat in the log' {
        Format-HeartbeatLog -Line @() | Should -Be 'no heartbeat in the status log (no ping address was given, or the status container is not running)'
    }
}

Describe 'Format-TaskResult' {
    It 'names the codes of a running task and a task that finished' {
        Format-TaskResult -Code 267009 | Should -Be 'running'
        Format-TaskResult -Code 0 | Should -Be 'finished without an error'
        Format-TaskResult -Code 1 | Should -Be 'error code 0x00000001'
    }
}

Describe 'Protect-ReportText' {
    It 'hides ping addresses, auth keys, client secrets and e-mail addresses' {
        $lines = Protect-ReportText -Line @(
            'a https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b b'
            'tskey-auth-abc123 GOCSPX-secret owner@example.org'
        )
        $lines[0] | Should -Be 'a [hidden] b'
        $lines[1] | Should -Be '[hidden] [hidden] [hidden]'
    }
    It 'hides a ping address without https:// and an ntfy address with its topic' {
        $lines = Protect-ReportText -Line @('hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b', 'https://ntfy.sh/franca-k3v9x2m8q1w7 ntfy.sh/franca-k3v9x2m8q1w7')
        $lines | Should -Be @('[hidden]', '[hidden] [hidden]')
    }
}

Describe 'New-FrancaReport' {
    BeforeAll {
        $windows = @{
            WindowsStarted = [DateTime]::new(2026, 12, 1, 9, 58, 0, [DateTimeKind]::Utc)
            TaskState      = 'Running'
            TaskLastRun    = [DateTime]::new(2026, 12, 1, 9, 58, 5, [DateTimeKind]::Utc)
            TaskResult     = 267009
        }
        $script:Report = New-FrancaReport -Collected $script:Collected -Windows $windows -Now $script:Now
        $script:Text = $script:Report -join "`n"
    }
    It 'has the parts the owner pastes into the chat' {
        $script:Report[0] | Should -Be 'Franca report, 2026-12-01 10:15 UTC'
        $script:Text | Should -Match 'Windows started: 2026-12-01 09:58 UTC'
        $script:Text | Should -Match 'Scheduled task Franca: Running, last started 2026-12-01 09:58 UTC, running'
        $script:Text | Should -Match 'Franca system started: 2026-12-01 09:58:30; Docker: active'
        $script:Text | Should -Match 'Version in \.env: 0\.1\.1; health check: ok, version v0\.1\.1'
        $script:Text | Should -Match 'Last backup: backed-up at 2026-12-01 09:45 UTC'
        $script:Text | Should -Match 'Last restore test: none yet'
        $script:Text | Should -Match 'Last restore from a backup: restored at 2026-12-01 09:50 UTC; sign-ins ended 2'
        $script:Text | Should -Match 'franca-before-restore-20261201T095000Z\.db, 2\.0 MB'
        $script:Text | Should -Match 'Heartbeat: on since'
    }
    It 'says whether the containers started after Windows' {
        $script:Text | Should -Match 'Containers started after Windows started: yes'
    }
    It 'has no secrets and no e-mail address' {
        $script:Text | Should -Not -Match 'hc-ping\.com'
        $script:Text | Should -Not -Match 'owner@example\.org'
    }
    It 'hides a secret or an e-mail address in any part of the text that is printed' {
        # Made-up secrets in the fields that the report prints: the messages of the status files, the version in the
        # health answer, the name of a check and the reason why the heartbeat is off. Without the filter, each of
        # them would reach the report.
        $planted = @(
            '##health'
            '{"status":"ok","version":"learner@example.org"}'
            '##checks'
            '[{"name":"https://ntfy.sh/franca-k3v9x2m8q1w7","group":"Franca","results":[{"success":false}]}]'
            '##updater'
            '{"result": "check-failed", "checkedAt": "2026-12-01T09:40:05+00:00", "message": "https://hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b"}'
            '##backup'
            '{"result": "backup-failed", "at": "2026-12-01T09:45:00+00:00", "message": "tskey-auth-x"}'
            '##restore'
            '{"result": "restore-failed", "at": "2026-12-01T09:50:00+00:00", "message": "GOCSPX-made-up-secret"}'
            '##heartbeat'
            '2026-12-01T09:59:20Z franca-status: the heartbeat is off: hc-ping.com/0f5a7c2e-1b3d-4e8f-9a6b-2c4d6e8f0a1b'
        )
        $text = (New-FrancaReport -Collected $planted -Windows @{} -Now $script:Now) -join "`n"
        foreach ($secret in @('learner@example', 'ntfy.sh', 'franca-k3v9x2m8q1w7', 'hc-ping', '0f5a7c2e', 'tskey', 'GOCSPX')) {
            $text | Should -Not -Match ([regex]::Escape($secret))
        }
        ([regex]::Matches($text, '\[hidden\]')).Count | Should -Be 6
    }
    It 'works without the facts from Windows' {
        $report = New-FrancaReport -Collected $script:Collected -Windows @{} -Now $script:Now
        ($report -join "`n") | Should -Match 'Windows started: unknown'
    }
}

Describe 'The collection script' {
    It 'reads only the listed lines of .env' {
        $CollectScript | Should -Match ([regex]::Escape("grep -E '^(FRANCA_VERSION|FRANCA_[A-Z]+_IMAGE|COMPOSE_PROFILES)='"))
    }
    It 'changes nothing in the Franca system' {
        $CollectScript | Should -Not -Match 'docker (compose )?(run|exec|stop|start|restart|rm|up|down)\b'
        $CollectScript | Should -Not -Match '(^|\s)(rm|mv|cp|tee)\s'
        ($CollectScript -replace '2>/dev/null|2>&1', '') | Should -Not -Match '>'
    }
    It 'is passed to sh without the carriage returns that PowerShell adds' {
        $CollectCommand | Should -Be @('-d', 'Franca', '-u', 'root', '-e', 'sh', '-c', "tr -d '\r' | sh")
    }
}
