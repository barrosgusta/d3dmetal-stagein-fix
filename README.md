# D3DMetal Stage-In Fix

A per-game workaround for a Direct3D 11 vertex-input compilation crash on Apple silicon. It was developed while investigating **Need for Speed Hot Pursuit Remastered** (Steam build 10351285) in CrossOver 26.3 with D3DMetal 4 beta 4.

The adapter supplies a precompiled Metal vertex fetch function for three known layouts. It leaves other layouts with the original compiler. A similar crash in a different game may have a different cause.

**Status** — Experimental. The original game-specific implementation passed a driving test. This reusable implementation passed local draw tests using the game's two affected shader signatures and independent synthetic shaders. Other titles have no gameplay validation yet.

## Requirements

- An Apple silicon Mac with Rosetta, Xcode and the Metal compiler. Run `xcrun -sdk macosx -f metal` to check the compiler.
- Your own CrossOver 26.3 installation with the **specific** D3DMetal 4 beta 4 files in `Contents/SharedSupport/CrossOver/lib64/apple_gptk`. The launcher verifies [file hashes](stagein.py). A stock installation or another build can fail this check.
- An existing private CrossOver bottle configured for D3DMetal. The optional Steam integration uses Windows Steam in that bottle and the usual Z: drive mapping.
- A game where using a local compatibility layer is permitted. Avoid games with anti-cheat or integrity requirements that prohibit custom libraries.

This is a source-only project. Build it locally. The output is tied to the installed paths and contains local runtime files. Keep that directory private.

## Build and check

From the repository root, set `APP` to your modified CrossOver application.

```bash
APP="/Applications/CrossOver-GPTK4.app"
OUT="$HOME/Library/Application Support/CrossOver/Runtimes/D3DMetal-StageIn-b4"
/usr/bin/python3 -B build.py --app "$APP" --out "$OUT" --test
/usr/bin/python3 -B "$OUT/stagein.py" check
```

Choose a **new** output directory. The build refuses to replace an existing installation. It compiles the three Metal functions and x86_64 adapter, copies the local Wine loader and ntdll.so, and locally signs the adapter and the private loader copy. The remaining runtime links point to the specified app. The build leaves the source app, bottles, game files and save paths alone.

A failed version check means the adapter has not been validated for that combination of binaries. Changing the expected hashes alone is unsafe because the implementation depends on private data layouts.

## Enable one game

For a direct launch, replace the example bottle, image name and Windows path.

```bash
/usr/bin/python3 -B "$OUT/stagein.py" run \
  --bottle Games --target Example.exe -- 'C:\Games\Example\Example.exe'
```

The target is the actual rendering executable's basename. It may differ from the launcher. For example, if a launcher starts a child called `Example.exe`, use `--target Example.exe` and supply the launcher's command after `--`. Both processes must use the same Wine launch chain. A separate, already-running launcher may start the game outside it.

### Steam

Save the game's current Launch Options first. The following command prints a per-game launch option without editing Steam.

```bash
/usr/bin/python3 -B "$OUT/stagein.py" steam-option \
  --bottle Steam --target Example.exe
```

Paste the output in that game's **Properties → General → Launch Options**. This generic option expects Steam's command to start with a Windows executable. It forwards arguments through CrossOver's `cxnative.exe`, which may translate Windows paths to Mac paths. Games with a special launcher protocol may need their own handoff.

**Hot Pursuit Remastered on Steam** uses an EA handoff. For this title only, generate the option with the command below. Close the EA client before testing. The command selects the newest complete EA client in the bottle and uses the game's Steam-to-EA launch URI. Steam and EA still handle login and ownership.

```bash
/usr/bin/python3 -B "$OUT/stagein.py" steam-option \
  --bottle Steam --target NFS11Remastered.exe --ea-hpr
```

Choose one launcher per game. If you already have a working game-specific fix, keep it until you are ready to test a replacement.

## Verify and undo

When running from Terminal, look for these messages on standard error.

```text
[stagein] beta 4 adapter active
[stagein] supplied full (4076 bytes)
```

The first line confirms process selection. The second confirms an actual substitution. Its variant and byte count may vary. A warm shader cache can bypass compilation. An active adapter alone does not establish that a game's shader matched.

For rollback, restore the original launch option or launch the game normally. Quit the game and its launcher before making changes. Compiled functions may persist in the per-game shader cache. For a clean comparison, preserve that cache before testing and restore it afterward. Leave unrelated caches and saves in place. Remove the private output directory once no launch option refers to it.

## Why it works

The affected shaders declare a scalar float for `BLENDINDICES0`, while the input layout binds `R8G8B8A8_UINT`. The failure was reproducible in the converter's stage-in generation path. The converter builds a small function to read the vertex buffer for the translated vertex shader.

[The adapter](src/adapter.cpp) interposes `IRCreateStageInFunction` for the selected launch. It checks the Windows executable name and the loaded x86_64 converter UUID. The [layout filter](src/layout.hpp) requires the expected shader reflection, attribute order, semantic index zero, buffer slot zero and per-vertex attributes. Position and normal are packed float3 at byte offsets 0 and 12.

| Variant | Tangent | Index byte | Half2 UV |
| --- | --- | ---: | ---: |
| Full | float3 at 24 | 36 | 40 |
| Compact | Absent | 24 | 28 |
| Padded | Unused | 36 | 40 |

[The Metal helper](src/stage.metal) reads the first unsigned byte, zero-extends it and preserves those bits in a float field with `as_type<float>(uint(base[BLEND_OFFSET]))`. The helper also checks vertex bounds. The converter consumes the compiled function through its beta 4 output object. The original game shaders and Apple compiler on disk are unchanged.

The helper library may be loaded by other processes within the same launch chain. Only the named Windows image activates substitution. Unmatched cases delegate to the original converter and can still encounter its original bug.

## Tests

`build.py --test` checks the layout filter, launcher behavior and GPU readback for all 256 index byte values plus neighboring attributes in each variant.

For an optional Direct3D 11 end-to-end test, use an existing disposable D3DMetal bottle and a MinGW-w64 toolchain with `x86_64-w64-mingw32-gcc` on PATH. The test uses synthetic HLSL, a 64 × 64 target and unique executable names for cold caches. It requires a working d3dcompiler_47 in the bottle.

```bash
/usr/bin/python3 -B tests/draw.py --launcher "$OUT/stagein.py" --bottle StageTest
```

Each case must draw 2,048 green and 2,048 red pixels. The three positive cases must each log one replacement. The R32_UINT control and the unselected image must log zero. This catches a failed pipeline that silently skips a draw even when the API reports success. The test can leave small, per-executable D3DMetal caches under names beginning with `StageInTest-`.

For compatibility reports, include software versions, renderer, the relevant stage-in messages and a minimal reproduction. Please omit account identifiers, complete client logs, vendor binaries, game assets and shader dumps.
