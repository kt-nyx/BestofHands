// SPDX-License-Identifier: GPL-3.0-or-later
using System.Diagnostics;
using QRCoder;
using SteamKit2;
using SteamKit2.Authentication;

internal static class Program
{
    private const string Repo = "kt-nyx/BestofHands";

    [STAThread]
    private static void Main()
    {
        ApplicationConfiguration.Initialize();
        using var window = new Form
        {
            Text = "Best of Hands • Steam Guard QR",
            ClientSize = new Size(540, 664), StartPosition = FormStartPosition.CenterScreen,
            TopMost = true, MaximizeBox = false, FormBorderStyle = FormBorderStyle.FixedDialog
        };
        var instructions = new Label
        {
            Text = "Scan with Steam Guard on an account that owns Baldur's Gate 3. " +
                   "Approving saves a reusable Steam session to GitHub Actions for " + Repo +
                   " (steam-build). Steam access can extend to other games on this account.",
            Bounds = new Rectangle(24, 16, 452, 96), Font = new Font("Segoe UI", 10)
        };
        var qr = new PictureBox { Bounds = new Rectangle(40, 112, 460, 460), SizeMode = PictureBoxSizeMode.CenterImage };
        var status = new Label { Bounds = new Rectangle(20, 580, 500, 70), TextAlign = ContentAlignment.MiddleCenter };
        window.Controls.AddRange([instructions, qr, status]);
        using var cancel = new CancellationTokenSource(TimeSpan.FromMinutes(8));
        window.FormClosed += (_, _) => cancel.Cancel();
        window.Shown += async (_, _) =>
        {
            var client = new SteamClient();
            try
            {
                status.Text = "Connecting to Steam…";
                client.Connect();
                using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(45));
                while (!client.IsConnected) await Task.Delay(100, timeout.Token);
                var session = await client.Authentication.BeginAuthSessionViaQRAsync(new AuthSessionDetails
                {
                    DeviceFriendlyName = "Best of Hands GitHub Actions",
                    IsPersistentSession = true
                });
                void Draw()
                {
                    using var generator = new QRCodeGenerator();
                    using var data = generator.CreateQrCode(session.ChallengeURL, QRCodeGenerator.ECCLevel.M);
                    using var code = new PngByteQRCode(data);
                    using var stream = new MemoryStream(code.GetGraphic(Math.Max(1, qr.Width / data.ModuleMatrix.Count)));
                    using var image = Image.FromStream(stream);
                    qr.Image?.Dispose();
                    qr.Image = new Bitmap(image);
                    status.Text = $"New Steam QR code at {DateTime.Now:T}. Scan using Steam Guard.";
                }
                session.ChallengeURLChanged = () => window.BeginInvoke(Draw);
                Draw();
                window.Activate();
                var login = await session.PollingWaitForResultAsync(cancel.Token);
                cancel.Token.ThrowIfCancellationRequested();
                qr.Image?.Dispose();
                qr.Image = null;
                window.TopMost = false;
                status.Text = "Setting the two GitHub environment secrets…";
                await SetSecret("STEAM_ACCOUNT", login.AccountName);
                await SetSecret("STEAM_REFRESH_TOKEN", login.RefreshToken);
                status.Text = "GitHub confirmed both secrets. You can close this window.";
            }
            catch (Exception error)
            {
                status.Text = $"Sign-in did not complete ({error.GetType().Name}). Close and retry.";
            }
            finally { client.Disconnect(); }
        };
        Application.Run(window);
    }

    private static async Task SetSecret(string name, string value)
    {
        var start = new ProcessStartInfo("gh.exe")
        {
            ArgumentList = { "secret", "set", name, "--repo", Repo, "--env", "steam-build" },
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true,
            StandardInputEncoding = new System.Text.UTF8Encoding(false)
        };
        using var gh = Process.Start(start) ?? throw new InvalidOperationException();
        await gh.StandardInput.WriteAsync(value);
        gh.StandardInput.Close();
        await gh.WaitForExitAsync();
        if (gh.ExitCode != 0) throw new InvalidOperationException("GitHub secret update failed.");
    }
}
