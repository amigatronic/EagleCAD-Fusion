"""Generate the figures used by the README and the PDF manual.

Requires: matplotlib (see requirements-docs.txt).
Run from the repository root:
    py docs/tools/make_figures.py
"""

import os
import sys
import tempfile
import xml.etree.ElementTree as ET

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import eagle_brd_to_sch as m  # noqa: E402

OUT = os.path.join(ROOT, "docs", "images")
DEMO = os.path.join(ROOT, "examples", "demo_555.brd")

BLUE, RED, GREY, GREEN = "#1f5fa8", "#b3261e", "#6b7280", "#1b7f4b"


def convert_to_tree(brd_path, **kwargs):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "out.sch")
        m.convert(brd_path, out, log=lambda _line: None, **kwargs)
        return ET.parse(out).getroot()


def draw_board(ax, brd_path):
    root = ET.parse(brd_path).getroot()
    board = root.find("drawing/board")
    for wire in board.findall("plain/wire"):
        ax.plot([float(wire.get("x1")), float(wire.get("x2"))],
                [float(wire.get("y1")), float(wire.get("y2"))], color=GREY, lw=2)
    packages = {(lib.get("name"), p.get("name")): p
                for lib in board.iter("library") for p in lib.iter("package")}
    for el in board.iter("element"):
        pkg = packages[(el.get("library"), el.get("package"))]
        xs = [float(c.get("x")) for c in pkg if c.tag in ("pad", "smd")]
        ys = [float(c.get("y")) for c in pkg if c.tag in ("pad", "smd")]
        cx, cy = float(el.get("x")), float(el.get("y"))
        w = max(max(xs) - min(xs), 2.5) + 2.4
        h = max(max(ys) - min(ys), 1.0) + 2.4
        ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fill=True,
                               fc="#dbe7f5", ec=BLUE, lw=1.2))
        for x, y in zip(xs, ys):
            ax.plot(cx + x, cy + y, "o", color=BLUE, ms=2.5)
        ax.text(cx, cy + h / 2 + 0.6, el.get("name"), ha="center", va="bottom", fontsize=8)
    ax.set_aspect("equal")
    ax.set_xlabel("x (mm)")
    ax.set_ylabel("y (mm)")
    ax.grid(True, alpha=0.25)


def draw_schematic(ax, root):
    sch = root.find("drawing/schematic")
    symbols = {(lib.get("name"), sym.get("name")): sym
               for lib in sch.iter("library") for sym in lib.iter("symbol")}
    gates = {(lib.get("name"), ds.get("name"), g.get("name")): g.get("symbol")
             for lib in sch.iter("library") for ds in lib.iter("deviceset") for g in ds.iter("gate")}
    parts = {p.get("name"): (p.get("library"), p.get("deviceset"), p.get("value", ""))
             for p in sch.iter("part")}
    pos = {}
    for inst in sch.iter("instance"):
        lib, ds, value = parts[inst.get("part")]
        sym = symbols[(lib, gates[(lib, ds, inst.get("gate"))])]
        ox, oy = float(inst.get("x")), float(inst.get("y"))
        pos[(inst.get("part"), inst.get("gate"))] = (ox, oy)
        xs, ys = [], []
        for w in sym.findall("wire"):
            xs += [float(w.get("x1")), float(w.get("x2"))]
            ys += [float(w.get("y1")), float(w.get("y2"))]
        ax.add_patch(Rectangle((ox + min(xs), oy + min(ys)), max(xs) - min(xs), max(ys) - min(ys),
                               fill=True, fc="#fff4d6", ec="#8a6d00", lw=1.2))
        for pin in sym.findall("pin"):
            px, py = float(pin.get("x")), float(pin.get("y"))
            right = pin.get("rot") == "R180"
            end = px + (-5.08 if right else 5.08)
            ax.plot([ox + px, ox + end], [oy + py, oy + py], color="#8a6d00", lw=1)
            ax.text(ox + end + (1.0 if not right else -1.0), oy + py, pin.get("name"),
                    ha="left" if not right else "right", va="center", fontsize=5.5, color=GREY)
        ax.text(ox + min(xs), oy + max(ys) + 1.2,
                "%s  %s" % (inst.get("part"), value), fontsize=7.5, fontweight="bold")
    # net stubs and labels
    pin_xy = {}
    for inst in sch.iter("instance"):
        lib, ds, _ = parts[inst.get("part")]
        sym = symbols[(lib, gates[(lib, ds, inst.get("gate"))])]
        ox, oy = pos[(inst.get("part"), inst.get("gate"))]
        for pin in sym.findall("pin"):
            pin_xy[(inst.get("part"), inst.get("gate"), pin.get("name"))] = (
                ox + float(pin.get("x")), oy + float(pin.get("y")))
    for net in sch.iter("net"):
        for seg in net.iter("segment"):
            wire = seg.find("wire")
            if wire is None:
                continue
            x1, y1, x2, y2 = (float(wire.get(k)) for k in ("x1", "y1", "x2", "y2"))
            ax.plot([x1, x2], [y1, y2], color=GREEN, lw=1.3)
            left = x2 < x1
            ax.text(x2 + (-0.8 if left else 0.8), y2, net.get("name"), fontsize=6,
                    color=GREEN, ha="right" if left else "left", va="center")
    ax.set_aspect("equal")
    ax.margins(x=0.10, y=0.14)
    ax.set_xlabel("x (mm)")
    ax.set_ylabel("y (mm)")
    ax.grid(True, alpha=0.2)


