# How the vertex fetch workaround works

D3DMetal generates a small Metal function that reads a vertex buffer and supplies the inputs to the translated vertex shader. This step is called **stage-in**. The adapter replaces that function for a narrow set of inputs. The game's vertex shader and the compiler on disk stay unchanged.

## Reproducing the crash

In Hot Pursuit Remastered, the input layout binds `BLENDINDICES0` as `R8G8B8A8_UINT`, while the translated shader expects a single `float`. Two shader signatures exhibited the mismatch. Each uses the first component of a four-byte element.

Replaying the captured layout and shader reflection on the unmodified beta 4 converter produced `EXC_BAD_ACCESS` in `llvm::TypeFinder::incorporateType` while linking. A separate Direct3D 11 draw using an affected game shader hit `0xc0000005`. Only the native replay established the LLVM stack.

Changing the input format to `R32_UINT` allowed the draw to complete, but that reads four bytes as one integer. We keep it as a negative control. The actual fix preserves the game's input format.

## Hot Pursuit gameplay test

Steam build 10351285 launched through Steam and EA with a copied profile and a fresh per-game D3DMetal cache. The shared adapter activated in the rendering process and supplied the full layout. The test passed the original crash point. Driving, vehicle and road rendering, and DualSense controls worked during a short drive.

