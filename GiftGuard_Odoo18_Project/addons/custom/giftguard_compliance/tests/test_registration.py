from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestGiftGuardRegistration(TransactionCase):
    def setUp(self):
        super().setUp()
        self.manager_group = self.env.ref("giftguard_compliance.group_giftguard_manager")
        self.client_group = self.env.ref("giftguard_compliance.group_giftguard_user")
        self.env.user.groups_id |= self.manager_group

    def _registration_request(self):
        user = self.env["res.users"].sudo().create({
            "name": "Pending GiftGuard Manager",
            "login": "pending_giftguard_manager",
            "password": "Registration-Test-Password",
            "active": False,
            "groups_id": [(6, 0, [self.manager_group.id])],
            "company_id": self.env.company.id,
            "company_ids": [(6, 0, [self.env.company.id])],
        })
        registration = self.env["giftguard.registration.request"].sudo().create({
            "name": "Admin access request: pending_giftguard_manager",
            "applicant_name": "Pending GiftGuard Manager",
            "email": "pending@example.test",
            "login": "pending_giftguard_manager",
            "user_id": user.id,
        })
        return registration, user

    def test_approval_activates_manager_account(self):
        registration, user = self._registration_request()

        registration.action_approve()

        self.assertTrue(user.active)
        self.assertTrue(user.has_group("giftguard_compliance.group_giftguard_manager"))
        self.assertEqual(registration.state, "approved")
        self.assertEqual(registration.reviewed_by, self.env.user)

    def test_rejection_removes_inactive_account(self):
        registration, user = self._registration_request()

        registration.action_reject()

        self.assertEqual(registration.state, "rejected")
        self.assertFalse(user.exists())
        self.assertFalse(registration.user_id)

    def test_deleting_pending_registration_removes_inactive_account(self):
        registration, user = self._registration_request()

        registration.unlink()

        self.assertFalse(registration.exists())
        self.assertFalse(user.exists())

    def test_deleting_approved_registration_keeps_active_account(self):
        registration, user = self._registration_request()
        registration.action_approve()

        registration.unlink()

        self.assertFalse(registration.exists())
        self.assertTrue(user.exists())
        self.assertTrue(user.active)

    def test_client_cannot_approve_admin_registration(self):
        registration, _user = self._registration_request()
        client = self.env["res.users"].create({
            "name": "GiftGuard Client",
            "login": "giftguard_registration_client",
            "groups_id": [(6, 0, [self.client_group.id])],
            "company_id": self.env.company.id,
            "company_ids": [(6, 0, [self.env.company.id])],
        })

        with self.assertRaises(AccessError):
            registration.with_user(client).action_approve()
