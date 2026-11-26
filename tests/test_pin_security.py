import unittest

from utils import pin_security


class PinSecurityTests(unittest.TestCase):
    def test_hash_verifies_without_storing_the_pin(self):
        stored = pin_security.hash_pin("4826")

        self.assertNotEqual(stored, "4826")
        self.assertTrue(pin_security.is_hashed(stored))
        self.assertTrue(pin_security.verify_pin("4826", stored))
        self.assertFalse(pin_security.verify_pin("0000", stored))

    def test_legacy_plain_pin_can_be_verified_for_upgrade(self):
        self.assertTrue(pin_security.verify_pin("4826", "4826"))
        self.assertFalse(pin_security.verify_pin("0000", "4826"))

    def test_malformed_hash_fails_closed(self):
        self.assertFalse(pin_security.verify_pin("4826", "pbkdf2_sha256$broken"))


if __name__ == "__main__":
    unittest.main()
