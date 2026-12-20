"""Staff messaging: direct, group and everyone; unread counts and conversations."""
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import config
from utils import messages, storage


class MessagingTests(unittest.TestCase):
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
        for u, n, ph in (("kofi", "Kofi Mensah", "024 123 4567"), ("ama", "Ama Boateng", "+233551112222"),
                         ("yaw", "Yaw Asante", "")):
            storage.append_row("users", {"username": u, "full_name": n, "role": config.ROLE_WORKSHOP,
                                         "pin": "1234", "active": "Yes", "phone": ph})
        # SMS alerts: run in the test thread and capture instead of sending.
        self.texts = []
        self._stack.enter_context(patch("utils.messages.SMS_IN_BACKGROUND", False))
        self._stack.enter_context(patch("reminders.send_sms_many",
                                        side_effect=lambda pairs: (self.texts.extend(pairs) or (True, "ok"))))
        users = {r["username"]: r for r in storage.read_table("users").to_dict("records")}
        self.admin, self.kofi, self.ama = users["admin"], users["kofi"], users["ama"]
        storage.update_row("users", self.admin["user_id"], {"phone": "0209998888"})

    def tearDown(self):
        self._stack.close()
        self._tmp.cleanup()

    def test_direct_message_is_private_and_unread_until_opened(self):
        messages.send(self.admin, [self.kofi["user_id"]], "Check the GTS-225 please")
        self.assertEqual(messages.unread_count(self.kofi["user_id"]), 1)
        self.assertEqual(messages.unread_count(self.ama["user_id"]), 0)
        th = messages.thread(self.kofi["user_id"], self.admin["user_id"])
        messages.mark_read(self.kofi["user_id"], th["msg_id"])
        self.assertEqual(messages.unread_count(self.kofi["user_id"]), 0)
        self.assertEqual(messages.unread_count(self.admin["user_id"]), 0)   # own message

    def test_message_to_everyone_reaches_all_and_is_read_separately(self):
        messages.send(self.admin, [messages.EVERYONE], "Delivery at 10:00")
        self.assertEqual(messages.unread_count(self.kofi["user_id"]), 1)
        self.assertEqual(messages.unread_count(self.ama["user_id"]), 1)
        messages.mark_read(self.kofi["user_id"], messages.unread(self.kofi["user_id"])["msg_id"])
        self.assertEqual(messages.unread_count(self.ama["user_id"]), 1)

    def test_several_people_get_their_own_copy_and_conversations_group_replies(self):
        n = messages.send(self.admin, [self.kofi["user_id"], self.ama["user_id"]], "Meeting at 4")
        self.assertEqual(n, 2)
        messages.send(self.kofi, [self.admin["user_id"]], "Noted")
        convs = messages.conversations(self.admin["user_id"])
        kofi = next(c for c in convs if c["key"] == self.kofi["user_id"])
        self.assertEqual((kofi["last_body"], kofi["unread"]), ("Noted", 1))
        self.assertEqual(len(messages.thread(self.admin["user_id"], self.kofi["user_id"])), 2)

    def test_direct_message_texts_only_that_person_and_names_the_sender(self):
        messages.send(self.admin, [self.kofi["user_id"]], "Check the GTS-225 please")
        self.assertEqual([p for p, _ in self.texts], ["0241234567"])
        self.assertIn("System Administrator", self.texts[0][1])
        self.assertIn("Check the GTS-225 please", self.texts[0][1])

    def test_message_to_everyone_texts_everyone_with_a_phone_except_the_sender(self):
        messages.send(self.kofi, [messages.EVERYONE], "Delivery at 10:00")
        self.assertEqual(sorted(p for p, _ in self.texts), ["0209998888", "0551112222"])  # not Kofi, not Yaw
        self.assertIn("Kofi Mensah (to all staff)", self.texts[0][1])

    def test_long_message_is_shortened_in_the_text(self):
        messages.send(self.admin, [self.kofi["user_id"]], "word " * 400)
        self.assertLessEqual(len(self.texts[0][1]), messages.SMS_MAX_CHARS)
        self.assertTrue(self.texts[0][1].endswith("Read the rest in the app."))

    def test_sms_alerts_can_be_switched_off(self):
        with patch("utils.messages.SMS_ALERTS", False):
            messages.send(self.admin, [self.kofi["user_id"]], "hi")
        self.assertEqual(self.texts, [])

    def test_validation(self):
        with self.assertRaises(ValueError):
            messages.send(self.admin, [self.kofi["user_id"]], "   ")
        with self.assertRaises(ValueError):
            messages.send(self.admin, [], "hi")
        with self.assertRaises(ValueError):
            messages.send(self.admin, [self.admin["user_id"]], "hi")


if __name__ == "__main__":
    unittest.main()


class BulkSmsRequestTests(unittest.TestCase):
    def test_one_request_carries_every_number(self):
        import json as _json

        import reminders

        calls = []

        class Resp:
            status_code, text = 200, "ok"

        cfg = {"sms": {"username": "u", "api_key": "k", "sender_id": "GEO-TECH"}}
        with (patch.object(reminders.st, "secrets", cfg),
              patch("reminders.requests.post", side_effect=lambda *a, **k: calls.append(k) or Resp())):
            ok, _ = reminders.send_sms_many([("0241234567", "hi"), ("0551112222", "hi"), ("bad", "x")])
        self.assertTrue(ok)
        self.assertEqual(len(calls), 1)
        payload = _json.loads(calls[0]["data"])
        self.assertEqual(payload["senderid"], "GEO-TECH")
        self.assertEqual([d["destination"] for d in payload["destinations"]], ["0241234567", "0551112222"])
