import base64
import io
import re

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class GiftGuardPolicy(models.Model):
    _name = "giftguard.policy"
    _description = "Organisation Gifting Policy"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "effective_date desc, id desc"

    name = fields.Char(string="Policy", required=True, tracking=True)
    organisation_id = fields.Many2one(
        "giftguard.organisation",
        string="Recipient Organisation",
        required=True,
        ondelete="restrict",
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        related="organisation_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    source_reference = fields.Char(
        required=True,
        help="Document reference or authorised source.",
    )
    owner_name = fields.Char(string="Policy Owner", required=True)
    effective_date = fields.Date(
        required=True,
        default=fields.Date.context_today,
    )
    review_date = fields.Date(required=True)
    document_file = fields.Binary(
        string="Policy Document",
        groups="giftguard_compliance.group_giftguard_manager",
    )
    document_filename = fields.Char(
        string="Document Filename",
        groups="giftguard_compliance.group_giftguard_manager",
    )
    extracted_text = fields.Text(
        readonly=True,
        groups="giftguard_compliance.group_giftguard_manager",
    )
    extraction_summary = fields.Text(
        readonly=True,
        groups="giftguard_compliance.group_giftguard_manager",
    )
    state = fields.Selection([
        ("draft", "Draft"), ("verified", "Verified"), ("expired", "Expired")
    ], default="draft", required=True, tracking=True)
    rule_ids = fields.One2many("giftguard.rule", "policy_id", string="Rules")
    version = fields.Integer(default=0, readonly=True, copy=False)

    @api.constrains("review_date", "effective_date")
    def _check_dates(self):
        for rec in self:
            if rec.review_date and rec.effective_date and rec.review_date < rec.effective_date:
                raise ValidationError(_("Review date cannot be before effective date."))

    @api.model_create_multi
    def create(self, vals_list):
        if any(
            vals.get("state", "draft") != "draft" or vals.get("version", 0) != 0
            for vals in vals_list
        ):
            raise UserError(_("Policies must be created as a new Draft version."))
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals or "version" in vals:
            raise UserError(_("Use the policy actions to change its state."))
        if self.filtered(lambda policy: policy.state != "draft"):
            raise UserError(_("Verified or expired policies cannot be changed."))
        return super().write(vals)

    def copy(self, default=None):
        default = dict(default or {})
        default.update({"state": "draft", "version": 0})
        return super().copy(default)

    def action_verify(self):
        for rec in self:
            if not self.env.user.has_group("giftguard_compliance.group_giftguard_manager"):
                raise UserError(_("Only GiftGuard managers can verify policies."))
            if rec.state != "draft":
                raise UserError(_("Only draft policies can be verified."))
            today = fields.Date.context_today(rec)
            if rec.effective_date > today or rec.review_date < today:
                raise UserError(
                    _("A policy can only be verified while it is within its effective dates.")
                )
            if not rec.rule_ids.filtered("active"):
                raise UserError(_("Add at least one active rule before verifying a policy."))
            if rec.rule_ids.filtered(
                lambda rule: rule.active
                and rule.rule_type == "annual_cumulative_limit"
                and rule.annual_period == "unspecified"
            ):
                raise UserError(_(
                    "Specify the annual period for each annual cumulative limit before verifying."
                ))
            super(GiftGuardPolicy, rec).write({
                "state": "verified",
                "version": rec.version + 1,
            })

    def action_create_new_version(self):
        self.ensure_one()
        if not self.env.user.has_group("giftguard_compliance.group_giftguard_manager"):
            raise UserError(_("Only GiftGuard managers can create policy versions."))
        if self.state == "draft":
            raise UserError(_("Create a new version from a verified or expired policy."))
        draft = self.copy({
            "name": _("%s (Draft)") % self.name,
            "state": "draft",
            "version": 0,
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("New Draft Policy Version"),
            "res_model": "giftguard.policy",
            "res_id": draft.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_refresh_candidate_rules(self):
        self.ensure_one()
        if not self.env.user.has_group("giftguard_compliance.group_giftguard_manager"):
            raise UserError(_("Only GiftGuard managers can refresh candidate rules."))
        if self.state != "draft":
            raise UserError(_("Candidate rules can only be refreshed on a Draft policy."))
        if not self.extracted_text:
            raise UserError(_("Extract the policy document before refreshing candidate rules."))
        candidate_rules, notes = self._extract_candidate_rules(self.extracted_text)
        self.rule_ids.unlink()
        for rule_values in candidate_rules:
            rule_values["policy_id"] = self.id
            self.env["giftguard.rule"].create(rule_values)
        self.write({
            "extraction_summary": "\n".join(notes) if notes else _(
                "Candidate rules extracted. Review each rule against the original policy before verification."
            ),
        })
        return True

    def action_extract_document(self):
        self.ensure_one()
        if not self.env.user.has_group("giftguard_compliance.group_giftguard_manager"):
            raise UserError(_("Only GiftGuard managers can extract policy documents."))
        if self.state != "draft":
            raise UserError(_("Policy documents can only be extracted into a Draft policy."))
        if not self.document_file or not self.document_filename:
            raise UserError(_("Upload a PDF or text policy document first."))
        if self.extracted_text:
            raise UserError(_("This document was already extracted. Create a new Draft policy to import it again."))

        try:
            raw = base64.b64decode(self.document_file)
        except (ValueError, TypeError):
            raise UserError(_("The uploaded document could not be decoded."))
        if len(raw) > 5 * 1024 * 1024:
            raise UserError(_("Policy documents must be 5 MB or smaller."))

        extension = self.document_filename.rsplit(".", 1)[-1].lower()
        try:
            if extension == "pdf":
                from PyPDF2 import PdfReader

                reader = PdfReader(io.BytesIO(raw))
                if reader.is_encrypted:
                    raise UserError(_("Password-protected PDFs are not supported."))
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
            elif extension == "txt":
                text = raw.decode("utf-8-sig")
            else:
                raise UserError(_("Upload a searchable PDF or a UTF-8 text file."))
        except UserError:
            raise
        except Exception as exc:
            raise UserError(_("Could not read this document: %s") % str(exc))

        text = re.sub(r"[ \t]+", " ", text).strip()
        if not text:
            raise UserError(_(
                "No selectable text was found. Scanned PDFs need OCR before they can be imported."
            ))
        if len(text) > 200000:
            text = text[:200000]

        candidate_rules, notes = self._extract_candidate_rules(text)
        self.write({
            "extracted_text": text,
            "extraction_summary": "\n".join(notes) if notes else _(
                "Candidate rules extracted. Review each rule against the original policy before verification."
            ),
        })
        for rule_values in candidate_rules:
            rule_values["policy_id"] = self.id
            self.env["giftguard.rule"].create(rule_values)
        return {
            "policy_id": self.id,
            "candidate_rule_count": len(candidate_rules),
            "summary": self.extraction_summary,
        }

    def _extract_candidate_rules(self, text):
        self.ensure_one()
        rules = []
        notes = []
        company_currency = self.organisation_id.company_id.currency_id
        matching_text = re.sub(r"\s+", " ", text)

        def amount_from(pattern):
            token = re.compile(
                r"(?:(INR|USD|EUR|GBP|CAD|AUD)\s*)?([₹$€£])?\s*"
                r"([0-9][0-9,]*(?:\.\d{1,2})?)\s*(INR|USD|EUR|GBP|CAD|AUD)?",
                re.IGNORECASE,
            )
            candidates = []
            for trigger in re.finditer(pattern, matching_text, re.IGNORECASE):
                region = matching_text[trigger.end():trigger.end() + 400]
                for match in token.finditer(region):
                    groups = match.groups()
                    prefix = region[:match.start()]
                    if re.search(
                        r"\b(?:section|clause|article|paragraph)\s*"
                        r"(?:no\.?\s*)?\d+(?:\.\d+)*\.?\s*$",
                        prefix,
                        re.IGNORECASE,
                    ):
                        continue
                    currency_code = groups[0] or groups[3]
                    symbol = groups[1]
                    if not currency_code and not symbol and match.start() > 45:
                        continue
                    amount = float(groups[2].replace(",", ""))
                    currency = self.env["res.currency"].search(
                        [("name", "=", currency_code.upper())], limit=1
                    ) if currency_code else company_currency
                    if not currency:
                        notes.append(_("A currency in the document was not configured; the organisation currency was used."))
                        currency = company_currency
                    elif symbol and not currency_code:
                        notes.append(_("A currency symbol was ambiguous; the organisation currency was used."))
                        currency = company_currency
                    direction_context = matching_text[
                        max(0, trigger.start() - 180):trigger.start()
                    ]
                    period_context = matching_text[
                        max(0, trigger.start() - 180):min(
                            len(matching_text),
                            trigger.end() + match.end() + 40,
                        )
                    ]
                    direction_matches = list(re.finditer(
                        r"\b(receiv\w*|giv\w*)\b",
                        direction_context,
                        re.IGNORECASE,
                    ))
                    direction = "both"
                    if direction_matches:
                        direction_word = direction_matches[-1].group(1).lower()
                        direction = (
                            "receiving" if direction_word.startswith("receiv")
                            else "giving"
                        )
                    if re.search(r"\bcalendar\s+year\b", period_context, re.IGNORECASE):
                        annual_period = "calendar_year"
                    elif re.search(
                        r"\b(?:financial|fiscal)\s+year\b",
                        period_context,
                        re.IGNORECASE,
                    ):
                        annual_period = "company_fiscal_year"
                    elif re.search(
                        r"\b(?:per\s+(?:year|annum)|annually|annual|yearly)\b",
                        period_context,
                        re.IGNORECASE,
                    ):
                        annual_period = "unspecified"
                    else:
                        annual_period = False
                    candidates.append({
                        "currency": currency,
                        "amount": amount,
                        "direction": direction,
                        "annual_period": annual_period,
                    })
                    break
            return candidates

        amount_rules = [
            (
                r"(?:max(?:imum)?\s+(?:gift\s+)?value|gift\s+(?:value\s+)?(?:limit|cap)|not\s+to\s+exceed|(?:shall|must)\s+not\s+exceed|cap(?:ped)?\s+at)",
                "max_value",
                _("Maximum gift value extracted from document"),
            ),
            (
                r"(?:approval\s+threshold|pre[- ]approval\s+threshold|approval\s+required\s+(?:for\s+)?(?:gifts?\s+)?above|requires?\s+(?:prior\s+)?approval\s+(?:for\s+)?(?:gifts?\s+)?above)",
                "approval_threshold",
                _("Approval threshold extracted from document"),
            ),
        ]
        for pattern, rule_type, description in amount_rules:
            parsed_candidates = amount_from(pattern)
            for parsed in parsed_candidates:
                currency = parsed["currency"]
                amount = parsed["amount"]
                candidate_type = rule_type
                values = {
                    "rule_type": candidate_type,
                    "currency_id": currency.id,
                    "amount": amount,
                    "description": description,
                }
                if parsed["annual_period"]:
                    values.update({
                        "rule_type": "annual_cumulative_limit",
                        "direction_scope": parsed["direction"],
                        "annual_period": parsed["annual_period"],
                    })
                rules.append(values)
                if values["rule_type"] == "annual_cumulative_limit":
                    notes.append(_(
                        "Annual amount wording was found. Confirm the direction, amount, "
                        "and annual period against the source before verification."
                    ))

        category_terms = {
            "alcohol": r"alcohol(?:ic beverages)?",
            "cash": r"cash(?!\s+equivalents?)",
            "gift cards": r"gift cards?",
            "entertainment": r"entertainment",
            "jewellery": r"(?:jewellery|jewelry)",
            "clothes": r"clothes?|apparel|garments?",
            "cash equivalents": r"cash equivalents?",
            "charity donations": (
                r"(?:charity|charitable)\s+donations?"
                r"|donations?\s+to\s+(?:a\s+)?charit(?:y|able)"
            ),
        }
        for category, term in category_terms.items():
            prohibited = re.search(
                rf"(?:prohibit\w*|forbidden|not\s+allowed|must\s+not|may\s+not|"
                rf"avoid(?:ed)?|not\s+acceptable).{{0,100}}\b{term}\b"
                rf"|\b{term}\b.{{0,100}}(?:prohibit\w*|forbidden|not\s+allowed|"
                rf"avoid(?:ed)?|not\s+acceptable)",
                matching_text,
                re.IGNORECASE | re.DOTALL,
            )
            if prohibited:
                rules.append({
                    "rule_type": "prohibited_category",
                    "category": category,
                    "description": _("Prohibited category candidate extracted from document"),
                })

        restricted_words = r"restricted|prohibit\w*|forbidden|not\s+permitted|requires?\s+review"
        for stage in ("negotiation", "procurement", "tender"):
            if re.search(rf"\b{stage}\b.{{0,70}}(?:{restricted_words})|(?:{restricted_words}).{{0,70}}\b{stage}\b", matching_text, re.IGNORECASE | re.DOTALL):
                rules.append({
                    "rule_type": "deal_stage",
                    "deal_stage": stage,
                    "description": _("Restricted deal-stage candidate extracted from document"),
                })

        if re.search(
            r"\bgovernment\s+officials?\b.{0,180}\b(?:legal\s+approval|"
            r"approved\s+by\s+legal)\b"
            r"|\b(?:legal\s+approval|approved\s+by\s+legal)\b.{0,180}"
            r"\bgovernment\s+officials?\b",
            matching_text,
            re.IGNORECASE | re.DOTALL,
        ):
            rules.append({
                "rule_type": "legal_approval",
                "description": _("Government-official Legal approval candidate extracted from document"),
            })

        if (
            re.search(r"\b(?:tickets?|event\s+passes?)\b", matching_text, re.IGNORECASE)
            and re.search(r"\bmarketing\b", matching_text, re.IGNORECASE)
            and re.search(
                r"\b(?:attend(?:ance|s|ed|ing)?|part\s+of\s+the\s+events?)\b",
                matching_text,
                re.IGNORECASE,
            )
        ):
            rules.append({
                "rule_type": "event_workflow",
                "description": _("Event Marketing and attendance candidate extracted from document"),
            })

        if (
            re.search(r"\b(?:marriage|childbirth|birthday)\b", matching_text, re.IGNORECASE)
            and re.search(
                r"\b(?:not\s+(?:be\s+)?(?:considered|treated)\s+"
                r"(?:for\s+)?corporate|non[- ]corporate)\b",
                matching_text,
                re.IGNORECASE,
            )
        ):
            rules.append({
                "rule_type": "non_corporate_occasion",
                "description": _("Non-corporate occasion candidate extracted from document"),
            })

        if re.search(
            r"\bwithin\s+(?:5|five)\s+working\s+days?\b",
            matching_text,
            re.IGNORECASE,
        ) and re.search(r"\bdeclar(?:e|ed|ation)\b", matching_text, re.IGNORECASE):
            rules.append({
                "rule_type": "declaration_deadline",
                "period_days": 5,
                "description": _("Five-working-day declaration deadline candidate extracted from document"),
            })

        limit = re.search(
            r"(?:no\s+more\s+than|maximum|max(?:imum)?\s+of)\s*(\d+)\s+"
            r"(?:approved\s+)?(?:gifts?|requests?)\b.{0,50}?"
            r"(?:in|per|within)\s*(\d+)\s*(days?|weeks?|months?)",
            matching_text,
            re.IGNORECASE | re.DOTALL,
        )
        if limit:
            period = int(limit.group(2))
            unit = limit.group(3).lower()
            period_days = period * (7 if unit.startswith("week") else 30 if unit.startswith("month") else 1)
            rules.append({
                "rule_type": "recipient_limit",
                "max_sends": int(limit.group(1)),
                "period_days": period_days,
                "description": _("Recipient request limit candidate extracted from document"),
            })

        if not rules:
            notes.append(_("No supported rules were confidently extracted. Add rules manually from the original policy."))
        else:
            notes.append(_("Extracted rules are candidates only. Confirm them against the source document before verifying this policy."))
        return rules, notes

    def action_expire(self):
        for rec in self:
            if not self.env.user.has_group("giftguard_compliance.group_giftguard_manager"):
                raise UserError(_("Only GiftGuard managers can expire policies."))
            if rec.state != "verified":
                raise UserError(_("Only verified policies can be expired."))
            super(GiftGuardPolicy, rec).write({"state": "expired"})

