# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-02

### Added
- Rebuild an EAGLE `.sch` from a `.brd`: libraries, generic symbols, devicesets, parts,
  net classes and nets.
- Window interface (tkinter) and command line.
- Package definitions copied unchanged from the board.
- 3D model assignment (`package3d_urn`) and user values on parts.
- Merge of libraries that appear several times in a board; metadata-only differences
  (`urn`, `library_version`) are ignored when comparing packages.
- Large packages split into several gates (`--max-pins-per-gate`).
- Layout that follows the component positions on the board, with overlap removal.
- Choice of sheet origin: lower-left corner of the symbols or the board origin
  (`--origin`).
- Smashed instances with visible NAME and VALUE texts, as EAGLE writes them.
- Built-in verification of packages, net classes, parts, 3D models and netlist.
- Protection against overwriting existing files.
- Unit tests, demo board, PDF manual.
