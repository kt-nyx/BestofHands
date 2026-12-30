# SPDX-License-Identifier: Unlicense
"""Render only reviewed BuildSpec fields and synchronized release metadata."""

import json
import os
import re
from pathlib import Path

STATE = Path("tools/bg3-build.json")
SOURCE = Path("native/src/BestOfHandsNative.cpp")
PROGRAMS = ("bg3_dx11.exe", "bg3.exe")
GLOBALS = {"serverGlobalRva", "modifierSystemIndexRva", "rollSystemIndexRva",
           "clientModifierDisabledPropertyRva"}
SIGNATURE = "kClientRollSourceContextSignature"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return Path(path).read_text(encoding="utf-8")


def save(path, value):
    Path(path).write_text(value, encoding="utf-8", newline="\n")


def tables(source):
    spec = source.split("struct BuildSpec {", 1)[1].split("};", 1)[0]
    keys = re.findall(r" (\w+);", spec)[1:]
    table = source.split("constexpr BuildSpec kBuilds[] = {", 1)[1].split("\n};", 1)[0]
    result = {name: [] for name in PROGRAMS}
    for name, values in re.findall(r'\{\s*L"([^"]+)",([^{}]+)\}', table):
        raw = [s.strip() for s in values.strip().rstrip(",").split(",")]
        row = dict(zip(keys, [int(s, 16) if s.startswith("0x") else s for s in raw], strict=True))
        result[name].append(row)
    for rows in result.values():
        require(len(keys) == 42 and rows[-1]["clientRollSourceContextSignature"] == SIGNATURE,
                "Unrecognized build table")
    return result


def guards(source):
    values = {}
    for count, symbol, body in re.findall(r"std::array<std::byte, (\d+)>\s+(k\w+Signature)\{(.*?)\};", source, re.S):
        value = bytes(int(b, 16) for b in re.findall(r"std::byte\{(0x[\da-fA-F]+)\}", body))
        require(len(value) == int(count), symbol)
        values[symbol] = value
    mapping = dict(re.findall(r"ValidateHookSite\(\s*g_build->(\w+),\s*(k\w+Signature)", source))
    mapping["clientRollSourceContextHookRva"] = SIGNATURE
    for key in ("clientTaskSelectionHook", "clientInputControllerUpdate", "clientGetCharacterTask", "clientSetRunningTask"):
        mapping[key+"Rva"] = "k" + key[0].upper() + key[1:].removesuffix("Hook") + "Signature"
    require(len(mapping) == 33, f"Expected 33 guarded locations, found {len(mapping)}")
    return {k: values[v] for k, v in mapping.items()}


def render(name, row):
    parts = [f'L"{name}"'] + [SIGNATURE if v == SIGNATURE else f"0x{v:08x}" for v in row.values()]
    lines = ["    {"]
    for i in range(0, len(parts), 3):
        lines.append("        " + ", ".join(parts[i:i+3]) + ",")
    return "\n".join(lines) + "\n    },\n"


def bump(product, build):
    old = read("VERSION").strip()
    major, minor, patch = map(int, old.split("."))
    new = f"{major}.{minor}.{patch + 1}"
    require(patch < 65535, "BG3 patch version overflow")
    module = Path("src/BestOfHands/Mods/BestOfHands")
    for path in ("native/CMakeLists.txt", "native/include/BridgeProtocol.h",
                 "native/tests/BridgeProtocolTests.cpp", "tests/lua/test_runner.lua",
                 module / "ScriptExtender/Lua/Server/Settings.lua"):
        text, count = re.subn(r"(?<![\d.])" + re.escape(old) + r"(?![\d.])", new, read(path))
        require(count, f"Missing {old} in {path}")
        save(path, text)
    packed = (major << 55) | (minor << 47) | (patch << 31)
    meta = module / "meta.lsx"
    before = f'id="Version64" type="int64" value="{packed}"'
    require(read(meta).count(before) == 2, "Unexpected BG3 metadata")
    save(meta, read(meta).replace(before, before.replace(str(packed), str(packed + (1 << 31)))))
    save("VERSION", new + "\n")
    history = read("CHANGELOG.md")
    require(history.startswith("# Changelog\n") and f"## Version {new}\n" not in history, "Unexpected changelog")
    entry = f"\n## Version {new}\n\n- Updated the mod for BG3 patch {product}.\n"
    save("CHANGELOG.md", history.replace("# Changelog\n", "# Changelog\n" + entry, 1))
    print(f"Prepared v{new} for Steam build {build}")


def apply(candidate, expected, rehearsal=False):
    previous = json.loads(read(STATE))
    source = read(SOURCE)
    known = tables(source)
    build, manifest = candidate["build"], candidate["manifest"]
    require(re.fullmatch(r"[1-9]\d{5,19}", build) and build == expected, "Wrong Steam build")
    require(re.fullmatch(r"[1-9]\d{12,19}", manifest), "Wrong Steam manifest")
    require(int(build) > int(previous["build"]) or (rehearsal and build == previous["build"]), "Stale update")
    product = candidate["product"]
    require(re.fullmatch(r"\d+\.\d+\.\d+\.\d+", product), "Invalid product version")
    state = {"build": build, "manifest": manifest, "sha256": {}}
    additions = ""
    for name in PROGRAMS:
        digest = candidate["sha256"][name]
        require(re.fullmatch("[0-9a-f]{64}", digest), "Invalid executable digest")
        state["sha256"][name] = digest
        old = known[name][-1]
        row = dict(zip(old, candidate["rows"][name], strict=True))
        for key, value in row.items():
            if key == "clientRollSourceContextSignature":
                require(value == SIGNATURE, "Unexpected source guard")
            else:
                require(type(value) is int and 0 < value < 2**32, "Invalid numeric field")
                if key.endswith("Rva"):
                    require(value < row["imageSize"], "Out of range")
        require(row["serverWorldOffset"] == old["serverWorldOffset"] == 0x2b0, "Changed server layout")
        matches = [t for t in known[name] if (t["timestamp"], t["imageSize"]) ==
                   (row["timestamp"], row["imageSize"])]
        if matches:
            require(matches == [row] and row == old and digest == previous["sha256"][name],
                    "Binary changed without a new identity or build rolled back")
        else:
            require(digest != previous["sha256"][name], "Changed identity for identical file")
            additions += render(name, row)
    if additions:
        start = source.index("constexpr BuildSpec kBuilds[] = {")
        end = source.index("\n};", start)
        updated = source[:end] + f"\n    // BG3 {product} / Steam {build}\n" + additions.rstrip() + source[end:]
        parsed = tables(updated)
        for name in PROGRAMS:
            require(list(parsed[name][-1].values()) == candidate["rows"][name], "Build table round trip failed")
        save(SOURCE, updated)
    if additions or rehearsal:
        bump(product, build)
    save(STATE, json.dumps(state, indent=2) + "\n")
    return bool(additions)


if __name__ == "__main__":
    changed = apply(json.loads(os.environ["CANDIDATE"]), os.environ["EXPECTED_BUILD"],
                    os.getenv("REHEARSAL") == "true")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(f"release={str(changed).lower()}", file=out)
            print("tag=v" + read("VERSION").strip(), file=out)
