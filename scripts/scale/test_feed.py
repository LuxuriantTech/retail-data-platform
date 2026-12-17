import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from feed import receive, supplier_api


class FeedTest(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            content = b"one line\n"
            files = []
            for filename in ["sales.csv", "stock.json", "atlas.csv", "boreal.json", "cedar.csv"]:
                (folder / filename).write_bytes(content)
                files.append(dict(name=filename, sha256=hashlib.sha256(content).hexdigest()))
            (folder / "manifest.json").write_text(json.dumps({"format_version": 1, "files": files}))
            with supplier_api(folder) as port:
                receive(port, folder / "ok")
                self.assertEqual((folder / "ok/sales.csv").read_bytes(), content)
                (folder / "sales.csv").write_bytes(b"corrupt")
                with self.assertRaisesRegex(ValueError, "empreinte"):
                    receive(port, folder / "failed")
                self.assertFalse((folder / "failed").exists())
                with self.assertRaises(FileExistsError):
                    receive(port, folder / "ok")
                files[0]["name"] = "../private.csv"
                (folder / "manifest.json").write_text(
                    json.dumps({"format_version": 1, "files": files})
                )
                with self.assertRaisesRegex(ValueError, "fichiers"):
                    receive(port, folder / "invalid")
                self.assertFalse((folder / "invalid").exists())


if __name__ == "__main__":
    unittest.main()
