"""Real D3D11 smoke test for an existing disposable D3DMetal bottle."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--bottle", required=True)
    args = parser.parse_args()
    source = Path(__file__).resolve().with_name("triangle.c")
    launcher = args.launcher.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="stagein-draw-") as tmp:
        exe = Path(tmp) / "triangle.exe"
        subprocess.run(["x86_64-w64-mingw32-gcc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-O2", "-static", "-s", source, "-o", exe, "-ld3d11", "-ld3dcompiler_47"], check=True)
        for case in ("control", "unselected", "compact", "padded", "full"):
            # Distinct names avoid previously populated per-image D3DMetal caches.
            program = Path(tmp) / ("StageInTest-" + uuid.uuid4().hex[:12] + ".exe")
            shutil.copy2(exe, program)
            target = "Different.exe" if case == "unselected" else program.name
            mode = "control" if case == "unselected" else case
            cmd = [sys.executable, "-B", launcher, "run", "--bottle", args.bottle,
                   "--target", target, "--", program, mode]
            result = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=60)
            log = result.stdout + result.stderr
            files = [line.partition(": ")[2] for line in log.splitlines()
                     if line.startswith("Stage-in log: ")]
            if len(files) != 1:
                sys.exit(f"{case}: expected one private log")
            recorded = Path(files[0]).read_text().splitlines()
            expected = [f"[stagein] requested {target}"]
            expected.extend(line for line in log.splitlines() if line.startswith("[stagein] "))
            if recorded != expected:
                sys.exit(f"{case}: diagnostic file differs from adapter events")
            active = "[stagein] beta 4 adapter active" in log
            calls = log.count("[stagein] supplied")
            substitution = mode != "control"
            if (result.returncode or active != (case != "unselected") or calls != int(substitution)
                    or (substitution and f"[stagein] supplied {mode} (" not in log)
                    or "2048 green pixels, 2048 background pixels" not in log
                    or "marking PSO" in log or "[ERROR]" in log):
                sys.exit(f"{case} failed (exit {result.returncode})\n{log}")
            print(f"PASS {case}: verified pixels and {calls} substitution(s)", flush=True)


if __name__ == "__main__":
    main()
