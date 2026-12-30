# SPDX-License-Identifier: GPL-3.0-or-later
# Build the pinned SteamRE client with a noninteractive login and build check.
param([Parameter(Mandatory)][string]$Source)
$ErrorActionPreference = 'Stop'
$project = Join-Path $Source 'DepotDownloader'
$login = @'
            if (string.IsNullOrEmpty(username)) throw new InvalidOperationException("Steam account missing");
            AccountSettingsStore.Instance.LoginTokens[username] =
                Environment.GetEnvironmentVariable("STEAM_REFRESH_TOKEN") ?? throw new InvalidOperationException("Steam session missing");
'@
$check = @'
            var actual = uVersion.ToString();
            if (actual != Environment.GetEnvironmentVariable("EXPECTED_BUILD") || branch != "public")
                throw new InvalidOperationException("Public Steam build changed. Retry on the next check.");
            Console.WriteLine($"Confirmed Steam build {actual}, Windows manifest {manifestId}.");
'@
function Add-SourceBlock($path, $anchor, $block) {
    $text = [IO.File]::ReadAllText($path)
    if (!$text.Contains($anchor) -or $text.IndexOf($anchor) -ne $text.LastIndexOf($anchor)) {
        throw "Unexpected DepotDownloader source layout in $path"
    }
    [IO.File]::WriteAllText($path, $text.Replace($anchor, $block + [Environment]::NewLine + $anchor))
}
Add-SourceBlock "$project\Program.cs" '            if (!ContentDownloader.Config.UseQrCode)' $login
Add-SourceBlock "$project\ContentDownloader.cs" '            return new DepotDownloadInfo(' $check
dotnet build "$project\DepotDownloader.csproj" -c Release -o "$Source\out" -p:EnforceCodeStyleInBuild=false
if ($LASTEXITCODE) { throw 'Unable to build the Steam download client.' }
