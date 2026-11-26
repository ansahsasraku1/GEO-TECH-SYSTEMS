import unittest

from mailer import _draft_fingerprint, build_html, validate_email_fields


class MailerTests(unittest.TestCase):
    def test_validation_requires_recipients_subject_and_message(self):
        self.assertEqual(
            validate_email_fields("person@example.com", "Subject", "Message"),
            [],
        )
        errors = validate_email_fields(
            "bad-address",
            "",
            " ",
            cc="also-bad",
        )
        self.assertEqual(len(errors), 3)

    def test_html_signature_escapes_account_name(self):
        rendered = build_html("Hello", "<Staff>", "Reception")

        self.assertIn("&lt;Staff&gt;", rendered)
        self.assertIn("Reception", rendered)
        self.assertNotIn("<Staff>", rendered)

    def test_draft_fingerprint_changes_when_message_changes(self):
        draft = {
            "user_id": "U001",
            "sender_name": "Staff",
            "sender_role": "Manager",
            "to": "person@example.com",
            "cc": "",
            "subject": "Subject",
            "body": "Original message",
            "attachments": [],
        }
        original = _draft_fingerprint(draft)
        draft["body"] = "Edited after preview"

        self.assertNotEqual(original, _draft_fingerprint(draft))


if __name__ == "__main__":
    unittest.main()
