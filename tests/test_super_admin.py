import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import config
import setup_super_admin
from utils import auth, storage, super_admin

ANSWERS = ["Kumasi", "Blue", "Ama Serwaa", "2009", "Jollof rice", "Bolt"]


class SuperAdminTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)

        def secret(name, default=""):
            return {"STORAGE_BACKEND": "csv", "INITIAL_ADMIN_PIN": "12345678"}.get(name, default)

        cfg = {"username": "owner", "full_name": "The Owner",
               "questions": [{"question": f"Q{i}", "answer_hash": super_admin.hash_answer(a)}
                             for i, a in enumerate(ANSWERS)]}
        self._stack = ExitStack()
        for p in (patch("utils.storage.config.DATA_DIR", str(d)),
                  patch("utils.storage._LOCK_PATH", str(d / ".lock")),
                  patch("utils.storage.config.get_secret", side_effect=secret),
                  patch("utils.super_admin._settings", return_value=cfg)):
            self._stack.enter_context(p)
        storage.init_storage()

    def tearDown(self):
        self._stack.close()
        self._tmp.cleanup()

    def test_four_of_six_opens_and_case_does_not_matter(self):
        self.assertTrue(super_admin.is_super_username(" Owner "))
        answers = ["kumasi!", "BLUE", "ama  serwaa", "2009", "wrong", "wrong"]
        self.assertEqual(super_admin.check_quiz(answers), (True, 4))
        self.assertFalse(super_admin.check_quiz(["x"] * 3 + ANSWERS[3:])[0])   # only 3 right

    def test_lock_after_three_failures(self):
        for _ in range(3):
            self.assertFalse(super_admin.check_quiz(["no"] * 6)[0])
        self.assertIsNotNone(super_admin.locked_until())
        self.assertFalse(super_admin.check_quiz(ANSWERS)[0])      # even right answers wait

    def test_account_cannot_use_a_pin_and_pages(self):
        user = super_admin.ensure_account()
        self.assertEqual(user["role"], config.ROLE_SUPER_ADMIN)
        self.assertEqual(super_admin.ensure_account()["user_id"], user["user_id"])   # no duplicate
        row = storage.read_table("users").set_index("username").loc["owner"]
        self.assertIsNone(auth.authenticate("owner", "1234"))
        self.assertNotIn(config.ROLE_SUPER_ADMIN, config.ROLES)                   # cannot be given
        for page in ("admin", "manager", "reception", "workshop", "documents"):
            self.assertIn(page, config.ROLE_PAGES[config.ROLE_SUPER_ADMIN])
        self.assertTrue(super_admin.is_protected(row.to_dict()))

    def test_username_taken_by_staff_is_refused(self):
        storage.append_row("users", {"username": "owner", "full_name": "Staff", "role": config.ROLE_WORKSHOP,
                                     "pin": "1234", "active": "Yes"})
        with self.assertRaises(storage.StorageError):
            super_admin.ensure_account()


class SetupScriptTests(unittest.TestCase):
    def test_old_block_is_replaced_and_rest_kept(self):
        text = ('STORAGE_BACKEND = "postgres"\n[sms]\nusername = "x"\n[super_admin]\nusername = "old"\n'
                '[[super_admin.questions]]\nquestion = "a"\n[email]\nusername = "y"\n')
        out = setup_super_admin.strip_old_block(text)
        self.assertNotIn("super_admin", out)
        self.assertIn("[sms]", out)
        self.assertIn("[email]", out)
        self.assertIn('STORAGE_BACKEND', out)


if __name__ == "__main__":
    unittest.main()


class DefaultPinTests(unittest.TestCase):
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

    def tearDown(self):
        self._stack.close()
        self._tmp.cleanup()

    def test_new_account_must_choose_own_pin(self):
        u = storage.append_row("users", {"username": "kwame", "full_name": "Kwame Boateng",
                                         "role": config.ROLE_WORKSHOP, "phone": "0241234567",
                                         "pin": storage.pin_for_storage(config.DEFAULT_PIN),
                                         "active": "Yes", "pin_must_change": "Yes"})
        user = auth.authenticate("kwame", config.DEFAULT_PIN)
        self.assertTrue(user["must_change_pin"])
        with self.assertRaises(ValueError):
            auth.set_pin(u["user_id"], "kwame", config.DEFAULT_PIN)
        auth.set_pin(u["user_id"], "kwame", "4826")
        self.assertIsNone(auth.authenticate("kwame", config.DEFAULT_PIN))
        self.assertFalse(auth.authenticate("kwame", "4826")["must_change_pin"])

    def test_sms_text_has_link_username_and_pin(self):
        text = auth.account_sms("Kwame Boateng", "kwame")
        for part in ("Kwame", config.APP_URL, "kwame", config.DEFAULT_PIN):
            self.assertIn(part, text)
        sent = []
        with patch("reminders.send_sms", side_effect=lambda p, m: (sent.append(p) or (True, "ok"))):
            self.assertTrue(auth.send_account_sms("+233 24 123 4567", "Kwame", "kwame")[0])
        self.assertEqual(sent, ["0241234567"])
