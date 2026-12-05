import unittest
from official_contact_change_monitor import is_role_address, normalized_host


class ContactMonitorTests(unittest.TestCase):
    def setUp(self):
        self.domains = {"lhv.ee"}

    def test_accepts_role_mailbox_on_approved_domain(self):
        self.assertTrue(is_role_address("press@lhv.ee", self.domains))
        self.assertTrue(is_role_address("investor.relations@lhv.ee", self.domains))

    def test_rejects_personal_mailbox(self):
        self.assertFalse(is_role_address("rain.lohmus@gmail.com", self.domains))

    def test_rejects_person_like_address(self):
        self.assertFalse(is_role_address("rain.lohmus@lhv.ee", self.domains))

    def test_rejects_unapproved_domain(self):
        self.assertFalse(is_role_address("press@example.net", self.domains))

    def test_normalizes_host(self):
        self.assertEqual(normalized_host("WWW.LHV.EE."), "lhv.ee")


if __name__ == "__main__":
    unittest.main()
