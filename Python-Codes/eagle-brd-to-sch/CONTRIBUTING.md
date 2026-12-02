# Contributing

Thanks for your interest in improving `eagle-brd-to-sch`. Bug reports, test boards,
ideas and pull requests are all welcome.

## Reporting a problem

Please open an issue and include:

- the tool version (`py eagle_brd_to_sch.py --version`), your Windows and Python versions;
- the **complete log** shown by the tool;
- the text of any EAGLE ERC *Consistency errors* (a screenshot is fine);
- if possible, a small board that shows the problem.

Boards can contain your intellectual property. Only attach a board if you are allowed to
share it, or reduce it to a minimal example first.

## Development setup

```
git clone https://github.com/amigatronic/eagle-brd-to-sch.git
cd eagle-brd-to-sch
py -m unittest discover -s tests -v
```

No dependencies are needed to run the tool or the tests. `requirements-docs.txt` is only
needed to rebuild the figures and the PDF manual.

## Guidelines

- **Standard library only** in `eagle_brd_to_sch.py`. If a feature really needs a third-party
  package, open an issue first; it must be free and optional.
- **English only** for code, comments, identifiers, log and error messages, and documentation.
- The generated schematic must stay consistent with the board. Every change that alters the
  output needs a test, and the built-in verification (`verify()`) must keep passing.
- Keep the command line and the window in sync: a new option appears in both.
- Keep functions small and documented with short docstrings.

## Tests

Tests live in `tests/` and use `unittest`. Boards used in tests are built in code
(see `make_board()`) or come from `examples/`. Please do not commit real customer boards.

## Pull requests

1. Create a branch from `main`.
2. Add or update tests and documentation (`README.md`, `CHANGELOG.md`, the manual if the
   window or the options change).
3. Make sure `py -m unittest discover -s tests` passes.
4. Open the pull request and fill in the template.

## Releasing (maintainers)

1. Update `__version__` in `eagle_brd_to_sch.py` and the entry in `CHANGELOG.md`.
2. Rebuild the manual: `py docs/tools/build_manual.py`.
3. Tag the commit: `git tag v1.0.0 && git push --tags`.
