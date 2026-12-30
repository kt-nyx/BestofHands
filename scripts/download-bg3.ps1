# SPDX-License-Identifier: Unlicense
# Download only the two Windows programs. Do not run them or save them as artifacts.
$ErrorActionPreference = 'Stop'
$baseline = Get-Content tools/bg3-build.json -Raw | ConvertFrom-Json
if (!$env:STEAM_ACCOUNT -or !$env:STEAM_REFRESH_TOKEN -or $env:EXPECTED_BUILD -notmatch '^[1-9]\d{5,19}$') {
    throw 'Missing Steam credentials or invalid public build.'
}
$filter = Join-Path $env:RUNNER_TEMP 'executables.txt'
@('bin/bg3.exe','bin/bg3_dx11.exe') | Set-Content $filter -Encoding ascii

function Get-Bg3Programs([string]$folder, [string]$manifest) {
    $destination = Join-Path $env:RUNNER_TEMP $folder
    $options = @('-app','1086940','-depot','1419652','-filelist',$filter,'-dir',$destination,
                 '-username',$env:STEAM_ACCOUNT,'-remember-password','-loginid','17419871')
    if ($manifest) { $options += @('-manifest',$manifest) }
    $result = & dotnet downloader/out/DepotDownloader.dll @options
    if ($LASTEXITCODE) { throw "Steam download failed ($folder). Check the Steam session, ownership and build." }
    $confirmation = @($result | Select-String '^Confirmed Steam build (\d+), Windows manifest (\d+)\.$')
    if ($confirmation.Count -ne 1) { throw 'Missing Steam build confirmation.' }
    $id = $confirmation[0].Matches[0].Groups[2].Value
    if ($manifest -and $id -ne $manifest) { throw 'Unexpected Steam manifest.' }
    Write-Host "$folder Windows manifest $id"
    foreach ($name in 'bg3_dx11.exe','bg3.exe') {
        $path = Join-Path $destination "bin/$name"
        $signature = Get-AuthenticodeSignature -LiteralPath $path
        if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Larian') {
            throw "$name has no verified Larian signature ($($signature.Status))."
        }
        Write-Host "Verified Larian signature for $name"
    }
    return $id
}
$current = Get-Bg3Programs 'public' ''
if ($env:REPLAY -eq 'true') {
    if ($current -ne '598465430155862319') { throw 'Replay requires the December 2026 Windows programs.' }
    Get-Bg3Programs 'reference' '1625295449847783523' | Out-Null
} elseif ($current -ne $baseline.manifest) {
    Get-Bg3Programs 'reference' $baseline.manifest | Out-Null
}
"MANIFEST=$current" >> $env:GITHUB_ENV

$versions = foreach ($exe in 'bg3_dx11.exe','bg3.exe') {
    $info = (Get-Item (Join-Path $env:RUNNER_TEMP "public/bin/$exe")).VersionInfo
    if ($info.ProductVersion -notmatch '^\d+\.\d+\.\d+\.\d+$') { throw 'Invalid product version.' }
    $info.ProductVersion
}
if ($versions[0] -ne $versions[1]) { throw 'BG3 versions disagree.' }
"PRODUCT=$($versions[0])" >> $env:GITHUB_ENV
