# Only loaded by the Windows PowerShell profile.
$dotfilesBash = Join-Path $env:ProgramFiles 'Git\bin\bash.exe'
$dotfilesAgents = (Join-Path $HOME 'Dotfiles\agents').Replace('\','/')
if ((Test-Path -LiteralPath $dotfilesBash) -and (Test-Path -LiteralPath "$dotfilesAgents/sync.sh")) {
    function Get-AgentHealth {
        param([switch]$Mcp, [switch]$Progress)
        $healthOptions = @()
        if ($Mcp) { $healthOptions += '--mcp' }
        if ($Progress) { $healthOptions += '--progress' }
        $healthEntry = Join-Path $HOME 'Dotfiles/agents/windows/continuity.py'
        if (Test-Path -LiteralPath $healthEntry) {
            & python -I -B -X utf8 $healthEntry @healthOptions
        }
    }
    $healthJournal = Join-Path $HOME 'AppData/Local/Dotfiles/Continuity/readiness.jsonl'
    if (Test-Path -LiteralPath $healthJournal) {
        try {
            $seen = Join-Path (Split-Path -Parent $healthJournal) 'reported-v2.txt'
            $lastSeen = if (Test-Path -LiteralPath $seen) { Get-Content -LiteralPath $seen -TotalCount 1 }
            $past = [string]::IsNullOrEmpty($lastSeen)
            $unread = @()
            $allWarnings = @()
            foreach ($line in [IO.File]::ReadLines($healthJournal)) {
                try { $entry = $line | ConvertFrom-Json -ErrorAction Stop } catch { continue }
                if ($null -eq $entry.result -or $entry.result -eq 0) { continue }
                $key = ([DateTimeOffset]$entry.when).ToUnixTimeSeconds().ToString() + '-' + $entry.action + '-' + $entry.result
                $event = [PSCustomObject]@{Key=$key; Time=$entry.when; Code=$entry.result}
                $allWarnings += $event
                if ($past) { $unread += $event }
                if ($lastSeen -eq $key) { $past=$true; $unread=@() }
            }
            if (-not $past) { $unread = $allWarnings }
            if ($unread.Count) {
                $recent = $unread[-1]
                $reason = switch ([int]$recent.Code) {
                    2 {'service unavailable or check error'}
                    4 {'still running or queued at check time'}
                    default {'failed, late, missing or changed Friday run'}
                }
                Write-Warning "T3 | $($unread.Count) unread check(s). Last at $($recent.Time) - $reason. Run Get-AgentHealth before retrying."
                Set-Content -LiteralPath $seen -Value $recent.Key -Encoding ascii -ErrorAction Stop
            }
        } catch {
            Write-Verbose 'T3 readiness record unavailable'
        }
    }
    function dotsync-push {
        & $dotfilesBash --noprofile --norc "$dotfilesAgents/push.sh" @args
    }
    if (-not (Get-Job -Name dotsync -ErrorAction SilentlyContinue | Where-Object State -eq 'Running')) {
        Start-Job -Name dotsync -ScriptBlock {
            param($bashFile, $entry)
            $statusDir = Join-Path $HOME 'AppData\Local\Dotfiles'
            [void][System.IO.Directory]::CreateDirectory($statusDir)
            $message = & $bashFile --noprofile --norc $entry 2>&1
            $code = $LASTEXITCODE
            $summary = if ($code -eq 0) { 'synchronized' } else { 'skipped or failed' }
            "$((Get-Date).ToString('o')) $summary ($code)" | Set-Content -LiteralPath (Join-Path $statusDir 'startup.log') -Encoding utf8
            $message
            if ($code -ne 0) { throw "Dotfiles sync exited with $code" }
        } -ArgumentList $dotfilesBash, "$dotfilesAgents/sync.sh" | Out-Null
    }
}
