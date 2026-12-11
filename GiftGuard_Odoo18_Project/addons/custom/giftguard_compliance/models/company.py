from datetime import date

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    giftguard_fiscal_year_start_month = fields.Selection(
        [(str(month), date(2000, month, 1).strftime("%B")) for month in range(1, 13)],
        string="GiftGuard Fiscal Year Start Month",
    )
    giftguard_fiscal_year_start_day = fields.Integer(
        string="GiftGuard Fiscal Year Start Day",
    )
    giftguard_work_calendar_id = fields.Many2one(
        "resource.calendar",
        string="GiftGuard Work Calendar",
        domain="[('company_id', 'in', [False, id])]",
        help="Used to count working days for GiftGuard declaration deadlines.",
    )

    @api.constrains(
        "giftguard_fiscal_year_start_month",
        "giftguard_fiscal_year_start_day",
        "giftguard_work_calendar_id",
    )
    def _check_giftguard_calendar_configuration(self):
        for company in self:
            month = company.giftguard_fiscal_year_start_month
            day = company.giftguard_fiscal_year_start_day
            if bool(month) != bool(day):
                raise ValidationError(
                    _("Set both the GiftGuard fiscal-year start month and day.")
                )
            if month and day:
                try:
                    date(2023, int(month), day)
                except (TypeError, ValueError):
                    raise ValidationError(
                        _("The GiftGuard fiscal-year start day is invalid for that month.")
                    )
            calendar = company.giftguard_work_calendar_id
            if (
                calendar
                and "company_id" in calendar._fields
                and calendar.company_id
                and calendar.company_id != company
            ):
                raise ValidationError(
                    _("The GiftGuard work calendar must belong to this company.")
                )
