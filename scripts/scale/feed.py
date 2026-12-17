"""Feed HTTP local de démonstration. Ne sert que cinq fichiers synthétiques nommés."""

import hashlib
import json
import shutil
import tempfile
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

NAMES = {"sales.csv", "stock.json", "atlas.csv", "boreal.json", "cedar.csv"}


@contextmanager
def supplier_api(source: Path):
    class Supplier(BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.removeprefix("/v1/")
            if self.path != "/v1/" + name or name not in NAMES | {"manifest.json"}:
                self.send_error(404)
                return
            path = source / name
            if path.is_symlink() or not path.is_file():
                self.send_error(404)
                return
            with path.open("rb") as f:
                self.send_response(200)
                self.send_header("Content-Length", str(path.stat().st_size))
                self.send_header(
                    "Content-Type",
                    "application/json" if name == "manifest.json" else "application/octet-stream",
                )
                self.end_headers()
                shutil.copyfileobj(f, self.wfile)

    with ThreadingHTTPServer(("127.0.0.1", 0), Supplier) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def download(port, name, path, limit):
    digest = hashlib.sha256()
    connection = HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        connection.request("GET", "/v1/" + name)
        with connection.getresponse() as res, path.open("xb") as f:
            if res.status != 200:
                raise ValueError(f"Flux HTTP refusé, statut {res.status}")
            size = 0
            while chunk := res.read(256 * 1024):
                size += len(chunk)
                if size > limit:
                    raise ValueError("Flux trop volumineux")
                digest.update(chunk)
                f.write(chunk)
            if size != int(res.getheader("Content-Length", "-1")):
                raise ValueError("Flux incomplet")
    finally:
        connection.close()
    return digest.hexdigest()


def receive(port: int, target: Path):
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp) / "snapshot"
        folder.mkdir()
        manifest = folder / "manifest.json"
        download(port, "manifest.json", manifest, 65536)
        data = json.loads(manifest.read_text())
        files = data["files"]
        if (
            data["format_version"] != 1
            or len(files) != len(NAMES)
            or {r["name"] for r in files} != NAMES
        ):
            raise ValueError("Liste de fichiers inattendue")
        for row in files:
            name = row["name"]
            if download(port, name, folder / name, 256 * 1024**2) != row["sha256"]:
                raise ValueError(f"{name} a une empreinte incorrecte")
        folder.rename(target)
    return data
