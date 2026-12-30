# SPDX-License-Identifier: Unlicense
"""Locate unchanged code in signed BG3 updates. Emit numbers and hashes only."""
import bisect
import hashlib
import json
import os
import re
import struct
from pathlib import Path

import numpy as np
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64, CS_GRP_CALL, CS_GRP_JUMP
from capstone.x86 import X86_REG_RIP, X86_OP_MEM
from bg3_patch import GLOBALS, PROGRAMS, SOURCE, STATE, guards, read, require, tables

DECODER = Cs(CS_ARCH_X86, CS_MODE_64)
DECODER.detail = True


class Image:
    def __init__(self, path):
        data = path.read_bytes()
        self.digest = hashlib.sha256(data).hexdigest()
        pe = pefile.PE(data=data, fast_load=True)
        require(pe.FILE_HEADER.Machine == 0x8664, "Not an AMD64 program")
        self.identity = (pe.FILE_HEADER.TimeDateStamp, pe.OPTIONAL_HEADER.SizeOfImage)
        text, = [s for s in pe.sections if s.Name.rstrip(b"\0") == b".text"]
        require(text.Characteristics & 0xa0000000 == 0x20000000, "Unexpected code permissions")
        self.base, self.code = text.VirtualAddress, text.get_data()
        self.writable = [(s.VirtualAddress, s.VirtualAddress + s.Misc_VirtualSize)
                         for s in pe.sections if s.Characteristics & 0xa0000000 == 0x80000000]
        exc = pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
        entries = pe.get_data(exc.VirtualAddress, exc.Size)
        self.functions = list(struct.iter_unpack("<III", entries))
        self.starts = [a for a, _, _ in self.functions]
        pe.close()

    def at(self, address, count):
        off = address - self.base
        require(0 <= off <= len(self.code) - count, "Address is outside .text")
        return self.code[off:off+count]

    def boundary(self, address, leaf=False):
        i = bisect.bisect_right(self.starts, address) - 1
        start, end, _ = self.functions[i]
        if not start <= address < end:
            return leaf
        if start == address:
            return True
        size = address - start
        return sum(ins[1] for ins in DECODER.disasm_lite(self.at(start, size), start)) == size


def pattern(image, address, size):
    """Keep opcodes, register choices, constants, field offsets and local branches exact."""
    data = image.at(address, size)
    spans = []
    end = 0
    for ins in DECODER.disasm(data, address):
        pos = ins.address - address
        if any(op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP for op in ins.operands):
            spans.append((pos + ins.disp_offset, ins.disp_size))
        elif ins.imm_size == 4 and (ins.group(CS_GRP_CALL) or ins.group(CS_GRP_JUMP)):
            target = ins.operands[0].imm
            if not address <= target < address + size:
                spans.append((pos + ins.imm_offset, 4))
        end = pos + ins.size
    chunks, fixed, begin = [], [], 0
    for offset, length in spans:
        chunks.extend((re.escape(data[begin:offset]), b"." * length))
        fixed.append((begin, data[begin:offset]))
        begin = offset + length
    chunks.append(re.escape(data[begin:end]))
    fixed.append((begin, data[begin:end]))
    offset, anchor = max(fixed, key=lambda pair: len(pair[1]))
    require(end >= 48 and len(anchor) >= 6, "Insufficient unchanged code for a reliable match")
    return re.compile(b"".join(chunks), re.S), offset, anchor


def matches(image, signature):
    regex, offset, anchor = signature
    found = set()
    pos = image.code.find(anchor)
    while pos >= 0:
        if pos >= offset and regex.match(image.code, pos - offset):
            found.add(image.base + pos - offset)
        pos = image.code.find(anchor, pos + 1)
    return found


def relocate(old, new, address, label):
    for size in (128, 320, 640):
        sig = pattern(old, address, size)
        targets = matches(new, sig)
        if len(targets) == 1 and matches(old, sig) == {address}:
            return targets.pop()
        if not targets:
            break
    raise ValueError(f"{label}: no unique matching instruction sequence")


def anchored_match(old, new, site, key):
    """Resolve duplicated compiler helpers only between two independently verified neighbors."""
    try:
        return relocate(old, new, site, key)
    except ValueError:
        pass
    candidates = matches(new, pattern(old, site, 96))
    require(candidates, f"{key}: surrounding instructions changed")
    index = bisect.bisect_left(old.starts, site)
    for direction in (-1, 1):
        for distance in range(1, 25):
            anchor = old.starts[index + direction * distance]
            if abs(anchor - site) > 16384:
                break
            try:
                location = relocate(old, new, anchor, key)
            except ValueError:
                continue
            if not new.boundary(location):
                continue
            candidates.intersection_update({location + (site - anchor)})
            break
        else:
            raise ValueError(f"{key}: no independent neighbor")
        require(abs(anchor - site) <= 16384, f"{key}: neighbors too far apart")
    require(len(candidates) == 1, f"{key}: inconsistent neighbor locations")
    print(f"{key}: resolved by matching code on both sides")
    return candidates.pop()


