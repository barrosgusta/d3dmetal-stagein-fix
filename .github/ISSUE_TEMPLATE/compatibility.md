---
name: Game compatibility
about: Report a successful, failed or partial test of one game
title: "[Compatibility] Game name and build"
---

Follow the [compatibility steps](https://github.com/barrosgusta/d3dmetal-stagein-fix/blob/main/CONTRIBUTING.md#test-game-compatibility). Partial results are welcome. Use one report per game and runtime combination.

### Setup

- Game, store and build
- Rendering executable name, without its path
- Mac chip and macOS version
- CrossOver version, bottle type and graphics backend
- D3DMetal version
- Adapter commit or game-specific version
- Launch method (direct, Steam, Steam with EA or other)

### Reproduction

Where did the original launch or scene fail? What steps did you repeat with the adapter? Note any other changes between runs.

### Results

Replace each “Unknown” with Pass, Fail, Skipped or a short observation.

| Check | Result |
| --- | --- |
| Runtime integrity check | Unknown |
| Adapter active | Unknown |
| Substitution (full, compact, padded, none or unknown) | Unknown |
| Shader cache (cold, warm or unknown) | Unknown |
| Menu reached | Unknown |
| Original failure point passed | Unknown |
| Geometry and textures look correct | Unknown |
| Normal exit and relaunch | Unknown |

### Relevant diagnostics

Paste only the relevant `[stagein]` or error lines, if available. Redact usernames, paths, IDs and credentials. Please omit complete logs, saves, shader dumps, game files and vendor binaries.
