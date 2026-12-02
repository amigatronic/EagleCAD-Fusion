"""Build the PDF manual: docs/EAGLE_BRD_to_SCH_Manual.pdf

Requires: reportlab (see requirements-docs.txt) and the images in docs/images
(run docs/tools/make_figures.py first).
Run from the repository root:
    py docs/tools/build_manual.py
"""

import os
import re
import struct
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import eagle_brd_to_sch as tool  # noqa: E402

IMAGES = os.path.join(ROOT, "docs", "images")
OUTPUT = os.path.join(ROOT, "docs", "EAGLE_BRD_to_SCH_Manual.pdf")
VERSION = tool.__version__

ACCENT = colors.HexColor("#1f5fa8")
LIGHT = colors.HexColor("#eef3fa")
GREY = colors.HexColor("#555555")

base = getSampleStyleSheet()
BODY = ParagraphStyle("Body", parent=base["BodyText"], fontName="Helvetica", fontSize=10,
                      leading=14.5, spaceAfter=6)
H1 = ParagraphStyle("H1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=18,
                    leading=22, textColor=ACCENT, spaceBefore=6, spaceAfter=10)
H2 = ParagraphStyle("H2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=13,
                    leading=17, textColor=colors.HexColor("#222222"), spaceBefore=10, spaceAfter=5)
CAPTION = ParagraphStyle("Caption", parent=BODY, fontSize=8.5, leading=11, textColor=GREY,
                         alignment=TA_CENTER, spaceAfter=10)
CELL = ParagraphStyle("Cell", parent=BODY, fontSize=9, leading=12, spaceAfter=0)
CELL_B = ParagraphStyle("CellB", parent=CELL, fontName="Helvetica-Bold")
CODE = ParagraphStyle("Code", fontName="Courier", fontSize=8.8, leading=11.5,
                      backColor=LIGHT, borderPadding=(5, 6, 5, 6), spaceBefore=4, spaceAfter=10,
                      leftIndent=4, rightIndent=4)
BULLET = ParagraphStyle("Bullet", parent=BODY, leftIndent=14, bulletIndent=3, spaceAfter=3)
NOTE = ParagraphStyle("Note", parent=BODY, fontSize=9, leading=12.5, backColor=colors.HexColor("#fff7e0"),
                      borderPadding=(5, 6, 5, 6), spaceBefore=4, spaceAfter=10, textColor=colors.HexColor("#5a4500"))
TOC_TITLE = ParagraphStyle("TocTitle", parent=H1)
TITLE = ParagraphStyle("Title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=30,
                       leading=36, textColor=ACCENT, alignment=0, spaceAfter=8)
SUBTITLE = ParagraphStyle("Subtitle", parent=BODY, fontSize=14, leading=19, textColor=GREY)


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def p(text, style=BODY):
    return Paragraph(text, style)


def bullets(items):
    return [Paragraph(item, BULLET, bulletText="-") for item in items]


def code(text):
    return Preformatted(text.strip("\n"), CODE)


def png_size(path):
    with open(path, "rb") as handle:
        header = handle.read(24)
    return struct.unpack(">II", header[16:24])


def figure(name, caption, width_cm=16.4):
    path = os.path.join(IMAGES, name)
    w, h = png_size(path)
    width = width_cm * cm
    img = Image(path, width=width, height=width * h / w)
    return KeepTogether([img, Spacer(1, 3), p(caption, CAPTION)])


def table(rows, widths, header=True):
    data = []
    for r, row in enumerate(rows):
        style = CELL_B if (header and r == 0) else CELL
        data.append([Paragraph(str(cell), style) for cell in row])
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1 if header else 0)
    commands = [("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d3e0")),
                ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), LIGHT)]
    t.setStyle(TableStyle(commands))
    return [t, Spacer(1, 10)]


