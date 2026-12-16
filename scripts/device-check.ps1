param([string]$Serial)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$adb = "$PWD\.local\sdk\platform-tools\adb.exe"
if (!(Test-Path $adb)) {
    $sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { "$env:LOCALAPPDATA\Android\Sdk" }
    $adb = "$sdk\platform-tools\adb.exe"
}
$devices = @(& $adb devices | ForEach-Object {
    if ($_ -match '^(\S+)\s+device$' -and !$_.StartsWith('emulator-')) { $Matches[1] }
})
if (!$Serial -and $devices.Count -eq 1) { $Serial = $devices[0] }
if (!$Serial -or $Serial -notin $devices) {
    throw 'Connect one authorized Android phone or pass -Serial for an authorized phone. No APK installed.'
}
if ((& $adb -s $Serial shell getprop ro.kernel.qemu) -eq '1') { throw 'A physical Android device is required.' }
& powershell.exe -NoProfile -File scripts/dev.ps1 install -Serial $Serial
if ($LASTEXITCODE) { throw 'Installation failed.' }
$forwarded = [bool]((& $adb -s $Serial reverse --list) -match 'tcp:8000 tcp:8000')
$running = [bool](& $adb -s $Serial shell pidof cn.keji.app)
$report = [ordered]@{
    checkedAt = (Get-Date).ToString('o')
    model = (& $adb -s $Serial shell getprop ro.product.model)
    androidVersion = (& $adb -s $Serial shell getprop ro.build.version.release)
    api = (& $adb -s $Serial shell getprop ro.build.version.sdk)
    apkSha256 = (Get-FileHash android/app/build/outputs/apk/debug/app-debug.apk).Hash
    portForwarded = $forwarded
    processRunning = $running
}
$report | ConvertTo-Json | Set-Content .local/device-check.json -Encoding utf8
if (!$forwarded -or !$running) { throw 'Check .local/device-check.json and inspect the phone.' }
Write-Output 'Installation and process checks passed. Manual device testing is still needed.'
