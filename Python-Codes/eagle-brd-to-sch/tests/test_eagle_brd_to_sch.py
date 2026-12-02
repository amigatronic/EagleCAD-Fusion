"""Unit tests for eagle_brd_to_sch (standard library only).

Run from the repository root:
    py -m unittest discover -s tests -v
"""

import contextlib
import io
import itertools
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import eagle_brd_to_sch as m  # noqa: E402

DEMO = os.path.join(ROOT, "examples", "demo_555.brd")


def make_board(libraries, elements, signals, classes=None):
    """Build a minimal EAGLE board document as text."""
    if classes is None:
        classes = '<class number="0" name="default" width="0.254" drill="0"/>'
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE eagle SYSTEM "eagle.dtd">\n'
        '<eagle version="9.6.2"><drawing><layers>'
        '<layer number="1" name="Top" color="4" fill="1" visible="yes" active="yes"/>'
        '<layer number="93" name="Pins" color="2" fill="1" visible="yes" active="yes"/>'
        '</layers><board><plain/>'
        "<libraries>%s</libraries><attributes/><variantdefs/>"
        "<classes>%s</classes><elements>%s</elements><signals>%s</signals>"
        "</board></drawing></eagle>" % (libraries, classes, elements, signals)
    )


def smd_package(name, extra_attr=""):
    return ('<package name="%s"%s><smd name="1" x="-1" y="0" dx="1" dy="1" layer="1"/>'
            '<smd name="2" x="1" y="0" dx="1" dy="1" layer="1"/></package>' % (name, extra_attr))


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, text):
        with open(self.path(name), "w", encoding="utf-8") as handle:
            handle.write(text)
        return self.path(name)

    def convert(self, brd, name="out.sch", **kwargs):
        lines = []
        ok = m.convert(brd, self.path(name), log=lines.append, **kwargs)
        return ok, lines, ET.parse(self.path(name)).getroot()


def symbol_boxes(root):
    """Independent bounding boxes (symbol, pins, stubs, labels) per instance."""
    sch = root.find("drawing/schematic")
    symbols = {(lib.get("name"), sym.get("name")): sym
               for lib in sch.iter("library") for sym in lib.iter("symbol")}
    gates = {(lib.get("name"), ds.get("name"), g.get("name")): g.get("symbol")
             for lib in sch.iter("library") for ds in lib.iter("deviceset")
             for g in ds.iter("gate")}
    parts = {p.get("name"): (p.get("library"), p.get("deviceset")) for p in sch.iter("part")}
    net_of = {}
    for net in sch.iter("net"):
        for ref in net.iter("pinref"):
            net_of[(ref.get("part"), ref.get("gate"), ref.get("pin"))] = net.get("name")
    boxes = {}
    for inst in sch.iter("instance"):
        lib, ds = parts[inst.get("part")]
        sym = symbols[(lib, gates[(lib, ds, inst.get("gate"))])]
        ox, oy = float(inst.get("x")), float(inst.get("y"))
        xs, ys = [], []
        for wire in sym.findall("wire"):
            xs += [float(wire.get("x1")), float(wire.get("x2"))]
            ys += [float(wire.get("y1")), float(wire.get("y2"))]
        for pin in sym.findall("pin"):
            px, py = float(pin.get("x")), float(pin.get("y"))
            direction = -1 if pin.get("rot") is None else 1
            net = net_of.get((inst.get("part"), inst.get("gate"), pin.get("name")))
            reach = 5.08 + (len(net) * 1.45 if net else 0.0)
            xs += [px, px + direction * reach]
            ys.append(py)
        boxes[(inst.get("part"), inst.get("gate"))] = (
            ox + min(xs), ox + max(xs), oy + min(ys), oy + max(ys))
    return boxes


def overlapping_pairs(boxes):
    return [(a, b) for (a, ra), (b, rb) in itertools.combinations(boxes.items(), 2)
            if ra[0] < rb[1] and rb[0] < ra[1] and ra[2] < rb[3] and rb[2] < ra[3]]


