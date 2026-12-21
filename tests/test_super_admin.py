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
