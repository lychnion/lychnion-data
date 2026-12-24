"""items.json: every file names the address it is published at. Without one,
the catalog points it at the newest release, which only has the files that
are new in it (the three guides were missing from 2026.12.0's catalog)."""
import json
import unittest
from pathlib import Path

ITEMS = Path(__file__).resolve().parent.parent / "items.json"


class Items(unittest.TestCase):
    def test_every_file_has_its_own_address(self):
        for i in json.loads(ITEMS.read_text(encoding="utf-8"))["items"]:
            for f in i["files"]:
                self.assertRegex(f.get("url") or "", r"^https://", f"{i['id']}: {f['name']}")


if __name__ == "__main__":
    unittest.main()
