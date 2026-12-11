from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class GiftGuardRule(models.Model):
    _name = "giftguard.rule"
    _description = "Gift Compliance Rule"
    _order = "sequence, id"

    policy_id = fields.Many2one(
        "giftguard.policy",
        string="Policy",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        related="policy_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    sequence = fields.Integer(default=10, index=True)
    rule_type = fields.Selection([
        ("max_value", "Maximum gift value"),
        ("approval_threshold", "Approval threshold"),
        ("annual_cumulative_limit", "Annual cumulative value limit"),
        ("prohibited_category", "Prohibited category"),
        ("deal_stage", "Restricted deal stage"),
        ("recipient_limit", "Recipient rolling-period approved-request limit"),
        ("legal_approval", "Government-official Legal approval"),
        ("event_workflow", "Event ticket/pass workflow"),
        ("non_corporate_occasion", "Non-corporate occasion"),
        ("declaration_deadline", "Gift declaration deadline"),
    ], required=True)
    active = fields.Boolean(default=True)
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        help="Required for maximum-value, approval-threshold, and annual-limit rules.",
    )
    amount = fields.Monetary(
        currency_field="currency_id",
        help="Compared only when the request uses this same currency; annual limits sum approved requests.",
    )
    category = fields.Char(
        help="Use a controlled category vocabulary agreed with the policy owner."
    )
    deal_stage = fields.Char(string="Restricted Deal Stage")
    max_sends = fields.Integer(
        string="Maximum Approved Requests",
        help="Counts previously approved requests, not gifts confirmed as delivered.",
    )
    direction_scope = fields.Selection([
        ("both", "Giving and receiving"),
        ("giving", "Gifts given"),
        ("receiving", "Gifts received"),
    ], string="Direction", default="both", required=True,
        help="Applies to annual cumulative-value rules only.")
    annual_period = fields.Selection([
        ("company_fiscal_year", "Company financial year"),
        ("calendar_year", "Calendar year"),
        ("unspecified", "Not specified by policy"),
    ], string="Annual Period", default="company_fiscal_year", required=True,
        help="Choose the period stated by the policy. Unspecified periods cannot be verified.")
    period_days = fields.Integer(
        string="Rolling Period (Days)",
        default=30,
        help="Used by recipient request limits and declaration-deadline rules.",
    )
    description = fields.Char(required=True)

    @api.onchange("rule_type")
    def _onchange_rule_type(self):
        for rule in self:
            if rule.rule_type == "declaration_deadline":
                rule.period_days = 5

    @api.constrains(
        "rule_type",
        "currency_id",
        "amount",
        "category",
        "deal_stage",
        "max_sends",
        "period_days",
    )
    def _check_rule_configuration(self):
        for rule in self:
            if rule.rule_type in (
                "max_value",
                "approval_threshold",
                "annual_cumulative_limit",
            ):
                if not rule.currency_id:
                    raise ValidationError(
                        _("Amount rules require a currency.")
                    )
                if rule.amount < 0:
                    raise ValidationError(_("Rule amounts cannot be negative."))
            elif rule.rule_type == "prohibited_category" and (
                not rule.category or not rule.category.strip()
            ):
                raise ValidationError(
                    _("A prohibited-category rule requires a category.")
                )
            elif rule.rule_type == "deal_stage" and (
                not rule.deal_stage or not rule.deal_stage.strip()
            ):
                raise ValidationError(
                    _("A deal-stage rule requires a deal stage.")
                )
            elif rule.rule_type == "recipient_limit":
                if rule.max_sends <= 0 or rule.period_days <= 0:
                    raise ValidationError(
                        _("Recipient limits require positive request and period limits.")
                    )
            elif rule.rule_type == "declaration_deadline" and rule.period_days <= 0:
                raise ValidationError(
                    _("Declaration deadlines require a positive number of working days.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            if (
                vals.get("rule_type") == "declaration_deadline"
                and "period_days" not in vals
            ):
                vals["period_days"] = 5
        policy_ids = [vals.get("policy_id") for vals in vals_list if vals.get("policy_id")]
        policies = self.env["giftguard.policy"].browse(policy_ids)
        if policies.filtered(lambda policy: policy.state != "draft"):
            raise ValidationError(_("Rules can only be added to draft policies."))
        return super().create(vals_list)

    def write(self, vals):
        policy = self.mapped("policy_id")
        if "policy_id" in vals:
            policy |= self.env["giftguard.policy"].browse(vals["policy_id"])
        if policy.filtered(lambda item: item.state != "draft"):
            raise ValidationError(_("Rules on verified or expired policies cannot be changed."))
        return super().write(vals)

