# Only loaded by the Windows PowerShell profile.
$dotfilesBash = Join-Path $env:ProgramFiles 'Git\bin\bash.exe'
$dotfilesAgents = (Join-Path $HOME 'Dotfiles\agents').Replace('\','/')
if ((Test-Path -LiteralPath $dotfilesBash) -and (Test-Path -LiteralPath "$dotfilesAgents/sync.sh")) {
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
