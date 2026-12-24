"""tool/build_package.py own_passages: a fact in a long list also gets a
passage of its own, word for word, or the build stops (lychnion/lychnion#85)."""
import contextlib
import importlib.util
import io
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent


def _load(folder):
    spec = importlib.util.spec_from_file_location("build_package", folder / "build_package.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bp = _load(TOOL)

WATER = "飲料水 3日分（1人1日3リットルが目安）"
WEEK = "※大規模災害発生時には、「1週間分」の備蓄が望ましいとされています。"
OTHER_WATER = "※飲料水とは別に、生活用水も必要です。"
LIST = ("備蓄", f"01\n{WATER}\n02\n非常食 3日分\n{WEEK}{OTHER_WATER}")
OTHER = ("準備", "リュックサックに詰めておきましょう。")


def wanted(*text, heading="備蓄"):
    return [{"heading": heading, "text": list(text)}]


class OwnPassages(unittest.TestCase):
    def test_line_and_sentence_follow_their_list_which_stays_whole(self):
        got = bp.with_own_passages([OTHER, LIST, OTHER], wanted(WATER, WEEK), "s")
        self.assertEqual(got, [OTHER, LIST, ("備蓄", f"{WATER}\n{WEEK}"), OTHER])

    def test_nothing_wanted_changes_nothing(self):
        self.assertEqual(bp.with_own_passages([OTHER, LIST], [], "s"), [OTHER, LIST])

    def test_stops_when_the_text_is_not_there_exactly_once(self):
        cases = {
            "another amount": ([LIST], wanted("飲料水 3日分（1人1日2リットルが目安）")),
            "part of a line": ([LIST], wanted("飲料水 3日分")),
            "part of a sentence": ([LIST], wanted("「1週間分」の備蓄が望ましいとされています。")),
            "another heading": ([OTHER, LIST], wanted(WATER, heading="準備")),
            "one part missing": ([LIST], wanted(WATER, "※3週間分")),
            "in two passages": ([LIST, LIST], wanted(WATER)),
            "twice in one passage": ([("備蓄", f"{WATER}\n{WATER}")], wanted(WATER)),
            "asked for twice": ([LIST], wanted(WATER) * 2),
            "parts of two passages": ([("備蓄", f"01\n{WATER}"), ("備蓄", f"02\n{WEEK}")], wanted(WATER, WEEK)),
            "same part twice": ([LIST], wanted(WATER, WATER)),
            "not in the page's order": ([LIST], wanted(WEEK, WATER)),
            "cut inside a quote": ([("備蓄", "「様子を見よう。」は禁物です。逃げてください。")], wanted("「様子を見よう。")),
            "cut after a quote": ([("備蓄", "「大丈夫。」と考えるのは危険です。逃げてください。")],
                                  wanted("」と考えるのは危険です。")),
            "a passage already": ([("備蓄", WATER)], wanted(WATER)),
            "no text": ([LIST], wanted()),
            "empty text": ([LIST], wanted("")),
        }
        for name, (ps, want) in cases.items():
            with self.subTest(name), self.assertRaises(SystemExit):
                bp.with_own_passages(ps, want, "s")

    def test_the_build_puts_it_into_the_package(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(TOOL, root / "tool", ignore=shutil.ignore_patterns("__pycache__"))
            (root / "packages").mkdir()
            (root / "packages" / "s.txt").write_text(f"## {LIST[0]}\n{LIST[1]}\n", encoding="utf-8")
            manifest = {"id": "t", "version": "1", "title": "t", "language": "ja", "sources": [
                {"id": "s", "title": "s", "snapshot": "s.txt", "own_passages": wanted(WATER, WEEK)}]}
            path = root / "packages" / "t.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                _load(root / "tool").main(path)
            db = sqlite3.connect(root / "build" / "packages" / "t.sqlite")
            rows = db.execute("SELECT heading, text FROM passages ORDER BY id").fetchall()
            db.close()
        self.assertEqual(rows, [LIST, ("備蓄", f"{WATER}\n{WEEK}")])

    def test_the_disaster_guide_asks_for_water_with_the_week(self):
        manifest = json.loads((TOOL.parent / "packages" / "jp.bousai.core.json").read_text(encoding="utf-8"))
        self.assertIn([WATER, WEEK], [w["text"] for s in manifest["sources"] for w in s.get("own_passages", [])])


if __name__ == "__main__":
    unittest.main()
