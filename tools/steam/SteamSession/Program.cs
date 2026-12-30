// SPDX-License-Identifier: GPL-3.0-or-later
using System.Diagnostics;
using SteamKit2;
using SteamKit2.Authentication;

const string repo = "kt-nyx/BestofHands";
const string environment = "steam-build";
var account = Environment.GetEnvironmentVariable("STEAM_ACCOUNT");
var token = Environment.GetEnvironmentVariable("STEAM_REFRESH_TOKEN");
var writer = Environment.GetEnvironmentVariable("STEAM_SECRET_WRITER");
var renew = args is ["--renew"];
if ((!renew && args is not ["--check"]) || string.IsNullOrWhiteSpace(account) ||
    string.IsNullOrWhiteSpace(token) || string.IsNullOrWhiteSpace(writer))
{
    Console.Error.WriteLine("Expected --check or --renew and all three steam-build secrets.");
    return 1;
}

// Keep the Steam credentials out of the GitHub CLI's environment and arguments.
foreach (var key in new[] { "STEAM_ACCOUNT", "STEAM_REFRESH_TOKEN", "STEAM_SECRET_WRITER" })
    Environment.SetEnvironmentVariable(key, null);

var client = new SteamClient();
try
{
    // A successful rotation can immediately invalidate the old login.
    // Exercise the actual environment write path before allowing Steam to rotate.
    await SecretCommand("set", "STEAM_RENEWAL_PROBE", "write check");
    await SecretCommand("delete", "STEAM_RENEWAL_PROBE", null);
    Console.WriteLine("Verified access to the steam-build environment.");
    var user = client.GetHandler<SteamUser>()!;
    var manager = new CallbackManager(client);
    SteamUser.LoggedOnCallback? session = null;
    using var connected = manager.Subscribe<SteamClient.ConnectedCallback>(_ =>
        user.LogOn(new SteamUser.LogOnDetails
        {
            Username = account, AccessToken = token, ShouldRememberPassword = true,
            LoginID = 0x534B32
        }));
    using var loggedOn = manager.Subscribe<SteamUser.LoggedOnCallback>(result => session = result);
    using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(75));
    client.Connect();
    while (session == null)
    {
        timeout.Token.ThrowIfCancellationRequested();
        manager.RunWaitCallbacks(TimeSpan.FromSeconds(1));
    }
    if (session.Result != EResult.OK)
    {
        Console.Error.WriteLine($"Steam sign-in failed ({session.Result}). Check Steam Guard and DEVELOPMENT.md.");
        return 1;
    }

    var result = await client.Authentication.GenerateAccessTokenForAppAsync(
        session.ClientSteamID!, token, allowRenewal: renew).WaitAsync(TimeSpan.FromSeconds(45));
    if (string.IsNullOrEmpty(result.RefreshToken) || result.RefreshToken == token)
    {
        Console.WriteLine(renew ? "Steam kept the current session. Check again tomorrow."
                                : "Steam accepted the login. Renewal was disabled for this check.");
        return 0;
    }

    // Save a replacement immediately. Never send it to logs, artifacts or job outputs.
    for (var attempt = 1; attempt <= 4; attempt++)
    {
        try
        {
            await SecretCommand("set", "STEAM_REFRESH_TOKEN", result.RefreshToken);
            Console.WriteLine("Saved the renewed Steam login in GitHub Secrets.");
            return 0;
        }
        catch when (attempt < 4) { await Task.Delay(TimeSpan.FromSeconds(5 * attempt)); }
    }
    return 1;
}
catch (AuthenticationException ex)
{
    Console.Error.WriteLine($"Steam rejected the session request ({ex.Result}).");
    return 1;
}
catch (Exception ex)
{
    Console.Error.WriteLine($"Session maintenance failed ({ex.GetType().Name}). Check the GitHub writer and Steam login.");
    return 1;
}
finally { client.Disconnect(); }

async Task SecretCommand(string operation, string name, string? value)
{
    var start = new ProcessStartInfo("gh")
    {
        ArgumentList = { "secret", operation, name, "--repo", repo, "--env", environment },
        UseShellExecute = false, RedirectStandardInput = true,
        StandardInputEncoding = new System.Text.UTF8Encoding(false)
    };
    start.Environment["GH_TOKEN"] = writer;
    start.Environment["GH_PROMPT_DISABLED"] = "1";
    using var gh = Process.Start(start) ?? throw new InvalidOperationException();
    if (value != null) await gh.StandardInput.WriteAsync(value);
    gh.StandardInput.Close();
    using var limit = new CancellationTokenSource(TimeSpan.FromSeconds(30));
    try { await gh.WaitForExitAsync(limit.Token); }
    catch (OperationCanceledException) { gh.Kill(); throw; }
    if (gh.ExitCode != 0) throw new InvalidOperationException();
}
