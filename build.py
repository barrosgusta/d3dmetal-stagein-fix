#!/usr/bin/env python3
"""Create a private, per-game runtime in a new directory using the local CrossOver installation."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from stagein import HERE, WINE, RES, LOCAL, check_vendor, sha

VARIANTS = (("full", 1, 36), ("compact", 0, 24), ("padded", 0, 36))


def command(*args):
    subprocess.run(args, check=True, cwd=HERE)


def sign(path):
    command("/usr/bin/codesign", "--force", "--sign", "-", path)
    command("/usr/bin/codesign", "--verify", path)


def build_adapter(cx, out, work):
    resources = cx / RES / "Resources"
    with (work / "stages.hpp").open("w") as header:
        for name, tangent, offset in VARIANTS:
            lib = work / (name + ".metallib")
            command("xcrun", "-sdk", "macosx", "metal", "-std=metal3.2", "-fno-fast-math",
                    f"-DTANGENT={tangent}", f"-DBLEND_OFFSET={offset}",
                    "-mmacosx-version-min=15.0", "src/stage.metal", "-o", lib)
            blob = lib.read_bytes()
            if not blob.startswith(b"MTLB"):
                raise ValueError(f"Invalid Metal library for {name}")
            header.write("static const unsigned char " + name + "[] = {" +
                         ",".join(map(str, blob)) + "};\n")
    command("xcrun", "clang++", "-std=c++17", "-arch", "x86_64", "-dynamiclib", "-O2",
            "-Wall", "-Wextra", "-Werror", "-fvisibility=hidden", "-mmacosx-version-min=15.0",
            "-Wl,-install_name,@rpath/stagein.dylib", "-Xlinker", "-rpath", "-Xlinker", resources,
            "-I", work, "src/adapter.cpp", "-L", resources, "-lmetalirconverter", "-o", out / "stagein.dylib")
    sign(out / "stagein.dylib")


def private_loader(cx, out):
    root = out / "runtime"
    (root / WINE).mkdir(parents=True)
    (root / "bin").mkdir()
    # These are independent new regular files. Never sign a link or a file inside the app.
    for name in ("wine", "ntdll.so"):
        original = cx / WINE / name
        dest = root / WINE / name
        with original.open("rb") as src, dest.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        dest.chmod(0o755)
    sign(root / WINE / "wine")
    for link in ("lib64", "share", "bin/wineserver", "lib/wine/i386-windows", "lib/wine/x86_64-windows"):
        (root / link).symlink_to(cx / link)
    for lib in (cx / WINE).glob("*.so"):
        if lib.name != "ntdll.so":
            (root / WINE / lib.name).symlink_to(lib)
    (root / WINE / "wine-preloader").symlink_to("wine")
    (root / "ntdll.so").symlink_to(cx / WINE / "ntdll.so")
    return {str(p.relative_to(root)): os.readlink(p) for p in root.rglob("*") if p.is_symlink()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--app", type=Path, required=True, help="CrossOver .app containing the supported runtime")
    p.add_argument("--out", type=Path, default=HERE / "build", help="new private output directory")
    p.add_argument("--test", action="store_true", help="run CPU and GPU checks before installing")
    args = p.parse_args()
    cx = args.app.expanduser().resolve() / "Contents/SharedSupport/CrossOver"
    out = args.out.expanduser().absolute()
    if out.exists() or out.is_symlink():
        p.error("Output already exists. Choose a new directory.")
    if any(c in str(out.resolve()) + str(cx) for c in ":\r\n"):
        p.error("Unsupported path character.")
    check_vendor(cx)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".stagein-", dir=out.parent) as tmp:
        tmp = Path(tmp)
        staging = tmp / "install"
        staging.mkdir(mode=0o700)
        build_adapter(cx, staging, tmp)
        if args.test:
            command(sys.executable, "-B", "tests/check.py", tmp)
        links = private_loader(cx, staging)
        shutil.copyfile(HERE / "stagein.py", staging / "stagein.py")
        data = {"crossover": str(cx), "links": links,
                "sha256": {str(f): sha(staging / f) for f in LOCAL}}
        (staging / "runtime.json").write_text(json.dumps(data, indent=2) + "\n")
        check_vendor(cx)
        command(sys.executable, "-B", staging / "stagein.py", "check")
        if os.path.lexists(out):
            raise ValueError("Output appeared during the build. Refusing to replace it.")
        staging.rename(out)
    command(sys.executable, "-B", out / "stagein.py", "check")
    print(f"Installed in {out}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Build stopped: {error}")
