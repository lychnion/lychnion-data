#!/usr/bin/env python3
"""Checks that a person has reviewed every English safety line.

    python3 -I tool/safety_lines.py [packages/<id>.json ...]
    python3 -I tool/safety_lines.py --built PACKAGE.sqlite packages/<id>.json

Without files it checks every package manifest. The build runs it too
(tool/build_package.py, also with --meta-only), and so does CI. --built
checks a built package against its manifest; tool/records.dart sign runs
it, since a file built earlier may hold an unreviewed line.

The app shows a safety line ("alert") above the AI answer. Its English text
("text_en") is Lychnion's own translation, so a package may ship only when a
person has compared each one with the Japanese line. That person then sets
the mark in the alert, never a tool:

    "text_en_reviewed": {"date": "2026-12-24", "for": "<hash>"}

"for" is the hash of the Japanese and the English text as they were
reviewed (the error message gives it), so an edit to either one needs a new
review. Exit status 1 when a line has no valid mark.
"""
import datetime
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def line_tables(db):
    """The tables with safety lines in a built package: guarded_alerts only
    when the package has guarded lines (tool/build_package.py)."""
    guarded = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'guarded_alerts'").fetchone()
    return ["alerts", "guarded_alerts"] if guarded else ["alerts"]


def built_lines(db, columns):
    """[columns] of every safety line in a built package, guarded or not."""
    return [row for t in line_tables(db) for row in db.execute(f"SELECT {columns} FROM {t}")]


