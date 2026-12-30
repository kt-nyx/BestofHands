# SPDX-License-Identifier: Unlicense
"""Exercise the release generator in a disposable checkout, including rejection paths."""
import copy
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from bg3_patch import PROGRAMS, SOURCE, STATE, apply, guards, read, tables


class Patches(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path.cwd()
        self.addCleanup(os.chdir, root)
        for name in (SOURCE, STATE, 'VERSION', 'CHANGELOG.md', 'native/CMakeLists.txt',
                     'native/include/BridgeProtocol.h', 'native/tests/BridgeProtocolTests.cpp',
                     'tests/lua/test_runner.lua', 'src/BestOfHands/Mods/BestOfHands/meta.lsx',
                     'src/BestOfHands/Mods/BestOfHands/ScriptExtender/Lua/Server/Settings.lua'):
            dest = Path(temp.name) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(name, dest)
        os.chdir(temp.name)
        self.previous = json.loads(read(STATE))
        self.build = str(int(self.previous["build"]) + 1)
        self.known = tables(read(SOURCE))
        self.data = dict(copy.deepcopy(self.previous), product="4.1.1.1234567", build=self.build,
                         rows={name: list(self.known[name][-1].values()) for name in PROGRAMS})

    def test_no_code_change(self):
        version = read("VERSION")
        self.assertFalse(apply(self.data, self.build))
        self.assertEqual(version, read("VERSION"))
        self.assertEqual(self.build, json.loads(read(STATE))["build"])

    def test_new_tables(self):
        self.assertEqual(len(guards(read(SOURCE))), 33)
        old_version = read("VERSION")
        for i, name in enumerate(PROGRAMS):
            self.data["rows"][name][0] += 1
            self.data["rows"][name][-1] += 16
            self.data["sha256"][name] = str(i) * 64
        self.assertTrue(apply(self.data, self.build))
        self.assertNotEqual(old_version, read("VERSION"))
        for name, rows in tables(read(SOURCE)).items():
            self.assertEqual(self.known[name], rows[:-1])
            self.assertEqual(self.data["rows"][name], list(rows[-1].values()))
        with self.assertRaises(ValueError):
            apply(self.data, self.build)

    def test_reject_unsafe_input(self):
        for pos, value in ((2, -1), (3, 0x2b8), (5, 0xffffffff), (6, "bad")):
            data = copy.deepcopy(self.data)
            data["rows"]["bg3.exe"][pos] = value
            with self.assertRaises(ValueError):
                apply(data, self.build)
        self.data["sha256"]["bg3.exe"] = "1" * 64
        with self.assertRaises(ValueError):
            apply(self.data, self.build)


if __name__ == "__main__":
    unittest.main()
