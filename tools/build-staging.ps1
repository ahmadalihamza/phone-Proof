# Uses the current Windows user's encrypted keystore credentials, never CLI password arguments.
param([ValidateSet('upload','direct')][string]$Channel='upload', [switch]$Offline, [switch]$Candidate)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$dir=Join-Path $env:LOCALAPPDATA 'PhoneProof/private/signing'
$env:JAVA_HOME=Join-Path $root '.tools/jdk-17.0.20.1+1'
$env:PHONEPROOF_KEYSTORE=Join-Path $dir "$Channel.p12"
$env:PHONEPROOF_KEY_ALIAS="phoneproof-$Channel"
$secret=Get-Content -LiteralPath "$dir/$Channel.dpapi" | ConvertTo-SecureString
$task=if($Channel -eq 'upload'){':app:bundleRelease'}else{':app:assembleDirect'}
Push-Location "$root/android"
try {
    $env:PHONEPROOF_STORE_PASSWORD=[System.Net.NetworkCredential]::new('', $secret).Password
    $env:PHONEPROOF_KEY_PASSWORD=$env:PHONEPROOF_STORE_PASSWORD
    $extra = @()
    if ($Offline) { $extra += '--offline' }
    if ($Candidate) { $extra += '-PcandidateBuild=true' }
    & "$root/.tools/gradle-8.11.1/bin/gradle.bat" --max-workers=1 --no-daemon @extra '-PapiBaseUrl=https://http--phoneproof-api--2lsx9bz6l89b.code.run/api/v1/' $task
    if ($LASTEXITCODE) {throw "Gradle failed for $Channel"}
} finally {
    Pop-Location
    $env:PHONEPROOF_STORE_PASSWORD=$env:PHONEPROOF_KEY_PASSWORD=$null
    $env:PHONEPROOF_KEYSTORE=$env:PHONEPROOF_KEY_ALIAS=$null
}
