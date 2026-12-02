#!/usr/bin/env python3
"""eagle_brd_to_sch.py - Rebuild an EAGLE schematic (.sch) from a board (.brd).

Uses only the Python standard library. Works with XML boards (EAGLE 6 or later).

What it generates
  * Libraries with the package definitions copied unchanged from the board.
  * One generic symbol per package (one passive pin per pad/SMD, same name).
  * One deviceset per package, with pin -> pad connects.
  * Parts with the same name, library, package and value as the board elements.
  * Net classes copied from the board.
  * Nets with the same names and pin members, drawn as short labelled stubs.

What it cannot recover from a .brd
  * Original symbols, gates, pin/gate swap data and supply symbols.
  * Schematic layout (symbols are placed on a simple grid).

Usage
  python eagle_brd_to_sch.py                      (no arguments: opens the window)
  python eagle_brd_to_sch.py board.brd            (command line)
  python eagle_brd_to_sch.py board.brd -o out.sch --max-pins-per-gate 40 --force
"""

import argparse
import copy
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict

__version__ = "1.0.0"

GRID = 2.54
PIN_LEN = 5.08          # "middle" pin length in EAGLE
STUB = 5.08             # net stub length drawn from each connected pin
LABEL_MARGIN = 25.4     # horizontal room reserved for net labels
TEXT_SIZE = 1.778
SHEET_WIDTH = 280.0
LAYOUT_LABELS = {"board": "Follow board positions", "grid": "Simple grid"}
DEFAULT_REL_VERSION = "9.6.2"

# Metadata that differs between copies of the same library asset without changing it.
META_ATTRS = ("urn", "library_version", "library_locally_modified")

# Schematic layers 91-99 must be active, otherwise the schematic looks empty.
# Layer 93 (pin numbers) is hidden by default in EAGLE.
SCH_LAYERS = {
    91: ("Nets", "2", "yes"),
    92: ("Busses", "1", "yes"),
    93: ("Pins", "2", "no"),
    94: ("Symbols", "4", "yes"),
    95: ("Names", "7", "yes"),
    96: ("Values", "7", "yes"),
    97: ("Info", "7", "yes"),
    98: ("Guide", "6", "yes"),
    99: ("SpiceOrder", "7", "yes"),
}


# --------------------------------------------------------------------------- helpers

