"""tool/routes_format.py: an area without tsunami data gets a version 2
file (no flood array), so the app shows no tsunami information instead of
"outside the inundation area" everywhere."""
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
    # Two nodes joined by one edge, stored both ways.
    return dict(
        lat=array("i", [35681200, 35682000]),
        lon=array("i", [139767100, 139768000]),
        offsets=array("I", [0, 1, 2]),
        targets=array("I", [1, 0]),
        lengths=array("H", [1234, 1234]),
        height=array("h", [32, 41]),
    )


def padded(n):
    return n + (-n % 4)


class RoutesFormat(unittest.TestCase):
    def test_no_inundation_data_gives_version_2_without_flood(self):
        f = io.BytesIO()
        version = rf.write(f, flood=None, **graph())
        data = f.getvalue()
        self.assertEqual(version, 2)
        magic, v, nodes, edges = data[:4], *struct.unpack("<III", data[4:16])
        self.assertEqual((magic, v, nodes, edges), (b"FKRG", 2, 2, 2))
        # header, lat, lon, offsets, targets, lengths (padded), height
        # (padded): nothing after the heights.
        size = 16 + 8 + 8 + 12 + 8 + padded(4) + padded(4)
        self.assertEqual(len(data), size)

    def test_inundation_data_gives_version_4_with_flood(self):
        f = io.BytesIO()
        version = rf.write(f, flood=array("B", [0, 17]), **graph())
        data = f.getvalue()
        self.assertEqual(version, 4)
        self.assertEqual(struct.unpack("<I", data[4:8])[0], 4)
        size = 16 + 8 + 8 + 12 + 8 + padded(4) + padded(4) + padded(2)
        self.assertEqual(len(data), size)
        self.assertEqual(data[size - 4:size - 2], bytes([0, 17]))


if __name__ == "__main__":
    unittest.main()
