# eagle-brd-to-sch

[![CI](https://github.com/amigatronic/eagle-brd-to-sch/actions/workflows/ci.yml/badge.svg)](https://github.com/amigatronic/eagle-brd-to-sch/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Rebuild an **EAGLE schematic (`.sch`)** from nothing but a **board (`.brd`)**.

EAGLE can generate a board from a schematic, but not the other way round. When only the
`.brd` is left, `eagle-brd-to-sch` reads it and writes a schematic that is consistent with
the board: same parts, same packages, same net classes, same netlist, same 3D models. You can then
open both files together, keep editing in the schematic and let forward/back annotation do its job.

![Workflow](docs/images/workflow.png)

> This is an independent community tool. It is not affiliated with, or endorsed by,
> Autodesk. EAGLE is a trademark of Autodesk, Inc.

## Features

- Window interface (no command line needed) and a full command line for batch use.
- Pure Python, **standard library only**: nothing to install besides Python itself.
- Generates libraries, symbols, devicesets, parts, net classes and nets from the board.
- Package definitions are copied unchanged, so EAGLE reports no package mismatch.
- Keeps the 3D model assigned to every part, user values and net class assignments.
- Merges libraries that appear twice in a board (for example a local and an online copy).
- Splits large packages into several gates (default: more than 40 pads).
- Places the symbols following the **component positions on the board**, scaled up and
  spaced so that symbols, pins, net labels and texts never overlap.
- Your choice for the sheet origin: lower-left corner of the symbols, or the board origin.
- Built-in verification: after writing the schematic the tool compares it with the board
  and tells you if anything differs.
- Never overwrites an existing file unless you say so.

![Board and generated schematic](docs/images/layout_comparison.png)

## Requirements

- Windows 10 or later
- [Python](https://www.python.org/downloads/windows/) 3.9 or later (the standard installer
  includes `tkinter`, which is used by the window)
- A board saved by EAGLE 6 or later (XML format). Boards saved in the old binary format
  must be opened and saved again in EAGLE first.

See [INSTALL.md](INSTALL.md) for step-by-step instructions.

## Quick start

1. Download or clone this repository.
2. Double-click `eagle_brd_to_sch.py`, or run in a terminal:

   ```
   py eagle_brd_to_sch.py
   ```

3. Press **Browse...** next to *Board (.brd)* and choose your board. The output name is
   proposed automatically.
4. Press **Convert**. The log shows a summary and the result of the verification.
5. Open the generated `.sch` in EAGLE, in the same folder as the `.brd` and with the same
   base name, then run the ERC.

![Main window](docs/images/gui_done.png)

A demo board is included: `examples/demo_555.brd`.

## Command line

```
py eagle_brd_to_sch.py board.brd
py eagle_brd_to_sch.py board.brd -o out.sch --layout board --origin board --force
```

| Option | Default | Meaning |
|---|---|---|
| `brd` | - | Input board file. Without any argument the window opens. |
| `-o`, `--output` | board name + `.sch` | Output schematic. |
| `--max-pins-per-gate N` | `40` | Split symbols with more pads into several gates. |
| `--layout {board,grid}` | `board` | `board`: follow the component positions. `grid`: simple left-to-right grid. |
| `--origin {corner,board}` | `corner` | `corner`: (0,0) at the lower-left corner of the symbols. `board`: (0,0) is the board origin (board layout only). |
| `--force` | off | Overwrite the output file if it exists. |
| `--version` | - | Print the version. |

Exit code: `0` success and verification passed, `1` error or verification failed.

## Sheet origin

![Origin modes](docs/images/origin_modes.png)

With `corner` every coordinate is positive and the sheet starts at the lower-left corner
of the symbols. With `board` the schematic uses the board coordinates multiplied by the
layout scale (printed in the log), so a board whose origin is at its centre produces
negative coordinates too.

## What is verified

After writing the file, the tool compares the schematic with the board and reports any
difference in: library packages, net classes, parts (library, package, value, 3D model)
and the netlist (every net with its pins). The log ends with `Verification OK` or lists
each `MISMATCH`.

## Limitations

- Symbols are generic rectangles with one passive pin per pad. The original symbols,
  gate and pin swap information and supply symbols are not stored in a board and cannot
  be recovered. Expect to redraw or replace symbols by hand.
- Nets are drawn as short labelled stubs, not as wires between parts.
- Rotation and mirroring of components on the board are ignored by the layout.
- Nets that exist only as copper (pours, stitching vias, orphan wires) have no pins. They
  are kept so the board stays consistent, and EAGLE shows the harmless warning
  *No pins on net*.
- The tool was developed and checked against files saved by EAGLE 9.6.2. Other versions
  are expected to work but have not been tested.

## Troubleshooting

| Message | Meaning |
|---|---|
| `... is not an XML board` | The board uses the old binary format. Open it in EAGLE and save it again. |
| `... already exists. Use --force ...` | Choose another output name or allow overwriting. |
| `library 'x' is defined N times in the board; merged into one` | Informational. A schematic can hold one library per name. |
| `package a/b is defined differently in duplicated libraries` | Two libraries with the same name contain different packages with the same name. The first one is kept. Check the board. |
| `MISMATCH: ...` | The written schematic does not match the board. Please open an issue and attach the log. |
| ERC: *No pins on net N$...* | Expected for copper-only nets, see Limitations. |

## Manual

A PDF manual with screenshots is available in
[`docs/EAGLE_BRD_to_SCH_Manual.pdf`](docs/EAGLE_BRD_to_SCH_Manual.pdf).

## Development

```
py -m unittest discover -s tests -v
```

The tests use only the standard library. Figures and the manual are generated with
`docs/tools/make_figures.py` and `docs/tools/build_manual.py` (see
`requirements-docs.txt`). See [CONTRIBUTING.md](CONTRIBUTING.md) and
[CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
