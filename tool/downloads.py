"""Files the builds reuse: complete or absent.

The builds reuse what is in their cache folders, so a download that was cut
off must never stay there: a short map extract could build a map with roads
missing. `complete` gives a temporary name next to the target
(`<name>.<random>.part`), its own for every build that runs at the same
time, and gives the file its real name only when all went well. `download`
also checks the size the server announced.
"""
import contextlib
import os
import urllib.request
import uuid


class IncompleteDownload(OSError):
    """The server sent another number of bytes than it announced."""


@contextlib.contextmanager
def complete(path):
    """Yields the temporary path to write; it becomes [path] (a Path) when
    the block ends without an error, and is deleted otherwise."""
    part = path.with_name(f"{path.name}.{uuid.uuid4().hex}.part")
    try:
        yield part
        os.replace(part, path)
    finally:
        # Also after Ctrl-C; gone already when all went well.
        part.unlink(missing_ok=True)


def download(url, path, agent, timeout):
    """Saves [url] as [path] (a Path), replacing nothing until all of it is
    there. Raises what urllib raises, or [IncompleteDownload]."""
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    with complete(path) as part:
        with urllib.request.urlopen(req, timeout=timeout) as r, open(part, "wb") as f:
            size = 0
            while chunk := r.read(1 << 20):
                f.write(chunk)
                size += len(chunk)
            # Reading in pieces, a cut connection looks like the end of the
            # file: only the announced size tells.
            want = r.headers.get("Content-Length")
        if want is not None and size != int(want):
            raise IncompleteDownload(f"{url}: got {size} of {want} bytes; run the build again")
