#!/usr/bin/env python3
"""Per-game CrossOver launcher for the D3DMetal 4 beta 4 vertex fetch workaround."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WINE = Path("lib/wine/x86_64-unix")
GPTK = Path("lib64/apple_gptk")
RES = GPTK / "external/D3DMetal.framework/Versions/A"
PINS = {
    GPTK / "external/libd3dshared.dylib": "359b318b6496b158289904fd672f45d975922bf26ab4f0a4ecf90e53d4f873ac",
    RES / "Resources/libmetalirconverter.dylib": "16af2f1b754a248ab1ec029fbce9690c72fef727e1644277054721ddc9afc723",
    RES / "D3DMetal": "f7c888006694680da02f52050204eece7bb8317d7ea0f17c6067f35d6145be76",
    GPTK / "wine/x86_64-windows/d3d11.dll": "ea1c3fbb49a4f2dec7568acd33340eeb018fb0ac1f6f03373846d962dd194185",
    GPTK / "wine/x86_64-windows/dxgi.dll": "ad8cc082eb733f868cce2fe5ec7213385b3fd420f2fb513faca70dfd7ec384a2",
    WINE / "wine": "b5edb0444b5b25ba0aa5091be1cba11680130895c338cc8044101bce98802a63",
    WINE / "ntdll.so": "ab32585d767ae631154235861a2e0e8ea61bd09267a2dd341a439e3e8ed071fc",
    Path("bin/wine"): "04da13c940c57919334520f2fee4adb2186edb41904faf8f86647a0a03114953",
    Path("bin/wineserver"): "f9c4ed146c7d6dfc94334255907d4e0658218585085ca2107a5181b4deb474fc",
}
LOCAL = (Path("stagein.dylib"), Path("runtime") / WINE / "wine",
         Path("runtime") / WINE / "ntdll.so", Path("stagein.py"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_vendor(cx):
    for file, digest in PINS.items():
        if sha(cx / file) != digest:
            raise ValueError(f"Unsupported build of {file}. Revalidate the ABI before updating pins.")


def check_runtime():
    manifest = HERE / "runtime.json"
    if not manifest.is_file():
        raise ValueError("Run the installed stagein.py from the output directory after building.")
    data = json.loads(manifest.read_text())
    cx = Path(data["crossover"])
    check_vendor(cx)
    for file in LOCAL:
        item = HERE / file
        if item.is_symlink() or sha(item) != data["sha256"][str(file)]:
            raise ValueError(f"Changed local file {file}. Rebuild into a fresh directory.")
    for link, dest in data["links"].items():
        p = HERE / "runtime" / link
        if not p.is_symlink() or not p.exists() or os.readlink(p) != dest:
            raise ValueError(f"Changed runtime link {link}")
    return cx


def validate(bottle, target):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9 _.()+-]*", bottle):
        raise ValueError("Supply a bottle name, without paths or wildcards.")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9 _.()+-]*\.exe", target, re.I):
        raise ValueError("Supply one exact .exe basename, without paths or wildcards.")


def steam_option(bottle, target, hpr):
    script = "Z:" + str(HERE / "stagein.py").replace("/", "\\")
    if any(c in script for c in '"%\r\n'):
        raise ValueError("Unsupported character in Steam launcher path.")
    return (r'"C:\windows\system32\cxnative.exe" "Z:\usr\bin\python3" '
            f'"{script}" run "--bottle={bottle}" "--target={target}" '
            + ("--ea-hpr " if hpr else "") + "-- %command%")


def bottle_directory(bottle):
    default = Path.home() / "Library/Application Support/CrossOver/Bottles"
    root = os.environ.get("CX_BOTTLE_PATH") or str(default)
    return Path(root) / bottle


def ea_hpr(bottle):
    # EA Steam passes a protocol URI. Use the newest complete local EA client.
    base = bottle_directory(bottle) / "drive_c"
    folders = {}
    for p in (base / "Program Files/Electronic Arts/EA Desktop").glob("*/EA Desktop"):
        if re.fullmatch(r"\d+\.\d+\.\d+\.\d+-\d+", p.parent.name) and all(
            (p / name).is_file() for name in ("EASteamLauncher.exe", "EADesktop.exe", "EALauncher.exe")
        ):
            folders[tuple(map(int, re.split(r"[.-]", p.parent.name)))] = p
    if not folders:
        raise ValueError("Cannot locate a complete EA Desktop client in this bottle.")
    launcher = (folders[max(folders)] / "EASteamLauncher.exe").relative_to(base)
    return [str(PureWindowsPath("C:/", launcher)), "steam2ea://launchgame/1328660?platform=steam&theme=NFSHP"]


def run(cx, bottle, target, program, hpr=False):
    if not program or not program[0].lower().endswith(".exe") or program[0].startswith("-"):
        raise ValueError("Supply a Windows executable after --.")
    if not (bottle_directory(bottle) / "cxbottle.conf").is_file():
        raise ValueError("Bottle not found. Use an existing private CrossOver bottle.")
    # Per launch only. No change to the host environment, app bundle or bottle.
    env = os.environ.copy()
    for key in ("CX_INITIALIZED", "CX_ROOT", "WINEDLLPATH", "WINELOADER", "WINEWRAPPER",
                "CX_WINELOADER", "WINESERVER", "WINEPREFIX", "WINEARCH",
                "CX_ALT_LOADER_SOCKET", "WINELOADERNOEXEC", "DYLD_LIBRARY_PATH",
                "DYLD_INSERT_LIBRARIES", "CX_GRAPHICS_BACKEND", "CX_ACTIVE_GRAPHICS_BACKEND",
                "NFS_HPR_B4_VERTEX_FIX", "STAGEIN_B4_TARGET"):
        env.pop(key, None)
    overrides = {
        "CX_ROOT": str(cx),
        "CX_APPLEGPTK_LIBD3DSHARED_PATH": str(cx / GPTK / "external/libd3dshared.dylib"),
        "DYLD_INSERT_LIBRARIES": str(HERE / "stagein.dylib"),
        "STAGEIN_B4_TARGET": target,
        "WINELOADERNOEXEC": "1",
        "CX_ALT_LOADER_SOCKET": "",
    }
    if hpr:
        overrides.update(SteamAppId="1328660", SteamGameId="1328660")
    opts = " ".join(shlex.quote(k + "=" + v) for k, v in overrides.items())
    cmd = [cx / "bin/wine", "--bottle", bottle, "--wait", "--env", opts,
           "--debugmsg", "-all,err+all", "--ux-app", HERE / "runtime" / WINE / "wine", *program]
    return subprocess.run(cmd, env=env).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="verify the installation without running Wine")
    for name in ("run", "steam-option"):
        p = commands.add_parser(name)
        p.add_argument("--bottle", required=True)
        p.add_argument("--target", required=True, help="exact Windows game basename, including .exe")
        p.add_argument("--ea-hpr", action="store_true", help="use the Hot Pursuit Remastered EA handoff")
        if name == "run":
            p.add_argument("program", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    cx = check_runtime()
    if args.action == "check":
        print("Verified CrossOver 26.3, D3DMetal 4 beta 4 and local adapter.")
        return 0
    validate(args.bottle, args.target)
    if os.environ.get("CX_BOTTLE") not in (None, "", args.bottle):
        parser.error("The active CrossOver bottle differs from --bottle.")
    if args.ea_hpr and args.target.lower() != "nfs11remastered.exe":
        parser.error("--ea-hpr requires NFS11Remastered.exe")
    if args.action == "steam-option":
        print(steam_option(args.bottle, args.target, args.ea_hpr))
        return 0
    program = args.program[1:] if args.program[:1] == ["--"] else args.program
    if args.ea_hpr:
        program = ea_hpr(args.bottle)
    return run(cx, args.bottle, args.target, program, args.ea_hpr)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError) as error:
        sys.exit(f"stagein: {error}")
