import csv
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from utils import auth, storage
from utils.pin_security import is_hashed, verify_pin


class FakeResult:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class StorageBackendTests(unittest.TestCase):
    def setUp(self):
        # These tests count exact database calls; the activity-log hook is tested separately.
        hooks = patch("utils.storage._WRITE_HOOKS", [])
        hooks.start()
        self.addCleanup(hooks.stop)

    def test_database_url_selects_postgres_when_backend_is_not_explicit(self):
        def secret(name, default=""):
            return {"DATABASE_URL": "postgresql://example"}.get(name, default)

        with patch("utils.storage.config.get_secret", side_effect=secret):
            self.assertTrue(storage.uses_postgres())

    def test_postgres_values_are_converted_to_native_types(self):
        from datetime import date, datetime, time

        self.assertEqual(
            storage._postgres_value("jobs", "logged_at", "2026-03-20 12:30:45"),
            datetime(2026, 3, 20, 12, 30, 45),
        )
        self.assertEqual(
            storage._postgres_value("jobs", "next_service_date", "2026-03-20"),
            date(2026, 3, 20),
        )
        self.assertEqual(
            storage._postgres_value("attendance", "sign_in_time", "08:15:00"),
            time(8, 15),
        )
        self.assertEqual(
            storage._postgres_value("jobs", "service_interval_months", "3"), 3
        )

    def test_job_and_initial_status_log_use_one_postgres_transaction(self):
        class Connection:
            def __init__(self):
                self.calls = []

            def execute(self, query, params=()):
                self.calls.append((query, params))
                index = len(self.calls) - 1
                if index in {0, 2}:
                    return FakeResult({"value": 1})
                table = "jobs" if index == 1 else "status_log"
                columns = storage.TABLES[table]["columns"]
                return FakeResult(dict(zip(columns, params)))

        connection = Connection()
        contexts = []

        @contextmanager
        def postgres_connection():
            contexts.append(True)
            yield connection

        with (
            patch("utils.storage._use_postgres", return_value=True),
            patch("utils.storage._postgres_connection", postgres_connection),
        ):
            saved = storage.append_job_with_status(
                {"customer_id": "C0001", "instrument_id": "I0001", "status": "Awaiting"},
                {"new_status": "Awaiting"},
            )

        self.assertEqual(saved["job_id"], "J0001")
        self.assertEqual(len(connection.calls), 4)
        self.assertEqual(len(contexts), 1)
        saved_log = dict(zip(
            storage.TABLES["status_log"]["columns"], connection.calls[3][1]
        ))
        self.assertEqual(saved_log["job_id"], saved["job_id"])

    def test_postgres_status_transition_updates_job_and_log_together(self):
        class Connection:
            def __init__(self, current_status):
                self.current_status = current_status
                self.calls = []

            def execute(self, query, params=()):
                self.calls.append((query, params))
                index = len(self.calls) - 1
                if index == 0:
                    return FakeResult({
                        "status": self.current_status,
                        "serial_number": "SN-100",
                    })
                if index == 2:
                    return FakeResult({"value": 9})
                if index == 3:
                    columns = storage.TABLES["status_log"]["columns"]
                    return FakeResult(dict(zip(columns, params)))
                return FakeResult()

        connection = Connection("Awaiting Collection")

        @contextmanager
        def postgres_connection():
            yield connection

        with (
            patch("utils.storage._use_postgres", return_value=True),
            patch("utils.storage._postgres_connection", postgres_connection),
        ):
            outcome, serial = storage.transition_job_status(
                "J0001",
                "Awaiting Collection",
                {"status": "Waiting / In Queue"},
                "workshop",
            )

        self.assertEqual((outcome, serial), ("updated", "SN-100"))
        self.assertEqual(len(connection.calls), 4)
        log_row = dict(zip(
            storage.TABLES["status_log"]["columns"], connection.calls[3][1]
        ))
        self.assertEqual(log_row["old_status"], "Awaiting Collection")
        self.assertEqual(log_row["new_status"], "Waiting / In Queue")

    def test_postgres_status_transition_rejects_stale_status_without_writes(self):
        class Connection:
            def __init__(self):
                self.calls = []

            def execute(self, query, params=()):
                self.calls.append((query, params))
                return FakeResult({
                    "status": "Work Started",
                    "serial_number": "SN-100",
                })

        connection = Connection()

        @contextmanager
        def postgres_connection():
            yield connection

        with (
            patch("utils.storage._use_postgres", return_value=True),
            patch("utils.storage._postgres_connection", postgres_connection),
        ):
            outcome, current = storage.transition_job_status(
                "J0001",
                "Awaiting Collection",
                {"status": "Waiting / In Queue"},
                "workshop",
            )

        self.assertEqual((outcome, current), ("changed", "Work Started"))
        self.assertEqual(len(connection.calls), 1)

    def test_expected_visit_upsert_updates_instead_of_duplicating_local_row(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)

            def secret(name, default=""):
                return "csv" if name == "STORAGE_BACKEND" else default

            with (
                patch("utils.storage.config.DATA_DIR", str(data_dir)),
                patch("utils.storage._LOCK_PATH", str(data_dir / ".storage.lock")),
                patch("utils.storage.config.get_secret", side_effect=secret),
            ):
                storage.upsert_expected_visit({
                    "serial_number": "SN-100",
                    "customer_id": "C0001",
                    "expected_date": "2026-03-20",
                })
                storage.upsert_expected_visit({
                    "serial_number": "SN-100",
                    "customer_id": "C0001",
                    "expected_date": "2026-03-21",
                })
                visits = storage.read_table("expected_visits")

        self.assertEqual(len(visits), 1)
        self.assertEqual(visits.loc[0, "expected_date"], "2026-03-21")

    def test_estimate_logo_uses_postgres_asset_store(self):
        import base64
        from estimate import logo_data_uri, save_logo

        class UploadedFile:
            name = "brand.png"

            def getvalue(self):
                return b"png-data"

        with (
            patch("utils.storage.uses_postgres", return_value=True),
            patch("utils.storage.write_app_asset") as write_asset,
            patch(
                "utils.storage.read_app_asset",
                return_value=("image/png", b"png-data"),
            ),
        ):
            name = save_logo(UploadedFile())
            uri = logo_data_uri({"logo_file": name})

        write_asset.assert_called_once_with("estimate_logo", "image/png", b"png-data")
        self.assertEqual(uri, "data:image/png;base64," + base64.b64encode(b"png-data").decode())

    def test_empty_postgres_database_seeds_hashed_admin_without_reading_csv(self):
        class Result:
            def __init__(self, row):
                self.row = row

            def fetchone(self):
                return self.row

        class Connection:
            def __init__(self):
                self.admin_rows = []

            def execute(self, query, params=()):
                query = " ".join(str(query).split())
                if "to_regclass" in query:
                    return Result({"table_exists": True})
                if "EXISTS (SELECT 1 FROM public.users" in query:
                    return Result({"has_users": False})
                if "nextval('public.users_id_seq')" in query:
                    return Result({"value": 1})
                if query.startswith("INSERT INTO public.users"):
                    self.admin_rows.append(params)
                return Result({})

        connection = Connection()

        @contextmanager
        def postgres_connection():
            yield connection

        def secret(name, default=""):
            return {
                "STORAGE_BACKEND": "postgres",
                "INITIAL_ADMIN_PIN": "73519428",
            }.get(name, default)

        with (
            patch("utils.storage._postgres_connection", postgres_connection),
            patch("utils.storage.config.get_secret", side_effect=secret),
            patch(
                "utils.storage.read_table",
                side_effect=AssertionError("PostgreSQL startup must not read CSV data"),
            ),
        ):
            storage.init_storage()

        self.assertEqual(len(connection.admin_rows), 1)
        admin = connection.admin_rows[0]
        self.assertEqual(admin[0], "U0001")
        self.assertEqual(admin[1], "admin")
        self.assertEqual(admin[3], "Administrator")
        self.assertEqual(admin[7], "Yes")
        self.assertTrue(is_hashed(admin[6]))
        self.assertTrue(verify_pin("73519428", admin[6]))

    def test_postgres_startup_does_not_replace_existing_users(self):
        class Result:
            def __init__(self, row):
                self.row = row

            def fetchone(self):
                return self.row

        class Connection:
            def __init__(self):
                self.inserted_admin = False

            def execute(self, query, params=()):
                query = " ".join(str(query).split())
                if "to_regclass" in query:
                    return Result({"table_exists": True})
                if "EXISTS (SELECT 1 FROM public.users" in query:
                    return Result({"has_users": True})
                if query.startswith("INSERT INTO public.users"):
                    self.inserted_admin = True
                return Result({})

        connection = Connection()

        @contextmanager
        def postgres_connection():
            yield connection

        def secret(name, default=""):
            return "postgres" if name == "STORAGE_BACKEND" else default

        with (
            patch("utils.storage._postgres_connection", postgres_connection),
            patch("utils.storage.config.get_secret", side_effect=secret),
        ):
            storage.init_storage()

        self.assertFalse(connection.inserted_admin)

    def test_local_init_migrates_plaintext_pins_to_hashes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)
            users_path = data_dir / "users.csv"
            with users_path.open("w", newline="", encoding="utf-8-sig") as file:
                legacy_columns = [
                    column for column in storage.TABLES["users"]["columns"]
                    if column not in {"department", "phone"}
                ]
                writer = csv.DictWriter(file, fieldnames=legacy_columns)
                writer.writeheader()
                writer.writerow({
                    "user_id": "U0001",
                    "username": "sample",
                    "full_name": "Sample User",
                    "role": "Administrator",
                    "pin": "4826",
                    "active": "Yes",
                    "created_at": "",
                })

            def secret(name, default=""):
                return "csv" if name == "STORAGE_BACKEND" else default

            with (
                patch("utils.storage.config.DATA_DIR", str(data_dir)),
                patch("utils.storage._LOCK_PATH", str(data_dir / ".storage.lock")),
                patch("utils.storage.config.get_secret", side_effect=secret),
            ):
                storage.init_storage()
                users = storage.read_table("users")

            stored_pin = users.loc[0, "pin"]
            self.assertEqual(len(users), 1)
            self.assertEqual(users.loc[0, "department"], "")
            self.assertEqual(users.loc[0, "phone"], "")
            self.assertNotEqual(stored_pin, "4826")
            self.assertTrue(is_hashed(stored_pin))
            self.assertTrue(verify_pin("4826", stored_pin))

    def test_local_login_accepts_hashed_pin(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)

            def secret(name, default=""):
                return "csv" if name == "STORAGE_BACKEND" else default

            with (
                patch("utils.storage.config.DATA_DIR", str(data_dir)),
                patch("utils.storage._LOCK_PATH", str(data_dir / ".storage.lock")),
                patch("utils.storage.config.get_secret", side_effect=secret),
            ):
                storage.write_table("users", pd.DataFrame([{
                    "user_id": "U0001", "username": "sample",
                    "full_name": "Sample User", "role": "Administrator",
                    "pin": "4826", "active": "Yes",
                }]))
                user = auth.authenticate("sample", "4826")
                stored_pin = storage.read_table("users").loc[0, "pin"]

            self.assertEqual(user["username"], "sample")
            self.assertTrue(is_hashed(stored_pin))
            self.assertTrue(verify_pin("4826", stored_pin))

    def test_account_update_uses_user_id_and_username_together(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)
            users = pd.DataFrame([
                {"user_id": "U0001", "username": "alice", "phone": "0240000000"},
                {"user_id": "U0001", "username": "bob", "phone": "0200000000"},
            ])

            def secret(name, default=""):
                return "csv" if name == "STORAGE_BACKEND" else default

            with (
                patch("utils.storage.config.DATA_DIR", str(data_dir)),
                patch("utils.storage._LOCK_PATH", str(data_dir / ".storage.lock")),
                patch("utils.storage.config.get_secret", side_effect=secret),
            ):
                storage.write_table("users", users)
                saved = storage.update_user_account(
                    "U0001", "alice", {"phone": "0550000000"}
                )
                result = storage.read_table("users").set_index("username")

            self.assertTrue(saved)
            self.assertEqual(result.loc["alice", "phone"], "0550000000")
            self.assertEqual(result.loc["bob", "phone"], "0200000000")

    def test_self_service_changes_hash_pin_and_scope_updates(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)
            users = pd.DataFrame([
                {
                    "user_id": "U0001", "username": "alice", "phone": "0240000000",
                    "pin": "4826", "active": "Yes",
                },
                {
                    "user_id": "U0001", "username": "bob", "phone": "0200000000",
                    "pin": "5937", "active": "Yes",
                },
            ])

            def secret(name, default=""):
                return "csv" if name == "STORAGE_BACKEND" else default

            with (
                patch("utils.storage.config.DATA_DIR", str(data_dir)),
                patch("utils.storage._LOCK_PATH", str(data_dir / ".storage.lock")),
                patch("utils.storage.config.get_secret", side_effect=secret),
            ):
                storage.write_table("users", users)
                auth.set_pin("U0001", "alice", "1357")
                auth.set_phone("U0001", "alice", "0550000000")
                result = storage.read_table("users").set_index("username")

            self.assertNotEqual(result.loc["alice", "pin"], "1357")
            self.assertTrue(is_hashed(result.loc["alice", "pin"]))
            self.assertTrue(verify_pin("1357", result.loc["alice", "pin"]))
            self.assertEqual(result.loc["alice", "phone"], "0550000000")
            self.assertNotEqual(result.loc["bob", "pin"], "5937")
            self.assertTrue(is_hashed(result.loc["bob", "pin"]))
            self.assertTrue(verify_pin("5937", result.loc["bob", "pin"]))
            self.assertEqual(result.loc["bob", "phone"], "0200000000")

    def test_postgres_pin_storage_hashes_plaintext_values(self):
        def secret(name, default=""):
            return "postgres" if name == "STORAGE_BACKEND" else default

        with patch("utils.storage.config.get_secret", side_effect=secret):
            stored_pin = storage.pin_for_storage("1357")

        self.assertTrue(is_hashed(stored_pin))
        self.assertTrue(verify_pin("1357", stored_pin))

    def test_supabase_import_hashes_plaintext_mock_pins(self):
        from migrate_to_supabase import _normalize_record

        record = _normalize_record(
            "users", {"user_id": "U0001", "username": "sample", "pin": "1234"}
        )

        self.assertTrue(is_hashed(record["pin"]))
        self.assertTrue(verify_pin("1234", record["pin"]))

    def test_local_auxiliary_data_round_trips(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)

            def secret(name, default=""):
                return "csv" if name == "STORAGE_BACKEND" else default

            with (
                patch("utils.storage.config.DATA_DIR", str(data_dir)),
                patch("utils.storage.config.get_secret", side_effect=secret),
            ):
                settings = {"vat_rate": 15}
                estimate = {"number": "GSL/TEST"}
                reminder = {
                    "sent_at": "2026-01-01",
                    "channel": "email",
                    "serial": "",
                    "customer": "",
                    "company": "",
                    "instrument": "",
                    "recipient": "example@example.test",
                    "message": "Test",
                    "sent_by": "Admin",
                    "status": "sent",
                }

                storage.write_app_setting("estimate_settings", settings)
                storage.append_estimate(estimate)
                storage.append_reminder_log(reminder, list(reminder))

                self.assertEqual(
                    storage.read_app_setting("estimate_settings"), settings
                )
                self.assertEqual(
                    pd.read_excel(data_dir / "estimates.xlsx").loc[0, "number"],
                    "GSL/TEST",
                )
                logs = storage.read_reminder_logs(list(reminder))
                self.assertEqual(len(logs), 1)
                self.assertEqual(logs.loc[0, "status"], "sent")

    def test_postgres_mode_requires_a_database_url(self):
        def secret(name, default=""):
            return "postgres" if name == "STORAGE_BACKEND" else default

        with patch("utils.storage.config.get_secret", side_effect=secret):
            with self.assertRaisesRegex(storage.StorageError, "DATABASE_URL"):
                storage.init_storage()


if __name__ == "__main__":
    unittest.main()
