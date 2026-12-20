"""Only Reception contacts customers; Reception, Manager and Workshop send custom emails."""
import unittest
from pathlib import Path

import config

ROOT = Path(__file__).resolve().parents[1]


class MessagingPermissionTests(unittest.TestCase):
    def test_only_reception_sends_reminders_and_sms(self):
        self.assertEqual(config.CUSTOMER_MESSAGE_ROLES, {config.ROLE_RECEPTIONIST})
        for role in (config.ROLE_ADMIN, config.ROLE_MANAGER, config.ROLE_WORKSHOP,
                     config.ROLE_NATIONAL_SERVICE):
            self.assertFalse(config.can_message_customers(role), role)

    def test_custom_email_roles(self):
        for role in (config.ROLE_RECEPTIONIST, config.ROLE_MANAGER, config.ROLE_WORKSHOP):
            self.assertTrue(config.can_send_custom_email(role), role)
        for role in (config.ROLE_ADMIN, config.ROLE_NATIONAL_SERVICE):
            self.assertFalse(config.can_send_custom_email(role), role)

    def test_send_email_page_in_the_right_menus(self):
        for role, pages in config.ROLE_PAGES.items():
            self.assertEqual("send_email" in pages, config.can_send_custom_email(role), role)

    def test_workshop_and_manager_pages_never_send_reminders_or_sms(self):
        for page in ("pages/2_Workshop.py", "pages/3_Manager.py", "pages/4_Admin.py"):
            source = (ROOT / page).read_text(encoding="utf-8")
            for name in ("send_sms", "render_send_sms_page", "render_due_reminders_page"):
                self.assertNotIn(name, source, f"{page} uses {name}")


if __name__ == "__main__":
    unittest.main()
