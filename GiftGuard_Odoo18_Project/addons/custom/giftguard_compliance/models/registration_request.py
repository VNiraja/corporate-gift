from odoo import fields, models, _
from odoo.exceptions import AccessError, UserError


class GiftGuardRegistrationRequest(models.Model):
    _name = "giftguard.registration.request"
    _description = "GiftGuard Admin Registration Request"
    _order = "id desc"

    name = fields.Char(required=True, readonly=True, index=True)
    applicant_name = fields.Char(required=True, readonly=True)
    email = fields.Char(required=True, readonly=True)
    login = fields.Char(required=True, readonly=True, index=True)
    user_id = fields.Many2one("res.users", readonly=True, ondelete="set null")
    state = fields.Selection(
        [
            ("pending", "Pending Approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        default="pending",
        required=True,
        readonly=True,
        index=True,
    )
    reviewed_by = fields.Many2one("res.users", readonly=True)

    def write(self, vals):
        protected_fields = {
            "name",
            "applicant_name",
            "email",
            "login",
            "user_id",
            "state",
            "reviewed_by",
        }
        if protected_fields.intersection(vals):
            raise UserError(_("Registration requests can only be updated through the review actions."))
        return super().write(vals)

    def _check_manager(self):
        if not self.env.user.has_group("giftguard_compliance.group_giftguard_manager"):
            raise AccessError(_("Only GiftGuard managers can review admin registration requests."))

    def action_approve(self):
        self._check_manager()
        for registration in self:
            if registration.state != "pending":
                raise UserError(_("Only pending registration requests can be approved."))
            if not registration.user_id or registration.user_id.active:
                raise UserError(_("The pending account is missing or is already active."))
            registration.user_id.sudo().write({"active": True})
            super(GiftGuardRegistrationRequest, registration).write({
                "state": "approved",
                "reviewed_by": self.env.user.id,
            })

    def action_reject(self):
        self._check_manager()
        for registration in self:
            if registration.state != "pending":
                raise UserError(_("Only pending registration requests can be rejected."))
            pending_user = registration.user_id
            super(GiftGuardRegistrationRequest, registration).write({
                "state": "rejected",
                "reviewed_by": self.env.user.id,
            })
            if pending_user and not pending_user.active:
                pending_user.sudo().unlink()

    def unlink(self):
        pending_users = self.filtered(
            lambda registration: registration.state == "pending"
            and registration.user_id
            and not registration.user_id.active
        ).mapped("user_id")
        result = super().unlink()
        pending_users.sudo().unlink()
        return result
