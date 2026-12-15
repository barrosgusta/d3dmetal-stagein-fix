# D3DMetal Stage-In Fix

A per-game workaround for a Direct3D 11 shader compilation crash in CrossOver on Apple silicon. It supports three vertex layouts based on a crash in **Need for Speed Hot Pursuit Remastered**. You can enable it for one game without editing CrossOver or the game files.

## Compatibility

This experimental build targets **CrossOver 26.3 with D3DMetal 4 beta 4**. The launcher checks the [exact runtime files](stagein.py). Other games can use the adapter if their vertex inputs match a supported layout.

| Test case | Verified | Scope |
| --- | --- | --- |
| Hot Pursuit Remastered, Steam build 10351285 | The original game-specific fix passed a drive with a copied profile. The shared adapter rendered both affected shader signatures in isolated draws. | Gameplay with the shared launcher remains unverified. |
| Synthetic Direct3D 11 test | All three layouts rendered correctly. Both controls ran without a substitution. | Tests use generated geometry without game assets. |
| Other games | No confirmed titles yet | [Report a game](https://github.com/barrosgusta/d3dmetal-stagein-fix/issues/new?template=compatibility.md) |

## Installation

Use an Apple silicon Mac with Rosetta, Xcode, the Metal compiler and an existing D3DMetal bottle. You supply the modified CrossOver app with the matching runtime. Run these commands from the repository root with a **new** output directory.

```sh
APP="/Applications/CrossOver-GPTK4.app"
OUT="$HOME/Library/Application Support/CrossOver/Runtimes/D3DMetal-StageIn-b4"
xcrun -sdk macosx -f metal
/usr/bin/python3 -B build.py --app "$APP" --out "$OUT" --test
/usr/bin/python3 -B "$OUT/stagein.py" check
```

The build creates a private loader and links it to your local CrossOver installation. Keep the output directory private. If a version check fails, see [Version checks](docs/architecture.md#version-checks).

## Usage

Use the executable that renders the game as `--target`. Keep your current launch options and a copy of your save before testing. Use this only with games that permit custom libraries.

### Steam

For Hot Pursuit Remastered, close the EA client and generate the Steam launch option with the EA handoff enabled.

```sh
/usr/bin/python3 -B "$OUT/stagein.py" steam-option \
  --bottle Steam --target NFS11Remastered.exe --ea-hpr
```

For a game that Steam launches directly, substitute its executable name.

```sh
/usr/bin/python3 -B "$OUT/stagein.py" steam-option \
  --bottle Steam --target Example.exe
```

Paste the printed line into the game's **Properties → General → Launch Options** in Windows Steam. The command assumes CrossOver's usual `Z:` mapping. Use one launcher at a time.

### Direct launch

```sh
/usr/bin/python3 -B "$OUT/stagein.py" run \
  --bottle Games --target Example.exe -- 'C:\Games\Example\Example.exe'
```

If a launcher starts the game, pass the launcher's command after `--` and keep the game's executable as the target. See [Launch behavior](docs/architecture.md#launch-behavior).

### Rollback

Quit the game and its launcher. Restore the previous Steam launch options or use your original direct launch command. A cached shader can survive the switch. If you backed up the game's shader cache, restore that copy with the game closed. Remove the private output directory only after all launch options stop referring to it.

## Architecture

```mermaid
flowchart TD
    A["D3DMetal requests a vertex fetch function"] --> B{"Selected game and verified converter?"}
    B -->|Yes| C{"Known layout and shader signature?"}
    B -->|No| D["Use the original converter"]
    C -->|No| D
    C -->|Yes| E["Supply a compiled Metal function"]
    D -->|Success| F["Build the Metal render pipeline"]
    E --> F
```

[Architecture and failure analysis](docs/architecture.md) covers the compiler crash, the three layouts and the GPU checks.

## Validation

From Terminal, look for these two messages.

```text
[stagein] beta 4 adapter active
[stagein] supplied full (4076 bytes)
```

`active` confirms process selection. `supplied` confirms a replacement. The variant and size may differ. A warm cache can skip compilation.

[CI](https://github.com/barrosgusta/d3dmetal-stagein-fix/actions/workflows/ci.yml) tests the layout filters and launcher, then cross-compiles the D3D11 test. The local build with `--test` also verifies all 256 index values on the GPU for each layout.

To check rendered pixels without game files, use a disposable D3DMetal bottle named `StageTest`, a working `d3dcompiler_47` and `x86_64-w64-mingw32-gcc` on your PATH.

```sh
/usr/bin/python3 -B tests/draw.py --launcher "$OUT/stagein.py" --bottle StageTest
```

## Contributing

[Share a compatibility result or submit a change](CONTRIBUTING.md). The original project code is available under the [MIT license](LICENSE).
