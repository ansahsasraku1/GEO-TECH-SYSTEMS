import unittest

import config


class RolePermissionTests(unittest.TestCase):
    def test_national_service_role_has_read_only_operational_pages(self):
        role = config.ROLE_NATIONAL_SERVICE

        self.assertIn(role, config.ROLES)
        self.assertIn("my_account", config.ROLE_PAGES[config.ROLE_RECEPTIONIST])
        self.assertIn("my_account", config.ROLE_PAGES[config.ROLE_WORKSHOP])
        self.assertIn("my_account", config.ROLE_PAGES[config.ROLE_MANAGER])
        self.assertIn("my_account", config.ROLE_PAGES[config.ROLE_ADMIN])
        self.assertEqual(
            set(config.ROLE_PAGES[role]),
            {
                "home", "reception", "workshop", "manager", "documents", "messages",
                "my_attendance", "sign_attendance", "my_account",
            },
        )
        for r in (config.ROLE_WORKSHOP, config.ROLE_MANAGER):   # shared job card / waybill archive
            self.assertIn("documents", config.ROLE_PAGES[r])
        for pages in config.ROLE_PAGES.values():          # everyone gets Home and Messages
            self.assertEqual(pages[0], "home")
            self.assertIn("messages", pages)
        self.assertNotIn("admin", config.ROLE_PAGES[role])
        self.assertNotIn("send_email", config.ROLE_PAGES[role])
        self.assertIn("send_email", config.ROLE_PAGES[config.ROLE_RECEPTIONIST])
        self.assertIn("send_email", config.ROLE_PAGES[config.ROLE_MANAGER])
        self.assertIn("send_email", config.ROLE_PAGES[config.ROLE_WORKSHOP])
        self.assertNotIn("send_email", config.ROLE_PAGES[config.ROLE_ADMIN])
        self.assertIn("forgot_pin", config.PUBLIC_PAGES)

    def test_departments_are_separate_from_roles(self):
        self.assertIn("Accounting", config.DEPARTMENTS)
        self.assertIn("Sales", config.DEPARTMENTS)
        self.assertIn("National Service / Interns", config.DEPARTMENTS)
        self.assertNotIn("Accounting", config.ROLES)
        self.assertNotIn("Sales", config.ROLES)


if __name__ == "__main__":
    unittest.main()
