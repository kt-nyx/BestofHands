# Best of Hands 2.4.2 release preparation

Version 2.4.2 adds compatibility with BG3's December 10, 2026 Windows update,
product version `4.1.1.7854485`, Steam build `27290467`. The previous DLL
cannot validate its native integration on this build and disables the affected
features. The fix adds reviewed locations for DX11 and Vulkan; existing
signatures, memory layouts, gameplay behavior and protocol 9 are unchanged.
Update both the DLL and PAK together to preserve their version handshake.

## Evidence and limits

Both downloaded executables passed Larian digital-signature verification.
All 33 guarded locations in each executable passed the existing exact byte
signatures and instruction-boundary checks. Server globals, named system-index
registration functions, client helper callers and memory-field accesses were
inspected separately. Hashes and location changes are documented in
[DEVELOPMENT.md](DEVELOPMENT.md#december-2026-compatibility-update-242).
Local sanitized evidence and verification reports are under `artifacts/`.

The release checks cover Lua behavior/syntax, native unit tests with assertions,
metadata, automation, workflow linting and archive contents. Packaging verifies
that the PAK contains exactly the 19 source files and the ZIP contains the
matching DLL, PAK and notices.

Gameplay on the December build has not yet been verified. Static checks cannot
establish successful hook installation in a live world, lockpick/disarm behavior,
Inspiration retries, roll presentation, multiplayer or interaction with other
mods. The coding agent must not launch BG3 or control Windows in this session.
Player-facing release notes explicitly preserve this distinction.

## Publication

The requested release is 2.4.2. Review the compatibility change, run the normal
checks, build/package both components, then use the existing GitHub Actions
release path. Preserve the protected `nexus-production` environment, current
Nexus download instructions and older visible versions. Do not bypass a
required environment approval. A Nexus page changelog needs signed-in editor
access; the official upload action has no changelog input.
