param(
    [ValidateSet('demo', 'api', 'test', 'build', 'install')]
    [string]$Action = 'demo',
    [string]$Serial = 'emulator-5582'
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$root = (Get-Location).Path
$local = Join-Path $root '.local'
New-Item -Path $local -ItemType Directory -Force | Out-Null
$env:PYTHONUTF8 = '1'
$env:GRADLE_USER_HOME = "$local\gradle"
if (Test-Path "$local\sdk\platforms\android-35") {
    $env:ANDROID_HOME = "$local\sdk"
    $env:ANDROID_USER_HOME = "$local\android"
    $env:ANDROID_AVD_HOME = "$local\avd"
} elseif (!$env:ANDROID_HOME) {
    $env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
}
if (Test-Path "$local\jdk-path.txt") {
    $env:JAVA_HOME = (Get-Content "$local\jdk-path.txt" -First 1).Trim()
} elseif (!$env:JAVA_HOME -and (Test-Path "$env:ProgramFiles\Android\Android Studio\jbr")) {
    $env:JAVA_HOME = "$env:ProgramFiles\Android\Android Studio\jbr"
}
$python = "$root\.venv\Scripts\python.exe"
$adb = "$env:ANDROID_HOME\platform-tools\adb.exe"
$apk = "$root\android\app\build\outputs\apk\debug\app-debug.apk"

function Invoke-KejiBuild {
    $gradle = "$root\android\gradlew.bat"
    if (Test-Path "$local\gradle-8.11.1\bin\gradle.bat") {
        $gradle = "$local\gradle-8.11.1\bin\gradle.bat"
    }
    & $gradle -p android :app:clean :app:assembleDebug :app:testDebugUnitTest --console=plain
    if ($LASTEXITCODE) { throw 'Android build failed.' }
}

function Test-KejiApi {
    try {
        $r = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
        return $r.service -eq 'keji' -and $r.status -eq 'ok'
    } catch { return $false }
}

function Start-KejiApi {
    if (Test-KejiApi) { return }
    $server = Start-Process -FilePath $python -ArgumentList '-m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log' -WindowStyle Hidden -RedirectStandardOutput "$local\api.log" -RedirectStandardError "$local\apierr.log" -PassThru
    for ($i=0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 600
        if (Test-KejiApi) { return }
        if ($server.HasExited) { break }
    }
    throw 'Cannot start Keji API. Check .local\apierr.log and port 8000.'
}

if ($Action -eq 'build') {
    Invoke-KejiBuild
    exit 0
}
if (!(Test-Path $python)) { throw 'Create .venv first. See README.md.' }
if ($Action -eq 'api') {
    & $python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
    exit $LASTEXITCODE
}
if ($Action -eq 'test') {
    & $python -m pytest backend/tests -q
    if ($LASTEXITCODE) { throw 'Backend tests failed.' }
    Invoke-KejiBuild
    exit 0
}
if (!(Test-Path $adb)) { throw 'Android SDK platform-tools missing.' }
if (!(Test-Path $apk)) { Invoke-KejiBuild }
Start-KejiApi
if ($Action -eq 'demo') {
    $Serial = 'emulator-5582'
    if (!((& $adb devices) -match '^emulator-5582\s+device')) {
        if (!(Test-Path "$local\avd\Keji.ini")) { throw 'Local demo AVD missing. Use install -Serial with your own device.' }
        Start-Process -FilePath "$env:ANDROID_HOME\emulator\emulator.exe" -ArgumentList '-avd Keji -port 5582 -no-snapshot -no-boot-anim -gpu swiftshader_indirect' -WindowStyle Normal
        Write-Host 'Starting the Android emulator...'
    }
    for ($i = 0; $i -lt 120; $i++) {
        if ((& $adb devices) -match '^emulator-5582\s+device') {
            if ((& $adb -s $Serial shell getprop sys.boot_completed) -match '1') { break }
        }
        Start-Sleep -Seconds 1
    }
    if ($i -ge 120) { throw 'Emulator boot timed out.' }
    if (!((& $adb -s $Serial emu avd name) -match '^Keji\s*$')) { throw 'Port 5582 belongs to another emulator.' }
}
& $adb -s $Serial reverse tcp:8000 tcp:8000
if ($LASTEXITCODE) { throw 'Cannot forward port 8000.' }
& $adb -s $Serial install -r $apk
if ($LASTEXITCODE) { throw 'APK installation failed.' }
& $adb -s $Serial shell am start -W -n cn.keji.app/.MainActivity
exit $LASTEXITCODE
