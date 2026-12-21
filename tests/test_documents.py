import json
import tempfile
import unittest
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from unittest.mock import patch

import config
from utils import documents, forms_pdf, storage


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)

        def secret(name, default=""):
            return {"STORAGE_BACKEND": "csv", "INITIAL_ADMIN_PIN": "12345678"}.get(name, default)

        self._stack = ExitStack()
        for p in (patch("utils.storage.config.DATA_DIR", str(d)),
                  patch("utils.storage._LOCK_PATH", str(d / ".lock")),
                  patch("utils.storage.config.get_secret", side_effect=secret)):
            self._stack.enter_context(p)
        storage.init_storage()
        self.user = {"username": "ama", "full_name": "Ama Boateng", "role": config.ROLE_RECEPTIONIST}
        self.cust = storage.append_row("customers", {"name": "Department of Urban Roads",
                                                     "phone": "0552292003", "address": ""})
        self.inst = storage.append_row("instruments", {
            "customer_id": self.cust["customer_id"], "serial_number": "WP129430",
            "instrument_type": "Auto Level", "brand": "Topcon", "model": "AT-B4A"})

    def tearDown(self):
        self._stack.close()
        self._tmp.cleanup()

    def _card(self, items, **header):
        h = {"address": "Amasaman", "contact_person": "Baaba", "date": date(2026, 12, 21)}
        h.update(header)
        return documents.create_job_card(self.cust, h, items, self.user)

    def test_one_card_many_instruments_each_its_own_job(self):
        card = self._card([
            {"instrument_id": self.inst["instrument_id"], "reasons": ["Diagnosis", "Calibration"],
             "accessories": ["Carry case"], "batteries": 2, "faults": ["Normal wear and tear"]},
            {"new": {"brand": "Leica", "model": "TS10", "instrument_type": "Total Station",
                     "serial_number": "123456"}, "reasons": ["Repairs"]},
        ])
        self.assertEqual(int(card["card_no"]), config.JOB_CARD_FIRST_NUMBER)
        jobs = documents.card_jobs(card["card_id"])
        self.assertEqual(len(jobs), 2)
        self.assertEqual({j["status"] for j in jobs}, {config.STATUS_AWAITING})
        self.assertEqual(jobs[0]["reason_type"], "Diagnosis, Calibration")
        self.assertEqual(json.loads(jobs[0]["accessories"])["batteries"], 2)
        self.assertEqual(jobs[1]["brand"], "Leica")          # new instrument was registered
        # address remembered on the customer
        cust = storage.read_table("customers").set_index("customer_id").loc[self.cust["customer_id"]]
        self.assertEqual(cust["address"], "Amasaman")
        pdf = forms_pdf.job_card_pdf(card, jobs, "Ama")
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_numbers_run_on_and_open_jobs_are_blocked(self):
        self._card([{"instrument_id": self.inst["instrument_id"], "reasons": ["Servicing"]}])
        with self.assertRaises(ValueError):
            self._card([{"instrument_id": self.inst["instrument_id"], "reasons": ["Servicing"]}])
        second = self._card([{"new": {"brand": "Sokkia", "instrument_type": "Auto Level",
                                      "serial_number": "B40-1"}, "reasons": ["Calibration"]}])
        self.assertEqual(int(second["card_no"]), config.JOB_CARD_FIRST_NUMBER + 1)
        with self.assertRaises(ValueError):           # no work requested
            self._card([{"new": {"brand": "X", "instrument_type": "Other", "serial_number": "Z1"},
                         "reasons": []}])

    def test_archive_search_and_filters(self):
        self._card([{"instrument_id": self.inst["instrument_id"], "reasons": ["Servicing"]}])
        self.assertEqual(len(documents.job_card_archive("urban")), 1)
        self.assertEqual(len(documents.job_card_archive("WP129430")), 1)
        self.assertEqual(len(documents.job_card_archive("", year="2026", month=12)), 1)
        self.assertEqual(len(documents.job_card_archive("", year="2026", month=11)), 0)
        self.assertEqual(len(documents.job_card_archive("", instrument_type="Auto Level")), 1)
        self.assertEqual(len(documents.job_card_archive("", instrument_type="Total Station")), 0)

    def test_waybill_from_card(self):
        card = self._card([{"instrument_id": self.inst["instrument_id"], "reasons": ["Calibration"]}])
        items = documents.items_from_card(card["card_id"])
        self.assertIn("WP129430", items[0]["description"])
        wb = documents.create_waybill({"to_name": "Desimone", "address": "Tema",
                                       "date": date(2026, 12, 1), "card_id": card["card_id"]},
                                      items + [{"description": ""}], self.user)
        self.assertEqual(int(wb["waybill_no"]), config.WAYBILL_FIRST_NUMBER)
        self.assertEqual(len(documents.waybill_items(wb)), 1)
        self.assertEqual(len(documents.waybill_archive("desimone", year="2026", month=12)), 1)
        self.assertTrue(forms_pdf.waybill_pdf(wb, "Ama").startswith(b"%PDF"))
        with self.assertRaises(ValueError):
            documents.create_waybill({"to_name": ""}, items, self.user)


if __name__ == "__main__":
    unittest.main()
