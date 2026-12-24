"""tool/downloads.py: a download that was cut off never ends up in a cache
(lychnion/lychnion-data#50)."""
import http.server
import importlib.util
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path

TOOL = Path(__file__).resolve().parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOL / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dl = _load("downloads")
BODY = b"0123456789" * 300_000  # several reads


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/missing":
            self.send_error(404)
            return
        self.send_response(200)
        if self.path == "/chunked-cut":
            self.protocol_version = "HTTP/1.1"
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"5\r\nabcde\r\n")  # and no last chunk
            return
        if self.path != "/no-length":
            self.send_header("Content-Length", str(len(BODY)))
        self.end_headers()
        self.wfile.write(BODY[: len(BODY) // 2] if self.path == "/cut" else BODY)

    def log_message(self, *args):
        pass


class Downloads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "x.osm.pbf"

    def get(self, name):
        dl.download(f"{self.url}/{name}", self.path, "test", 10)

    def files(self):
        return sorted(p.name for p in self.dir.iterdir())

    def test_complete_file_is_kept(self):
        for name in ("full", "no-length"):
            self.get(name)
            self.assertEqual(self.path.read_bytes(), BODY)
            self.assertEqual(self.files(), ["x.osm.pbf"])

    def test_cut_download_leaves_nothing(self):
        with self.assertRaises(dl.IncompleteDownload):
            self.get("cut")
        self.assertEqual(self.files(), [])

    def test_cut_chunked_download_leaves_nothing(self):
        with self.assertRaises(Exception):
            self.get("chunked-cut")
        self.assertEqual(self.files(), [])

    def test_missing_page_leaves_nothing(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.get("missing")
        self.assertEqual(self.files(), [])

    def test_builds_at_the_same_time_do_not_share_a_part(self):
        with dl.complete(self.path) as a:
            a.write_bytes(b"first")
            with self.assertRaises(KeyboardInterrupt):
                with dl.complete(self.path) as b:
                    self.assertNotEqual(a, b)
                    b.write_bytes(b"cut")
                    raise KeyboardInterrupt
            self.assertFalse(self.path.exists())
        self.assertEqual(self.path.read_bytes(), b"first")
        self.assertEqual(self.files(), ["x.osm.pbf"])

    def test_every_build_tool_downloads_this_way(self):
        # The builds with map libraries cannot run in CI, so by their text.
        for name in ("build_package", "build_map", "build_routes"):
            text = (TOOL / f"{name}.py").read_text(encoding="utf-8")
            self.assertIn("downloads.download(", text, name)
            self.assertNotIn("r.read(", text, name)
        # And each `pmtiles extract` writes to a part file.
        for name in ("build_map", "contours"):
            text = (TOOL / f"{name}.py").read_text(encoding="utf-8")
            before, _, after = text.partition('"pmtiles", "extract"')
            self.assertIn("with downloads.complete(", before.splitlines()[-2], name)
            self.assertIn("str(part)", after.splitlines()[0], name)


if __name__ == "__main__":
    unittest.main()
