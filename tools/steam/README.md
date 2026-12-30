# Steam access for Best of Hands

These standalone helpers come from [CargoBoxSell](https://github.com/kt-nyx/CargoBoxSell/tree/26b6fdfe86eeb8b247b9813429f1c1fb53a3567d/tools) and were adapted for BestofHands on 2026-12-30. They remain under GPL-3.0-or-later, see [LICENSE](LICENSE). They are never packaged with the mod.

For the first sign-in or after revocation, run `dotnet run --project tools/steam/SteamLogin -c Release` on Windows with .NET 10 and GitHub CLI signed in. Scan the QR with Steam Guard on an account that owns BG3. Approving grants a persistent Steam login that may also access other games owned by the account.

The helper stores STEAM_ACCOUNT and STEAM_REFRESH_TOKEN in the main-only steam-build environment. STEAM_SECRET_WRITER is a separate fine-grained GitHub token for BestofHands with Environments read/write and Metadata read. It can manage all environments in this repository. Only the daily Steam session workflow uses it. Within 30 days of expiry it checks secret writes and requests renewal. Run it manually to check both services. Outside the renewal window this leaves the Steam login intact.
