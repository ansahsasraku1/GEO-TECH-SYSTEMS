"""Working hours, automatic sign-out, overtime, corrections and the activity log."""
import tempfile
import unittest
from contextlib import ExitStack
from datetime import date, datetime, time
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pyarrow as pa

import config
from utils import activity, attendance, corrections, storage, work_settings

TZ = ZoneInfo(config.TIMEZONE)
# Friday 18 December 2026 is a working day.
FRI = date(2026, 12, 18)


class Clock:
    def __init__(self, value: datetime):
        self.value = value

    def set(self, h, m=0, day=FRI):
        self.value = datetime.combine(day, time(h, m), tzinfo=TZ)

    def __call__(self):
        return self.value


class AttendanceRulesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        data_dir = Path(self._tmp.name)
        self.clock = Clock(datetime.combine(FRI, time(7, 50), tzinfo=TZ))

        def secret(name, default=""):
            return {"STORAGE_BACKEND": "csv", "INITIAL_ADMIN_PIN": "12345678"}.get(name, default)

        self._stack = ExitStack()
        for p in (
            patch("utils.storage.config.DATA_DIR", str(data_dir)),
            patch("utils.storage._LOCK_PATH", str(data_dir / ".storage.lock")),
            patch("utils.storage.config.get_secret", side_effect=secret),
            patch("utils.storage.now", side_effect=self.clock),
            patch("utils.attendance._CLOSE_INTERVAL_SECONDS", 0),
        ):
            self._stack.enter_context(p)
        storage.init_storage()
        self.admin = self._user("admin")
        self.manager = self._add("mgr", "Mary Manager", config.ROLE_MANAGER)
        self.kofi = self._add("kofi", "Kofi Workshop", config.ROLE_WORKSHOP)
        self.ama = self._add("ama", "Ama Reception", config.ROLE_RECEPTIONIST)

    def tearDown(self):
        self._stack.close()
        self._tmp.cleanup()

    def _user(self, username):
        u = storage.read_table("users")
        return u[u["username"] == username].iloc[0].to_dict()

    def _add(self, username, name, role):
        storage.append_row("users", {
            "username": username, "full_name": name, "role": role, "pin": "1234",
            "active": "Yes", "created_at": "2026-12-01 08:00:00",
        })
        return self._user(username)

    def _att(self):
        return storage.read_table("attendance")

    # ---------- working hours ----------
    def test_admin_can_change_working_hours(self):
        work_settings.save_work_hours({"work_days": [0, 1, 2, 3, 4, 5], "start_time": "07:30",
                                       "end_time": "16:00", "late_grace_minutes": 5,
                                       "overtime_early_minutes": 10})
        self.assertEqual(work_settings.end_time(), time(16, 0))
        self.assertIn("Monday to Saturday", work_settings.describe_hours())
        with self.assertRaises(ValueError):
            work_settings.save_work_hours({"work_days": [0], "start_time": "17:00",
                                           "end_time": "08:00"})

    # ---------- regular day ----------
    def test_auto_sign_out_at_closing_time_even_when_noticed_later(self):
        self.clock.set(8, 20)
        ok, msg = attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.assertTrue(ok)
        self.assertIn("late", msg)               # 20 minutes > 10-minute grace
        self.clock.set(16, 59)
        attendance.close_expired_sessions(force=True)
        self.assertEqual(attendance.today_record(self.kofi["user_id"])["sign_out_time"], "")
        self.clock.set(21, 30)                    # nobody opened the app until 21:30
        attendance.close_expired_sessions(force=True)
        rec = attendance.today_record(self.kofi["user_id"])
        self.assertEqual(rec["sign_out_time"], "17:00:00")
        self.assertEqual(rec["sign_out_method"], "Auto")

        hist = attendance.history(self.kofi["user_id"], FRI, FRI)
        self.assertEqual(hist.loc[0, "Status"], "Late")
        self.assertEqual(hist.loc[0, "Hours"], 8.67)
        self.assertTrue(hist.loc[0, "Signed out by"].startswith("System"))
        pa.Table.from_pandas(hist, preserve_index=False)

    def test_previous_day_open_session_is_closed_at_that_days_closing_time(self):
        self.clock.set(8, 0, day=date(2026, 12, 17))
        attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.clock.set(7, 45)                     # next morning
        attendance.close_expired_sessions(force=True)
        att = self._att()
        self.assertEqual(att.iloc[0]["sign_out_time"], "17:00:00")

    def test_early_leave_is_allowed_and_flagged(self):
        self.clock.set(7, 55)
        attendance.sign_in(self.ama, 10, 5, "Phone")
        self.clock.set(14, 0)
        ok, _ = attendance.sign_out(self.ama, 10, 5, "Phone")
        self.assertTrue(ok)
        hist = attendance.history(self.ama["user_id"], FRI, FRI)
        self.assertEqual(hist.loc[0, "Status"], "Early leave")

    def test_no_regular_sign_in_after_closing_or_on_weekend(self):
        self.clock.set(17, 30)
        ok, msg = attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.assertFalse(ok)
        self.assertIn("overtime", msg.lower())
        self.clock.set(9, 0, day=date(2026, 12, 19))   # Saturday
        ok, msg = attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.assertFalse(ok)
        self.assertIn("not a working day", msg)

    # ---------- overtime ----------
    def test_overtime_created_while_running_counts_from_creation(self):
        self.clock.set(8, 0)
        attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.clock.set(18, 0)                     # admin creates 17:00-19:00 at 18:00
        with activity.acting_as(self.admin):
            ot_id = attendance.create_overtime(FRI, time(17), time(19), "Urgent calibration",
                                               [self.kofi["user_id"]], self.admin)
        self.clock.set(18, 5)
        ok, msg = attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.assertTrue(ok, msg)
        self.assertIn("counts from 18:05", msg)   # cannot count before he actually signed in
        ok, msg = attendance.sign_out(self.kofi, 10, 5, "Phone")
        self.assertFalse(ok)                      # no sign-out for overtime
        self.clock.set(19, 40)
        attendance.close_expired_sessions(force=True)
        rec = attendance.overtime_record(self.kofi["user_id"], ot_id)
        self.assertEqual(rec["sign_out_time"], "19:00:00")
        self.assertAlmostEqual(attendance.overtime_hours(rec), 55 / 60)
        hist = attendance.history(self.kofi["user_id"], FRI, FRI)
        self.assertAlmostEqual(hist.loc[0, "Overtime (h)"], 0.92)
        self.assertEqual(hist.loc[0, "Hours"], 9.0)

    def test_overtime_signed_in_early_counts_from_start(self):
        self.clock.set(12, 0)
        ot_id = attendance.create_overtime(FRI, time(17, 30), time(19), "Stock count",
                                           [self.ama["user_id"]], self.admin)
        self.clock.set(17, 20)                    # 10 minutes early: allowed (15-minute window)
        ok, msg = attendance.sign_in(self.ama, 10, 5, "Phone")
        self.assertTrue(ok, msg)
        rec = attendance.overtime_record(self.ama["user_id"], ot_id)
        self.assertEqual(rec["effective_start"], "17:30:00")

    def test_only_selected_workers_can_sign_in_for_overtime(self):
        self.clock.set(12, 0)
        attendance.create_overtime(FRI, time(17, 30), time(19), "Stock count",
                                   [self.ama["user_id"]], self.admin)
        self.clock.set(17, 45)
        ok, _ = attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.assertFalse(ok)

    def test_overtime_rules(self):
        self.clock.set(12, 0)
        with self.assertRaises(ValueError):       # inside working hours
            attendance.create_overtime(FRI, time(15), time(18), "x", [self.kofi["user_id"]], self.admin)
        with self.assertRaises(ValueError):       # already over
            attendance.create_overtime(FRI, time(5), time(7), "x", [self.kofi["user_id"]], self.admin)
        with self.assertRaises(ValueError):       # no workers
            attendance.create_overtime(FRI, time(17), time(19), "x", [], self.admin)
        attendance.create_overtime(FRI, time(17), time(19), "x", [self.kofi["user_id"]], self.admin)
        with self.assertRaises(ValueError):       # double booking
            attendance.create_overtime(FRI, time(18), time(20), "y", [self.kofi["user_id"]], self.admin)

    def test_removed_worker_is_signed_out_at_removal_time(self):
        self.clock.set(12, 0)
        ot_id = attendance.create_overtime(FRI, time(17), time(20), "Audit",
                                           [self.kofi["user_id"], self.ama["user_id"]], self.admin)
        self.clock.set(17, 0)
        attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.clock.set(18, 15)
        attendance.update_overtime_staff(ot_id, [self.ama["user_id"]], self.admin)
        rec = attendance.overtime_record(self.kofi["user_id"], ot_id)
        self.assertEqual(rec["sign_out_time"], "18:15:00")

    # ---------- corrections ----------
    def test_correction_needs_manager_approval_and_keeps_original(self):
        self.clock.set(8, 40)
        attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.clock.set(10, 0)
        corr_id = corrections.request(self.kofi["user_id"], FRI, time(8, 5), time(17),
                                      "GPS failed at the gate", self.admin)
        # Nothing changes before approval.
        self.assertEqual(attendance.today_record(self.kofi["user_id"])["sign_in_time"], "08:40:00")
        with self.assertRaises(ValueError):
            corrections.approve(corr_id, self.admin)      # requester / not a manager
        corrections.approve(corr_id, self.manager, "Confirmed with reception")
        rec = attendance.today_record(self.kofi["user_id"])
        self.assertEqual((rec["sign_in_time"], rec["sign_out_time"]), ("08:05:00", "17:00:00"))
        corr = storage.read_table("attendance_corrections").iloc[0]
        self.assertEqual((corr["original_sign_in"], corr["status"]), ("08:40:00", "Approved"))

    def test_correction_can_create_a_missing_day(self):
        self.clock.set(10, 0)
        corr_id = corrections.request(self.ama["user_id"], date(2026, 12, 17), time(8), time(17),
                                      "Forgot to sign in", self.admin)
        corrections.approve(corr_id, self.manager)
        hist = attendance.history(self.ama["user_id"], date(2026, 12, 17), date(2026, 12, 17))
        self.assertEqual(hist.loc[0, "Status"], "Present")
        self.assertEqual(hist.loc[0, "Signed out by"], "Correction")

    def test_reject_needs_a_note(self):
        self.clock.set(10, 0)
        corr_id = corrections.request(self.ama["user_id"], FRI, time(8), time(17), "x", self.admin)
        with self.assertRaises(ValueError):
            corrections.reject(corr_id, self.manager, "")
        corrections.reject(corr_id, self.manager, "No evidence")
        self.assertTrue(corrections.pending().empty)

    # ---------- activity log ----------
    def test_everything_lands_in_the_activity_log_with_the_right_person(self):
        self.clock.set(8, 0)
        attendance.sign_in(self.kofi, 10, 5, "Phone")
        self.clock.set(12, 0)
        with activity.acting_as(self.admin):
            storage.append_row("customers", {"name": "Acme Surveys", "phone": "0241234567"})
        self.clock.set(18, 0)
        attendance.close_expired_sessions(force=True)
        log = activity.read_log("2026-12-18 00:00:00", "2026-12-18 23:59:59")
        actions = list(zip(log["full_name"], log["action"]))
        self.assertIn(("Kofi Workshop", "Signed in"), actions)
        self.assertIn(("System Administrator", "Added customer"), actions)
        self.assertIn(("System (automatic)", "Automatic sign-out"), actions)
        self.assertFalse(log["details"].str.contains("pbkdf2").any())   # PINs never logged


if __name__ == "__main__":
    unittest.main()
