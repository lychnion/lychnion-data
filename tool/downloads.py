"""Downloads for the build tools: a cached file is complete or absent.

The builds reuse what is in their cache folders, so a download that was cut
off must never stay there: a short map extract could build a map with roads
missing. `download` writes next to the target (`<name>.part`), checks the
size the server announced, and only then gives the file its name.
"""
import os
import urllib.request


class IncompleteDownload(OSError):
    """The server sent another number of bytes than it announced."""


def download(url, path, agent, timeout):
    """Saves [url] as [path] (a Path), replacing nothing until all of it is
    there. Raises what urllib raises, or [IncompleteDownload]."""
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    part = path.with_name(path.name + ".part")
    try:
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
        os.replace(part, path)
    finally:
        # Also after Ctrl-C; gone already when all went well.
        part.unlink(missing_ok=True)