At shutdown, Steam reported exit status \`0xC0000005\` for the game. Wine recorded a fault at the same address in an earlier session with the game-specific launcher. The cause remains open. This run verifies the in-game workaround. It leaves a clean exit, extended play and other games unverified.

## Launch behavior

[The launcher](../stagein.py) starts CrossOver with a private Wine loader and an adapter scoped to that launch chain. The adapter can load in several processes. It activates only when the Wine image argument matches the selected executable's basename and the converter UUID matches. Comparison is case-insensitive. A game name in a later argument does not select the process.

For Steam, `steam-option` prints a command that routes `%command%` through CrossOver's `cxnative.exe`. The generic path expects a Windows executable. The Hot Pursuit option locates the newest complete EA client in the bottle and invokes its Steam launch URI for app `1328660`. Steam and EA handle authorization. If an already-running client starts the game outside this launch chain, the adapter may never reach the game process.

## Matching a draw

[The adapter](../src/adapter.cpp) interposes `IRCreateStageInFunction`. The [filter](../src/layout.hpp) first checks the input descriptor, then compares the converter's reflection against two supported vertex signatures. Every accepted element uses semantic index 0, input slot 0 and per-vertex stepping. The position and normal are packed `float3` values at byte offsets 0 and 12.

| Variant | Tangent at byte 24 | Index byte | UV pair | Minimum readable bytes |
| --- | --- | ---: | ---: | ---: |
| Full | Read as `float3` | 36 | 40 | 44 |
| Compact | Absent | 24 | 28 | 32 |
| Padded | Skipped | 36 | 40 | 44 |

The compact and padded variants both feed the shorter signature. A layout with a tangent can also feed that signature if the shader omits the tangent. The padded variant skips those 12 bytes. Unknown layouts and signatures follow the original compiler path, where the original failure can still occur.

## Preserving the index bits

The [Metal function](../src/stage.metal) checks the buffer bounds, reads the first index byte and zero-extends it to a 32-bit integer. It reinterprets those bits in the float field expected by the caller.

```metal
v.blendindices = as_type<float>(uint(base[BLEND_OFFSET]));
```

For an input byte of 42, this produces `0x0000002A`. A numeric conversion to `42.0f` would produce `0x42280000` and change what the caller reads. The function also unpacks the two half-precision texture coordinates immediately after the index element.

## Version checks

The supported installation places the Apple runtime under `Contents/SharedSupport/CrossOver/lib64/apple_gptk`. [The builder](../build.py) verifies hashes, compiles the Metal variants, embeds them in an x86_64 adapter and creates independent copies of the Wine loader and `ntdll.so`. It signs the adapter and the private loader copy locally. The remaining runtime links refer to the supplied CrossOver app.

At launch, the tool verifies the pinned vendor files, local files and links. The adapter also checks the UUID of the loaded x86_64 converter. These checks matter because the input descriptor, serialized reflection and output object use private interfaces. Beta 4 stores a retained `dispatch_data_t` at the beginning of `IRMetalLibBinary`. The adapter checks for an empty output and verifies the assigned payload with the converter's bytecode accessors.

A future build needs its descriptor layout, signature format, memory ownership and Metal linking behavior checked again. Updating the pins alone cannot establish compatibility.

## Diagnostics

From the source directory, run the preflight with your actual app and bottle.

```sh
/usr/bin/python3 -B stagein.py doctor --app "/Applications/CrossOver-GPTK4.app" --bottle Steam --ea-hpr
```

With `--app`, the command checks the host, x86_64 execution, build tools and pinned vendor files. Without it, run the installed copy to check the private files, runtime links and vendor hashes. The command never starts Wine or changes a bottle.

| Symptom | Next step |
| --- | --- |
| A vendor check fails | Use the matching runtime. Read [version checks](#version-checks) before considering a new build. |
| The bottle is missing | Check its exact name and any custom `CX_BOTTLE_PATH`. |
| Graphics is Auto | Confirm D3DMetal is in use. An explicit alternative backend fails this check. |
| Steam launch option fails | Use `--steam` to check the default Z: mapping and `cxnative.exe`. For Hot Pursuit use `--ea-hpr` to check EA's files too. |
| Log ends at `requested` | Check the target basename, allow the client time to start and close any existing EA session before retrying. The selected process might also lack access to the log. |
| Log ends at `active` | The compiler may have reused a cache or seen no matching signature. Record this result separately from a confirmed substitution. |

A failed check returns exit status 1. A warning alone returns 0. A successful preflight cannot verify account access, actual shader use or gameplay.

The launcher creates a private per-launch file (mode 0600) under `~/Library/Logs/D3DMetal-StageIn/`. The selected process appends the adapter events even if the client redirects stderr. Logging stops at about 64 KiB per file. Files stay local until removed. Old diagnostic files can be removed after the corresponding game exits. Add `--no-log` before `--` for direct launches or regenerate the Steam line with `--no-log`. Terminal diagnostics remain available.

## Running the drawing tests

Use a disposable D3DMetal bottle named `StageTest`, a working `d3dcompiler_47` and `x86_64-w64-mingw32-gcc` on your PATH. Set `OUT` to the installation directory.

```sh
/usr/bin/python3 -B tests/draw.py --launcher "$OUT/stagein.py" --bottle StageTest
```

Each case compares the private file against stderr and verifies the resulting pixels. Only the positive cases should report a substitution.

## Why the tests read pixels

An early experiment reused a function compiled with the beta 3 converter. Metal rejected conflicting `irc.version_patch` metadata. D3DMetal marked the pipeline as a no-op, and the draw still returned successfully. A completion check missed the missing geometry.

The project checks three different outcomes.

| Check | What it establishes |
| --- | --- |
| [Layout filters](../tests/layout.cpp) and [launcher tests](../tests/launcher.py) | Supported inputs match, near misses fall through, and the launcher targets the intended image. |
| [Metal readback](../tests/gpu.mm) | All 256 possible first bytes keep their bit patterns and the adjacent attributes reach the caller intact for each variant. |
| [D3D11 draw](../tests/draw.py) | The [synthetic triangle](../tests/triangle.c) covers 2,048 green pixels on a 64 × 64 target and leaves 2,048 red pixels. The three matching cases each log one substitution. The format control and unselected image log zero. |

Each draw case uses a unique executable name to avoid a previous test's cached result. Small per-image caches may remain under names beginning with `StageInTest-`. These checks do not establish gameplay compatibility. See [testing a game](../CONTRIBUTING.md#test-game-compatibility) for the remaining steps.
