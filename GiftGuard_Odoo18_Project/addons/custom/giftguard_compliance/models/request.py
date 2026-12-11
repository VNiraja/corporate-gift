from datetime import datetime, time, timedelta

import pytz
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class GiftGuardRequest(models.Model):
    _name = "giftguard.request"
    _description = "Gift Compliance Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="Reference",
        default=lambda self: _("New"),
        readonly=True,
        copy=False,
        index=True,
    )
    organisation_id = fields.Many2one(
        "giftguard.organisation",
        string="Recipient Organisation",
        required=True,
        ondelete="restrict",
        index=True,
    )
    company_id = fields.Many2one(
        related="organisation_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    policy_id = fields.Many2one(
        "giftguard.policy",
        readonly=True,
        ondelete="restrict",
        index=True,
        copy=False,
    )
    recipient_ref = fields.Char(
        required=True,
        index=True,
        help="Use a pseudonymous or customer-side reference where possible.",
    )
    recipient_email = fields.Char(
        help="Only retain if needed for the agreed workflow."
    )
    gift_description = fields.Char(required=True)
    category = fields.Char(required=True, index=True)
    gift_direction = fields.Selection([
        ("giving", "Gift Given"),
        ("receiving", "Gift Received"),
    ])
    gift_purpose = fields.Selection([
        ("corporate", "Corporate"),
        ("marriage", "Marriage"),
        ("childbirth", "Childbirth"),
        ("birthday", "Birthday"),
    ])
    recipient_type = fields.Selection([
        ("individual", "Individual"),
        ("government_official", "Government Official"),
    ])
    gift_type = fields.Selection([
        ("gift", "Other Gift"),
        ("ticket", "Ticket"),
        ("event_pass", "Event Pass"),
    ])
    legal_approval = fields.Selection([
        ("approved", "Legal Approval Recorded"),
        ("rejected", "Legal Approval Rejected"),
    ], tracking=True)
    marketing_approval = fields.Selection([
        ("approved", "Marketing Approved"),
        ("rejected", "Marketing Rejected"),
    ], tracking=True)
    associate_attending = fields.Selection([
        ("yes", "Associate Attending"),
        ("no", "Associate Not Attending"),
    ], tracking=True)
    gift_date = fields.Date()
    amount = fields.Monetary(
        required=True,
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        "res.currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    deal_stage = fields.Char()
    status = fields.Selection([
        ("draft", "Draft"), ("approved", "Approved"),
        ("blocked", "Blocked"), ("review_required", "Review Required"),
        ("rejected", "Rejected"),
    ], default="draft", tracking=True, readonly=True, copy=False)
    decision_reason = fields.Text(readonly=True, tracking=True, copy=False)
    policy_version = fields.Integer(readonly=True, copy=False)
    evaluated_at = fields.Datetime(readonly=True, tracking=True, copy=False)
    reviewer_id = fields.Many2one("res.users", readonly=True, tracking=True, copy=False)
    reviewer_note = fields.Text(copy=False)
    correction_note = fields.Text(copy=False)
    corrected_by = fields.Many2one("res.users", readonly=True, copy=False)
    corrected_at = fields.Datetime(readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        decision_fields = {
            "policy_id",
            "decision_reason",
            "policy_version",
            "evaluated_at",
            "reviewer_id",
            "reviewer_note",
            "correction_note",
            "corrected_by",
            "corrected_at",
        }
        approval_fact_fields = {
            "legal_approval",
            "marketing_approval",
            "associate_attending",
        }
        if (
            not self.env.user.has_group("giftguard_compliance.group_giftguard_reviewer")
            and not self.env.su
            and any(
                vals.get(field)
                for vals in vals_list
                for field in approval_fact_fields
            )
        ):
            raise UserError(_("Only compliance reviewers can record approval evidence."))
        for vals in vals_list:
            if vals.get("status") not in (None, False, "", "draft") or any(
                vals.get(field) not in (None, False, "", 0)
                for field in decision_fields
            ):
                raise UserError(_("Requests must be created in Draft state."))
            for field in decision_fields:
                vals.pop(field, None)
            vals.pop("status", None)
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("giftguard.request") or _("New")
        return super().create(vals_list)

    def write(self, vals):
        protected_fields = {
            "status",
            "policy_id",
            "decision_reason",
            "policy_version",
            "evaluated_at",
            "reviewer_id",
            "corrected_by",
            "corrected_at",
        }
        if protected_fields.intersection(vals):
            raise UserError(_("Use the request actions to record a compliance decision."))
        if "reviewer_note" in vals:
            if not self.env.user.has_group("giftguard_compliance.group_giftguard_reviewer"):
                raise UserError(_("Only compliance reviewers can update reviewer notes."))
            if self.filtered(lambda record: record.status != "review_required"):
                raise UserError(_("Reviewer notes can only be changed on requests under review."))
        if "correction_note" in vals:
            if not self.env.user.has_group("giftguard_compliance.group_giftguard_reviewer"):
                raise UserError(_("Only compliance reviewers can update correction notes."))
            if self.filtered(
                lambda record: record.status != "approved" or record.corrected_at
            ):
                raise UserError(
                    _("Correction notes can only be entered for approved requests not yet corrected.")
                )
        approval_fact_fields = {
            "legal_approval",
            "marketing_approval",
            "associate_attending",
        }
        changed_approval_facts = approval_fact_fields.intersection(vals)
        if changed_approval_facts and not self.env.user.has_group(
            "giftguard_compliance.group_giftguard_reviewer"
        ):
            raise UserError(_("Only compliance reviewers can update approval evidence."))
        if changed_approval_facts and self.filtered(
            lambda record: record.status not in ("draft", "review_required")
        ):
            raise UserError(_("Approval facts can only be updated on draft or review-required requests."))
        input_fields = {
            "organisation_id",
            "recipient_ref",
            "recipient_email",
            "gift_description",
            "category",
            "gift_direction",
            "gift_purpose",
            "recipient_type",
            "gift_type",
            "gift_date",
            "amount",
            "currency_id",
            "deal_stage",
        }
        if input_fields.intersection(vals) and self.filtered(
            lambda record: record.status != "draft"
        ):
            raise UserError(_("An evaluated request cannot be changed."))
        return super().write(vals)

    @api.constrains("amount")
    def _check_amount(self):
        for rec in self:
            if rec.amount < 0:
                raise ValidationError(_("Gift amount cannot be negative."))

    @api.constrains("recipient_ref", "gift_description", "category")
    def _check_required_text(self):
        for rec in self:
            if any(
                not value or not value.strip()
                for value in (rec.recipient_ref, rec.gift_description, rec.category)
            ):
                raise ValidationError(
                    _("Recipient reference, gift description, and category cannot be empty.")
                )

    def action_evaluate(self):
        for rec in self:
            if rec.status != "draft":
                raise UserError(_("Only draft requests can be evaluated."))
            result = rec._evaluate()
            super(GiftGuardRequest, rec).write({
                "policy_id": result.get("policy_id"),
                "status": result["status"],
                "decision_reason": result["reason"],
                "policy_version": result.get("version", 0),
                "evaluated_at": fields.Datetime.now(),
            })
            rec.sudo().message_post(
                body=_("Compliance decision: %(status)s. %(reason)s")
                % {"status": result["status"], "reason": result["reason"]},
                author_id=self.env.user.partner_id.id,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )
        return True

    @staticmethod
    def _normalise_category(value):
        return " ".join((value or "").split()).casefold()

    @staticmethod
    def _fiscal_year_dates(company, on_date):
        month = company.giftguard_fiscal_year_start_month
        day = company.giftguard_fiscal_year_start_day
        if not month or not day:
            return None
        month = int(month)
        try:
            current_start = on_date.replace(
                year=on_date.year,
                month=month,
                day=day,
            )
        except ValueError:
            return None
        if on_date < current_start:
            start = current_start.replace(year=current_start.year - 1)
        else:
            start = current_start
        try:
            next_start = start.replace(year=start.year + 1)
        except ValueError:
            return None
        return start, next_start - timedelta(days=1)

    @staticmethod
    def _local_midnight_as_utc(calendar, on_date):
        timezone = pytz.timezone(calendar.tz or "UTC")
        local_midnight = timezone.localize(datetime.combine(on_date, time.min))
        return local_midnight.astimezone(pytz.UTC)

    @staticmethod
    def _working_days_between(calendar, first_date, last_date):
        if first_date > last_date:
            return 0
        timezone = pytz.timezone(calendar.tz or "UTC")
        start = GiftGuardRequest._local_midnight_as_utc(calendar, first_date)
        end = GiftGuardRequest._local_midnight_as_utc(
            calendar, last_date + timedelta(days=1)
        )
        interval_groups = calendar._work_intervals_batch(
            start,
            end,
            tz=timezone,
            compute_leaves=True,
        )
        working_dates = set()
        for intervals in interval_groups.values():
            for interval_start, interval_end, _metadata in intervals:
                if interval_start.tzinfo is None:
                    interval_start = pytz.UTC.localize(interval_start)
                if interval_end.tzinfo is None:
                    interval_end = pytz.UTC.localize(interval_end)
                interval_start = interval_start.astimezone(timezone)
                interval_end = interval_end.astimezone(timezone)
                current_date = max(first_date, interval_start.date())
                interval_last_date = min(last_date, interval_end.date())
                while current_date <= interval_last_date:
                    day_start = timezone.localize(
                        datetime.combine(current_date, time.min)
                    )
                    day_end = timezone.localize(
                        datetime.combine(current_date + timedelta(days=1), time.min)
                    )
                    if interval_start < day_end and interval_end > day_start:
                        working_dates.add(current_date)
                    current_date += timedelta(days=1)
        return len(working_dates)

    def _evaluate(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        if not self.organisation_id.active:
            return {
                "status": "review_required",
                "reason": "Recipient organisation is inactive; compliance owner review required.",
            }
        policy = self.env["giftguard.policy"].search([
            ("organisation_id", "=", self.organisation_id.id),
            ("state", "=", "verified"),
            ("effective_date", "<=", today),
            ("review_date", ">=", today),
        ], order="effective_date desc, id desc", limit=1)

        if not policy:
            return {
                "status": "review_required",
                "reason": "No current verified policy is available; compliance owner review required.",
            }

        prohibited = []
        blocked = []
        review = []
        excluded = []
        company = self.organisation_id.company_id
        rules = policy.rule_ids.filtered("active").sorted(
            key=lambda item: (item.sequence, item.id)
        )
        rule_types = set(rules.mapped("rule_type"))
        annual_limit_configured = "annual_cumulative_limit" in rule_types
        purpose_required = annual_limit_configured or "non_corporate_occasion" in rule_types
        corporate_gift = True

        if purpose_required:
            if not self.gift_purpose:
                review.append("Gift purpose is missing; confirm whether this is a corporate gift.")
                corporate_gift = False
            elif self.gift_purpose != "corporate":
                excluded.append(
                    "This gift is for a personal occasion and is not treated as a corporate gift by this policy."
                )
                corporate_gift = False
        if annual_limit_configured and corporate_gift and not self.gift_direction:
            review.append("Gift direction is missing; giving and receiving limits cannot be distinguished.")
        if annual_limit_configured and corporate_gift and not self.gift_date:
            review.append("Gift date is missing; the annual policy period cannot be determined.")
        if corporate_gift and "legal_approval" in rule_types:
            if not self.recipient_type:
                review.append("Recipient type is missing; government-official status must be confirmed.")
            elif self.recipient_type == "government_official":
                if self.legal_approval != "approved":
                    if self.legal_approval == "rejected":
                        blocked.append("Legal approval was rejected for a gift to a government official.")
                    else:
                        review.append("Gifts to government officials require Legal approval.")
        if corporate_gift and "event_workflow" in rule_types:
            if not self.gift_type:
                review.append("Gift type is missing; confirm whether this is a ticket or event pass.")
            elif self.gift_type in ("ticket", "event_pass"):
                if self.marketing_approval == "rejected":
                    blocked.append("Marketing rejected this event gift.")
                elif self.marketing_approval != "approved":
                    review.append("Marketing approval is missing or not approved for this event gift.")
                if self.associate_attending == "no":
                    blocked.append("An associate of the sending company will not attend the event.")
                elif self.associate_attending != "yes":
                    review.append("An associate of the sending company must attend the event.")

        for rule in rules.filtered(lambda item: item.rule_type == "declaration_deadline"):
            if not self.gift_date:
                review.append("Gift date is missing; the declaration deadline cannot be verified.")
                continue
            calendar = company.giftguard_work_calendar_id
            if not calendar:
                review.append("Company work calendar is not configured; declaration timing requires review.")
                continue
            declared_at = self.create_date or fields.Datetime.now()
            if declared_at.tzinfo is None:
                declared_at = pytz.UTC.localize(declared_at)
            declared_date = declared_at.astimezone(
                pytz.timezone(calendar.tz or "UTC")
            ).date()
            if declared_date > self.gift_date:
                working_days = self._working_days_between(
                    calendar,
                    self.gift_date + timedelta(days=1),
                    declared_date,
                )
                if working_days > rule.period_days:
                    review.append(
                        f"Gift was declared more than {rule.period_days} company working days after it was given."
                    )

        for rule in rules:
            if rule.rule_type == "prohibited_category":
                if self._normalise_category(rule.category) == self._normalise_category(self.category):
                    prohibited.append(f"Gift category '{self.category}' is prohibited.")
                continue

            if not corporate_gift:
                continue

            if rule.rule_type == "max_value":
                if rule.currency_id != self.currency_id:
                    review.append("Currency conversion is not configured; value rule requires manual review.")
                elif self.currency_id.compare_amounts(self.amount, rule.amount) > 0:
                    blocked.append(
                        f"Gift value {self.amount:.2f} exceeds maximum {rule.amount:.2f} "
                        f"{rule.currency_id.name}."
                    )
            elif rule.rule_type == "approval_threshold":
                if rule.currency_id != self.currency_id:
                    review.append("Currency conversion is not configured for approval threshold.")
                elif self.currency_id.compare_amounts(self.amount, rule.amount) > 0:
                    review.append(
                        f"Gift exceeds approval threshold {rule.amount:.2f} "
                        f"{rule.currency_id.name}; reviewer approval required."
                    )
            elif rule.rule_type == "annual_cumulative_limit":
                if rule.direction_scope not in ("both", self.gift_direction):
                    continue
                if not self.gift_direction:
                    continue
                if rule.currency_id != self.currency_id:
                    review.append(
                        "Currency conversion is not configured for the annual cumulative limit."
                    )
                    continue
                if not self.gift_date:
                    continue
                if rule.annual_period == "unspecified":
                    review.append(
                        "The annual limit period is unspecified in this policy; policy-owner review is required."
                    )
                    continue
                if rule.annual_period == "calendar_year":
                    period_start = self.gift_date.replace(month=1, day=1)
                    period_name = "calendar year"
                else:
                    fiscal_year = self._fiscal_year_dates(company, self.gift_date)
                    if not fiscal_year:
                        review.append(
                            "Company GiftGuard fiscal-year start is not configured; annual limit requires review."
                        )
                        continue
                    period_start, _period_end = fiscal_year
                    period_name = "company financial year"
                previous_domain = [
                    ("company_id", "=", company.id),
                    ("organisation_id", "=", self.organisation_id.id),
                    ("recipient_ref", "=", self.recipient_ref),
                    ("gift_direction", "=", self.gift_direction),
                    ("gift_purpose", "=", "corporate"),
                    ("gift_date", ">=", period_start),
                    ("gift_date", "<=", self.gift_date),
                    ("status", "=", "approved"),
                    ("id", "!=", self.id),
                ]
                previous = self.sudo().search(previous_domain)
                if any(request.currency_id != rule.currency_id for request in previous):
                    review.append(
                        "A prior approved gift uses a different currency; annual total requires manual review."
                    )
                    continue
                unknown_previous = self.sudo().search_count([
                    ("company_id", "=", company.id),
                    ("organisation_id", "=", self.organisation_id.id),
                    ("recipient_ref", "=", self.recipient_ref),
                    ("status", "=", "approved"),
                    ("id", "!=", self.id),
                    "|",
                    "|",
                    ("gift_date", "=", False),
                    ("gift_direction", "=", False),
                    ("gift_purpose", "=", False),
                ])
                if unknown_previous:
                    review.append(
                        "A prior approved request lacks gift date, direction, or purpose; annual total requires manual review."
                    )
                    continue
                previous_total = sum(previous.mapped("amount"))
                cumulative_total = previous_total + self.amount
                if self.currency_id.compare_amounts(cumulative_total, rule.amount) > 0:
                    review.append(
                        f"Annual approved gifts would total {cumulative_total:.2f} "
                        f"{rule.currency_id.name}, exceeding the {rule.amount:.2f} limit; "
                        f"prior approval is required for this {period_name}."
                    )
            elif rule.rule_type == "deal_stage":
                if not self.deal_stage:
                    review.append("Deal stage is missing; the restricted-stage rule requires manual review.")
                elif self._normalise_category(self.deal_stage) == self._normalise_category(rule.deal_stage):
                    review.append(f"Deal stage '{self.deal_stage}' requires compliance review.")
            elif rule.rule_type == "recipient_limit":
                since = fields.Datetime.now() - timedelta(days=rule.period_days)
                count = self.search_count([
                    ("id", "!=", self.id),
                    ("organisation_id", "=", self.organisation_id.id),
                    ("recipient_ref", "=", self.recipient_ref),
                    ("create_date", ">=", since),
                    ("status", "=", "approved"),
                ])
                if count >= rule.max_sends:
                    blocked.append(
                        f"Recipient approved-request limit reached: "
                        f"{rule.max_sends} in {rule.period_days} days."
                    )

        if prohibited:
            status, reason = "blocked", " ".join(prohibited)
        elif blocked:
            status, reason = "blocked", " ".join(blocked)
        elif review:
            status, reason = "review_required", " ".join(review)
        elif excluded:
            status, reason = "approved", " ".join(excluded)
        else:
            status, reason = "approved", "All configured rules passed."
        return {
            "status": status,
            "reason": reason,
            "policy_id": policy.id,
            "version": policy.version,
        }

    def action_approve_review(self):
        for rec in self:
            if not self.env.user.has_group("giftguard_compliance.group_giftguard_reviewer"):
                raise UserError(_("Only compliance reviewers can approve requests."))
            if rec.status != "review_required":
                raise UserError(_("Only review-required requests can be approved."))
            if not rec.reviewer_note or not rec.reviewer_note.strip():
                raise UserError(_("Enter a reviewer note before approving this request."))
            active_policy_rules = rec.policy_id.rule_ids.filtered("active")
            active_rule_types = set(active_policy_rules.mapped("rule_type"))
            if (
                "legal_approval" in active_rule_types
                and rec.recipient_type == "government_official"
                and rec.legal_approval != "approved"
            ):
                raise UserError(_("Record confirmed Legal approval before approving this request."))
            if (
                "event_workflow" in active_rule_types
                and rec.gift_type in ("ticket", "event_pass")
            ):
                if rec.marketing_approval != "approved":
                    raise UserError(_("Record confirmed Marketing approval before approving this request."))
                if rec.associate_attending != "yes":
                    raise UserError(_("Confirm a Tech Mahindra associate will attend before approving this request."))
            super(GiftGuardRequest, rec).write({
                "status": "approved",
                "reviewer_id": self.env.user.id,
            })
            rec.sudo().message_post(
                body=_("Approved by %s. %s") % (self.env.user.name, rec.reviewer_note or ""),
                author_id=self.env.user.partner_id.id,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )

    def action_reject_review(self):
        for rec in self:
            if not self.env.user.has_group("giftguard_compliance.group_giftguard_reviewer"):
                raise UserError(_("Only compliance reviewers can reject requests."))
            if rec.status != "review_required":
                raise UserError(_("Only review-required requests can be rejected."))
            if not rec.reviewer_note or not rec.reviewer_note.strip():
                raise UserError(_("Enter a reviewer note before rejecting this request."))
            super(GiftGuardRequest, rec).write({
                "status": "rejected",
                "reviewer_id": self.env.user.id,
            })
            rec.sudo().message_post(
                body=_("Rejected by %s. %s") % (self.env.user.name, rec.reviewer_note or ""),
                author_id=self.env.user.partner_id.id,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )

    def action_correct_approved_rejection(self):
        for rec in self:
            if not self.env.user.has_group("giftguard_compliance.group_giftguard_reviewer"):
                raise UserError(_("Only compliance reviewers can correct approved requests."))
            if rec.status != "approved" or rec.corrected_at:
                raise UserError(_("Only approved, uncorrected requests can be corrected."))
            if not rec.correction_note or not rec.correction_note.strip():
                raise UserError(_("Enter a correction note before rejecting this approved request."))
            super(GiftGuardRequest, rec).write({
                "status": "rejected",
                "corrected_by": self.env.user.id,
                "corrected_at": fields.Datetime.now(),
            })
            rec.sudo().message_post(
                body=_("Approval corrected to Rejected by %(reviewer)s. %(reason)s")
                % {
                    "reviewer": self.env.user.name,
                    "reason": rec.correction_note,
                },
                author_id=self.env.user.partner_id.id,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )
