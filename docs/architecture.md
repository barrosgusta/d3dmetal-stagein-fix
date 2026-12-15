# How the vertex fetch workaround works

D3DMetal generates a small Metal function that reads a vertex buffer and supplies the inputs to the translated vertex shader. This step is called **stage-in**. The adapter replaces that function for a narrow set of inputs. The game's vertex shader and the compiler on disk stay unchanged.

## Reproducing the crash

In Hot Pursuit Remastered, the input layout binds `BLENDINDICES0` as `R8G8B8A8_UINT`, while the translated shader expects a single `float`. Two shader signatures exhibited the mismatch. Each uses the first component of a four-byte element.

Replaying the captured layout and shader reflection on the unmodified beta 4 converter produced `EXC_BAD_ACCESS` in `llvm::TypeFinder::incorporateType` while linking. A separate Direct3D 11 draw using an affected game shader hit `0xc0000005`. Only the native replay established the LLVM stack.

Changing the input format to `R32_UINT` allowed the draw to complete, but that reads four bytes as one integer. We keep it as a negative control. The actual fix preserves the game's input format.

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

## Why the tests read pixels

An early experiment reused a function compiled with the beta 3 converter. Metal rejected conflicting `irc.version_patch` metadata. D3DMetal marked the pipeline as a no-op, and the draw still returned successfully. A completion check missed the missing geometry.

The project checks three different outcomes.

| Check | What it establishes |
| --- | --- |
| [Layout filters](../tests/layout.cpp) and [launcher tests](../tests/launcher.py) | Supported inputs match, near misses fall through, and the launcher targets the intended image. |
| [Metal readback](../tests/gpu.mm) | All 256 possible first bytes keep their bit patterns and the adjacent attributes reach the caller intact for each variant. |
| [D3D11 draw](../tests/draw.py) | The [synthetic triangle](../tests/triangle.c) covers 2,048 green pixels on a 64 × 64 target and leaves 2,048 red pixels. The three matching cases each log one substitution. The format control and unselected image log zero. |

Each draw case uses a unique executable name to avoid a previous test's cached result. Small per-image caches may remain under names beginning with `StageInTest-`. These checks do not establish gameplay compatibility. See [testing a game](../CONTRIBUTING.md#test-game-compatibility) for the remaining steps.
