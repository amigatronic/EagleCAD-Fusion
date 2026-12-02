# Installation

These instructions are for Windows 10 or later.

## 1. Install Python

1. Download Python 3.9 or later from <https://www.python.org/downloads/windows/>.
2. Run the installer. Tick **Add python.exe to PATH** on the first page.
3. Keep the default options. *tcl/tk and IDLE* must stay selected: the window needs it.
4. Check the installation in a terminal (PowerShell or Command Prompt):

   ```
   py --version
   py -c "import tkinter; print('tkinter OK')"
   ```

## 2. Get the tool

Either download the repository as a ZIP file from GitHub and extract it, or clone it:

```
git clone https://github.com/amigatronic/eagle-brd-to-sch.git
cd eagle-brd-to-sch
```

The tool is a single file, `eagle_brd_to_sch.py`, without third-party dependencies.

## 3. Run it

Window:

```
py eagle_brd_to_sch.py
```

You can also double-click the file in Explorer. To avoid the console window, rename a
copy of the file to `eagle_brd_to_sch.pyw`.

Command line:

```
py eagle_brd_to_sch.py path\to\board.brd
```

## Optional: install as commands

From the repository folder:

```
py -m pip install .
```

This adds two commands:

- `eagle-brd-to-sch` - command line
- `eagle-brd-to-sch-gui` - opens the window, without a console

To remove them: `py -m pip uninstall eagle-brd-to-sch`.

## Optional: build a single `.exe`

[Nuitka](https://nuitka.net/) can compile the script into one executable. Check its
documentation for the options of your version; a typical command is:

```
py -m pip install nuitka
py -m nuitka --onefile --enable-plugin=tk-inter --windows-console-mode=disable eagle_brd_to_sch.py
```

Nuitka needs a C compiler and offers to download one on first use.

## Run the tests

```
py -m unittest discover -s tests -v
```

## Rebuild the figures and the PDF manual

```
py -m pip install -r requirements-docs.txt
py docs/tools/make_figures.py
py docs/tools/build_manual.py
```
