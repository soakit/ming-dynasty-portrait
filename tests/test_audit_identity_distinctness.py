from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import audit_identity_distinctness as module


class IdentityDistinctnessCliTests(unittest.TestCase):
    def test_load_heads_resolves_only_requested_roles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "yan_song.png").write_bytes(b"yan-song")
            (root / "lu_bing.png").write_bytes(b"lu-bing")
            (root / "ignored.png").write_bytes(b"ignored")

            heads = module.load_heads(
                root,
                ("yan_song", "lu_bing"),
            )

            self.assertEqual(
                heads,
                {
                    "yan_song": root / "yan_song.png",
                    "lu_bing": root / "lu_bing.png",
                },
            )

    def test_main_returns_nonzero_and_writes_report_when_gate_rejects(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            heads_dir = root / "heads"
            heads_dir.mkdir()
            for role_id in module.REQUIRED_ROLES:
                (heads_dir / f"{role_id}.png").write_bytes(role_id.encode())
            output = root / "distinctness.json"
            rejected = {
                "schema_version": 1,
                "status": "rejected",
                "max_pair": {
                    "roles": ["yan_song", "zhang_cong"],
                    "similarity": 0.61,
                },
                "violations": [
                    {
                        "roles": ["yan_song", "zhang_cong"],
                        "similarity": 0.61,
                    }
                ],
            }
            with mock.patch.object(
                module.identity_qa,
                "audit_identity_distinctness",
                return_value=rejected,
            ):
                exit_code = module.main(
                    [
                        "--heads-dir",
                        str(heads_dir),
                        "--model-dir",
                        str(root / "models"),
                        "--max-similarity",
                        "0.55",
                        "--output",
                        str(output),
                    ]
                )

            self.assertEqual(exit_code, 2)
            self.assertEqual(
                json.loads(output.read_text(encoding="utf-8"))["status"],
                "rejected",
            )


if __name__ == "__main__":
    unittest.main()
