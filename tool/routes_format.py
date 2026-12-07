"""Writes a walking graph file (<id>.routes.bin); format in build_routes.py.

Kept apart from build_routes.py, which needs osmium, shapely and the rest,
so the tests can check the file layout with the standard library alone.
"""
import struct
import sys


def write(f, lat, lon, offsets, targets, lengths, height, flood):
    """Writes the graph to the binary file [f]. [flood] is None for an area
    without tsunami inundation data: the file is then version 2 (no flood
    array), so the app knows it has none. A version 4 file with every node
    at 0 would tell the app the whole area is outside any inundation area,
    which is not known (central Tokyo: the A40 data covers only the
    islands)."""
    version = 2 if flood is None else 4
    f.write(b"FKRG" + struct.pack("<III", version, len(lat), len(targets)))
    parts = [lat, lon, offsets, targets, lengths, height]
    if flood is not None:
        parts.append(flood)
    for a in parts:
        if sys.byteorder != "little":
            a = a.__copy__()
            a.byteswap()
        f.write(a.tobytes())
        f.write(b"\0" * (-f.tell() % 4))
    return version
