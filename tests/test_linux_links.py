# SPDX-License-Identifier: AGPL-3.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import kapa_mcp.readers as r


@unittest.skipUnless(r._openat2 is not None, "Linux x86-64")
class LinuxLinks(unittest.TestCase):
    def test_integrated_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            doc = root / "doc"
            doc.write_bytes(b"x")
            r._no_links(doc, integrated=True)
            (root / "sym").symlink_to(doc)
            (root / "dir").symlink_to(root, target_is_directory=True)
            (root / "hard").hardlink_to(doc)
            for mode in (r._openat2, None):
                with patch.object(r, "_openat2", mode):
                    for name in ("sym", "dir/doc", "hard"):
                        with self.subTest(name=name, native=mode is not None):
                            with self.assertRaises(ValueError):
                                r._no_links(root / name, integrated=True)
