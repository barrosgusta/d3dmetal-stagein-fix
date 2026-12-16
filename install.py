#!/usr/bin/env python3
"""Install from source or move a verified private installation to the macOS Trash."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from stagein import HERE, doctor, private_files

DEFAULT = Path.home() / "Library/Application Support/CrossOver/Runtimes/D3DMetal-StageIn-b4"
APP = Path("/Applications/CrossOver-GPTK4.app")


def verify_removal(root):
    """Refuse extra files, directory substitutions or edited files, even after a vendor update."""
    if root.is_symlink() or not root.is_dir() or root.resolve() != root:
        raise ValueError("Choose the real installation directory without symlinks.")
    _, files = private_files(root, allow_missing_vendor=True)
    expected = files | {parent for item in files for parent in item.parents if parent != Path(".")}

    def fail(error):
        raise error

    # The directory links point into CrossOver. Never walk their contents.
    actual = set()
    for directory, dirs, names in os.walk(root, onerror=fail, followlinks=False):
        for name in dirs + names:
            entry = (Path(directory) / name).relative_to(root)
            if entry not in expected:
                raise ValueError(f"Extra item {entry}. Move it somewhere safe before uninstalling.")
            actual.add(entry)
    if expected != actual:
        raise ValueError("Incomplete runtime directory.")


def trash(root):
    verify_removal(root)
    # Ask macOS for the appropriate Trash on this volume. Never recursively delete the tree.
    script = """
    ObjC.import('Foundation')
    function run(argv) {
        var url = $.NSURL.fileURLWithPath(argv[0])
        var error = Ref()
        if (!$.NSFileManager.defaultManager.trashItemAtURLResultingItemURLError(url, null, error))
            throw Error(ObjC.unwrap(error[0].localizedDescription))
    }
    """
    subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", script, str(root)], check=True)
    if os.path.lexists(root):
        raise ValueError("The directory still exists. Check Finder.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, help="CrossOver app containing the matching runtime")
    parser.add_argument("--out", type=Path, default=DEFAULT, help="private installation path")
    parser.add_argument("--uninstall", action="store_true", help="move a verified installation to Trash")
    parser.add_argument("--yes", action="store_true", help="accept the displayed paths without prompting")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("This installer requires macOS.")
    root = args.out.expanduser().absolute()
    print("Private runtime:", root)
    if args.uninstall:
        if args.app:
            parser.error("--app is only used for installation.")
        verify_removal(root)
        print("Quit the game and its client and restore your previous launch options first.")
        question = "Move this private runtime to the Trash?"
    else:
        if os.path.lexists(root):
            parser.error("Output exists. Choose another --out, or uninstall the existing build first.")
        app = args.app or APP
        if not args.app and not args.yes:
            app = Path(input(f"CrossOver app [{APP}] ").strip() or str(APP))
        print("Using:", app, flush=True)
        if doctor(app):
            return 1
        question = "Build locally, run the tests and install?"
    if not args.yes and input(question + " [y/N] ").strip().lower() not in ("y", "yes"):
        print("Cancelled.")
        return 0
    if args.uninstall:
        trash(root)
        print("Moved to Trash. Use Finder to restore it to the same location if needed.")
    else:
        subprocess.run([sys.executable, "-B", HERE / "build.py", "--app", app,
                        "--out", root, "--test"], check=True)
        print("Installed. Choose a game using the launch instructions in README.md.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, EOFError, subprocess.CalledProcessError) as error:
        sys.exit(f"Installer stopped: {error}")
