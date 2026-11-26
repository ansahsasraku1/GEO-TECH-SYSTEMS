import re
import unittest
from unittest.mock import patch

from utils import otp


class OTPTests(unittest.TestCase):
    def setUp(self):
        self.settings = {}
        self.read_patch = patch(
            "utils.otp.storage.read_app_setting",
            side_effect=lambda key, default=None: self.settings.get(key, default),
        )
        self.write_patch = patch(
            "utils.otp.storage.write_app_setting",
            side_effect=lambda key, value: self.settings.__setitem__(key, value),
        )
        self.read_patch.start()
        self.write_patch.start()
        self.addCleanup(self.read_patch.stop)
        self.addCleanup(self.write_patch.stop)
        self.messages = []

    def sender(self, phone, message):
        self.messages.append((phone, message))
        return True, "accepted"

    def sent_code(self):
        return re.search(r"code: (\d{6})", self.messages[-1][1]).group(1)

    def test_code_is_hashed_expires_and_is_single_use(self):
        otp.request_code("alice", "forgot-pin", "0240000000", self.sender, now=1000)
        challenge = next(iter(self.settings.values()))
        code = self.sent_code()

        self.assertNotIn(code, str(challenge))
        otp.verify_code("alice", "forgot-pin", code, now=1001)
        with self.assertRaisesRegex(otp.OTPError, "Request a new"):
            otp.verify_code("alice", "forgot-pin", code, now=1002)

    def test_code_can_be_verified_before_a_two_step_update_then_consumed(self):
        otp.request_code(
            "alice", "change-phone", "0240000000", self.sender,
            context={"new_phone": "0550000000"}, now=1000,
        )
        code = self.sent_code()

        context = otp.verify_code(
            "alice", "change-phone", code, now=1001, consume=False
        )
        self.assertEqual(context, {"new_phone": "0550000000"})

        otp.consume_code("alice", "change-phone", code, now=1001)
        with self.assertRaisesRegex(otp.OTPError, "Request a new"):
            otp.verify_code("alice", "change-phone", code, now=1002)

    def test_cooldown_applies_across_requests_for_the_same_account(self):
        otp.request_code("alice", "forgot-pin", "0240000000", self.sender, now=1000)

        with self.assertRaisesRegex(otp.OTPError, "wait one minute"):
            otp.request_code("alice", "forgot-pin", "0240000000", self.sender, now=1059)

        otp.request_code("alice", "forgot-pin", "0240000000", self.sender, now=1060)
        self.assertEqual(len(self.messages), 2)

    def test_expired_code_cannot_be_used(self):
        otp.request_code("alice", "forgot-pin", "0240000000", self.sender, now=1000)

        with self.assertRaisesRegex(otp.OTPError, "expired"):
            otp.verify_code(
                "alice", "forgot-pin", self.sent_code(),
                now=1000 + otp.OTP_LIFETIME_SECONDS,
            )

    def test_five_wrong_attempts_lock_the_challenge(self):
        otp.request_code("alice", "forgot-pin", "0240000000", self.sender, now=1000)
        code = self.sent_code()
        wrong_code = "000000" if code != "000000" else "000001"
        for _ in range(otp.MAX_ATTEMPTS):
            with self.assertRaisesRegex(otp.OTPError, "incorrect"):
                otp.verify_code("alice", "forgot-pin", wrong_code, now=1001)

        with self.assertRaisesRegex(otp.OTPError, "Too many"):
            otp.verify_code("alice", "forgot-pin", code, now=1002)

    def test_send_failure_invalidates_the_code_and_preserves_cooldown(self):
        def failed_sender(phone, message):
            return False, "provider response must not be shown"

        with self.assertRaisesRegex(otp.OTPError, "SMS could not be sent"):
            otp.request_code("alice", "forgot-pin", "0240000000", failed_sender, now=1000)

        with self.assertRaisesRegex(otp.OTPError, "wait one minute"):
            otp.request_code("alice", "forgot-pin", "0240000000", self.sender, now=1020)


if __name__ == "__main__":
    unittest.main()
