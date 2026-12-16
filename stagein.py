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
import tempfile
import time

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


def private_files(root, *, allow_missing_vendor=False):
    """Check the same private files for launch and removal, even after an app update."""
    manifest = root / "runtime.json"
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("Missing runtime manifest. Use the private installation directory.")
    data = json.loads(manifest.read_text())
    if (not isinstance(data, dict) or not isinstance(data.get("crossover"), str)
            or not isinstance(data.get("links"), dict) or not isinstance(data.get("sha256"), dict)
            or set(data["sha256"]) != {str(p) for p in LOCAL}):
        raise ValueError("Unrecognized runtime manifest.")
    cx = Path(data["crossover"])
    fixed = {"lib64", "share", "bin/wineserver", "lib/wine/x86_64-windows",
             "lib/wine/i386-windows", str(WINE / "wine-preloader"), "ntdll.so"}
    if not cx.is_absolute() or not fixed.issubset(data["links"]):
        raise ValueError("Incomplete runtime manifest.")
    expected = set(LOCAL) | {Path("runtime.json")}
    for link in data["links"]:
        other = Path(link)
        if link not in fixed and (other.parent != WINE or other.suffix != ".so"
                                  or other.name == "ntdll.so" or str(other) != link):
            raise ValueError("Unexpected runtime link in manifest.")
        expected.add(Path("runtime") / link)
    for directory in {parent for item in expected for parent in item.parents}:
        path = root / directory
        if path.is_symlink() or not path.is_dir():
            raise ValueError(f"Changed runtime directory {directory}.")
    for file in LOCAL:
        item = root / file
        if item.is_symlink() or not item.is_file() or sha(item) != data["sha256"][str(file)]:
            raise ValueError(f"Changed local file {file}. Rebuild into a fresh directory.")
    for link, dest in data["links"].items():
        p = root / "runtime" / link
        if not p.is_symlink() or os.readlink(p) != dest or (not allow_missing_vendor and not p.exists()):
            raise ValueError(f"Changed runtime link {link}")
    return cx, expected


def check_runtime():
    cx, _ = private_files(HERE)
    check_vendor(cx)
    return cx


def validate_bottle(bottle):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9 _.()+-]*", bottle):
        raise ValueError("Supply a bottle name, without paths or wildcards.")


def validate(bottle, target):
    validate_bottle(bottle)
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9 _.()+-]*\.exe", target, re.I):
        raise ValueError("Supply one exact .exe basename, without paths or wildcards.")


def steam_option(bottle, target, hpr, log=True):
    script = "Z:" + str(HERE / "stagein.py").replace("/", "\\")
    if any(c in script for c in '"%\r\n'):
        raise ValueError("Unsupported character in Steam launcher path.")
    return (r'"C:\windows\system32\cxnative.exe" "Z:\usr\bin\python3" '
            f'"{script}" run "--bottle={bottle}" "--target={target}" '
            + ("--ea-hpr " if hpr else "") + ("" if log else "--no-log ") + "-- %command%")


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


def create_log(target):
    """Create a private per-launch file. Never record arguments or Wine/EA output."""
    directory = Path.home() / "Library/Logs/D3DMetal-StageIn"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    prefix = time.strftime("%Y%m%d-%H%M%S-")
    fd, name = tempfile.mkstemp(dir=directory, prefix=prefix, suffix=".log")
    with os.fdopen(fd, "w") as stream:
        stream.write(f"[stagein] requested {target}\n")
    return name


def run(cx, bottle, target, program, hpr=False, log=True):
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
                "NFS_HPR_B4_VERTEX_FIX", "STAGEIN_B4_TARGET", "STAGEIN_B4_LOG"):
        env.pop(key, None)
    overrides = {
        "CX_ROOT": str(cx),
        "CX_APPLEGPTK_LIBD3DSHARED_PATH": str(cx / GPTK / "external/libd3dshared.dylib"),
        "DYLD_INSERT_LIBRARIES": str(HERE / "stagein.dylib"),
        "STAGEIN_B4_TARGET": target,
        "WINELOADERNOEXEC": "1",
        "CX_ALT_LOADER_SOCKET": "",
    }
    if log:
        try:
            overrides["STAGEIN_B4_LOG"] = create_log(target)
            print("Stage-in log:", overrides["STAGEIN_B4_LOG"], file=sys.stderr, flush=True)
        except OSError:
            print("stagein: cannot create diagnostic log. Continuing without it.", file=sys.stderr)
    if hpr:
        overrides.update(SteamAppId="1328660", SteamGameId="1328660")
    opts = " ".join(shlex.quote(k + "=" + v) for k, v in overrides.items())
    cmd = [cx / "bin/wine", "--bottle", bottle, "--wait", "--env", opts,
           "--debugmsg", "-all,err+all", "--ux-app", HERE / "runtime" / WINE / "wine", *program]
    return subprocess.run(cmd, env=env).returncode


def backend(conf):
    """Read the configured setting only. Auto may select a different renderer at launch."""
    section = ""
    value = "auto"
    for line in conf.splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line.lower()
        if section == "[environmentvariables]":
            m = re.match(r'"CX_GRAPHICS_BACKEND"\s*=\s*"([^"]*)"', line, re.I)
            if m:
                value = m[1].lower() or "auto"
    return value