class DemoBoardTests(TempDirCase):
    def test_conversion_passes_verification(self):
        ok, lines, _ = self.convert(DEMO)
        self.assertTrue(ok)
        self.assertTrue(any(line.startswith("Verification OK") for line in lines))

    def test_parts_and_nets_match_the_board(self):
        _, _, root = self.convert(DEMO)
        sch = root.find("drawing/schematic")
        self.assertEqual(len(sch.findall("parts/part")), 8)
        self.assertEqual(len(sch.findall("sheets/sheet/nets/net")), 7)
        vcc = [n for n in sch.iter("net") if n.get("name") == "VCC"][0]
        self.assertEqual({(r.get("part"), r.get("pin")) for r in vcc.iter("pinref")},
                         {("IC1", "8"), ("IC1", "4"), ("R1", "1"), ("J1", "1")})

    def test_symbol_has_one_pin_per_pad(self):
        _, _, root = self.convert(DEMO)
        symbol = [s for s in root.iter("symbol") if s.get("name") == "DIP8"][0]
        self.assertEqual(sorted(p.get("name") for p in symbol.findall("pin")),
                         [str(i) for i in range(1, 9)])

    def test_packages_are_copied_unchanged(self):
        _, _, root = self.convert(DEMO)
        board = ET.parse(DEMO).getroot()
        wanted = {p.get("name"): ET.tostring(p) for p in board.iter("package")}
        got = {p.get("name"): ET.tostring(p) for lib in root.iter("library")
               for p in lib.iter("package")}
        self.assertEqual(set(wanted), set(got))

    def test_layers_91_to_99_are_active_and_93_is_hidden(self):
        _, _, root = self.convert(DEMO)
        layers = {int(layer.get("number")): layer for layer in root.iter("layer")}
        for number in range(91, 100):
            self.assertEqual(layers[number].get("active"), "yes")
        self.assertEqual(layers[93].get("visible"), "no")
        self.assertEqual(layers[91].get("visible"), "yes")

    def test_instances_are_smashed_with_name_and_value(self):
        _, _, root = self.convert(DEMO)
        for inst in root.iter("instance"):
            self.assertEqual(inst.get("smashed"), "yes")
            self.assertEqual([a.get("name") for a in inst.findall("attribute")],
                             ["NAME", "VALUE"])

    def test_device_values_are_user_defined(self):
        _, _, root = self.convert(DEMO)
        for deviceset in root.iter("deviceset"):
            self.assertEqual(deviceset.get("uservalue"), "yes")

    def test_net_classes_are_copied(self):
        _, _, root = self.convert(DEMO)
        classes = [c.attrib for c in root.find("drawing/schematic/classes")]
        self.assertEqual([c["name"] for c in classes], ["default", "power"])
        self.assertEqual(classes[1]["width"], "0.508")


class LayoutTests(TempDirCase):
    def test_board_layout_has_no_overlaps(self):
        _, _, root = self.convert(DEMO, layout="board")
        self.assertEqual(overlapping_pairs(symbol_boxes(root)), [])

    def test_grid_layout_has_no_overlaps(self):
        _, _, root = self.convert(DEMO, layout="grid")
        self.assertEqual(overlapping_pairs(symbol_boxes(root)), [])

    def test_corner_origin_puts_everything_in_the_first_quadrant(self):
        _, _, root = self.convert(DEMO, origin="corner")
        boxes = symbol_boxes(root).values()
        self.assertGreaterEqual(min(b[0] for b in boxes), -0.001)
        self.assertGreaterEqual(min(b[2] for b in boxes), -0.001)
        self.assertLess(min(b[0] for b in boxes), 30.0)
        self.assertLess(min(b[2] for b in boxes), 30.0)

    def test_board_origin_keeps_the_quadrants_of_the_board(self):
        with open(DEMO, encoding="utf-8") as handle:
            text = handle.read()
        board = ET.fromstring(text.replace("<!DOCTYPE eagle SYSTEM \"eagle.dtd\">", ""))
        for el in board.iter("element"):          # shift the board so its origin is central
            el.set("x", str(float(el.get("x")) - 20))
            el.set("y", str(float(el.get("y")) - 14))
        brd = self.write("shifted.brd", ET.tostring(board, encoding="unicode"))
        ok, _, root = self.convert(brd, origin="board")
        self.assertTrue(ok)
        placed = {i.get("part"): (float(i.get("x")), float(i.get("y")))
                  for i in root.iter("instance")}
        for el in board.iter("element"):
            bx, by = float(el.get("x")), float(el.get("y"))
            sx, sy = placed[el.get("name")]
            if abs(bx) > 5:
                self.assertEqual(bx > 0, sx > 0, el.get("name"))
            if abs(by) > 5:
                self.assertEqual(by > 0, sy > 0, el.get("name"))
        self.assertTrue(any(x < 0 for x, _ in placed.values()))

    def test_board_origin_is_ignored_for_grid_layout(self):
        ok, lines, _ = self.convert(DEMO, layout="grid", origin="board")
        self.assertTrue(ok)
        self.assertTrue(any("lower-left" in line for line in lines))

    def test_neighbours_on_the_board_stay_in_the_same_order(self):
        _, _, root = self.convert(DEMO, layout="board")
        placed = {i.get("part"): float(i.get("x")) for i in root.iter("instance")}
        self.assertLess(placed["J1"], placed["IC1"])
        self.assertLess(placed["IC1"], placed["D1"])


