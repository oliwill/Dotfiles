# Only loaded by the Windows PowerShell profile.
$dotfilesBash = Join-Path $env:ProgramFiles 'Git\bin\bash.exe'
$dotfilesAgents = (Join-Path $HOME 'Dotfiles\agents').Replace('\','/')
if ((Test-Path -LiteralPath $dotfilesBash) -and (Test-Path -LiteralPath "$dotfilesAgents/sync.sh")) {
    function Get-AgentHealth {
        $healthEntry = Join-Path $HOME 'Dotfiles/agents/windows/continuity.py'
        if (Test-Path -LiteralPath $healthEntry) {
            & python -I -B -X utf8 $healthEntry
        }
    }
    $healthJournal = Join-Path $HOME 'AppData/Local/Dotfiles/Continuity/readiness.jsonl'
    if (Test-Path -LiteralPath $healthJournal) {
        try {
            $latestT3 = Get-Content -LiteralPath $healthJournal -Tail 1 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
            if (($latestT3.state -ne 'ready') -or ($latestT3.schedule | Where-Object { $_.overdue -or ($_.missed -and $latestT3.action -eq 'check') })) {
                $seen = Join-Path (Split-Path -Parent $healthJournal) 'reported.txt'
                $previousT3 = if (Test-Path -LiteralPath $seen) { Get-Content -LiteralPath $seen -TotalCount 1 }
                if ($previousT3 -ne $latestT3.when) {
                    Write-Warning 'T3 was offline or missed a scheduled run. Use Get-AgentHealth to review the last result.'
                    Set-Content -LiteralPath $seen -Value $latestT3.when -Encoding ascii -ErrorAction SilentlyContinue
                }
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
