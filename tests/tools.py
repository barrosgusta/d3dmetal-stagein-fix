"""Portable preflight, logging and rollback checks using only temporary files."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install
import stagein


class Tools(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = patch.dict(os.environ, {"HOME": str(self.home), "CX_BOTTLE_PATH": str(self.home),
                                      "CX_BOTTLE": ""})
        env.start()
        self.addCleanup(env.stop)
        self.bottle = self.home / "Games"
        self.config = self.bottle / "cxbottle.conf"
        (self.bottle / "drive_c").mkdir(parents=True)
        self.config.write_text('[EnvironmentVariables]\n"CX_GRAPHICS_BACKEND" = "d3dmetal"\n')

    def test_backend(self):
        setting = '"CX_GRAPHICS_BACKEND" = "dxvk"'
        self.assertEqual(stagein.backend(setting), "auto")
        self.assertEqual(stagein.backend('[EnvironmentVariables]\n;;' + setting), "auto")
        self.config.write_text('[EnvironmentVariables]\n' + setting)
        self.assertIn("FAIL", dict(stagein.bottle_checks("Games")))
        self.config.write_text("")
        self.assertIn("WARN", dict(stagein.bottle_checks("Games")))

    def test_bottle(self):
        self.assertEqual(set(dict(stagein.bottle_checks("Games"))), {"OK"})
        self.assertIn("FAIL", dict(stagein.bottle_checks("Wrong")))
        with patch.dict(os.environ, {"CX_BOTTLE": "Other"}):
            self.assertIn("FAIL", dict(stagein.bottle_checks("Games")))

    def test_handoff(self):
        self.assertEqual(sum(s == "FAIL" for s, _ in stagein.bottle_checks("Games", hpr=True)), 3)
        (self.bottle / "dosdevices").mkdir()
        (self.bottle / "dosdevices/z:").symlink_to("/")
        sysdir = self.bottle / "drive_c/windows/system32"
        sysdir.mkdir(parents=True)
        (sysdir / "cxnative.exe").touch()
        self.assertNotIn("FAIL", dict(stagein.bottle_checks("Games", steam=True)))
        self.assertIn("FAIL", dict(stagein.bottle_checks("Games", hpr=True)))

    def test_doctor_status(self):
        with patch.object(stagein, "host_checks", return_value=[]), \
             patch.object(stagein, "check_runtime") as check, redirect_stdout(StringIO()):
            self.assertEqual(stagein.doctor(bottle="Games"), 0)
            self.assertEqual(stagein.doctor(steam=True), 1)
            self.assertEqual(stagein.doctor(bottle="../"), 1)
            check.side_effect = ValueError("wrong converter")
            self.assertEqual(stagein.doctor(bottle="Games"), 1)

    def test_log_private(self):
        first, second = (Path(stagein.create_log("Example.exe")) for _ in range(2))
        self.assertNotEqual(first, second)
        self.assertEqual(first.stat().st_mode & 0o777, 0o600)
        self.assertEqual(first.read_text(), "[stagein] requested Example.exe\n")

    def test_log_optional(self):
        option = stagein.steam_option("Games", "NFS11Remastered.exe", True, log=False)
        self.assertTrue(option.endswith("--ea-hpr --no-log -- %command%"))
        with patch.dict(os.environ, {"STAGEIN_B4_LOG": "stale"}), \
             patch.object(stagein, "create_log") as creator, \
             patch.object(stagein.subprocess, "run") as run:
            stagein.run(self.home, "Games", "Example.exe", ["Example.exe"], log=False)
            creator.assert_not_called()
            self.assertNotIn("STAGEIN_B4_LOG", run.call_args.kwargs["env"])
            self.assertNotIn("STAGEIN_B4_LOG", str(run.call_args.args[0]))

    def test_log_error_does_not_block_launch(self):
        with patch.object(stagein, "create_log", side_effect=PermissionError), \
             patch.object(stagein.subprocess, "run") as run, patch.object(sys, "stderr", StringIO()):
            stagein.run(self.home, "Games", "Example.exe", ["Example.exe"])
            run.assert_called_once()
            self.assertNotIn("STAGEIN_B4_LOG", str(run.call_args.args[0]))

    def private_runtime(self):
        root = self.home / "Test installation"
        for file in stagein.LOCAL:
            (root / file).parent.mkdir(parents=True, exist_ok=True)
            (root / file).write_text("local test file")
        links = {}
        for name in ("lib64", "share", "bin/wineserver", "lib/wine/i386-windows",
                     "lib/wine/x86_64-windows", "lib/wine/x86_64-unix/wine-preloader",
                     "ntdll.so", "lib/wine/x86_64-unix/test.so"):
            link = root / "runtime" / name
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(self.bottle)
            links[name] = str(self.bottle)
        data = {"crossover": str(self.bottle), "links": links, "sha256": {str(k): stagein.sha(root / k) for k in stagein.LOCAL}}
        (root / "runtime.json").write_text(json.dumps(data))
        return root

    def test_trash_refuses_extra_files_and_changed_code(self):
        root = self.private_runtime()
        install.verify_removal(root)
        with patch.object(install.subprocess, "run") as run:
            (root / "save").touch()
            with self.assertRaises(ValueError):
                install.trash(root)
            (root / "save").unlink()
            (root / "stagein.py").write_text("changed")
            with self.assertRaises(ValueError):
                install.trash(root)
            run.assert_not_called()

    def test_trash_refuses_alias_and_link_substitution(self):
        root = self.private_runtime()
        alias = self.home / "Alias"
        alias.symlink_to(root)
        with self.assertRaises(ValueError):
            install.verify_removal(alias)
        (root / "runtime/share").unlink()
        (root / "runtime/share").symlink_to(self.home)
        with self.assertRaises(ValueError):
            install.verify_removal(root)

    def test_trash_does_not_follow_broken_vendor_links(self):
        root = self.private_runtime()
        self.bottle.rename(self.home / "Moved")
        install.verify_removal(root)


if __name__ == "__main__":
    unittest.main()