def bottle_checks(bottle, steam=False, hpr=False):
    validate_bottle(bottle)
    if os.environ.get("CX_BOTTLE") not in (None, "", bottle):
        yield "FAIL", "Active CrossOver bottle differs. Run from a fresh Terminal."
    path = bottle_directory(bottle)
    config = path / "cxbottle.conf"
    if not config.is_file() or not (path / "drive_c").is_dir():
        yield "FAIL", "Bottle missing or incomplete. Check --bottle and CX_BOTTLE_PATH."
        return
    yield "OK", "Bottle configuration and C: drive found."
    renderer = backend(config.read_text(errors="replace"))
    if renderer == "auto":
        yield "WARN", "Graphics is Auto. Confirm D3DMetal is selected at launch."
    elif renderer != "d3dmetal":
        yield "FAIL", "Another graphics backend is configured. Select D3DMetal in CrossOver."
    else:
        yield "OK", "D3DMetal configured."
    if steam or hpr:
        if (path / "dosdevices/z:").resolve() != Path("/"):
            yield "FAIL", "Steam launch options require the default Z: mapping to /."
        else:
            yield "OK", "Steam Z: mapping."
        if (path / "drive_c/windows/system32/cxnative.exe").is_file():
            yield "OK", "CrossOver native helper."
        else:
            yield "FAIL", "Missing system32/cxnative.exe. Check the selected Steam bottle."
    if hpr:
        try:
            ea_hpr(bottle)
        except ValueError as error:
            yield "FAIL", str(error)
        else:
            yield "OK", "EA handoff files found. Quit EA before testing."


def host_checks(build):
    if sys.platform != "darwin":
        yield "FAIL", "Use an Apple silicon Mac running macOS 15 or later."
        return
    if int(os.uname().release.split(".")[0]) < 24:
        yield "FAIL", "The adapter targets macOS 15 or later."
    if subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.arm64"],
                      capture_output=True).stdout.strip() != b"1":
        yield "FAIL", "An Apple silicon Mac is required."
    if subprocess.run(["/usr/bin/arch", "-x86_64", "/usr/bin/true"], capture_output=True).returncode:
        yield "FAIL", "The x86_64 runtime could not start. Check Rosetta."
    else:
        yield "OK", "x86_64 execution."
    if build:
        for tool in ("clang++", "metal"):
            if subprocess.run(["/usr/bin/xcrun", "-sdk", "macosx", "-f", tool],
                              capture_output=True).returncode:
                yield "FAIL", f"Missing {tool}. Check Xcode and the Metal Toolchain."
            else:
                yield "OK", f"Found {tool}."
        if not os.access("/usr/bin/codesign", os.X_OK):
            yield "FAIL", "Missing codesign."


def doctor(app=None, bottle=None, steam=False, hpr=False):
    """Read-only checks, including source preflight before the private runtime exists."""
    failed = False

    def show(status, message):
        nonlocal failed
        print(f"[{status}] {message}")
        if status == "FAIL":
            failed = True

    for status, message in host_checks(app is not None):
        show(status, message)
    try:
        if app is None:
            check_runtime()
            show("OK", "Installed adapter, runtime files and links verified.")
        else:
            check_vendor(app.expanduser().resolve() / "Contents/SharedSupport/CrossOver")
            show("OK", "CrossOver 26.3 and D3DMetal 4 beta 4 files verified.")
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        show("FAIL", str(error))
    if bottle:
        try:
            for status, message in bottle_checks(bottle, steam, hpr):
                show(status, message)
        except (ValueError, OSError, RuntimeError) as error:
            show("FAIL", str(error))
    elif steam or hpr or bottle == "":
        show("FAIL", "Supply --bottle with the name of your existing bottle.")
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="verify the installation without running Wine")
    diag = commands.add_parser("doctor", help="diagnose a build or installation without launching a game")
    diag.add_argument("--app", type=Path, help="check this CrossOver app and build tools before installing")
    diag.add_argument("--bottle", help="also inspect this CrossOver bottle")
    diag.add_argument("--steam", action="store_true", help="verify the Z: mapping and native helper")
    diag.add_argument("--ea-hpr", action="store_true", help="also check Steam and EA handoff files")
    for name in ("run", "steam-option"):
        p = commands.add_parser(name)
        p.add_argument("--bottle", required=True)
        p.add_argument("--target", required=True, help="exact Windows game basename, including .exe")
        p.add_argument("--ea-hpr", action="store_true", help="use the Hot Pursuit Remastered EA handoff")
        p.add_argument("--no-log", action="store_true", help="skip the per-launch diagnostic file")
        if name == "run":
            p.add_argument("program", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "doctor":
        return doctor(args.app, args.bottle, args.steam, args.ea_hpr)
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
        print(steam_option(args.bottle, args.target, args.ea_hpr, not args.no_log))
        return 0
    program = args.program[1:] if args.program[:1] == ["--"] else args.program
    if args.ea_hpr:
        program = ea_hpr(args.bottle)
    return run(cx, args.bottle, args.target, program, args.ea_hpr, not args.no_log)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError) as error:
        sys.exit(f"stagein: {error}")
