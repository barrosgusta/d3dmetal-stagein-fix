"""Regression tests for the per-game launcher. No live bottle or client is used."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stagein


class Launcher(unittest.TestCase):
    def test_names(self):
        stagein.validate("Steam 2", "Game Name-Win64.exe")
        for image in ("*", "*.exe", "All", "a.exe/other.exe", r"C:\foo.exe", "a.exe\n"):
            with self.assertRaises(ValueError):
                stagein.validate("Steam", image)
        for name in ("", "..", "a/b", "a\nb", "d:"):
            with self.assertRaises(ValueError):
                stagein.validate(name, "Example.exe")

    def test_steam_arguments(self):
        # cxnative can expand a bare Game.exe to a full path. Bind the value to its flag.
        arg = stagein.steam_option("Steam 2", "Game Name.exe", False)
        self.assertIn('"--bottle=Steam 2" "--target=Game Name.exe"', arg)
        self.assertTrue(arg.endswith("-- %command%"))
        self.assertNotIn("--ea-hpr", arg)

    def test_ea_client(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"CX_BOTTLE_PATH": tmp}):
            root = Path(tmp) / "Steam/drive_c/Program Files/Electronic Arts/EA Desktop"
            for version in ["1.9.0.0-9", "1.10.0.0-1", "2.0.0.0-1"]:
                directory = root / version / "EA Desktop"
                directory.mkdir(parents=True)
                for name in ["EASteamLauncher.exe", "EADesktop.exe", "EALauncher.exe"]:
                    if version[0] == "2" and name == "EADesktop.exe":
                        continue
                    (directory / name).touch()
            exe, uri = stagein.ea_hpr("Steam")
            self.assertIn("1.10.0.0-1", exe)
            self.assertTrue(exe.endswith(r"\EA Desktop\EASteamLauncher.exe"))
            self.assertIn("1328660", uri)

    def test_mismatch(self):
        with TemporaryDirectory() as tmp, patch.object(stagein, "PINS", {Path("lib"): "0" * 64}):
            (Path(tmp) / "lib").write_bytes(b"wrong build")
            with self.assertRaisesRegex(ValueError, "Unsupported build"):
                stagein.check_vendor(Path(tmp))


if __name__ == "__main__":
    unittest.main()
