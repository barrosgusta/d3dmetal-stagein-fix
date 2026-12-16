"""Self-contained tests. Shader bytecode is generated locally by build.py."""
import subprocess
import sys
from pathlib import Path

work = Path(sys.argv[1])


def call(*args):
    subprocess.run(args, check=True)


call("xcrun", "clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-Isrc",
     "tests/layout.cpp", "-o", work / "layout")
call(work / "layout")
call("xcrun", "clang++", "-std=c++17", "-fobjc-arc", "-framework", "Metal", "-framework",
     "Foundation", "tests/gpu.mm", "-o", work / "gpu")
for name in ("full", "compact", "padded"):
    call(work / "gpu", work / (name + ".metallib"), name)
call(sys.executable, "-B", "tests/launcher.py")
call(sys.executable, "-B", "tests/tools.py")
