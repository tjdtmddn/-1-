$ErrorActionPreference = 'Stop'
$program = [IO.Path]::GetFullPath($config.executable)
$root = [IO.Path]::GetDirectoryName($program)
$stage = [IO.Path]::GetFullPath($config.stage)
$stageName = [IO.Path]::GetFileName($stage)
if ([IO.Path]::GetDirectoryName($stage) -ne $root -or $stageName -notlike '.daily-mission-update-*') {
    throw 'Invalid update directory.'
}

$runtime = Join-Path $root 'runtime'
$oldProgram = Join-Path $stage 'previous.exe'
$oldRuntime = Join-Path $stage 'previous-runtime'
$payload = Join-Path $stage 'payload'
$newProgram = Join-Path $payload ([IO.Path]::GetFileName($program))
$newRuntime = Join-Path $payload 'runtime'
$ready = Join-Path $stage 'ready'
$hadProgram = $false
$hadRuntime = $false
$placedProgram = $false
$placedRuntime = $false
$newApp = $null
$env:PYINSTALLER_RESET_ENVIRONMENT = '1'

try {
    $previous = Get-Process -Id ([int]$config.pid) -ErrorAction SilentlyContinue
    if ($previous -and -not $previous.WaitForExit(45000)) {
        throw 'The running app did not close.'
    }

    [IO.File]::Move($program, $oldProgram)
    $hadProgram = $true
    [IO.Directory]::Move($runtime, $oldRuntime)
    $hadRuntime = $true
    [IO.Directory]::Move($newRuntime, $runtime)
    $placedRuntime = $true
    [IO.File]::Move($newProgram, $program)
    $placedProgram = $true

    $env:DAILY_MISSION_UPDATE_STAGE = $stage
    try {
        $newApp = Start-Process -FilePath $program -WorkingDirectory $root -PassThru
    } finally {
        Remove-Item Env:DAILY_MISSION_UPDATE_STAGE -ErrorAction SilentlyContinue
    }
    $until = [DateTime]::UtcNow.AddSeconds(45)
    while (-not [IO.File]::Exists($ready)) {
        if ($newApp.HasExited -or [DateTime]::UtcNow -ge $until) {
            throw 'The updated app failed to start.'
        }
        Start-Sleep -Milliseconds 250
    }
} catch {
    $failure = $_
    $restored = $false
    try {
        if ($newApp -and -not $newApp.HasExited) {
            Stop-Process -Id $newApp.Id -Force
            $newApp.WaitForExit()
        }
        if ($placedProgram) { [IO.File]::Move($program, $newProgram) }
        if ($placedRuntime) { [IO.Directory]::Move($runtime, $newRuntime) }
        if ($hadRuntime) { [IO.Directory]::Move($oldRuntime, $runtime) }
        if ($hadProgram) { [IO.File]::Move($oldProgram, $program) }
        $restored = $true
        if ($hadProgram) { Start-Process -FilePath $program -WorkingDirectory $root }
    } finally {
        $failure.ToString() | Set-Content -LiteralPath (Join-Path $stage 'error.log') -Encoding UTF8
        Add-Type -AssemblyName System.Windows.Forms
        $message = '업데이트를 적용하지 못했어요. 앱을 닫은 뒤 다시 시도해 주세요.'
        if (-not $restored) { $message += "`r`n이전 실행 파일과 실행 폴더가 남아 있는 위치: $stage" }
        [void][Windows.Forms.MessageBox]::Show($message, '하루 랜덤 미션')
    }
    exit 1
}

Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