def natural_key(text):
    """Sort key that orders 'P2' before 'P10'."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", text)]


def fmt(value):
    """Format a float for XML output without trailing zeros."""
    text = "%.4f" % value
    text = text.rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def snap(value):
    """Snap a coordinate to the 0.1 inch grid."""
    return round(value / GRID) * GRID


def canon(elem, skip=()):
    """Canonical, whitespace-insensitive representation of an XML element.

    Attributes listed in 'skip' (for example the library source 'urn') are ignored.
    """
    return (
        elem.tag,
        tuple(sorted((k, v) for k, v in elem.attrib.items() if k not in skip)),
        (elem.text or "").strip(),
        tuple(canon(child, skip) for child in elem),
    )


class ConversionError(Exception):
    """Raised for any user-facing error (bad input, existing output, ...)."""


def fail(message):
    raise ConversionError(message)


# --------------------------------------------------------------------------- loading

def load_board(path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        fail("'%s' is not an XML board. EAGLE 6 or later is required: open it "
             "in EAGLE and save it again." % path)
    except OSError as exc:
        fail("cannot read '%s': %s" % (path, exc))
    board = root.find("drawing/board")
    if board is None:
        fail("no <board> element found. Is '%s' really a .brd file?" % path)
    return root, board


def package_pads(package):
    """Return (sorted unique pad/SMD names, list of duplicated names)."""
    seen, names, duplicates = set(), [], []
    for child in package:
        if child.tag in ("pad", "smd"):
            name = child.get("name")
            if name in seen:
                duplicates.append(name)
            else:
                seen.add(name)
                names.append(name)
    return sorted(names, key=natural_key), duplicates


# --------------------------------------------------------------------------- symbols

def build_symbol(symbol_name, pads):
    """Create a generic rectangular symbol with one passive pin per pad."""
    count = len(pads)
    left_count = (count + 1) // 2
    left, right = pads[:left_count], pads[left_count:]
    rows = max(left_count, 1)

    p0 = GRID * (rows // 2)               # y of the first pin row
    top = p0 + GRID
    bottom = p0 - GRID * rows

    name_w = max([len(p) for p in left] or [0]) + max([len(p) for p in right] or [0])
    width = max(10.16, math.ceil((name_w * 1.6 + 5.08) / 5.08) * 5.08)
    half = width / 2.0

    sym = ET.Element("symbol", name=symbol_name)
    corners = [(-half, bottom, half, bottom), (half, bottom, half, top),
               (half, top, -half, top), (-half, top, -half, bottom)]
    for x1, y1, x2, y2 in corners:
        ET.SubElement(sym, "wire", x1=fmt(x1), y1=fmt(y1), x2=fmt(x2), y2=fmt(y2),
                      width="0.254", layer="94")

    pins = {}
    for i, pad in enumerate(left):
        y = p0 - GRID * i
        x = -(half + PIN_LEN)
        ET.SubElement(sym, "pin", name=pad, x=fmt(x), y=fmt(y), length="middle",
                      direction="pas", visible="pin")
        pins[pad] = (x, y, "L")
    for i, pad in enumerate(right):
        y = p0 - GRID * i
        x = half + PIN_LEN
        ET.SubElement(sym, "pin", name=pad, x=fmt(x), y=fmt(y), length="middle",
                      direction="pas", visible="pin", rot="R180")
        pins[pad] = (x, y, "R")

    text = ET.SubElement(sym, "text", x=fmt(-half), y=fmt(top + 1.27),
                         size=fmt(TEXT_SIZE), layer="95")
    text.text = ">NAME"
    text = ET.SubElement(sym, "text", x=fmt(-half), y=fmt(bottom - 3.81),
                         size=fmt(TEXT_SIZE), layer="96")
    text.text = ">VALUE"

    info = {"half": half, "top": top, "bottom": bottom, "pins": pins,
            "name_pos": (-half, top + 1.27), "value_pos": (-half, bottom - 3.81)}
    return sym, info


def element_prefix(name):
    match = re.match(r"[A-Za-z]+", name)
    return match.group(0) if match else "U"


def build_libraries(board, max_pins, warnings):
    """Build the <libraries> element and a lookup of gates per (library, package)."""
    prefixes = defaultdict(lambda: defaultdict(int))
    for el in board.findall("elements/element"):
        prefixes[(el.get("library"), el.get("package"))][element_prefix(el.get("name"))] += 1

    urns3d = defaultdict(lambda: defaultdict(int))
    for el in board.findall("elements/element"):
        if el.get("package3d_urn"):
            urns3d[(el.get("library"), el.get("package"))][el.get("package3d_urn")] += 1

    libraries = ET.Element("libraries")
    gate_info = {}          # (library, package) -> list of (gate_name, symbol_info, pads)

    # A board can hold several libraries with the same name (different sources/urn),
    # but a schematic cannot: merge them into a single library per name.
    groups = {}
    for lib in board.findall("libraries/library"):
        groups.setdefault(lib.get("name"), []).append(lib)

    for lib_name, group in groups.items():
        if len(group) > 1:
            warnings.append("library '%s' is defined %d times in the board; merged into one"
                            % (lib_name, len(group)))
        packages = ET.Element("packages")
        merged = {}
        for lib in group:
            source = lib.find("packages")
            for package in (source if source is not None else []):
                key = package.get("name")
                if key not in merged:
                    merged[key] = canon(package, META_ATTRS)
                    packages.append(copy.deepcopy(package))
                elif merged[key] != canon(package, META_ATTRS):
                    warnings.append("package %s/%s is defined differently in duplicated "
                                    "libraries; the first definition is kept"
                                    % (lib_name, key))
        new_lib = ET.SubElement(libraries, "library", name=lib_name)
        if len(packages) == 0:
            continue
        new_lib.append(packages)
        packages3d = ET.SubElement(new_lib, "packages3d")
        seen3d = set()
        for lib in group:
            source3d = lib.find("packages3d")
            for package3d in (source3d if source3d is not None else []):
                key3d = package3d.get("urn") or package3d.get("name")
                if key3d not in seen3d:
                    seen3d.add(key3d)
                    packages3d.append(copy.deepcopy(package3d))
        if len(packages3d) == 0:
            new_lib.remove(packages3d)
        symbols = ET.SubElement(new_lib, "symbols")
        devicesets = ET.SubElement(new_lib, "devicesets")
        used_symbol_names = set()

        for package in packages:
            pkg_name = package.get("name")
            pads, duplicates = package_pads(package)
            if duplicates:
                warnings.append("package %s/%s has duplicated pad names: %s"
                                % (lib_name, pkg_name, ", ".join(sorted(set(duplicates)))))
            chunks = [pads[i:i + max_pins] for i in range(0, len(pads), max_pins)] or [[]]

            votes = prefixes.get((lib_name, pkg_name))
            prefix = max(votes, key=votes.get) if votes else "U"

            deviceset = ET.SubElement(devicesets, "deviceset", name=pkg_name,
                                      prefix=prefix, uservalue="yes")
            gates_el = ET.SubElement(deviceset, "gates")
            device = ET.SubElement(ET.SubElement(deviceset, "devices"), "device",
                                   name="", package=pkg_name)
            connects = ET.Element("connects")

            gates = []
            for k, chunk in enumerate(chunks):
                gate_name = "G$%d" % (k + 1)
                sym_name = pkg_name if len(chunks) == 1 else "%s_%d" % (pkg_name, k + 1)
                while sym_name in used_symbol_names:
                    sym_name += "_"
                used_symbol_names.add(sym_name)
                sym, info = build_symbol(sym_name, chunk)
                symbols.append(sym)
                ET.SubElement(gates_el, "gate", name=gate_name, symbol=sym_name,
                              x=fmt(k * 40.64), y="0")
                for pad in sorted(chunk):
                    ET.SubElement(connects, "connect", gate=gate_name, pin=pad, pad=pad)
                gates.append((gate_name, info, chunk))

            if len(connects):
                device.append(connects)
            votes3d = urns3d.get((lib_name, pkg_name))
            if votes3d:
                if len(votes3d) > 1:
                    warnings.append("package %s/%s uses %d different 3D packages in the board; "
                                    "the most common one is used"
                                    % (lib_name, pkg_name, len(votes3d)))
                ET.SubElement(ET.SubElement(device, "package3dinstances"),
                                       "package3dinstance",
                                       package3d_urn=max(votes3d, key=votes3d.get))
            tech = ET.SubElement(device, "technologies")
            ET.SubElement(tech, "technology", name="")
            gate_info[(lib_name, pkg_name)] = gates

    return libraries, gate_info


# --------------------------------------------------------------------------- layers

def build_layers(root):
    layers = ET.Element("layers")
    source = root.find("drawing/layers")
    present = set()
    if source is not None:
        for layer in source:
            new = copy.deepcopy(layer)
            number = int(new.get("number"))
            present.add(number)
            if number in SCH_LAYERS:
                new.set("name", SCH_LAYERS[number][0])
                new.set("color", SCH_LAYERS[number][1])
                new.set("fill", "1")
                new.set("visible", SCH_LAYERS[number][2])
                new.set("active", "yes")
            elif number < 91:
                new.set("visible", "no")
                new.set("active", "no")
            layers.append(new)
    for number, (name, color, visible) in SCH_LAYERS.items():
        if number not in present:
            ET.SubElement(layers, "layer", number=str(number), name=name, color=color,
                          fill="1", visible=visible, active="yes")
    return layers


# --------------------------------------------------------------------------- schematic

# --------------------------------------------------------------------------- layout

LABEL_CHAR = 1.45       # approximate width of one label character (size 1.778)


def item_rect(item, pad_net):
    """Bounding box (x0, x1, y0, y1), relative to the symbol origin, including
    pins, net stubs, net labels and the NAME/VALUE texts."""
    info, el = item["info"], item["el"]
    left_len = right_len = 0.0
    for pad, (_px, _py, side) in info["pins"].items():
        net = pad_net.get((el.get("name"), pad))
        if net:
            width = len(net) * LABEL_CHAR + 2.54
            if side == "L":
                left_len = max(left_len, width)
            else:
                right_len = max(right_len, width)
    base = info["half"] + PIN_LEN + STUB
    x0, x1 = -(base + left_len), base + right_len
    text_len = max(len(el.get("name") or ""), len(el.get("value") or "")) * LABEL_CHAR
    x1 = max(x1, -info["half"] + text_len)
    return (x0, x1, info["bottom"] - 7.62, info["top"] + 5.08)


def layout_grid(items):
    """Flow layout: symbols left to right, wrapping at SHEET_WIDTH."""
    placement = []
    x_cur, y_cur, row_h = 0.0, 0.0, 0.0
    for item in items:
        info = item["info"]
        foot_w = 2 * (info["half"] + PIN_LEN + STUB + LABEL_MARGIN)
        foot_h = (info["top"] - info["bottom"]) + 15.24
        if x_cur > 0 and x_cur + foot_w > SHEET_WIDTH:
            x_cur, y_cur, row_h = 0.0, y_cur - row_h, 0.0
        placement.append((snap(x_cur + foot_w / 2.0), snap(y_cur - 5.08 - info["top"])))
        x_cur += foot_w
        row_h = max(row_h, foot_h)
    max_right = max([pos[0] + it["info"]["half"] + PIN_LEN + STUB + LABEL_MARGIN
                     for pos, it in zip(placement, items)] or [0.0])
    return placement, max_right, "grid layout"


def _abs_rect(pos, rect):
    return (pos[0] + rect[0], pos[0] + rect[1], pos[1] + rect[2], pos[1] + rect[3])


def _relax(pos, rects, gap, passes=400):
    """Push overlapping symbols apart along the axis of least penetration."""
    n = len(pos)
    for _ in range(passes):
        moved = False
        order = sorted(range(n), key=lambda i: pos[i][0] + rects[i][0])
        for a in range(n):
            i = order[a]
            for b in range(a + 1, n):
                j = order[b]
                ri, rj = _abs_rect(pos[i], rects[i]), _abs_rect(pos[j], rects[j])
                if rj[0] >= ri[1] + gap:
                    break
                pen_x = min(ri[1], rj[1]) - max(ri[0], rj[0]) + gap
                pen_y = min(ri[3], rj[3]) - max(ri[2], rj[2]) + gap
                if pen_x <= 0 or pen_y <= 0:
                    continue
                if pen_x <= pen_y:
                    sign = 1.0 if (ri[0] + ri[1]) <= (rj[0] + rj[1]) else -1.0
                    pos[i][0] -= sign * pen_x / 2.0
                    pos[j][0] += sign * pen_x / 2.0
                else:
                    sign = 1.0 if (ri[2] + ri[3]) <= (rj[2] + rj[3]) else -1.0
                    pos[i][1] -= sign * pen_y / 2.0
                    pos[j][1] += sign * pen_y / 2.0
                moved = True
        if not moved:
            break


def _legalize(pos, rects, gap):
    """Guarantee that no two symbols overlap: move leftovers to the nearest free spot."""
    def overlaps(a, b):
        return a[0] < b[1] + gap and b[0] < a[1] + gap and a[2] < b[3] + gap and b[2] < a[3] + gap

    placed = []
    order = sorted(range(len(pos)), key=lambda i: (-pos[i][1], pos[i][0]))
    step = 2 * GRID
    for i in order:
        cand = (pos[i][0], pos[i][1])
        if any(overlaps(_abs_rect(cand, rects[i]), r) for r in placed):
            found = False
            for radius in range(1, 600):
                ring = [(dx, dy) for dx in range(-radius, radius + 1) for dy in (-radius, radius)]
                ring += [(dx, dy) for dy in range(-radius + 1, radius) for dx in (-radius, radius)]
                ring.sort(key=lambda d: (abs(d[0]) + abs(d[1]), d))
                for dx, dy in ring:
                    c = (pos[i][0] + dx * step, pos[i][1] + dy * step)
                    if not any(overlaps(_abs_rect(c, rects[i]), r) for r in placed):
                        cand, found = c, True
                        break
                if found:
                    break
        pos[i] = [cand[0], cand[1]]
        placed.append(_abs_rect(cand, rects[i]))


def layout_board(items, pad_net):
    """Keep the relative arrangement of the components on the board, scaled up so the
    symbols fit, then remove every overlap."""
    if not items:
        return [], 0.0, "board layout"
    for item in items:
        item["rect"] = item_rect(item, pad_net)
    rects = [item["rect"] for item in items]
    xs = [float(item["el"].get("x") or 0) for item in items]
    ys = [float(item["el"].get("y") or 0) for item in items]
    area = sum((r[1] - r[0]) * (r[3] - r[2]) for r in rects)
    board_w = max(max(xs) - min(xs), 10.0)
    board_h = max(max(ys) - min(ys), 10.0)
    scale = min(20.0, max(1.0, math.sqrt(area / (0.35 * board_w * board_h))))

    pos = []
    for item, x, y, rect in zip(items, xs, ys, rects):
        pos.append([x * scale, y * scale - item["k"] * (rect[3] - rect[2] + 5.08)])
    _relax(pos, rects, 5.08)
    pos = [[snap(p[0]), snap(p[1])] for p in pos]
    _legalize(pos, rects, GRID)

    return [(p[0], p[1]) for p in pos], 0.0, "board layout, scale %.1fx" % scale


def anchor_origin(items, placement, origin="corner"):
    """Set the sheet origin.

    origin="corner": translate the layout so that the lower-left corner of all symbols
    (pins, labels and texts included) sits at (0, 0), with Y pointing up like the board.
    origin="board" : keep the board origin at (0, 0); coordinates are the board
    coordinates times the layout scale, so they can be negative.
    Returns (placement, right edge, top edge)."""
    if not items:
        return [], 0.0, 0.0
    for item in items:
        if "rect" not in item:
            item["rect"] = item_rect(item, item["pad_net"])
    dx = dy = 0.0
    if origin == "corner":
        min_x = min(p[0] + it["rect"][0] for p, it in zip(placement, items))
        min_y = min(p[1] + it["rect"][2] for p, it in zip(placement, items))
        dx = math.ceil(round(-min_x / GRID, 6)) * GRID
        dy = math.ceil(round(-min_y / GRID, 6)) * GRID
    moved = [(p[0] + dx, p[1] + dy) for p in placement]
    right = max(p[0] + it["rect"][1] for p, it in zip(moved, items))
    top = max(p[1] + it["rect"][3] for p, it in zip(moved, items))
    return moved, right, top


def build_schematic(root, board, max_pins, layout="board", origin="corner"):
    warnings = []
    notes = []
    libraries, gate_info = build_libraries(board, max_pins, warnings)

    eagle = ET.Element("eagle", version=root.get("version", DEFAULT_REL_VERSION))
    drawing = ET.SubElement(eagle, "drawing")
    settings = ET.SubElement(drawing, "settings")
    ET.SubElement(settings, "setting", alwaysvectorfont="no")
    ET.SubElement(settings, "setting", verticaltext="up")
    ET.SubElement(drawing, "grid", distance="0.1", unitdist="inch", unit="inch",
                  style="lines", multiple="1", display="no", altdistance="0.01",
                  altunitdist="inch", altunit="inch")
    drawing.append(build_layers(root))

    schematic = ET.SubElement(drawing, "schematic", xreflabel="%F%N/%S.%C%R",
                              xrefpart="/%S.%C%R")
    schematic.append(libraries)
    ET.SubElement(schematic, "attributes")
    ET.SubElement(schematic, "variantdefs")

    classes = ET.SubElement(schematic, "classes")
    board_classes = board.find("classes")
    if board_classes is not None:
        for cls in board_classes:
            classes.append(copy.deepcopy(cls))
    else:
        ET.SubElement(classes, "class", number="0", name="default", width="0", drill="0")

    # Parts.
    parts_el = ET.SubElement(schematic, "parts")
    elements = sorted(board.findall("elements/element"), key=lambda e: natural_key(e.get("name")))
    for el in elements:
        part = ET.SubElement(parts_el, "part", name=el.get("name"), library=el.get("library"),
                             deviceset=el.get("package"), device="")
        if el.get("package3d_urn"):
            part.set("package3d_urn", el.get("package3d_urn"))
        if el.get("value"):
            part.set("value", el.get("value"))

    # Instances: one per gate, placed by the chosen layout.
    sheet = ET.SubElement(ET.SubElement(schematic, "sheets"), "sheet")
    ET.SubElement(sheet, "plain")
    instances = ET.SubElement(sheet, "instances")

    pad_net = {}
    for signal in board.findall("signals/signal"):
        for ref in signal.findall("contactref"):
            pad_net[(ref.get("element"), ref.get("pad"))] = signal.get("name")

    items = []
    for el in elements:
        key = (el.get("library"), el.get("package"))
        gates = gate_info.get(key)
        if gates is None:
            warnings.append("element %s uses missing package %s/%s; skipped"
                            % (el.get("name"), key[0], key[1]))
            continue
        for k, (gate_name, info, chunk) in enumerate(gates):
            items.append({"el": el, "gate": gate_name, "info": info, "k": k})

    for item in items:
        item["pad_net"] = pad_net
    if layout == "board":
        placement, _unused, note = layout_board(items, pad_net)
    else:
        placement, _unused, note = layout_grid(items)
    if origin == "board" and layout != "board":
        notes.append("Origin    : the board origin option needs the board layout; "
                     "using the lower-left corner")
        origin = "corner"
    placement, max_right, top_edge = anchor_origin(items, placement, origin)
    if origin == "board":
        notes.append("Layout    : %s, origin (0, 0) = board origin" % note)
    else:
        notes.append("Layout    : %s, origin (0, 0) at the lower-left corner, sheet area "
                     "about %.0f x %.0f mm" % (note, max_right, top_edge))

    pin_map = {}            # element name -> {pad: (gate, abs_x, abs_y, side)}
    for item, (ox, oy) in zip(items, placement):
        el, info, gate_name = item["el"], item["info"], item["gate"]
        pin_map.setdefault(el.get("name"), {})
        inst = ET.SubElement(instances, "instance", part=el.get("name"), gate=gate_name,
                             x=fmt(ox), y=fmt(oy), smashed="yes")
        for attr, layer, (tx, ty) in (("NAME", "95", info["name_pos"]),
                                      ("VALUE", "96", info["value_pos"])):
            ET.SubElement(inst, "attribute", name=attr, x=fmt(ox + tx), y=fmt(oy + ty),
                          size=fmt(TEXT_SIZE), layer=layer)
        for pad, (px, py, side) in info["pins"].items():
            pin_map[el.get("name")][pad] = (gate_name, ox + px, oy + py, side)

    ET.SubElement(sheet, "busses")
    nets_el = ET.SubElement(sheet, "nets")

    # Nets.
    # Nets without pins are parked in columns to the right of the symbols.
    park_x = snap(max_right + 15.24)
    parked = 0
    for signal in board.findall("signals/signal"):
        net = ET.SubElement(nets_el, "net", name=signal.get("name"),
                            **{"class": signal.get("class", "0")})
        connected = 0
        for ref in signal.findall("contactref"):
            element, pad = ref.get("element"), ref.get("pad")
            entry = pin_map.get(element, {}).get(pad)
            if entry is None:
                warnings.append("signal %s: contactref %s.%s has no matching pin; skipped"
                                % (signal.get("name"), element, pad))
                continue
            gate_name, px, py, side = entry
            direction = -1 if side == "L" else 1
            ex = px + direction * STUB
            seg = ET.SubElement(net, "segment")
            ET.SubElement(seg, "pinref", part=element, gate=gate_name, pin=pad)
            ET.SubElement(seg, "wire", x1=fmt(px), y1=fmt(py), x2=fmt(ex), y2=fmt(py),
                          width="0.1524", layer="91")
            label = ET.SubElement(seg, "label", x=fmt(ex), y=fmt(py),
                                  size=fmt(TEXT_SIZE), layer="95")
            if side == "L":
                label.set("rot", "R180")
            connected += 1
        if connected == 0:
            # Net without pins (for example a copper pour): keep it so board and
            # schematic stay consistent. ERC will warn "No pins on net".
            px = snap(park_x + (parked // 40) * 50.8)
            py = snap(top_edge - 7.62 - (parked % 40) * 7.62)
            parked += 1
            seg = ET.SubElement(net, "segment")
            ET.SubElement(seg, "wire", x1=fmt(px), y1=fmt(py), x2=fmt(px + STUB), y2=fmt(py),
                          width="0.1524", layer="91")
            ET.SubElement(seg, "label", x=fmt(px), y=fmt(py), size=fmt(TEXT_SIZE), layer="95")

    return eagle, warnings, notes


# --------------------------------------------------------------------------- verification

def verify(board, eagle):
    """Compare the generated schematic against the board. Returns a list of problems."""
    problems = []
    schematic = eagle.find("drawing/schematic")

    # Packages must be identical, otherwise EAGLE reports package mismatches.
    def package_variants(libs):
        found = {}
        for lib in libs:
            source = lib.find("packages")
            for package in (source if source is not None else []):
                found.setdefault((lib.get("name"), package.get("name")), set()).add(
                    canon(package, META_ATTRS))
        return found

    board_pk = package_variants(board.findall("libraries/library"))
    sch_pk = package_variants(schematic.findall("libraries/library"))
    for key in sorted(set(board_pk) | set(sch_pk), key=lambda k: (natural_key(k[0]), natural_key(k[1]))):
        if key not in sch_pk or key not in board_pk or not sch_pk[key] <= board_pk[key]:
            problems.append("package %s/%s differs between board and schematic" % key)
        elif len(board_pk[key]) > 1:
            problems.append("package %s/%s has conflicting definitions in the board" % key)

    # Net classes.
    board_classes = board.find("classes")
    board_cls = [canon(c) for c in board_classes] if board_classes is not None else []
    sch_cls = [canon(c) for c in schematic.find("classes")]
    if board_classes is not None and board_cls != sch_cls:
        problems.append("net classes differ between board and schematic")

    # Parts.
    board_parts = {e.get("name"): (e.get("library"), e.get("package"), e.get("value") or "",
                                   e.get("package3d_urn") or "")
                   for e in board.findall("elements/element")}
    sch_parts = {p.get("name"): (p.get("library"), p.get("deviceset"), p.get("value") or "",
                                 p.get("package3d_urn") or "")
                 for p in schematic.findall("parts/part")}
    if board_parts != sch_parts:
        for name in sorted(set(board_parts) | set(sch_parts), key=natural_key):
            if board_parts.get(name) != sch_parts.get(name):
                problems.append("part %s differs: board=%s schematic=%s"
                                % (name, board_parts.get(name), sch_parts.get(name)))

    # Netlist: resolve schematic pin references to pads through the device connects.
    connect_map = {}
    for lib in schematic.findall("libraries/library"):
        for ds in lib.findall("devicesets/deviceset"):
            for dev in ds.findall("devices/device"):
                connect_map[(lib.get("name"), ds.get("name"), dev.get("name"))] = {
                    (c.get("gate"), c.get("pin")): c.get("pad")
                    for c in dev.findall("connects/connect")}
    part_key = {p.get("name"): (p.get("library"), p.get("deviceset"), p.get("device"))
                for p in schematic.findall("parts/part")}

    sch_nets = {}
    for net in schematic.findall("sheets/sheet/nets/net"):
        members = sch_nets.setdefault((net.get("name"), net.get("class")), set())
        for ref in net.iter("pinref"):
            pad = connect_map.get(part_key.get(ref.get("part")), {}).get(
                (ref.get("gate"), ref.get("pin")))
            members.add((ref.get("part"), pad))

    board_nets = {}
    for signal in board.findall("signals/signal"):
        board_nets[(signal.get("name"), signal.get("class", "0"))] = {
            (c.get("element"), c.get("pad")) for c in signal.findall("contactref")}

    for key in sorted(set(board_nets) | set(sch_nets), key=lambda k: natural_key(k[0])):
        if key not in board_nets:
            problems.append("net %s exists only in the schematic" % key[0])
        elif key not in sch_nets:
            problems.append("signal %s exists only in the board" % key[0])
        elif board_nets[key] != sch_nets[key]:
            diff = sorted(board_nets[key] ^ sch_nets[key], key=lambda t: natural_key(str(t)))
            problems.append("net %s has different pins: %s" % (key[0], diff[:6]))
    return problems


# --------------------------------------------------------------------------- conversion

def write_schematic(eagle, path):
    ET.indent(eagle)
    body = ET.tostring(eagle, encoding="unicode")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write('<?xml version="1.0" encoding="utf-8"?>\n'
                     '<!DOCTYPE eagle SYSTEM "eagle.dtd">\n' + body + "\n")


def convert(brd_path, out_path, max_pins=40, force=False, log=print, layout="board",
            origin="corner"):
    """Convert a board into a schematic. Returns True if the verification passed."""
    if max_pins < 2:
        fail("max pins per gate must be at least 2")
    if not os.path.isfile(brd_path):
        fail("board file not found: %s" % brd_path)
    if os.path.abspath(out_path) == os.path.abspath(brd_path):
        fail("the output file cannot be the board file itself")
    if os.path.exists(out_path) and not force:
        fail("'%s' already exists. Use --force to overwrite it or -o to choose "
             "another name." % out_path)

    root, board = load_board(brd_path)
    eagle, warnings, notes = build_schematic(root, board, max_pins, layout, origin)
    problems = verify(board, eagle)
    try:
        write_schematic(eagle, out_path)
    except OSError as exc:
        fail("cannot write '%s': %s" % (out_path, exc))

    signals = board.findall("signals/signal")
    empty = [s.get("name") for s in signals if not s.findall("contactref")]
    log("Board     : %s" % brd_path)
    log("Schematic : %s" % out_path)
    log("Parts     : %d" % len(board.findall("elements/element")))
    log("Nets      : %d (%d without pins)" % (len(signals), len(empty)))
    for message in notes:
        log(message)
    for name in empty:
        log("  net without pins: %s (ERC will show a warning)" % name)
    for message in warnings:
        log("WARNING: " + message)
    if problems:
        for message in problems:
            log("MISMATCH: " + message)
        log("Verification FAILED.")
        return False
    log("Verification OK: parts, packages, net classes and netlist match the board.")
    return True


# --------------------------------------------------------------------------- window

def run_gui():
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, scrolledtext, ttk
    except ImportError:
        fail("tkinter is not available in this Python installation")

    root = tk.Tk()
    root.title("EAGLE BRD to SCH converter %s" % __version__)
    root.minsize(680, 460)

    brd_var = tk.StringVar()
    out_var = tk.StringVar()
    pins_var = tk.StringVar(value="40")
    layout_var = tk.StringVar(value=LAYOUT_LABELS["board"])
    origin_var = tk.BooleanVar(value=False)
    auto = {"out": ""}      # last automatically proposed output path

    frame = ttk.Frame(root, padding=10)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)
    frame.rowconfigure(6, weight=1)

    def log(line):
        text.configure(state="normal")
        text.insert("end", line + "\n")
        text.see("end")
        text.configure(state="disabled")
        root.update_idletasks()

    def browse_brd():
        path = filedialog.askopenfilename(
            title="Select the EAGLE board",
            filetypes=[("EAGLE board", "*.brd"), ("All files", "*.*")])
        if not path:
            return
        path = os.path.normpath(path)
        brd_var.set(path)
        if not out_var.get() or out_var.get() == auto["out"]:
            auto["out"] = os.path.splitext(path)[0] + ".sch"
            out_var.set(auto["out"])

    def browse_out():
        initial = out_var.get() or auto["out"]
        path = filedialog.asksaveasfilename(
            title="Save the schematic as",
            defaultextension=".sch",
            initialdir=os.path.dirname(initial) or None,
            initialfile=os.path.basename(initial) or None,
            confirmoverwrite=False,
            filetypes=[("EAGLE schematic", "*.sch"), ("All files", "*.*")])
        if path:
            out_var.set(os.path.normpath(path))

    def open_folder():
        folder = os.path.dirname(out_var.get())
        if folder and os.path.isdir(folder) and hasattr(os, "startfile"):
            os.startfile(folder)

    def do_convert():
        brd, out = brd_var.get().strip(), out_var.get().strip()
        if not brd:
            messagebox.showwarning("Missing board", "Select the .brd file first.")
            return
        if not out:
            messagebox.showwarning("Missing output", "Choose where to save the .sch file.")
            return
        try:
            max_pins = int(pins_var.get())
        except ValueError:
            messagebox.showwarning("Invalid value", "Max pins per gate must be a number.")
            return
        force = False
        if os.path.exists(out):
            if not messagebox.askyesno(
                    "File exists",
                    "'%s' already exists.\n\nOverwrite it?" % os.path.basename(out),
                    icon="warning", default="no"):
                return
            force = True
        text.configure(state="normal")
        text.delete("1.0", "end")
        text.configure(state="disabled")
        try:
            layout = [k for k, v in LAYOUT_LABELS.items() if v == layout_var.get()][0]
            ok = convert(brd, out, max_pins, force, log, layout,
                         "board" if origin_var.get() else "corner")
        except ConversionError as exc:
            log("ERROR: %s" % exc)
            messagebox.showerror("Conversion failed", str(exc))
            return
        if ok:
            status.set("Done: verification OK.")
            folder_btn.state(["!disabled"])
        else:
            status.set("Done, but verification found mismatches (see log).")
            messagebox.showwarning("Verification failed",
                                   "The schematic was written but does not match the "
                                   "board. See the log for details.")

    ttk.Label(frame, text="Board (.brd):").grid(row=0, column=0, sticky="w", pady=4)
    ttk.Entry(frame, textvariable=brd_var).grid(row=0, column=1, sticky="ew", padx=6)
    ttk.Button(frame, text="Browse...", command=browse_brd).grid(row=0, column=2)

    ttk.Label(frame, text="Schematic (.sch):").grid(row=1, column=0, sticky="w", pady=4)
    ttk.Entry(frame, textvariable=out_var).grid(row=1, column=1, sticky="ew", padx=6)
    ttk.Button(frame, text="Browse...", command=browse_out).grid(row=1, column=2)

    ttk.Label(frame, text="Max pins per gate:").grid(row=2, column=0, sticky="w", pady=4)
    ttk.Spinbox(frame, from_=2, to=500, textvariable=pins_var, width=6).grid(
        row=2, column=1, sticky="w", padx=6)

    ttk.Label(frame, text="Symbol layout:").grid(row=3, column=0, sticky="w", pady=4)
    ttk.Combobox(frame, textvariable=layout_var, state="readonly", width=34,
                 values=list(LAYOUT_LABELS.values())).grid(row=3, column=1, sticky="w", padx=6)

    ttk.Checkbutton(frame, text="Follow board origin coordinates (0,0)  "
                    "[otherwise: origin at the lower-left corner]",
                    variable=origin_var).grid(row=4, column=0, columnspan=3, sticky="w", pady=2)

    buttons = ttk.Frame(frame)
    buttons.grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)
    ttk.Button(buttons, text="Convert", command=do_convert).pack(side="left")
    folder_btn = ttk.Button(buttons, text="Open folder", command=open_folder)
    folder_btn.pack(side="left", padx=6)
    folder_btn.state(["disabled"])
    ttk.Button(buttons, text="Close", command=root.destroy).pack(side="right")

    text = scrolledtext.ScrolledText(frame, height=12, state="disabled", wrap="word")
    text.grid(row=6, column=0, columnspan=3, sticky="nsew")

    status = tk.StringVar(value="Select a board and press Convert.")
    ttk.Label(frame, textvariable=status).grid(row=7, column=0, columnspan=3,
                                               sticky="w", pady=(6, 0))
    root.mainloop()


# --------------------------------------------------------------------------- main

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if not argv:
            run_gui()
            return 0

        parser = argparse.ArgumentParser(
            description="Rebuild an EAGLE schematic (.sch) from a board (.brd). "
                        "Run without arguments to open the window.")
        parser.add_argument("brd", help="input EAGLE board file (XML)")
        parser.add_argument("-o", "--output",
                            help="output .sch path (default: same name as the board)")
        parser.add_argument("--max-pins-per-gate", type=int, default=40,
                            help="split symbols with more pads into several gates (default: 40)")
        parser.add_argument("--layout", choices=("board", "grid"), default="board",
                            help="symbol placement: follow the component positions on the "
                                 "board (default) or a simple grid")
        parser.add_argument("--origin", choices=("corner", "board"), default="corner",
                            help="sheet origin (0, 0): lower-left corner of the symbols "
                                 "(default) or the board origin (board layout only)")
        parser.add_argument("--force", action="store_true",
                            help="overwrite the output file if it already exists")
        parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
        args = parser.parse_args(argv)

        out_path = args.output or os.path.splitext(args.brd)[0] + ".sch"
        ok = convert(args.brd, out_path, args.max_pins_per_gate, args.force,
                     layout=args.layout, origin=args.origin)
        return 0 if ok else 1
    except ConversionError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
