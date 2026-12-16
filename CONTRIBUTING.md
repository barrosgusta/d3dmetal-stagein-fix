# Contributing to D3DMetal Stage-In Fix

[Open a compatibility report](https://github.com/barrosgusta/d3dmetal-stagein-fix/issues/new?template=compatibility.md) for a game you tried. Partial results and failed tests help identify where the workaround applies. For a build or launcher bug, [open an issue](https://github.com/barrosgusta/d3dmetal-stagein-fix/issues/new) with the smallest steps that reproduce it.

## Test game compatibility

1. **Record the baseline.** Note the game build, rendering executable, Mac chip, macOS, CrossOver and D3DMetal versions. Describe where the game normally fails. If you already have a reliable reproduction, use it. Save your existing launch options and use a copy of your save for any test that writes progress.
2. **Check the runtime.** Follow [Installation](README.md#installation). Stop if the version check fails. Include the filename from the error and the version you used.
3. **Launch one game.** Follow [Usage](README.md#usage). Check whether the adapter logged `active` and whether it logged `supplied`. Record the variant if available. A warm cache can skip compilation. If you cannot see the log, mark the substitution as unknown.
4. **Revisit the failing scene.** Record whether you reached the menu, passed the failure point, saw the expected geometry and could quit normally. A successful launch alone leaves rendering unverified.
5. **Restore your setup.** Quit the game and its launcher, then [undo the test](README.md#rollback). If you preserved a per-game cache, restore it with the game closed.

Share only the relevant diagnostic lines. Remove account IDs, user paths and credentials. Keep client logs, saves, game files, shader dumps, compiled libraries and vendor binaries off GitHub.

## Verify a change

Run the portable checks from the repository root with Python 3 and a C++17 compiler.

```sh
python3 -B tests/launcher.py
python3 -B tests/tools.py
work="$(mktemp -d)"
c++ -std=c++17 -Wall -Wextra -Werror -Isrc tests/layout.cpp -o "$work/layout-test"
"$work/layout-test"
```

[CI](.github/workflows/ci.yml) also cross-compiles the synthetic D3D11 program. For renderer changes, run the [local GPU and Direct3D checks](docs/architecture.md#running-the-drawing-tests) on a supported Mac. Report which checks you ran and which you skipped.

For a new layout, include a synthetic input that exercises the fix and a similar input that must use the original compiler. Check the resulting pixels and attribute values. For a new runtime version, verify the [private interfaces](docs/architecture.md#version-checks) before changing the expected hashes.

## Send a pull request

- Branch from `main` and keep each commit focused. Follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) with a short imperative subject such as `fix(launcher): preserve spaces in executable names`.
- Describe the failure, the change and the evidence that it works. Link any related compatibility report.
- Include only source and synthetic fixtures you can share under the [MIT license](LICENSE).
