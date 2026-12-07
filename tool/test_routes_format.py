"""tool/routes_format.py: an area without tsunami data gets a version 2
file (no flood array), so the app shows no tsunami information instead of
"outside the inundation area" everywhere. The layout (arrays, and padding
to 4 bytes after each) is what lib/map/route_graph.dart reads."""
import importlib.util
import io
import struct
import unittest
from array import array
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "routes_format", Path(__file__).resolve().parent / "routes_format.py")
rf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rf)


def graph():
    # Three nodes and three edges (odd counts, so lengths, heights and
    # flood each need padding).
    return dict(
        lat=array("i", [35681200, 35682000, 35683000]),
        lon=array("i", [139767100, 139768000, 139769000]),
        offsets=array("I", [0, 1, 2, 3]),
        targets=array("I", [1, 2, 0]),
        lengths=array("H", [1234, 2345, 3456]),
        height=array("h", [32, 41, -32768]),
    )


def expected(version, flood=None):
    """The file built by hand, as route_graph.dart reads it."""
    g = graph()
    out = b"FKRG" + struct.pack("<III", version, 3, 3)
    out += struct.pack("<3i", *g["lat"]) + struct.pack("<3i", *g["lon"])
    out += struct.pack("<4I", *g["offsets"]) + struct.pack("<3I", *g["targets"])
    out += struct.pack("<3H", *g["lengths"]) + b"\0\0"
    out += struct.pack("<3h", *g["height"]) + b"\0\0"
    if flood is not None:
        out += bytes(flood) + b"\0"
    return out


class RoutesFormat(unittest.TestCase):
    def test_no_inundation_data_gives_version_2_without_flood(self):
        f = io.BytesIO()
        g = graph()
        self.assertEqual(rf.write(f, flood=None, **g), 2)
        self.assertEqual(f.getvalue(), expected(2))
        # The caller's arrays are left as they were.
        self.assertEqual(g, graph())

    def test_inundation_data_gives_version_4_with_flood(self):
        f = io.BytesIO()
        flood = array("B", [0, 1, 0x21])
        self.assertEqual(rf.write(f, flood=flood, **graph()), 4)
        self.assertEqual(f.getvalue(), expected(4, [0, 1, 0x21]))


if __name__ == "__main__":
    unittest.main()
