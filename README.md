# D3DMetal Stage-In Fix

A per-game workaround for a Direct3D 11 shader compilation crash in CrossOver on Apple silicon. It supports three vertex layouts based on a crash in **Need for Speed Hot Pursuit Remastered**. You can enable it for one game without editing CrossOver or the game files.

## Compatibility

This experimental build targets **CrossOver 26.3 with D3DMetal 4 beta 4**. The launcher checks the [exact runtime files](stagein.py). Other games can use the adapter if their vertex inputs match a supported layout.

| Test case | Verified | Scope |
| --- | --- | --- |
| Hot Pursuit Remastered, Steam build 10351285 | Steam and EA launched the shared adapter with a copied profile and a fresh D3DMetal cache. A full-layout replacement was logged. Driving, graphics and DualSense controls worked. | [Access violation on exit](docs/architecture.md#hot-pursuit-gameplay-test). |
| Synthetic Direct3D 11 test | All three layouts rendered correctly. Both controls ran without a substitution. | Tests use generated geometry without game assets. |
| Other games | No confirmed titles yet | [Report a game](https://github.com/barrosgusta/d3dmetal-stagein-fix/issues/new?template=compatibility.md) |

## Installation

Use an Apple silicon Mac running macOS 15 or later with Rosetta, Xcode, the Metal Toolchain and an existing D3DMetal bottle. Supply your own CrossOver 26.3 app with the matching beta 4 runtime. Run these commands from the extracted source directory.

```sh
/usr/bin/python3 -B install.py
OUT="$HOME/Library/Application Support/CrossOver/Runtimes/D3DMetal-StageIn-b4"
/usr/bin/python3 -B "$OUT/stagein.py" doctor --bottle Steam --ea-hpr
```

The installer prompts for the CrossOver app, checks the vendor files, builds locally and runs the CPU and GPU tests. It creates a private loader in a new directory. Keep that directory private. If the default output exists, use `--out` with a new path and set `OUT` to match.

For other Steam games, replace `--ea-hpr` with `--steam`. For direct launches use only `--bottle` and the bottle name. See [diagnostics](docs/architecture.md#diagnostics) to interpret results or check a setup before installing.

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

Quit the game and its launcher. Restore the previous Steam launch options or use your original direct launch command. A cached shader can survive the switch. If you backed up the game's shader cache, restore that copy with the game closed. Once all launch options stop using the private loader, run the following command from the source directory.

```sh
/usr/bin/python3 -B install.py --uninstall --out "$OUT"
```

The uninstaller checks the directory and moves it to the macOS Trash. It stops if it finds extra or modified files. To undo the removal, restore the folder to the same location and recheck the runtime.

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

Inspect the latest file in `~/Library/Logs/D3DMetal-StageIn/`. A successful substitution looks like this.

```text
[stagein] requested NFS11Remastered.exe
[stagein] beta 4 adapter active
[stagein] supplied full (4076 bytes)
```

`requested` records the target, `active` confirms the selected process and `supplied` confirms a replacement. A warm cache can skip compilation. The private file contains only the target basename and adapter events. Pass `--no-log` to `steam-option` or `run` to skip file logging.

[CI](https://github.com/barrosgusta/d3dmetal-stagein-fix/actions/workflows/ci.yml) tests the layout filters, launcher, installer and diagnostics, then cross-compiles the D3D11 test. Local checks also verify all 256 index values per layout on the GPU. See [running the drawing tests](docs/architecture.md#running-the-drawing-tests).

## Contributing

[Share a compatibility result or submit a change](CONTRIBUTING.md). The original project code is available under the [MIT license](LICENSE).
