"""The read cache must never hide a change, and must save repeated database trips."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from utils import storage


class ReadCacheTests(unittest.TestCase):
    def test_csv_change_is_visible_immediately(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            with (patch("utils.storage.config.DATA_DIR", str(d)),
                  patch("utils.storage._LOCK_PATH", str(d / ".lock")),
                  patch("utils.storage.config.get_secret",
                        side_effect=lambda n, default="": "csv" if n == "STORAGE_BACKEND" else default)):
                self.assertTrue(storage.read_table("customers").empty)
                storage.append_row("customers", {"name": "Acme", "phone": "0241112222"})
                self.assertEqual(storage.read_table("customers")["name"].tolist(), ["Acme"])
                storage.update_row("customers", "C0001", {"name": "Acme Surveys"})
                self.assertEqual(storage.read_table("customers")["name"].tolist(), ["Acme Surveys"])

    def test_postgres_reads_are_reused_until_a_write(self):
        calls = []
        frame = pd.DataFrame([{"customer_id": "C0001", "name": "Acme"}])

        def uncached(table, postgres):
            calls.append(table)
            return frame.copy()

        with (patch("utils.storage._use_postgres", return_value=True),
              patch("utils.storage._read_table_uncached", side_effect=uncached)):
            storage.read_table("customers")
            storage.read_table("customers")
            storage.read_table("customers")
            self.assertEqual(calls, ["customers"])          # one database trip, not three
            storage._notify("update", "customers", "C0001", {"name": "x"})
            storage.read_table("customers")
            self.assertEqual(calls, ["customers", "customers"])

    def test_cached_frames_cannot_be_changed_by_callers(self):
        with (patch("utils.storage._use_postgres", return_value=True),
              patch("utils.storage._read_table_uncached",
                    return_value=pd.DataFrame([{"customer_id": "C1", "name": "A"}]))):
            first = storage.read_table("customers")
            first.loc[0, "name"] = "changed"
            self.assertEqual(storage.read_table("customers").loc[0, "name"], "A")


if __name__ == "__main__":
    unittest.main()
