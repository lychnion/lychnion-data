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

    def test_a_leftover_part_is_never_used(self):
        (self.dir / "x.osm.pbf.part").write_bytes(b"old")
        self.get("full")
        self.assertEqual(self.path.read_bytes(), BODY)

    def test_every_build_tool_downloads_this_way(self):
        # The builds with map libraries cannot run in CI, so by their text.
        for name in ("build_package", "build_map", "build_routes"):
            text = (TOOL / f"{name}.py").read_text(encoding="utf-8")
            self.assertIn("downloads.download(", text, name)
            self.assertNotIn("r.read(", text, name)


if __name__ == "__main__":
    unittest.main()
