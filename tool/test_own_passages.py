"""tool/build_package.py own_passages: a line of a long list also gets a
passage of its own, word for word, or the build stops (lychnion/lychnion#85)."""
import importlib.util
import json
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("build_package", TOOL / "build_package.py")
bp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bp)

WATER = "飲料水 3日分（1人1日3リットルが目安）"
LIST = ("備蓄", f"01\n{WATER}\n02\n非常食 3日分")
OTHER = ("準備", "リュックサックに詰めておきましょう。")


class OwnPassages(unittest.TestCase):
    def test_line_follows_its_list_which_stays_whole(self):
        got = bp.with_own_passages([OTHER, LIST, OTHER], [{"heading": "備蓄", "line": WATER}], "s")
        self.assertEqual(got, [OTHER, LIST, ("備蓄", WATER), OTHER])

    def test_nothing_wanted_changes_nothing(self):
        self.assertEqual(bp.with_own_passages([OTHER, LIST], [], "s"), [OTHER, LIST])

    def test_stops_when_the_page_changed(self):
        for heading, line in (("備蓄", "飲料水 3日分（1人1日2リットルが目安）"),  # another amount
                              ("備蓄", "飲料水 3日分"),  # only part of the line
                              ("準備", WATER)):  # under another heading
            with self.subTest(heading=heading, line=line), self.assertRaises(SystemExit):
                bp.with_own_passages([OTHER, LIST], [{"heading": heading, "line": line}], "s")

    def test_stops_when_the_line_is_there_twice(self):
        with self.assertRaises(SystemExit):
            bp.with_own_passages([LIST, LIST], [{"heading": "備蓄", "line": WATER}], "s")

    def test_the_disaster_guide_asks_for_the_water_line(self):
        manifest = json.loads((TOOL.parent / "packages" / "jp.bousai.core.json").read_text(encoding="utf-8"))
        lines = [w["line"] for s in manifest["sources"] for w in s.get("own_passages", [])]
        self.assertIn(WATER, lines)


if __name__ == "__main__":
    unittest.main()