def references(image, globals_by_address):
    """Find RIP-relative references, then verify each operand by decoding the instruction."""
    # Inspect overlapping little-endian offsets in bounded chunks instead of
    # disassembling every function. A displacement can precede an immediate.
    result = {key: [] for key in globals_by_address.values()}
    for pos in range(0, len(image.code) - 3, 1_000_000):
        n = min(1_000_000, len(image.code) - pos - 3)
        disps = np.ndarray((n,), dtype="<i4", buffer=image.code, offset=pos, strides=(1,))
        ends = disps + np.arange(image.base + pos + 4, image.base + pos + 4 + n, dtype=np.int64)
        for target, label in globals_by_address.items():
            for i in np.flatnonzero((ends >= target - 4) & (ends <= target)):
                disp = image.base + pos + int(i)
                for length in range(7, 1, -1):
                    start = disp - length
                    ins = next(DECODER.disasm(image.at(start, 15), start, count=1), None)
                    if (ins and ins.disp_offset == length and ins.disp_size == 4 and
                            ins.address + ins.size + ins.disp == target and
                            any(o.type == X86_OP_MEM and o.mem.base == X86_REG_RIP for o in ins.operands)
                            and image.boundary(start)):
                        result[label].append(start)
                        break
    return result


def move_globals(old, new, row):
    addresses = {row[key]: key for key in GLOBALS}
    require(len(addresses) == len(GLOBALS), "Overlapping reference data")
    moved = {}
    for key, sites in references(old, addresses).items():
        targets = set()
        verified = 0
        for site in sites[:64]:
            try:
                address = relocate(old, new, site, key)
            except ValueError:
                continue
            require(new.boundary(address), f"{key}: invalid reference boundary")
            ins = next(DECODER.disasm(new.at(address, 15), address, count=1))
            target = address + ins.size + ins.disp
            require(any(a <= target < b for a, b in new.writable), f"{key}: invalid global")
            targets.add(target)
            require(len(targets) == 1, f"{key}: contradictory references")
            verified += 1
            if verified == 8:
                break
        require(targets, f"{key}: no verified references among {len(sites)} sites")
        moved[key] = targets.pop()
        print(f"{key}: verified reference and writable destination")
    return moved


def inspect(old, new, row, signatures):
    require(old.identity == (row["timestamp"], row["imageSize"]), "Wrong reference build")
    result = dict(row)
    result["timestamp"], result["imageSize"] = new.identity
    code = set(signatures) | {"clientPropertyChangedRva"}
    require(code | GLOBALS == {k for k in row if k.endswith("Rva")}, "Incomplete native coverage")
    errors = []
    for key in sorted(code):
        try:
            address = anchored_match(old, new, row[key], key)
        except ValueError as err:
            errors.append(str(err))
            continue
        guard = signatures.get(key)
        if guard:
            require(old.at(row[key], len(guard)) == new.at(address, len(guard)) == guard,
                    f"{key}: runtime guard changed")
        require(new.boundary(address, leaf=key == "clientGetCharacterTaskRva"),
                f"{key}: invalid instruction boundary")
        result[key] = address
    require(not errors, "Unresolved sites: " + ", ".join(errors))
    require(result["clientSetRunningTaskRva"] - result["clientGetCharacterTaskRva"] == 32,
            "Task accessors changed")
    result.update(move_globals(old, new, row))
    require(len({result[k] for k in code | GLOBALS}) == len(code | GLOBALS), "Overlapping addresses")
    if old.digest == new.digest:
        require(row == result, "Self-check failed to reconstruct the reviewed table")
    print("Verified 33 runtime guards, the property helper and four globals")
    return result


def main():
    root = Path(os.environ["RUNNER_TEMP"])
    source = read(SOURCE)
    known = tables(source)
    previous = json.loads(read(STATE))
    replay = os.getenv("REPLAY") == "true"
    if replay:
        previous = {"manifest": "1625295449847783523", "sha256": {
            "bg3_dx11.exe": "6fa3cd43e1ade63c49d7ab9d82231f6e60ff5fc906db62c1be76cd926f37af00",
            "bg3.exe": "e37dacd2fe5e9b781e44de7220266b9228f23f52c20f73099e9facb2e62ecda0",
        }}
    candidate = dict(build=os.environ["EXPECTED_BUILD"], manifest=os.environ["MANIFEST"],
                     product=os.environ["PRODUCT"], sha256={}, rows={})
    for name in PROGRAMS:
        print("Checking", name, flush=True)
        new = Image(root / "public/bin" / name)
        old = new if previous["manifest"] == candidate["manifest"] else Image(root / "reference/bin" / name)
        require(previous["sha256"][name] == old.digest, "Reference digest mismatch")
        reference = known[name][-2 if replay else -1]
        row = inspect(old, new, reference, guards(source))
        if replay:
            require(row == known[name][-1], f"Reconstructed {name} table disagrees with December review")
            print("Reproduced the reviewed December update from the September executable")
        candidate["sha256"][name] = new.digest
        candidate["rows"][name] = list(row.values())
        del old, new
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("candidate=" + json.dumps(candidate, separators=(",", ":")), file=out)


if __name__ == "__main__":
    main()