class LibraryTests(TempDirCase):
    def test_same_name_libraries_are_merged(self):
        libs = ('<library name="rcl" urn="urn:adsk.eagle:library:334"><packages>%s</packages></library>'
                '<library name="rcl"><packages>%s</packages></library>'
                % (smd_package("R0805"), smd_package("C0805")))
        els = ('<element name="R1" library="rcl" package="R0805" value="1k" x="1" y="1"/>'
               '<element name="C1" library="rcl" package="C0805" value="1n" x="5" y="1"/>')
        sigs = ('<signal name="N$1"><contactref element="R1" pad="1"/>'
                '<contactref element="C1" pad="1"/></signal>')
        ok, lines, root = self.convert(self.write("a.brd", make_board(libs, els, sigs)))
        self.assertTrue(ok)
        self.assertEqual([l.get("name") for l in root.iter("library")], ["rcl"])
        self.assertTrue(any("defined 2 times" in line for line in lines))

    def test_metadata_only_differences_are_not_conflicts(self):
        libs = ('<library name="x"><packages>%s</packages></library>'
                '<library name="x" urn="urn:adsk.eagle:library:1"><packages>%s</packages></library>'
                % (smd_package("R0805", ' urn="urn:a/1" library_version="7"'),
                   smd_package("R0805", ' urn="urn:a/1"')))
        els = '<element name="R1" library="x" package="R0805" value="1k" x="1" y="1"/>'
        ok, lines, _ = self.convert(self.write("b.brd", make_board(libs, els, "")))
        self.assertTrue(ok)
        self.assertFalse(any(line.startswith("MISMATCH") for line in lines))

    def test_real_package_conflicts_are_reported(self):
        other = smd_package("R0805").replace('x="-1"', 'x="-2"')
        libs = ('<library name="x"><packages>%s</packages></library>'
                '<library name="x"><packages>%s</packages></library>'
                % (smd_package("R0805"), other))
        els = '<element name="R1" library="x" package="R0805" value="1k" x="1" y="1"/>'
        ok, lines, _ = self.convert(self.write("c.brd", make_board(libs, els, "")))
        self.assertFalse(ok)
        self.assertTrue(any(line.startswith("MISMATCH") for line in lines))

    def test_3d_package_is_assigned_to_the_part(self):
        libs = ('<library name="x"><packages>%s</packages><packages3d>'
                '<package3d name="R0805" urn="urn:adsk.eagle:package:1/1" type="model">'
                '<packageinstances><packageinstance name="R0805"/></packageinstances>'
                "</package3d></packages3d></library>" % smd_package("R0805"))
        els = ('<element name="R1" library="x" package="R0805" value="1k" '
               'package3d_urn="urn:adsk.eagle:package:1/1" x="1" y="1"/>')
        ok, _, root = self.convert(self.write("d.brd", make_board(libs, els, "")))
        self.assertTrue(ok)
        part = root.find("drawing/schematic/parts/part")
        self.assertEqual(part.get("package3d_urn"), "urn:adsk.eagle:package:1/1")
        self.assertIsNotNone(root.find(".//packages3d/package3d"))

    def test_empty_value_is_omitted(self):
        libs = '<library name="x"><packages>%s</packages></library>' % smd_package("R0805")
        els = '<element name="E$1" library="x" package="R0805" value="" x="1" y="1"/>'
        _, _, root = self.convert(self.write("e.brd", make_board(libs, els, "")))
        self.assertIsNone(root.find("drawing/schematic/parts/part").get("value"))

    def test_large_packages_are_split_into_gates(self):
        pads = "".join('<pad name="%d" x="%d" y="0" drill="0.8"/>' % (i, i) for i in range(1, 51))
        libs = '<library name="x"><packages><package name="BIG">%s</package></packages></library>' % pads
        els = '<element name="U1" library="x" package="BIG" value="" x="1" y="1"/>'
        sigs = ('<signal name="A"><contactref element="U1" pad="1"/></signal>'
                '<signal name="B"><contactref element="U1" pad="50"/></signal>')
        ok, _, root = self.convert(self.write("f.brd", make_board(libs, els, sigs)),
                                   max_pins=40)
        self.assertTrue(ok)
        self.assertEqual(len(list(root.iter("gate"))), 2)
        self.assertEqual(len(list(root.iter("instance"))), 2)
        self.assertEqual(overlapping_pairs(symbol_boxes(root)), [])