def fig_layout_comparison():
    root = convert_to_tree(DEMO, layout="board", origin="corner")
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 5.2), gridspec_kw={"width_ratios": [1, 2.1]})
    draw_board(a, DEMO)
    a.set_title("Board: component positions (mm)", fontsize=11)
    a.set_xlim(-3, 43)
    a.set_ylim(-3, 31)
    draw_schematic(b, root)
    b.set_title("Generated schematic, layout 'Follow board positions'", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "layout_comparison.png"), dpi=150)
    plt.close(fig)


def fig_origin_modes():
    corner = convert_to_tree(DEMO, layout="board", origin="corner")
    # Same board with its origin moved to the middle, to show the board origin mode.
    board = ET.parse(DEMO).getroot()
    for el in board.iter("element"):
        el.set("x", str(float(el.get("x")) - 20))
        el.set("y", str(float(el.get("y")) - 14))
    with tempfile.TemporaryDirectory() as tmp:
        shifted = os.path.join(tmp, "shifted.brd")
        ET.ElementTree(board).write(shifted, encoding="utf-8", xml_declaration=True)
        centred = convert_to_tree(shifted, layout="board", origin="board")
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.6))
    for ax, root, title, offset in (
            (axes[0], corner, "Origin at the lower-left corner (default)", (8, 8)),
            (axes[1], centred, "Origin = board origin (board origin at the centre)", (-52, -30))):
        draw_schematic(ax, root)
        ax.axhline(0, color=RED, lw=1.2)
        ax.axvline(0, color=RED, lw=1.2)
        ax.plot(0, 0, "o", color=RED, ms=7)
        ax.annotate("(0, 0)", (0, 0), xytext=offset, textcoords="offset points", color=RED, fontsize=10)
        ax.set_title(title, fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "origin_modes.png"), dpi=150)
    plt.close(fig)


def fig_workflow():
    fig, ax = plt.subplots(figsize=(12, 3.4))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 3.4)
    ax.axis("off")

    def box(x, y, w, h, text, fc, ec):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05,rounding_size=0.12",
                                    fc=fc, ec=ec, lw=1.6))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=10)

    def arrow(x1, y1, x2, y2):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=16,
                                     lw=1.6, color="#333333"))

    box(0.2, 1.2, 2.2, 1.2, "Board file\n(.brd, XML)", "#dbe7f5", BLUE)
    box(3.5, 1.2, 2.9, 1.2, "eagle_brd_to_sch\nwindow or command line", "#fff4d6", "#8a6d00")
    box(7.5, 1.2, 2.0, 1.2, "Schematic\n(.sch)", "#dff3e7", GREEN)
    box(10.3, 1.2, 1.5, 1.2, "EAGLE\nERC", "#f3e3e1", RED)
    arrow(2.4, 1.8, 3.5, 1.8)
    arrow(6.4, 1.8, 7.5, 1.8)
    arrow(9.5, 1.8, 10.3, 1.8)
    ax.text(4.95, 0.6, "built-in check: parts, packages,\nnet classes, 3D models, netlist",
            ha="center", va="center", fontsize=8.5, color=GREY)
    ax.annotate("", xy=(4.95, 1.2), xytext=(4.95, 0.9),
                arrowprops=dict(arrowstyle="-", color=GREY, lw=1, ls="--"))
    ax.text(10.4, 0.6, "open the .sch next to the .brd:\nno consistency errors expected",
            ha="center", va="center", fontsize=8.5, color=GREY)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "workflow.png"), dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    fig_workflow()
    fig_layout_comparison()
    fig_origin_modes()
    print("figures written to", OUT)
