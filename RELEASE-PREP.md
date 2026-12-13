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

On December 13, the maintainer reported everything seemed to work in-game.
Fresh logs establish Vulkan as the tested renderer: both native hook sets and
the server update slots installed, and both capabilities plus client roll
presentation reached ready. The installed PAK/DLL hashes matched the checked
build. This supports Vulkan startup and the player's overall confirmation;
individual lockpick/disarm cases, Inspiration retries, presentation edge cases
and multiplayer were not independently recorded. DX11 remains statically
validated without gameplay confirmation. The coding agent did not launch BG3
or control Windows.

The initial failed test was an installation issue: Steam had restored the
original `bink2w64.dll`, so Native Mod Loader and the Best of Hands DLL never
loaded. The PAK consequently read a stale November status file. README now
explains how to restore that prerequisite after an update or reinstall, and
the status-file version diagnostic no longer implies that an old DLL is loaded.

## Publication

Three independent review agents checked the native tables against both current
executables, startup/MCM behavior, and release metadata/archive contents. No
functional update defect was found. Review fixes clarify the stale-status
diagnostic and installation guidance and record the Vulkan gameplay evidence.
After those fixes, all 86 Lua tests, native Release CTest, syntax, metadata,
automation and workflow checks passed; the PAK and ZIP were rebuilt and their
contents verified. The native DLL is byte-identical to the tested build.

The maintainer authorized publication after review on December 13, 2026.
The approved Nexus changelog is: "Updated the mod for BG3 patch 4.1.1.7854485."
The prepared version is 2.4.2. Use the existing GitHub Actions
release path. Preserve the protected `nexus-production` environment, current
Nexus download instructions and older visible versions. Do not bypass a
required environment approval. The upload action is pinned to its reviewed
changelog-support commit; it receives the current version's CHANGELOG.md entry
and the global mod ID resolved through the fixed game/mod API endpoint.
Post-upload checks verify that exact mod-page changelog, the preserved download
description and the preceding version's continued visibility.
