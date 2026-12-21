import tempfile
import unittest
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from unittest.mock import patch

import config
from utils import documents, notify, storage


class NotifyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)

        def secret(name, default=""):
            return {"STORAGE_BACKEND": "csv", "INITIAL_ADMIN_PIN": "12345678"}.get(name, default)

        self._stack = ExitStack()
        for p in (patch("utils.storage.config.DATA_DIR", str(d)),
                  patch("utils.storage._LOCK_PATH", str(d / ".lock")),
                  patch("utils.storage.config.get_secret", side_effect=secret),
                  patch("utils.notify.IN_BACKGROUND", False)):
            self._stack.enter_context(p)
        self.sms = []
        self._stack.enter_context(patch("reminders.send_sms",
                                        side_effect=lambda ph, m: (self.sms.append((ph, m)) or (True, "ok"))))
        self._stack.enter_context(patch("reminders.append_reminder_log", create=True))
        storage.init_storage()
        self.user = {"username": "ama", "full_name": "Ama", "role": config.ROLE_RECEPTIONIST}
        self.cust = storage.append_row("customers", {"name": "Urban Roads", "phone": "0552292003"})
        self.inst = storage.append_row("instruments", {"customer_id": self.cust["customer_id"],
                                                       "serial_number": "WP1", "instrument_type": "Auto Level",
                                                       "brand": "Topcon", "model": "AT-B4A"})

    def tearDown(self):
        self._stack.close()
        self._tmp.cleanup()

    def _card(self):
        return documents.create_job_card(self.cust, {"date": date(2026, 1, 1)},
                                         [{"instrument_id": self.inst["instrument_id"],
                                           "reasons": ["Servicing"]}], self.user)

    def _finish(self, job_id, finished="2026-01-01 10:00:00", due="2026-04-01"):
        storage.update_row("jobs", job_id, {"status": config.STATUS_FINISHED, "finished_at": finished,
                                            "next_service_date": due})

    def test_thank_you_and_work_done_sent_once(self):
        card = self._card()
        notify.thank_you_for_card(card["card_id"])
        notify.thank_you_for_card(card["card_id"])
        self.assertEqual(len(self.sms), 1)
        self.assertIn("thank you", self.sms[0][1].lower())
        job = documents.card_jobs(card["card_id"])[0]
        self._finish(job["job_id"])
        notify.work_done(job["job_id"])
        notify.work_done(job["job_id"])
        self.assertEqual(len(self.sms), 2)
        self.assertIn("ready for collection", self.sms[1][1])
        jobs = storage.read_table("jobs").set_index("job_id")
        self.assertNotEqual(jobs.loc[job["job_id"], "email_sent_at"], "")

    def test_reminder_stages(self):
        # 90-day interval: third = 30 days before, then 14, 7, 1
        self.assertEqual(notify.stage_thresholds(date(2026, 1, 1), date(2026, 4, 1)),
                         [("third", 30), ("2w", 14), ("1w", 7), ("1d", 1)])
        # 10-day interval: no 2-week reminder; a third left = 3 days
        self.assertEqual([s for s, _ in notify.stage_thresholds(date(2026, 1, 1), date(2026, 1, 11))],
                         ["1w", "third", "1d"])

    def test_reminders_sent_at_each_stage_then_stop_when_brought_in(self):
        card = self._card()
        job = documents.card_jobs(card["card_id"])[0]
        self._finish(job["job_id"])                       # due 2026-04-01, 90 days
        run = lambda d: notify.run_service_reminders(today=d, force_hours=True)
        self.assertEqual(run(date(2026, 2, 1)), 0)        # 59 days left: nothing yet
        self.assertEqual(run(date(2026, 3, 2)), 1)        # 30 days left: "third"
        self.assertEqual(run(date(2026, 3, 3)), 0)        # not again
        self.assertEqual(run(date(2026, 3, 18)), 1)       # 14 days
        self.assertEqual(run(date(2026, 3, 31)), 1)       # 1 day (1-week was missed -> skipped)
        stages = notify.history(job_id=job["job_id"])
        self.assertEqual(set(stages[stages["kind"] == "service"]["stage"]), {"third", "2w", "1w", "1d"})
        self.assertIn("skipped", set(stages["status"]))

        # A second instrument: brought in before the 2-week reminder -> reminders stop.
        inst2 = storage.append_row("instruments", {"customer_id": self.cust["customer_id"],
                                                   "serial_number": "WP2", "instrument_type": "Auto Level"})
        c2 = documents.create_job_card(self.cust, {}, [{"instrument_id": inst2["instrument_id"],
                                                        "reasons": ["Servicing"]}], self.user)
        j2 = documents.card_jobs(c2["card_id"])[0]
        self._finish(j2["job_id"], finished="2026-01-01 10:00:00", due="2026-04-01")
        storage.update_row("jobs", j2["job_id"], {"logged_at": "2026-01-01 09:00:00"})
        storage.append_row("jobs", {"customer_id": self.cust["customer_id"], "instrument_id": inst2["instrument_id"],
                                    "serial_number": "WP2", "status": config.STATUS_AWAITING,
                                    "logged_at": "2026-03-10 09:00:00"})
        self.assertEqual([j["job_id"] for j, *_ in notify.reminders_to_send(date(2026, 3, 18))], [])

    def test_collection_reminders_wait_48h_and_stop_after_two(self):
        from datetime import datetime, timedelta
        card = self._card()
        job_id = documents.card_jobs(card["card_id"])[0]["job_id"]
        self._finish(job_id, finished=storage.now_str())
        notify.work_done(job_id)                                  # automatic "work done"
        job = storage.read_table("jobs").set_index("job_id").loc[job_id].to_dict() | {"job_id": job_id}
        info = notify.collection_status(job)
        self.assertTrue(info["told"])
        self.assertIn("automatically", info["last_label"])
        self.assertFalse(info["can_remind"])                      # too soon
        ok, msg = notify.send_collection_reminder(job_id, self.user)
        self.assertFalse(ok)

        def age_log(hours):                                       # pretend messages are older
            log = storage.read_table("auto_messages")
            for r in log.to_dict("records"):
                t = datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M:%S") - timedelta(hours=hours)
                storage.update_row("auto_messages", r["am_id"], {"created_at": t.strftime("%Y-%m-%d %H:%M:%S")})

        age_log(49)
        self.assertEqual(notify.send_collection_reminder(job_id, self.user)[0], True)
        self.assertIn("reminder", self.sms[-1][1])
        self.assertFalse(notify.send_collection_reminder(job_id, self.user)[0])   # 48 h again
        age_log(49)
        self.assertTrue(notify.send_collection_reminder(job_id, self.user)[0])
        age_log(49)
        info = notify.collection_status(job)
        self.assertTrue(info["must_call"])
        self.assertFalse(notify.send_collection_reminder(job_id, self.user)[0])
        self.assertEqual(info["messages"], 3)
        notify.mark_called(job_id, self.user)
        self.assertEqual(notify.collection_status(job)["calls"], 1)

    def test_tell_ready_when_automatic_message_failed(self):
        card = self._card()
        job_id = documents.card_jobs(card["card_id"])[0]["job_id"]
        self._finish(job_id, finished=storage.now_str())
        with patch("reminders.send_sms", return_value=(False, "SMS is not configured")):
            notify.work_done(job_id)
        job = storage.read_table("jobs").set_index("job_id").loc[job_id].to_dict() | {"job_id": job_id}
        info = notify.collection_status(job)
        self.assertFalse(info["told"])
        self.assertIn("not configured", info["auto_failed"])
        self.assertTrue(notify.tell_ready(job_id, self.user)[0])
        self.assertTrue(notify.collection_status(job)["told"])


if __name__ == "__main__":
    unittest.main()