class NetTests(TempDirCase):
    def test_nets_without_pins_are_kept_and_parked_to_the_right(self):
        libs = '<library name="x"><packages>%s</packages></library>' % smd_package("R0805")
        els = '<element name="R1" library="x" package="R0805" value="1k" x="1" y="1"/>'
        sigs = ('<signal name="N$1"><contactref element="R1" pad="1"/></signal>'
                '<signal name="N$2"><wire x1="0" y1="0" x2="1" y2="1" width="0.2" layer="1"/></signal>')
        ok, lines, root = self.convert(self.write("g.brd", make_board(libs, els, sigs)))
        self.assertTrue(ok)
        net = [n for n in root.iter("net") if n.get("name") == "N$2"][0]
        self.assertEqual(len(list(net.iter("pinref"))), 0)
        parked_x = float(net.find("segment/wire").get("x1"))
        right = max(b[1] for b in symbol_boxes(root).values())
        self.assertGreater(parked_x, right)
        self.assertTrue(any("net without pins: N$2" in line for line in lines))


class SafetyTests(TempDirCase):
    def test_existing_output_is_not_overwritten_without_force(self):
        out = self.path("keep.sch")
        with open(out, "w") as handle:
            handle.write("precious")
        with self.assertRaises(m.ConversionError):
            m.convert(DEMO, out, log=lambda _line: None)
        with open(out) as handle:
            self.assertEqual(handle.read(), "precious")
        self.assertTrue(m.convert(DEMO, out, force=True, log=lambda _line: None))

    def test_output_cannot_be_the_board_itself(self):
        with open(DEMO, encoding="utf-8") as handle:
            brd = self.write("same.brd", handle.read())
        with self.assertRaises(m.ConversionError):
            m.convert(brd, brd, force=True, log=lambda _line: None)

    def test_binary_boards_are_rejected_with_a_clear_message(self):
        brd = self.write("old.brd", "EAGLE binary junk")
        with self.assertRaises(m.ConversionError) as ctx:
            m.convert(brd, self.path("x.sch"), log=lambda _line: None)
        self.assertIn("EAGLE 6 or later", str(ctx.exception))

    def test_missing_board(self):
        with self.assertRaises(m.ConversionError):
            m.convert(self.path("nope.brd"), self.path("x.sch"), log=lambda _line: None)

    def test_invalid_max_pins(self):
        with self.assertRaises(m.ConversionError):
            m.convert(DEMO, self.path("x.sch"), max_pins=1, log=lambda _line: None)


class CommandLineTests(TempDirCase):
    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = m.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_successful_run(self):
        code, out, _ = self.run_main(DEMO, "-o", self.path("cli.sch"))
        self.assertEqual(code, 0)
        self.assertIn("Verification OK", out)
        self.assertTrue(os.path.isfile(self.path("cli.sch")))

    def test_options_are_accepted(self):
        code, _, _ = self.run_main(DEMO, "-o", self.path("o.sch"), "--layout", "grid",
                                   "--origin", "board", "--max-pins-per-gate", "20", "--force")
        self.assertEqual(code, 0)

    def test_errors_return_one(self):
        code, _, err = self.run_main(self.path("missing.brd"))
        self.assertEqual(code, 1)
        self.assertIn("ERROR", err)


if __name__ == "__main__":
    unittest.main()
