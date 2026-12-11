import re

from odoo import Command, _, http
from odoo.exceptions import UserError
from odoo.http import request


_LOGIN_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class GiftGuardRegistration(http.Controller):
    @http.route(
        "/giftguard/v1/csrf-token",
        type="json",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def csrf_token(self):
        return {"token": request.csrf_token()}

    @http.route(
        "/giftguard/v1/register",
        type="json",
        auth="public",
        methods=["POST"],
        csrf=True,
    )
    def register(
        self,
        role=None,
        name=None,
        email=None,
        login=None,
        password=None,
        confirm_password=None,
        **kwargs,
    ):
        if role not in ("client", "admin"):
            raise UserError(_("Choose a valid account type."))
        if not all(
            isinstance(value, str)
            for value in (name, email, login, password, confirm_password)
        ):
            raise UserError(_("Complete every registration field."))

        name = name.strip()
        email = email.strip().lower()
        login = login.strip().lower()
        if not name or len(name) > 120:
            raise UserError(_("Enter a name of 1 to 120 characters."))
        if len(email) > 254 or not _EMAIL_PATTERN.fullmatch(email):
            raise UserError(_("Enter a valid email address."))
        if not _LOGIN_PATTERN.fullmatch(login):
            raise UserError(
                _("Username must be 3 to 64 characters and use letters, numbers, dots, underscores, or hyphens.")
            )
        if len(password) < 12:
            raise UserError(_("Password must be at least 12 characters."))
        if password != confirm_password:
            raise UserError(_("The password confirmation does not match."))

        Users = request.env["res.users"].sudo()
        if Users.search_count([("login", "ilike", login)]):
            raise UserError(_("This username is unavailable. Try another or contact the administrator."))

        group_xmlid = (
            "giftguard_compliance.group_giftguard_user"
            if role == "client"
            else "giftguard_compliance.group_giftguard_manager"
        )
        user = Users.with_context(no_reset_password=True).create({
            "name": name,
            "login": login,
            "email": email,
            "password": password,
            "active": role == "client",
            "groups_id": [Command.set([request.env.ref(group_xmlid).id])],
            "company_id": request.env.company.id,
            "company_ids": [Command.set([request.env.company.id])],
        })

        if role == "admin":
            request.env["giftguard.registration.request"].sudo().create({
                "name": _("Admin access request: %s") % login,
                "applicant_name": name,
                "email": email,
                "login": login,
                "user_id": user.id,
            })
            return {"status": "pending"}
        return {"status": "active"}
