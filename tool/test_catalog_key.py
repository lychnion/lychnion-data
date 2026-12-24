"""`catalog --public-key` with Lychnion's own keys (lychnion/lychnion-data#49):
the everyday key makes the same complete catalog as no key at all, a key no
longer trusted makes none.

The built-in root's private key is offline, so this runs a copy of
tool/records.dart with a test root built in, in its own folder with its own
keys/ and attestations/. Needs Dart and `dart pub get`.
"""
import json
import shutil
import subprocess
import tempfile
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / ".dart_tool" / "package_config.json"


@unittest.skipUnless(shutil.which("dart"), "needs Dart")
class CatalogKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.dir = Path(tmp.name).resolve()
        cls.build(None)
        cls.root, cls.every, cls.next, cls.other = (cls.keygen() for _ in range(4))
        cls.build(cls.root[1])
        (cls.dir / "items.json").write_text('{"items": []}')
        (cls.dir / "records").mkdir()
        (cls.dir / "attestations").mkdir()
        cls.run_tool("grant-request", "--key", "-", "--scope", "data,attestations",
                     "--out", "req.json", key=cls.every)
        cls.run_tool("grant", "--key", "-", "--from", "req.json",
                     "--expect-key", cls.every[1], key=cls.root)
        (cls.dir / "city.json").write_text(json.dumps({
            "publisher": "jp.city.sendai", "key": cls.other[1],
            "title": {"ja": "仙台市", "en": "Sendai City"}, "url": "https://www.city.sendai.jp/"}))
        cls.run_tool("attest", "--key", "-", "--from", "city.json", key=cls.root)
        cls.keys = cls.dir / "keys" / "lychnion.json"
        cls.granted = cls.keys.read_bytes()

    @classmethod
    def build(cls, root):
        """Compiles tool/records.dart, with [root] as the built-in root."""
        config = json.loads(CONFIG.read_text())
        for p in config["packages"]:
            p["rootUri"] = urllib.parse.urljoin(CONFIG.as_uri(), p["rootUri"])
            if p["name"] == "lychnion_format" and root:
                src = Path(urllib.parse.unquote(urllib.parse.urlparse(p["rootUri"]).path))
                copy = cls.dir / "lychnion_format"
                shutil.copytree(src / "lib", copy / "lib")
                f = copy / "lib" / "src" / "publishers.dart"
                text = f.read_text()
                start = text.index("lychnionPublicKey = '") + len("lychnionPublicKey = '")
                f.write_text(text[:start] + root + text[text.index("'", start):])
                p["rootUri"] = copy.as_uri()
        (cls.dir / "packages.json").write_text(json.dumps(config))
        (cls.dir / "tool").mkdir(exist_ok=True)
        for f in (ROOT / "tool").glob("*.dart"):
            shutil.copy(f, cls.dir / "tool")
        subprocess.run(
            ["dart", "compile", "kernel", "--packages", "packages.json",
             "-o", "tool/records.dill", "tool/records.dart"],
            cwd=cls.dir, check=True, capture_output=True)

    @classmethod
    def keygen(cls):
        r = cls.run_tool("keygen")
        return r.stdout.strip(), r.stderr.strip().removeprefix("public key: ")

    @classmethod
    def run_tool(cls, *args, key=None, ok=True):
        r = subprocess.run(["dart", "tool/records.dill", *args], cwd=cls.dir,
                           capture_output=True, text=True, input=key and key[0] + "\n")
        if (r.returncode == 0) != ok:
            raise AssertionError(f"{args}: exit {r.returncode}\n{r.stdout}{r.stderr}")
        return r

    def setUp(self):
        self.keys.write_bytes(self.granted)
        (self.dir / "catalog.json").unlink(missing_ok=True)

    def catalog(self, *args, key, ok=True):
        r = self.run_tool("catalog", "--key", "-", "--items", "items.json",
                          "--records", "records", "--base", "https://example.org/",
                          "--out", "catalog.json", *args, key=key, ok=ok)
        out = self.dir / "catalog.json"
        return r, json.loads(out.read_text()) if out.exists() else None

    def test_every_trusted_key_makes_the_same_catalog(self):
        _, want = self.catalog(key=self.every)
        self.assertEqual(len(want["attestations"]), 1)
        self.assertEqual(len(want["keys"]), 1)
        for public in (self.every, self.root):
            for signer in (self.every, self.root):
                _, got = self.catalog("--public-key", public[1], key=signer)
                self.assertEqual(got["attestations"], want["attestations"])
                self.assertEqual(got["keys"], want["keys"])

    def test_a_revoked_key_makes_none(self):
        self.run_tool("revoke-key", "--key", "-", "--revoked", self.every[1], key=self.root)
        r, got = self.catalog("--public-key", self.every[1], key=self.root, ok=False)
        self.assertIn("no longer trusts", r.stderr)
        self.assertIsNone(got)

    def test_after_a_root_replacement(self):
        self.run_tool("replace-request", "--key", "-", "--out", "rreq.json", key=self.next)
        self.run_tool("replace", "--key", "-", "--from", "rreq.json",
                      "--expect-key", self.next[1], key=self.root)
        # The old root stays trusted by the app's rules: still Lychnion's,
        # and complete.
        _, want = self.catalog(key=self.next)
        self.assertEqual(len(want["keys"]), 2)
        for public in (self.root, self.next):
            _, got = self.catalog("--public-key", public[1], key=self.next)
            self.assertEqual(got["keys"], want["keys"])
            self.assertEqual(got["attestations"], want["attestations"])
        # Its grants lapsed.
        (self.dir / "catalog.json").unlink()
        r, got = self.catalog("--public-key", self.every[1], key=self.next, ok=False)
        self.assertIn("no longer trusts", r.stderr)
        self.assertIsNone(got)

    def test_another_key_says_what_is_left_out(self):
        r, got = self.catalog("--public-key", self.other[1], key=self.other)
        self.assertIn("another publisher's catalog", r.stderr)
        self.assertFalse(got.get("attestations"))


if __name__ == "__main__":
    unittest.main()