def line_hash(text, text_en):
    return hashlib.sha256(json.dumps([text, text_en], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _real_date(value):
    # The form too: fromisoformat also takes 20261224 and 2026-W52-4.
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


# A misspelled "guarded" would put a harmful line where every app shows it.
KEYS = {"id", "source", "all", "all_en", "text", "text_en", "text_en_reviewed", "text_en_note", "guarded"}

# A misspelled "lines_only" would give the AI passages it must not have.
SOURCE_KEYS = {"id", "title", "publisher", "url", "licence", "licence_url", "attribution", "region", "note",
               "snapshot", "disabled", "lines_only", "own_passages", "end_marker", "drop_lines_containing",
               "skip_headings", "skip_heading_prefixes", "own_skip_headings_only", "min_japanese_ratio"}


def problems(manifest):
    """What is wrong with the safety lines of a manifest: an unknown key, a
    "guarded" that is not true, an id used twice, and one message per
    English line without a valid review mark. Also a source with an unknown
    key or an odd "lines_only"."""
    out, seen = [], set()
    for s in manifest.get("sources", []):
        if unknown := sorted(s.keys() - SOURCE_KEYS):
            out.append(f"source {s.get('id')}: unknown key {', '.join(unknown)}")
        if s.get("lines_only", True) is not True:
            out.append(f'source {s.get("id")}: "lines_only" must be true, or left out')
        elif "lines_only" in s and s.get("own_passages"):
            out.append(f'source {s.get("id")}: "own_passages" and "lines_only" exclude each other')
    for n, a in enumerate(manifest.get("alerts", []), 1):
        if missing := [k for k in ("id", "source", "text") if not isinstance(a.get(k), str)] + \
                [k for k in ("all",) if not isinstance(a.get(k), list)]:
            out.append(f"alert {a.get('id')} (number {n}): no {', '.join(missing)}")
            continue
        if unknown := sorted(a.keys() - KEYS):
            out.append(f"alert {a['id']}: unknown key {', '.join(unknown)}")
        if a.get("guarded", True) is not True:
            out.append(f'alert {a["id"]}: "guarded" must be true, or left out')
        if a["id"] in seen:
            out.append(f"alert {a['id']}: the id is used twice")
        seen.add(a["id"])
        # Absent or null: the app has no English line to show. Anything
        # else, also an empty text, would be stored in the package.
        if a.get("text_en") is None:
            continue
        want = line_hash(a["text"], a["text_en"])
        mark = a.get("text_en_reviewed")
        if mark is None:
            why = "not reviewed"
        elif not isinstance(mark, dict) or not _real_date(mark.get("date")):
            why = 'the review mark needs {"date": "YYYY-MM-DD", "for": "<hash>"}'
        elif mark.get("for") != want:
            why = "changed since its review"
        else:
            continue
        out.append(f"alert {a['id']}: English safety line {why}\n"
                   f"  ja: {a['text']}\n  en: {a['text_en']}\n  hash: {want}")
    return out


def built_problems(db, manifest):
    """What keeps a package built earlier from shipping with this manifest:
    a safety line in it that is not the manifest's (reviewed) one."""
    now = {a["id"]: (a["text"], a.get("text_en")) for a in manifest.get("alerts", [])}
    built = {i: (ja, en) for i, ja, en in built_lines(db, "id, text, text_en")}
    out = [f"alert {i}: the built package has another text than the manifest; build it again"
           for i in sorted(now.keys() | built.keys()) if now.get(i) != built.get(i)]
    ids = [i for (i,) in built_lines(db, "id")]
    out += [f"alert {i}: more than once in the built package; build it again"
            for i in sorted(set(ids)) if ids.count(i) > 1]
    # A guarded line in the table alerts would show in app versions that
    # have no rule for it.
    guarded = {a["id"] for a in manifest.get("alerts", []) if a.get("guarded")}
    plain = {i for (i,) in db.execute("SELECT id FROM alerts")}
    out += [f"alert {i}: guarded in only one of the manifest and the built package; build it again"
            for i in sorted(now.keys() & built.keys()) if (i in guarded) == (i in plain)]
    out += [f"source {s['id']}: only for safety lines, but the built package has passages of it; build it again"
            for s in manifest.get("sources", []) if s.get("lines_only")
            and db.execute("SELECT 1 FROM passages WHERE source_id = ?", (s["id"],)).fetchone()]
    return out


def other_changes(db, manifest):
    """Changes of the safety lines that only a real build puts into the
    package: when a line shows, its source, or an English text added or
    removed."""
    built = {r[0]: r[1:] for r in built_lines(
        db, "id, source_id, match_all, match_all_en, text_en IS NULL")}
    out = []
    for a in manifest.get("alerts", []):
        if a["id"] not in built:
            continue
        source, words, words_en, no_english = built[a["id"]]
        # The words as values: another builder may write the JSON differently.
        have = (source, json.loads(words or "[]"), json.loads(words_en or "[]"), no_english)
        if have != (a["source"], a["all"], a.get("all_en", []), int(a.get("text_en") is None)):
            out.append(f"alert {a['id']}: its source, its words (\"all\", \"all_en\") or whether it has an "
                       "English text changed; build it again")
    return out


def check_built(package, manifest_path):
    """Messages for a built package that must not be signed. A package
    without a manifest here passes only without English safety lines."""
    # mode=ro: a wrong path must fail, not make an empty file.
    db = sqlite3.connect(f"{Path(package).resolve().as_uri()}?mode=ro", uri=True)
    try:
        if Path(manifest_path).exists():
            manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            # The comparisons need lines that are complete.
            return problems(manifest) or built_problems(db, manifest) + other_changes(db, manifest)
        return [f"alert {i}: English safety line without a review: no manifest {manifest_path}"
                for i, en in built_lines(db, "id, text_en") if en is not None]
    except (sqlite3.Error, ValueError) as e:
        return [f"{package}: cannot read its safety lines ({e}); build it again"]
    finally:
        db.close()


def main(paths):
    if paths[:1] == ["--built"]:
        if len(paths) != 3:
            sys.exit(__doc__)
        found = check_built(*paths[1:])
        print("\n".join(found) or "every English safety line reviewed")
        return 1 if found else 0
    failed = checked = 0
    for p in paths or sorted(ROOT.glob("packages/*.json")):
        manifest = json.loads(Path(p).read_text(encoding="utf-8"))
        checked += sum(1 for a in manifest.get("alerts", []) if a.get("text_en") is not None)
        for m in problems(manifest):
            failed += 1
            print(f"{Path(p).name}: {m}")
    print(f"{checked - failed} of {checked} English safety lines reviewed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