class ManualDoc(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and flowable.style.name in ("H1", "H2"):
            level = 0 if flowable.style.name == "H1" else 1
            text = re.sub(r"<[^>]+>", "", flowable.getPlainText())
            key = "h%d" % id(flowable)
            self.canv.bookmarkPage(key)
            self.notify("TOCEntry", (level, text, self.page, key))


def decorate(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GREY)
    canvas.drawString(2.2 * cm, 1.2 * cm, "eagle-brd-to-sch %s - User manual" % VERSION)
    canvas.drawRightString(A4[0] - 2.2 * cm, 1.2 * cm, "Page %d" % doc.page)
    canvas.setStrokeColor(colors.HexColor("#c9d3e0"))
    canvas.line(2.2 * cm, 1.6 * cm, A4[0] - 2.2 * cm, 1.6 * cm)
    canvas.restoreState()


def first_page(canvas, doc):
    pass


def story():
    s = []
    # ---- Title page
    s += [Spacer(1, 5 * cm), p("eagle-brd-to-sch", TITLE),
          p("Rebuild an EAGLE schematic from a board file", SUBTITLE), Spacer(1, 0.8 * cm),
          p("User manual - version %s" % VERSION, SUBTITLE), Spacer(1, 3.5 * cm)]
    s += [figure("workflow.png", "From a board file to a consistent schematic.", 15.5)]
    s += [Spacer(1, 1.5 * cm),
          p("This is an independent community tool. It is not affiliated with, or endorsed by, "
            "Autodesk. EAGLE is a trademark of Autodesk, Inc. Released under the MIT license.",
            CAPTION),
          PageBreak()]

    # ---- Contents
    toc = TableOfContents()
    toc.levelStyles = [
        ParagraphStyle("TOC1", fontName="Helvetica-Bold", fontSize=10.5, leading=16, leftIndent=0),
        ParagraphStyle("TOC2", fontName="Helvetica", fontSize=9.5, leading=14, leftIndent=14)]
    s += [p("Contents", TOC_TITLE), toc, PageBreak()]

    # ---- 1 Introduction
    s += [p("1. Introduction", H1),
          p("EAGLE can create a board from a schematic, but it cannot create a schematic from "
            "a board. If you only have the board file (<b>.brd</b>), <b>eagle-brd-to-sch</b> reads it "
            "and writes a schematic (<b>.sch</b>) that is consistent with it: the same parts, the same "
            "packages, the same net classes, the same netlist and the same 3D models. You can then open "
            "the two files together, keep working in the schematic, and let EAGLE's forward and back "
            "annotation keep them in sync."),
          p("The tool is a single Python file that uses only the standard library. It has a window "
            "interface for everyday use and a command line for batch work. After writing the "
            "schematic it checks it against the board and tells you whether anything differs."),
          p("What the tool cannot do", H2),
          p("A board does not store the original symbols, the gates, the pin and gate swap data or the "
            "drawing of the schematic. The generated schematic therefore uses generic rectangular "
            "symbols with one passive pin per pad, and the nets are drawn as short labelled stubs. It is "
            "electrically identical to the board, but you will normally replace the symbols and "
            "tidy the sheet by hand."),
          Spacer(1, 10)]

    # ---- 2 Requirements
    s += [p("2. Requirements and installation", H1),
          p("The tool runs on <b>Windows 10 or later</b> with <b>Python 3.9 or later</b>. No extra "
            "packages are needed."),
          p("2.1 Install Python", H2)]
    s += bullets([
        "Download Python from <b>python.org/downloads/windows</b>.",
        "In the installer tick <b>Add python.exe to PATH</b>.",
        "Keep <b>tcl/tk and IDLE</b> selected: the window needs it.",
        "Check the installation in PowerShell or Command Prompt:"])
    s += [code("py --version\npy -c \"import tkinter; print('tkinter OK')\"")]
    s += [p("2.2 Get the tool", H2),
          p("Download the repository as a ZIP file from GitHub and extract it, or clone it with git. "
            "The tool itself is the file <b>eagle_brd_to_sch.py</b>."),
          p("2.3 Optional: install as commands", H2),
          code("py -m pip install ."),
          p("This adds <b>eagle-brd-to-sch</b> (command line) and <b>eagle-brd-to-sch-gui</b> "
            "(opens the window without a console). Remove them with "
            "<font face='Courier'>py -m pip uninstall eagle-brd-to-sch</font>."),
          p("The board must be saved by EAGLE 6 or later (XML format). A board in the old binary format "
            "must be opened and saved again in EAGLE first.", NOTE),
          PageBreak()]

    # ---- 3 Quick start
    s += [p("3. Quick start: the window", H1),
          p("Start the window by double-clicking <b>eagle_brd_to_sch.py</b>, or from a terminal:"),
          code("py eagle_brd_to_sch.py"),
          figure("gui_start.png", "Figure 1 - The main window before converting.", 13.5),
          p("Fill in the fields and press <b>Convert</b>:"),
          ]
    s += table([
        ["Control", "Meaning"],
        ["Board (.brd)", "The board to read. <b>Browse...</b> opens the standard file dialog."],
        ["Schematic (.sch)", "The file to write. It is proposed automatically next to the board, with the "
                              "same base name. EAGLE expects both files to share the base name."],
        ["Max pins per gate", "Packages with more pads than this value are split into several gates "
                               "(default 40)."],
        ["Symbol layout", "<b>Follow board positions</b> places each symbol where its component is on the "
                           "board. <b>Simple grid</b> places them left to right in rows."],
        ["Follow board origin coordinates", "Tick it to make the sheet origin (0,0) the board origin. "
                                            "Unticked, (0,0) is the lower-left corner of the symbols."],
        ["Convert", "Writes the schematic and verifies it. If the output file already exists you are "
                    "asked before it is overwritten (the default answer is No)."],
        ["Open folder", "Becomes available after a successful conversion and opens the output folder in "
                        "Explorer."],
        ["Log and status line", "Summary of the conversion and the verification result."],
    ], [4.6, 11.8])
    s += [figure("gui_done.png", "Figure 2 - After a successful conversion of the demo board "
                                  "(examples/demo_555.brd).", 13.5),
          p("The screenshots were captured in a headless session. On Windows the title bar, the "
            "fonts and the colours follow your system theme.", NOTE),
          p("The last log line must read <b>Verification OK</b>. If it lists <b>MISMATCH</b> lines, "
            "see chapter 9.")]
    s += [PageBreak()]

    # ---- 4 Command line
    s += [p("4. Command line", H1),
          p("Run the tool with a board file to skip the window:"),
          code("py eagle_brd_to_sch.py board.brd\n"
               "py eagle_brd_to_sch.py board.brd -o out.sch --layout board --origin board --force")]
    s += table([
        ["Option", "Default", "Meaning"],
        ["brd", "-", "Input board file. With no argument at all the window opens."],
        ["-o, --output", "board name + .sch", "Output schematic."],
        ["--max-pins-per-gate N", "40", "Split symbols with more pads than N into several gates (N >= 2)."],
        ["--layout {board,grid}", "board", "<b>board</b> follows the component positions. <b>grid</b> is a simple "
                                          "left-to-right flow."],
        ["--origin {corner,board}", "corner", "<b>corner</b>: (0,0) at the lower-left corner of the symbols. "
                                              "<b>board</b>: (0,0) is the board origin (board layout only)."],
        ["--force", "off", "Overwrite the output file if it exists."],
        ["--version", "-", "Print the version and exit."],
    ], [4.4, 3.0, 9.0])
    s += [p("Exit codes", H2)]
    s += table([["Code", "Meaning"],
                ["0", "The schematic was written and the verification passed."],
                ["1", "An error occurred (message on standard error), or the verification found mismatches."]],
               [2.5, 13.9])
    s += [PageBreak()]

    # ---- 5 Layout and origin
    s += [p("5. Symbol layout and sheet origin", H1),
          p("5.1 Follow board positions", H2),
          p("In this layout every symbol starts at the position of its component on the board. "
            "Because a symbol with its pins, net labels and texts is much larger than a small "
            "component, the positions are multiplied by a scale factor chosen from the total area "
            "of the symbols (between 1x and 20x). The remaining overlaps are then removed: "
            "symbols are pushed apart along the axis of least overlap, snapped to the 2.54 mm grid, "
            "and any symbol that still collides is moved to the nearest free spot. The result keeps "
            "the neighbours of the board close to each other with a minimum clearance of 2.54 mm between "
            "the occupied areas."),
          figure("layout_comparison.png", "Figure 3 - Component positions on the demo board (left) and the "
                                           "generated schematic (right)."),
          p("The log prints the scale factor and the size of the sheet area, for example "
            "<font face='Courier'>board layout, scale 6.3x, ... sheet area about 256 x 117 mm</font>. "
            "A symbol that needs several gates places them one below the other. Rotation and mirroring of "
            "the components are ignored."),
          p("5.2 Simple grid", H2),
          p("Symbols are placed from left to right and wrapped into rows. Use it when the physical "
            "arrangement does not matter."),
          p("5.3 Sheet origin", H2)]
    s += table([
        ["Mode", "Result"],
        ["Lower-left corner (default)", "The lower-left corner of the area occupied by all symbols (pins, "
                                        "labels and texts included) is placed at (0,0). All coordinates are "
                                        "positive and Y points up, like on the board."],
        ["Follow board origin", "(0,0) of the sheet is (0,0) of the board. Coordinates are the board "
                                "coordinates times the scale factor, so they can be negative when the "
                                "board origin is inside the board. Needs the board layout."],
    ], [4.6, 11.8])
    s += [figure("origin_modes.png", "Figure 4 - The two origin modes. Left: default. Right: the same "
                                      "board with its origin at the centre, using 'Follow board origin'."),
          p("Nets without pins", H2),
          p("Nets that exist only as copper (pours, stitching vias, orphan wires) have no pins. They are "
            "kept so the board stays consistent and are parked in a column to the right of the symbols, "
            "from top to bottom with a 7.62 mm pitch (a new column every 40 nets)."),
          PageBreak()]

    # ---- 6 What is generated
    s += [p("6. What is generated", H1)]
    s += table([
        ["From the board", "In the schematic"],
        ["Libraries and their packages", "Libraries with the same name, with every package copied unchanged. "
                                         "Libraries that appear several times in the board are merged."],
        ["3D packages", "The 3D package library entries are copied and each part carries the same 3D model "
                        "as the board element."],
        ["Pads and SMDs of a package", "A rectangular symbol with one passive pin per pad, named like the pad. "
                                       "Pins are split between the left and right side in natural order "
                                       "(2 before 10). Large packages are split into gates G$1, G$2, ..."],
        ["Package", "A deviceset (same name as the package) with user-defined value and the pin to pad "
                    "connections."],
        ["Element", "A part with the same name, library, package and value (an empty value is omitted, "
                    "as EAGLE does). One instance per gate with the NAME and VALUE texts."],
        ["Net classes", "The same classes with their width, drill and clearances."],
        ["Signals and contact references", "Nets with the same names and the same pins. Each connected pin gets a "
                                           "5.08 mm stub with the net name as label; segments with the same "
                                           "name are one net."],
        ["Layers", "Layers 91-99 are active. Layer 93 (pin numbers) is hidden, as EAGLE does by default."],
    ], [5.2, 11.2])
    s += [p("7. Verification", H1),
          p("After writing the file the tool compares the schematic with the board. It checks that:")]
    s += bullets([
        "every package of every library is identical in both files (ignoring only metadata such as "
        "<font face='Courier'>urn</font> and <font face='Courier'>library_version</font>);",
        "the net classes are identical;",
        "every part has the same library, package, value and 3D model;",
        "every net exists in both files with the same class and exactly the same pins."])
    s += [p("The result is printed at the end of the log: <b>Verification OK</b> or one "
            "<b>MISMATCH</b> line per difference. The check works on the files, not on EAGLE itself: "
            "run the ERC in EAGLE as the final test."),
          PageBreak()]

    # ---- 8 Using in EAGLE
    s += [p("8. Using the schematic in EAGLE", H1)]
    s += [Paragraph(t, BULLET, bulletText="%d." % (i + 1)) for i, t in enumerate([
        "Put the generated <b>.sch</b> in the same folder as the <b>.brd</b> and keep the same base name.",
        "Open the schematic and the board in EAGLE.",
        "Run the ERC in the schematic and look at the <b>Consistency errors</b> list. It should be "
        "empty.",
        "The only warnings you should see are <i>No pins on net ...</i> for nets that exist only as "
        "copper. They are harmless.",
        "Replace the generic symbols and tidy the sheet. Add new parts in the schematic: they appear "
        "in the board through forward annotation."])]
    s += [p("The tool was developed and checked against files saved by EAGLE 9.6.2. Other versions "
            "are expected to work but have not been tested.", NOTE),
          p("9. Troubleshooting", H1)]
    s += table([
        ["Message or symptom", "Meaning and action"],
        ["... is not an XML board", "The board is in the old binary format. Open it in EAGLE and save it again."],
        ["... already exists. Use --force ...", "Choose another file name, or allow overwriting (window: answer Yes to "
                                                "the question; command line: --force)."],
        ["The output file cannot be the board file", "Choose an output name that differs from the board."],
        ["library 'x' is defined N times in the board; merged into one",
         "Information only. A schematic can hold a single library per name."],
        ["package a/b is defined differently in duplicated libraries",
         "Two libraries with the same name contain different packages with the same name. The first is kept "
         "and the verification reports a MISMATCH. Check the board."],
        ["MISMATCH: ...", "The written schematic does not match the board. Open an issue and attach the log."],
        ["tkinter is not available", "Reinstall Python and keep <i>tcl/tk and IDLE</i> selected."],
        ["ERC: No pins on net N$...", "Expected for copper-only nets (see chapter 5)."],
        ["The window does not open on double-click",
         "Run <font face='Courier'>py eagle_brd_to_sch.py</font> in a terminal to see any error."],
    ], [6.0, 10.4])
    s += [p("10. Limitations", H1)]
    s += bullets([
        "Symbols are generic. Original symbols, gate and pin swap data and supply symbols cannot be "
        "recovered from a board.",
        "Nets are drawn as labelled stubs, not as wires between parts.",
        "Rotation and mirroring of components on the board are ignored by the layout.",
        "The schematic of a large board can be big: the scale factor is needed to avoid overlaps.",
        "Only XML boards (EAGLE 6 or later) are supported."])
    s += [PageBreak()]

    # ---- 11 Building an exe, 12 development
    s += [p("11. Building a single executable (optional)", H1),
          p("<b>Nuitka</b> can compile the script into one executable. Check its documentation for the "
            "options of your version; a typical command is:"),
          code("py -m pip install nuitka\n"
               "py -m nuitka --onefile --enable-plugin=tk-inter ^\n"
               "    --windows-console-mode=disable eagle_brd_to_sch.py"),
          p("The caret (^) continues the command on the next line in Command Prompt."),
          p("Nuitka needs a C compiler and offers to download one on first use. The executable has not "
            "been tested as part of this release.", NOTE),
          p("12. Demo board, tests and contributing", H1),
          p("The folder <b>examples</b> contains <b>demo_555.brd</b>, a small hand-written board with an "
            "astable 555 timer circuit. It is used by the tests and by the figures of this manual."),
          p("Run the unit tests from the repository root:"),
          code("py -m unittest discover -s tests -v"),
          p("Rebuild the figures and this manual:"),
          code("py -m pip install -r requirements-docs.txt\n"
               "py docs/tools/make_figures.py\n"
               "py docs/tools/build_manual.py"),
          p("Bug reports, test boards and pull requests are welcome; see CONTRIBUTING.md. "
            "When you attach a board, make sure you are allowed to share it."),
          p("License", H2),
          p("MIT License. See the file LICENSE in the repository.")]
    return s


def main():
    doc = ManualDoc(OUTPUT, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                    topMargin=2.0 * cm, bottomMargin=2.2 * cm,
                    title="eagle-brd-to-sch - User manual", author="eagle-brd-to-sch contributors",
                    subject="Rebuild an EAGLE schematic from a board file")
    doc.multiBuild(story(), onFirstPage=first_page, onLaterPages=decorate)
    print("written", OUTPUT)


if __name__ == "__main__":
    main()
