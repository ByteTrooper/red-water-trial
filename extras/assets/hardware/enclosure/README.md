# Speaker enclosure (Pi 5 + I2S amp + 3 W speaker + I2S mic + button + LED)

Modelled headless with Sculta (pure-Rust CLI) from `enclosure.sculta`. Concept/first-pass geometry, not print-tested.

## Source and licence of the tool
- https://github.com/wrong-nebula/sculta, v0.4.6, GPL-3.0-or-later (tool only; our outputs are our own files).
- Active: last commit 2026-12-12, 427 commits, ~18.8k stars, 6 releases (latest v0.4.6, 2026-12-07). Star count not independently checked.
- Built from a shallow clone with `cargo build --release --locked` (default members only: core, lang, cli, mcp). No build.rs, no install scripts, deps are serde/serde_json/thiserror/smallvec from crates.io. Built first try (1m40s). Binary is 3.7 MB, not the advertised 1.7 MB.
- Not followed: the README's "paste into your agent" setup runbook, npm/npx path, prebuilt releases.

## Method
Units mm, Z up. Shell body (94.8 x 66.8 x 48, 2.4 wall) with Pi 5 on four standoffs, shelf on two rails above it carrying the speaker and amp, separate lid with speaker grille (15 holes) and button hole. Cutouts: USB-C (10.6 x 5.2, front wall), mic port (d2), LED window (d5.2), button (d4.8, lid).
Component envelopes are proxies (boxes/cylinder), all in `enclosure.sculta`:
- Pi 5 85 x 56 x 17 (standard board size; USB-C 11.2 mm from corner on the long edge, from memory of the mech drawing, verify against rpi5-mechanical-drawing.pdf)
- Speaker 70 x 30 x 19.7 (bbox of the 3351 STEP read as text)
- Mic 18 x 2 x 13 (bbox of Adafruit 6049 STEP points, approximate)
- Amp 17.8 x 19.05 x 6 (STL bbox 2.57 thick plus 3.4 mm allowance for header/terminal)
- Button 6 x 6 x 5.5, LED d5 x 10 (nominal)

## Checks run (all pass)
- `sculta eval --scene --critique`: all 9 parts WT=ok NM=0, exit 0 (strict).
- `sculta lint --scene`: 0 findings, no INTERSECTING pairs; only intended resting contacts (`lint_report.json`).
- clearance(): speaker-lid 0.9 mm, Pi-shelf 2.6, button-speaker 1.0, mic-speaker 10, mic-Pi 7.7, LED-wall hole 0.1 (tight), amp-wall 0.48.

## What worked / did not
- Importer: `load()` reads STL/OBJ/GLB. STL of the amp loaded fine (`import_check.sculta`, run with `--no-strict`: fits, 0.475 mm to speaker, 1.7 mm to wall). Imported Adafruit models are multi-shell, so strict mode rejects them (overlapping shells warning); keep them out of strict builds.
- STEP is export-only in Sculta: none of the downloaded STEP files (Pi 5, speaker, mic, button, LED) could be imported. Pi 5 zips were not extracted.
- Language quirks hit: comments are `#` not `//`; list comprehensions need `range()` and a single `for`; `bevel` gives 1-segment chamfers.
- Exported STEP is analytic B-Rep (23 CYLINDRICAL_SURFACE, 106 faces); not opened in a CAD tool, so import into FreeCAD/Fusion is unverified.

## Honest limits
- Clearances are between envelopes, not real connector geometry: USB-C/HDMI/Ethernet housings, cooler, header pins, cabling and amp terminal block are not modelled. USB-C slot is sized by nominal values only.
- No fasteners or snap fit: lid sits loose (no lip, since the speaker top is 0.9 mm below it); shelf is a separate insert resting on rails, so the Pi must be fitted before the shelf. Ethernet/USB-A side of the Pi is sealed by the wall (no access).
- No acoustic design (port, sealed volume, mic isolation). LED hole clearance 0.1 mm is too tight for FDM; widen to ~0.3.
- Nothing printed or checked in a slicer.

## Files
enclosure.sculta (source), import_check.sculta, enclosure_assembly.{step,stl,glb} (all 9 parts), body.stl / shelf.stl / lid.stl (printable), enclosure_assembly.png (iso), enclosure_quad.png, enclosure_blueprint.svg, lint_report.json.
