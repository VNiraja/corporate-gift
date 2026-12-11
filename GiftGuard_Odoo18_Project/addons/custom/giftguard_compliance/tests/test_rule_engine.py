import json
from datetime import timedelta

from lxml import etree
from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestGiftGuardRuleEngine(TransactionCase):
    def setUp(self):
        super().setUp()
        self.env.user.groups_id |= self.env.ref(
            "giftguard_compliance.group_giftguard_manager"
        )
        self.calendar = self.env["resource.calendar"].create({
            "name": "GiftGuard Test Work Calendar",
            "company_id": self.env.company.id,
            "tz": "UTC",
            "attendance_ids": [
                (0, 0, {
                    "name": day_name,
                    "dayofweek": str(day),
                    "hour_from": 9,
                    "hour_to": 17,
                })
                for day, day_name in enumerate(
                    ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
                )
            ],
        })
        self.env.company.write({
            "giftguard_fiscal_year_start_month": "4",
            "giftguard_fiscal_year_start_day": 1,
            "giftguard_work_calendar_id": self.calendar.id,
        })
        self.org = self.env["giftguard.organisation"].create({
            "name": "Example Recipient Ltd",
            "policy_owner": "Compliance Team",
        })
        today = fields.Date.context_today(self.env.user)
        self.policy = self.env["giftguard.policy"].create({
            "name": "Gift Policy v1",
            "organisation_id": self.org.id,
            "source_reference": "Customer-approved test policy",
            "owner_name": "Compliance Team",
            "effective_date": fields.Date.to_string(today - timedelta(days=1)),
            "review_date": fields.Date.to_string(today + timedelta(days=365)),
        })
        self.policy.rule_ids = [(0, 0, {
            "rule_type": "max_value",
            "currency_id": self.env.company.currency_id.id,
            "amount": 3000,
            "description": "Maximum gift value",
        }), (0, 0, {
            "rule_type": "prohibited_category",
            "category": "alcohol",
            "description": "Alcohol is prohibited",
        }), (0, 0, {
            "rule_type": "recipient_limit",
            "max_sends": 2,
            "period_days": 30,
            "description": "Maximum two approved requests in 30 days",
        })]
        self.policy.action_verify()

    def _request(self, amount=1000, category="books", **values):
        request_values = {
            "organisation_id": self.org.id,
            "recipient_ref": "recipient-hash-001",
            "gift_description": "Demo gift",
            "category": category,
            "amount": amount,
            "currency_id": self.env.company.currency_id.id,
            "gift_direction": "giving",
            "gift_purpose": "corporate",
            "recipient_type": "individual",
            "gift_type": "gift",
            "gift_date": fields.Date.context_today(self.env.user),
        }
        request_values.update(values)
        return self.env["giftguard.request"].create(request_values)

    def _annual_policy(self):
        usd = self.env["res.currency"].search([("name", "=", "USD")], limit=1)
        self.assertTrue(usd, "USD must be configured for the policy tests.")
        organisation = self.env["giftguard.organisation"].create({
            "name": "Annual Limit Recipient",
            "policy_owner": "Compliance Team",
        })
        today = fields.Date.context_today(self.env.user)
        policy = self.env["giftguard.policy"].create({
            "name": "Annual Gift Policy",
            "organisation_id": organisation.id,
            "source_reference": "Customer-approved annual limit test policy",
            "owner_name": "Compliance Team",
            "effective_date": today - timedelta(days=1),
            "review_date": today + timedelta(days=365),
        })
        policy.rule_ids = [
            (0, 0, {
                "rule_type": "annual_cumulative_limit",
                "currency_id": usd.id,
                "amount": 100,
                "direction_scope": "both",
                "description": "Maximum USD 100 in approved gifts per company financial year.",
            }),
            (0, 0, {
                "rule_type": "approval_threshold",
                "currency_id": usd.id,
                "amount": 100,
                "description": "Gifts above USD 100 require prior approval.",
            }),
            *[
                (0, 0, {
                    "rule_type": "prohibited_category",
                    "category": category,
                    "description": f"{category} gifts are prohibited.",
                })
                for category in (
                    "Jewellery",
                    "Clothes",
                    "Cash",
                    "Cash equivalents",
                    "Charity donations",
                )
            ],
            (0, 0, {
                "rule_type": "legal_approval",
                "description": "Government officials require Legal approval.",
            }),
            (0, 0, {
                "rule_type": "event_workflow",
                "description": "Events require Marketing approval and attendance.",
            }),
            (0, 0, {
                "rule_type": "non_corporate_occasion",
                "description": "Personal occasions are not corporate gifts.",
            }),
            (0, 0, {
                "rule_type": "declaration_deadline",
                "period_days": 5,
                "description": "Declare gifts within five working days.",
            }),
        ]
        policy.action_verify()
        return organisation, usd

    def _annual_request(self, organisation, usd, amount, category="Food", **values):
        values.setdefault("organisation_id", organisation.id)
        values.setdefault("currency_id", usd.id)
        return self._request(
            amount=amount,
            category=category,
            **values,
        )

    def _other_currency(self, currency):
        other_currency = self.env["res.currency"].with_context(
            active_test=False
        ).search(
            [("id", "!=", currency.id)],
            limit=1,
        )
        if other_currency:
            if not other_currency.active:
                other_currency.active = True
            return other_currency
        return self.env["res.currency"].create({
            "name": "EUR",
            "symbol": "EUR",
            "rounding": 0.01,
            "position": "after",
        })

    def test_approved_under_cap(self):
        req = self._request()
        req.action_evaluate()
        self.assertEqual(req.status, "approved")

    def test_missing_current_policy_does_not_auto_approve(self):
        organisation = self.env["giftguard.organisation"].create({
            "name": "No Current Policy Recipient",
            "policy_owner": "Compliance Team",
        })
        request = self._request(organisation_id=organisation.id)

        request.action_evaluate()

        self.assertEqual(request.status, "review_required")
        self.assertIn("No current verified policy", request.decision_reason)

    def test_existing_policy_without_new_conditions_keeps_legacy_evaluation(self):
        req = self.env["giftguard.request"].create({
            "organisation_id": self.org.id,
            "recipient_ref": "legacy-policy-recipient",
            "gift_description": "Routine gift",
            "category": "books",
            "amount": 1000,
            "currency_id": self.env.company.currency_id.id,
        })

        req.action_evaluate()

        self.assertEqual(req.status, "approved")

    def test_client_without_email_can_evaluate_request(self):
        user = self.env["res.users"].create({
            "name": "GiftGuard No-Email User",
            "login": "giftguard_no_email_user",
            "groups_id": [(6, 0, [self.env.ref(
                "giftguard_compliance.group_giftguard_user"
            ).id])],
            "company_id": self.env.company.id,
            "company_ids": [(6, 0, [self.env.company.id])],
        })
        req = self._request()
        req.with_user(user).action_evaluate()
        self.assertEqual(req.status, "approved")

    def test_client_cannot_assert_legal_or_marketing_approval(self):
        user = self.env["res.users"].create({
            "name": "GiftGuard Approval-Fact Client",
            "login": "giftguard_approval_fact_client",
            "groups_id": [(6, 0, [self.env.ref(
                "giftguard_compliance.group_giftguard_user"
            ).id])],
            "company_id": self.env.company.id,
            "company_ids": [(6, 0, [self.env.company.id])],
        })

        with self.assertRaises(UserError):
            self.env["giftguard.request"].with_user(user).create({
                "organisation_id": self.org.id,
                "recipient_ref": "approval-fact-client",
                "gift_description": "Event ticket",
                "category": "events",
                "amount": 20,
                "currency_id": self.env.company.currency_id.id,
                "marketing_approval": "approved",
            })

    def test_blocked_over_cap(self):
        req = self._request(amount=3500)
        req.action_evaluate()
        self.assertEqual(req.status, "blocked")

    def test_blocked_prohibited_category(self):
        req = self._request(category="Alcohol")
        req.action_evaluate()
        self.assertEqual(req.status, "blocked")

    def test_currency_mismatch_requires_review(self):
        currency = self._other_currency(self.env.company.currency_id)
        req = self._request()
        req.currency_id = currency
        req.action_evaluate()
        self.assertEqual(req.status, "review_required")

    def test_recipient_limit_counts_only_approved_requests(self):
        for _index in range(2):
            req = self._request()
            req.action_evaluate()
            self.assertEqual(req.status, "approved")

        req = self._request()
        req.action_evaluate()
        self.assertEqual(req.status, "blocked")
        self.assertIn("approved-request limit", req.decision_reason)

    def test_verified_policy_and_rules_are_immutable(self):
        with self.assertRaises(UserError):
            self.policy.write({"name": "Changed policy"})
        with self.assertRaises(ValidationError):
            self.policy.rule_ids[0].write({"amount": 5000})

    def test_manager_can_delete_verified_policy_and_its_rules(self):
        rules = self.policy.rule_ids

        self.policy.unlink()

        self.assertFalse(self.policy.exists())
        self.assertFalse(rules.exists())

    def test_manager_can_delete_evaluated_request(self):
        request = self._request()
        request.action_evaluate()

        request.unlink()

        self.assertFalse(request.exists())

    def test_non_manager_cannot_delete_request(self):
        client = self.env["res.users"].create({
            "name": "GiftGuard Delete-Test Client",
            "login": "giftguard_delete_test_client",
            "groups_id": [(6, 0, [self.env.ref(
                "giftguard_compliance.group_giftguard_user"
            ).id])],
            "company_id": self.env.company.id,
            "company_ids": [(6, 0, [self.env.company.id])],
        })
        request = self._request()

        with self.assertRaises(AccessError):
            request.with_user(client).unlink()

        self.assertTrue(request.exists())

    def test_policy_requires_active_rule_to_verify(self):
        policy = self.env["giftguard.policy"].create({
            "name": "Empty Policy",
            "organisation_id": self.org.id,
            "source_reference": "Customer-approved test policy",
            "owner_name": "Compliance Team",
            "effective_date": fields.Date.context_today(self.env.user),
            "review_date": fields.Date.context_today(self.env.user) + timedelta(days=30),
        })
        with self.assertRaises(UserError):
            policy.action_verify()

    def test_document_extraction_reports_unconfigured_explicit_currency(self):
        rules, notes = self.policy._extract_candidate_rules(
            "Maximum gift value INR 1,000."
        )
        maximum_rule = next(rule for rule in rules if rule["rule_type"] == "max_value")
        self.assertEqual(maximum_rule["amount"], 1000)
        self.assertTrue(any("currency in the document was not configured" in note for note in notes))

    def test_document_extraction_does_not_read_section_number_as_gift_limit(self):
        rules, notes = self.policy._extract_candidate_rules(
            "Maximum gift value is defined under section 3.1.\n"
            "3.1 Receiving gifts: The maximum value of gifts allowed per associate "
            "from a client, customer, or vendor per year is USD 100."
        )
        maximum_rule = next(
            rule for rule in rules
            if rule["rule_type"] == "annual_cumulative_limit"
        )
        self.assertEqual(maximum_rule["amount"], 100)
        self.assertEqual(maximum_rule["direction_scope"], "receiving")
        self.assertEqual(
            self.env["res.currency"].browse(maximum_rule["currency_id"]).name,
            "USD",
        )
        self.assertTrue(any("Annual amount wording" in note for note in notes))

    def test_document_extraction_keeps_directions_and_annual_periods_separate(self):
        source_text = (
            "3.1 Receiving gifts: The maximum value of gifts allowed per associate "
            "from a client, customer, or vendor per year is USD 100. "
            "3.2 Giving gifts: The maximum value of gifts given to an individual "
            "recipient in the company's financial year is USD 100. "
            "Gifting jewellery, clothes, cash or cash equivalents, donation to "
            "charity must always be avoided. "
            "Tickets and passes should be routed through Marketing; an associate "
            "should be part of the events. "
            "Gifts to a government official must always be approved by Legal. "
            "Marriage, childbirth, and birthdays should not be considered for "
            "corporate gifting purposes. Gifts must be declared within five "
            "working days."
        )

        rules, _notes = self.policy._extract_candidate_rules(source_text)
        annual_rules = [
            rule for rule in rules
            if rule["rule_type"] == "annual_cumulative_limit"
        ]

        self.assertEqual(len(annual_rules), 2)
        self.assertEqual(
            {
                (rule["direction_scope"], rule["annual_period"], rule["amount"])
                for rule in annual_rules
            },
            {
                ("receiving", "unspecified", 100),
                ("giving", "company_fiscal_year", 100),
            },
        )
        self.assertEqual(
            {
                rule["category"] for rule in rules
                if rule["rule_type"] == "prohibited_category"
            },
            {"jewellery", "clothes", "cash", "cash equivalents", "charity donations"},
        )
        self.assertTrue(any(rule["rule_type"] == "event_workflow" for rule in rules))
        self.assertTrue(any(rule["rule_type"] == "legal_approval" for rule in rules))
        self.assertTrue(any(rule["rule_type"] == "non_corporate_occasion" for rule in rules))
        self.assertTrue(any(rule["rule_type"] == "declaration_deadline" for rule in rules))

    def test_document_extraction_detects_policy_specific_special_conditions(self):
        rules, _notes = self.policy._extract_candidate_rules(
            "Gifts to government officials require Legal approval. "
            "Tickets and event passes require Marketing workflow and an associate to attend. "
            "Marriage, childbirth, and birthdays are not considered corporate gifts. "
            "Gifts must be declared within five working days."
        )

        self.assertEqual(
            {rule["rule_type"] for rule in rules},
            {
                "legal_approval",
                "event_workflow",
                "non_corporate_occasion",
                "declaration_deadline",
            },
        )

    def test_new_policy_version_refreshes_candidates_without_changing_verified_source(self):
        action = self.policy.action_create_new_version()
        draft = self.env["giftguard.policy"].browse(action["res_id"])
        draft.extracted_text = (
            "Receiving gifts have an annual maximum value of USD 100 per year."
        )

        draft.action_refresh_candidate_rules()

        self.assertEqual(draft.state, "draft")
        self.assertEqual(draft.organisation_id, self.policy.organisation_id)
        self.assertEqual(draft.rule_ids.mapped("rule_type"), ["annual_cumulative_limit"])
        self.assertEqual(draft.rule_ids.amount, 100)
        self.assertEqual(draft.rule_ids.direction_scope, "receiving")
        self.assertEqual(draft.rule_ids.annual_period, "unspecified")
        self.assertEqual(self.policy.state, "verified")
        self.assertEqual(self.policy.rule_ids.filtered(
            lambda rule: rule.rule_type == "max_value"
        ).amount, 3000)

    def test_policy_cannot_verify_annual_limit_with_unspecified_period(self):
        policy = self.env["giftguard.policy"].create({
            "name": "Unspecified Annual Period",
            "organisation_id": self.org.id,
            "source_reference": "Annual period verification test",
            "owner_name": "Compliance Team",
            "effective_date": fields.Date.context_today(self.env.user),
            "review_date": fields.Date.context_today(self.env.user) + timedelta(days=30),
        })
        self.env["giftguard.rule"].create({
            "policy_id": policy.id,
            "rule_type": "annual_cumulative_limit",
            "currency_id": self.env.company.currency_id.id,
            "amount": 100,
            "annual_period": "unspecified",
            "description": "Annual cap without an explicit period.",
        })

        with self.assertRaises(UserError):
            policy.action_verify()

    def test_document_extraction_supports_common_limit_phrases_and_currency_formats(self):
        examples = (
            ("Gifts must not exceed USD 250.", 250, "USD"),
            ("The gift cap is USD 1,500.", 1500, "USD"),
            ("Maximum gift value: $75.", 75, self.env.company.currency_id.name),
        )
        for text, expected_amount, expected_currency in examples:
            with self.subTest(text=text):
                rules, _notes = self.policy._extract_candidate_rules(text)
                maximum_rule = next(
                    rule for rule in rules if rule["rule_type"] == "max_value"
                )
                currency = self.env["res.currency"].browse(
                    maximum_rule["currency_id"]
                )
                self.assertEqual(maximum_rule["amount"], expected_amount)
                self.assertEqual(currency.name, expected_currency)

    def test_missing_deal_stage_requires_review_when_restricted(self):
        organisation = self.env["giftguard.organisation"].create({
            "name": "Stage Restricted Recipient",
            "policy_owner": "Compliance Team",
        })
        today = fields.Date.context_today(self.env.user)
        policy = self.env["giftguard.policy"].create({
            "name": "Restricted Stage Policy",
            "organisation_id": organisation.id,
            "source_reference": "Customer-approved test policy",
            "owner_name": "Compliance Team",
            "effective_date": today,
            "review_date": today + timedelta(days=30),
        })
        policy.rule_ids = [(0, 0, {
            "rule_type": "deal_stage",
            "deal_stage": "negotiation",
            "description": "Review requests during negotiation",
        })]
        policy.action_verify()
        req = self.env["giftguard.request"].create({
            "organisation_id": organisation.id,
            "recipient_ref": "recipient-hash-stage",
            "gift_description": "Demo gift",
            "category": "books",
            "amount": 100,
            "currency_id": self.env.company.currency_id.id,
            "gift_direction": "giving",
            "gift_purpose": "corporate",
            "recipient_type": "individual",
            "gift_type": "gift",
            "gift_date": today,
        })
        req.action_evaluate()
        self.assertEqual(req.status, "review_required")
        self.assertIn("Deal stage is missing", req.decision_reason)

    def test_evaluated_request_cannot_be_changed_or_manually_approved(self):
        req = self._request()
        req.action_evaluate()
        duplicate = req.copy()
        self.assertEqual(duplicate.status, "draft")
        self.assertFalse(duplicate.policy_id)
        with self.assertRaises(UserError):
            req.write({"status": "approved"})
        with self.assertRaises(UserError):
            req.write({"amount": 1})

    def test_request_cannot_be_created_with_a_forged_decision(self):
        with self.assertRaises(UserError):
            self.env["giftguard.request"].create({
                "organisation_id": self.org.id,
                "recipient_ref": "recipient-hash-002",
                "gift_description": "Demo gift",
                "category": "books",
                "amount": 100,
                "currency_id": self.env.company.currency_id.id,
                "status": "approved",
            })
        with self.assertRaises(UserError):
            self.env["giftguard.request"].create({
                "organisation_id": self.org.id,
                "recipient_ref": "recipient-hash-003",
                "gift_description": "Forged decision",
                "category": "books",
                "amount": 100,
                "currency_id": self.env.company.currency_id.id,
                "decision_reason": "Approved without evaluation",
            })

    def test_request_form_can_create_with_empty_decision_fields(self):
        request = self.env["giftguard.request"].create({
            "organisation_id": self.org.id,
            "recipient_ref": "recipient-hash-004",
            "gift_description": "Draft gift",
            "category": "books",
            "amount": 100,
            "currency_id": self.env.company.currency_id.id,
            "status": "draft",
            "policy_id": False,
            "decision_reason": False,
            "policy_version": 0,
            "evaluated_at": False,
            "reviewer_id": False,
            "reviewer_note": False,
        })

        self.assertEqual(request.status, "draft")
        self.assertFalse(request.policy_id)
        self.assertFalse(request.decision_reason)

    def test_review_approval_requires_a_reason(self):
        currency = self._other_currency(self.env.company.currency_id)
        req = self._request()
        req.currency_id = currency
        req.action_evaluate()
        self.assertEqual(req.status, "review_required")
        with self.assertRaises(UserError):
            req.action_approve_review()
        req.reviewer_note = "Confirmed with the policy owner."
        req.action_approve_review()
        self.assertEqual(req.status, "approved")

    def test_review_rejection_requires_a_reason(self):
        currency = self._other_currency(self.env.company.currency_id)
        req = self._request(currency_id=currency.id)
        req.action_evaluate()
        self.assertEqual(req.status, "review_required")
        with self.assertRaises(UserError):
            req.action_reject_review()
        req.reviewer_note = "Legal approval was not granted."
        req.action_reject_review()
        self.assertEqual(req.status, "rejected")

    def test_review_form_confirms_the_selected_decision(self):
        view = self.env.ref("giftguard_compliance.view_giftguard_request_form")
        root = etree.fromstring(view.arch_db.encode())
        buttons = {
            button.get("string"): button
            for button in root.xpath("./header/button")
        }

        approve = buttons["Approve Review"]
        reject = buttons["Reject Review"]
        self.assertEqual(approve.get("name"), "action_approve_review")
        self.assertIn("Approve", approve.get("confirm", ""))
        self.assertEqual(reject.get("name"), "action_reject_review")
        self.assertIn("Reject", reject.get("confirm", ""))
        self.assertIn("btn-danger", reject.get("class", ""))
        correction = buttons["Correct Approval: Reject"]
        self.assertEqual(
            correction.get("name"),
            "action_correct_approved_rejection",
        )
        self.assertIn("original approval", correction.get("confirm", ""))

    def test_approved_request_can_be_corrected_to_rejected_with_audit(self):
        currency = self._other_currency(self.env.company.currency_id)
        request = self._request(currency_id=currency.id)
        request.action_evaluate()
        request.reviewer_note = "Initial review approved."
        request.action_approve_review()
        original_reviewer = request.reviewer_id
        original_reason = request.decision_reason

        request.correction_note = "Correcting accidental approval; reviewer intended rejection."
        request.action_correct_approved_rejection()

        self.assertEqual(request.status, "rejected")
        self.assertEqual(request.reviewer_id, original_reviewer)
        self.assertEqual(request.decision_reason, original_reason)
        self.assertEqual(request.corrected_by, self.env.user)
        self.assertTrue(request.corrected_at)
        self.assertIn(
            "Approval corrected to Rejected",
            "".join(request.message_ids.mapped("body")),
        )

    def test_approved_request_correction_requires_a_note(self):
        request = self._request()
        request.action_evaluate()
        self.assertEqual(request.status, "approved")

        with self.assertRaises(UserError):
            request.action_correct_approved_rejection()
        self.assertEqual(request.status, "approved")

    def test_negative_amount_is_rejected(self):
        with self.assertRaises(ValidationError):
            self._request(amount=-1)

    def test_company_record_rule_hides_other_company_data(self):
        company_b = self.env["res.company"].create({"name": "Company B"})
        organisation_b = self.env["giftguard.organisation"].create({
            "name": "Company B Recipient",
            "policy_owner": "Compliance Team",
            "company_id": company_b.id,
        })
        user = self.env["res.users"].create({
            "name": "GiftGuard User",
            "login": "giftguard_company_rule_user",
            "groups_id": [(6, 0, [self.env.ref(
                "giftguard_compliance.group_giftguard_user"
            ).id])],
            "company_id": self.env.company.id,
            "company_ids": [(6, 0, [self.env.company.id])],
        })
        with self.assertRaises(AccessError):
            organisation_b.with_user(user).read(["name"])

    def test_annual_policy_approves_sweet_box_under_limit(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Food",
            gift_description="Sweet Box",
        )

        request.action_evaluate()

        self.assertEqual(request.status, "approved")

    def test_annual_policy_includes_flowers_in_gift_value(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            30,
            "Flowers",
            gift_description="Flowers",
        )

        request.action_evaluate()

        self.assertEqual(request.status, "approved")

    def test_annual_policy_blocks_cash_with_case_and_whitespace_variance(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(organisation, usd, 20, "  cAsH  ")

        request.action_evaluate()

        self.assertEqual(request.status, "blocked")

    def test_annual_policy_blocks_jewellery(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(organisation, usd, 50, "Jewellery")

        request.action_evaluate()

        self.assertEqual(request.status, "blocked")

    def test_annual_policy_blocks_clothes_and_charity_donations(self):
        organisation, usd = self._annual_policy()
        for category in ("Clothes", "Charity donations", "Cash equivalents"):
            with self.subTest(category=category):
                request = self._annual_request(organisation, usd, 20, category)
                request.action_evaluate()
                self.assertEqual(request.status, "blocked")

    def test_individual_amount_above_annual_limit_requires_review(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(organisation, usd, 120, "Food")

        request.action_evaluate()

        self.assertEqual(request.status, "review_required")
        self.assertNotIn("exceeds maximum", request.decision_reason)
        self.assertIn("prior approval", request.decision_reason)

    def test_cumulative_approved_amount_above_limit_requires_review(self):
        organisation, usd = self._annual_policy()
        previous = self._annual_request(organisation, usd, 90, "Food")
        previous.action_evaluate()
        self.assertEqual(previous.status, "approved")

        current = self._annual_request(organisation, usd, 20, "Food")
        current.action_evaluate()

        self.assertEqual(current.status, "review_required")
        self.assertIn("Annual approved gifts would total 110.00 USD", current.decision_reason)

    def test_flowers_are_included_in_the_cumulative_amount(self):
        organisation, usd = self._annual_policy()
        previous = self._annual_request(organisation, usd, 80, "Flowers")
        previous.action_evaluate()
        self.assertEqual(previous.status, "approved")

        current = self._annual_request(organisation, usd, 30, "Food")
        current.action_evaluate()

        self.assertEqual(current.status, "review_required")
        self.assertIn("Annual approved gifts would total 110.00 USD", current.decision_reason)

    def test_government_official_requires_legal_review(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Food",
            recipient_type="government_official",
        )

        request.action_evaluate()

        self.assertEqual(request.status, "review_required")
        self.assertIn("Legal approval", request.decision_reason)
        request.reviewer_note = "Waiting for Legal approval."
        with self.assertRaises(UserError):
            request.action_approve_review()
        request.legal_approval = "approved"
        request.reviewer_note = "Legal approval confirmed."
        request.action_approve_review()
        self.assertEqual(request.status, "approved")

    def test_preapproved_government_gift_is_decided_automatically(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Food",
            recipient_type="government_official",
            legal_approval="approved",
        )

        request.action_evaluate()

        self.assertEqual(request.status, "approved")
        self.assertEqual(request.decision_reason, "All configured rules passed.")

    def test_rejected_legal_approval_blocks_automatically(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Food",
            recipient_type="government_official",
            legal_approval="rejected",
        )

        request.action_evaluate()

        self.assertEqual(request.status, "blocked")
        self.assertIn("Legal approval was rejected", request.decision_reason)

    def test_event_tickets_require_marketing_review_and_attendance(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Event tickets",
            gift_type="ticket",
        )

        request.action_evaluate()

        self.assertEqual(request.status, "review_required")
        self.assertIn("Marketing approval", request.decision_reason)
        self.assertIn("must attend the event", request.decision_reason)
        request.reviewer_note = "Waiting for Marketing confirmation."
        with self.assertRaises(UserError):
            request.action_approve_review()
        request.write({
            "marketing_approval": "approved",
            "associate_attending": "yes",
        })
        request.reviewer_note = "Marketing approval and attendance confirmed."
        request.action_approve_review()
        self.assertEqual(request.status, "approved")

    def test_preapproved_event_gift_is_decided_automatically(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Event tickets",
            gift_type="ticket",
            marketing_approval="approved",
            associate_attending="yes",
        )

        request.action_evaluate()

        self.assertEqual(request.status, "approved")
        self.assertEqual(request.decision_reason, "All configured rules passed.")

    def test_rejected_event_conditions_block_automatically(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Event tickets",
            gift_type="ticket",
            marketing_approval="rejected",
            associate_attending="no",
        )

        request.action_evaluate()

        self.assertEqual(request.status, "blocked")
        self.assertIn("Marketing rejected", request.decision_reason)
        self.assertIn("will not attend", request.decision_reason)

    def test_annual_limit_is_separate_for_giving_and_receiving(self):
        organisation, usd = self._annual_policy()
        previous = self._annual_request(
            organisation,
            usd,
            90,
            "Food",
            gift_direction="receiving",
        )
        previous.action_evaluate()
        self.assertEqual(previous.status, "approved")

        current = self._annual_request(
            organisation,
            usd,
            20,
            "Food",
            gift_direction="giving",
        )
        current.action_evaluate()

        self.assertEqual(current.status, "approved")

    def test_annual_currency_mismatch_requires_review(self):
        organisation, usd = self._annual_policy()
        currency = self._other_currency(usd)
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Food",
            currency_id=currency.id,
        )

        request.action_evaluate()

        self.assertEqual(request.status, "review_required")

    def test_explicit_calendar_year_limit_does_not_require_company_fiscal_year(self):
        usd = self.env["res.currency"].search([("name", "=", "USD")], limit=1)
        organisation = self.env["giftguard.organisation"].create({
            "name": "Calendar Year Recipient",
            "policy_owner": "Compliance Team",
        })
        today = fields.Date.context_today(self.env.user)
        policy = self.env["giftguard.policy"].create({
            "name": "Explicit Calendar Year Policy",
            "organisation_id": organisation.id,
            "source_reference": "Policy explicitly states calendar year",
            "owner_name": "Compliance Team",
            "effective_date": today - timedelta(days=1),
            "review_date": today + timedelta(days=30),
        })
        self.env["giftguard.rule"].create({
            "policy_id": policy.id,
            "rule_type": "annual_cumulative_limit",
            "currency_id": usd.id,
            "amount": 100,
            "annual_period": "calendar_year",
            "description": "Explicit calendar-year cumulative limit.",
        })
        policy.action_verify()
        self.env.company.write({
            "giftguard_fiscal_year_start_month": False,
            "giftguard_fiscal_year_start_day": False,
        })
        request = self._annual_request(organisation, usd, 20, "Food")

        request.action_evaluate()

        self.assertEqual(request.status, "approved")

    def test_personal_occasion_is_excluded_from_corporate_gift_rules(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Food",
            gift_purpose="birthday",
            recipient_type=False,
            gift_type=False,
        )

        request.action_evaluate()

        self.assertEqual(request.status, "approved")
        self.assertIn("not treated as a corporate gift", request.decision_reason)

    def test_missing_critical_request_facts_require_review(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(
            organisation,
            usd,
            20,
            "Food",
            gift_direction=False,
            gift_purpose=False,
            recipient_type=False,
            gift_type=False,
            gift_date=False,
        )

        request.action_evaluate()

        self.assertEqual(request.status, "review_required")

    def test_declaration_deadline_uses_company_work_calendar(self):
        organisation, usd = self._annual_policy()
        request = self._annual_request(organisation, usd, 20, "Food")
        request.gift_date = fields.Date.context_today(self.env.user) - timedelta(days=10)

        request.action_evaluate()

        self.assertEqual(request.status, "review_required")
        self.assertIn("5 company working days", request.decision_reason)

    def test_fiscal_year_uses_configured_company_start_date(self):
        request_model = self.env["giftguard.request"]
        first_period = request_model._fiscal_year_dates(
            self.env.company,
            fields.Date.from_string("2026-03-31"),
        )
        second_period = request_model._fiscal_year_dates(
            self.env.company,
            fields.Date.from_string("2026-04-01"),
        )

        self.assertEqual(
            first_period,
            (
                fields.Date.from_string("2025-04-01"),
                fields.Date.from_string("2026-03-31"),
            ),
        )
        self.assertEqual(
            second_period,
            (
                fields.Date.from_string("2026-04-01"),
                fields.Date.from_string("2027-03-31"),
            ),
        )


@tagged("post_install", "-at_install")
class TestGiftGuardAPI(HttpCase):
    def setUp(self):
        super().setUp()
        self.env.user.groups_id |= self.env.ref(
            "giftguard_compliance.group_giftguard_manager"
        )
        company = self.env.company
        calendar = self.env["resource.calendar"].create({
            "name": "GiftGuard API Test Calendar",
            "company_id": company.id,
            "tz": "UTC",
            "attendance_ids": [
                (0, 0, {
                    "name": day_name,
                    "dayofweek": str(day),
                    "hour_from": 9,
                    "hour_to": 17,
                })
                for day, day_name in enumerate(
                    ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
                )
            ],
        })
        company.write({
            "giftguard_fiscal_year_start_month": "4",
            "giftguard_fiscal_year_start_day": 1,
            "giftguard_work_calendar_id": calendar.id,
        })
        organisation = self.env["giftguard.organisation"].create({
            "name": "GiftGuard API Test Recipient",
            "policy_owner": "Compliance Team",
        })
        today = fields.Date.context_today(self.env.user)
        policy = self.env["giftguard.policy"].create({
            "name": "GiftGuard API Test Policy",
            "organisation_id": organisation.id,
            "source_reference": "API contract test",
            "owner_name": "Compliance Team",
            "effective_date": today - timedelta(days=1),
            "review_date": today + timedelta(days=30),
        })
        policy.rule_ids = [(0, 0, {
            "rule_type": "approval_threshold",
            "currency_id": company.currency_id.id,
            "amount": 10000,
            "description": "API test threshold",
        }), (0, 0, {
            "rule_type": "event_workflow",
            "description": "API event gifts require Marketing approval and attendance.",
        })]
        policy.action_verify()
        self.organisation = organisation
        self.env["ir.config_parameter"].sudo().set_param(
            "giftguard.api_token",
            "giftguard-test-token",
        )

    def test_evaluate_endpoint_preserves_response_structure(self):
        response = self.url_open(
            "/giftguard/v1/evaluate",
            data=json.dumps({
                "organisation_id": self.organisation.id,
                "recipient_ref": "api-test-recipient",
                "gift_description": "Stationery",
                "category": "stationery",
                "amount": 20,
                "currency": self.env.company.currency_id.name,
                "gift_direction": "giving",
                "gift_purpose": "corporate",
                "recipient_type": "individual",
                "gift_type": "gift",
                "gift_date": fields.Date.to_string(
                    fields.Date.context_today(self.env.user)
                ),
            }),
            headers={
                "Authorization": "Bearer giftguard-test-token",
                "Content-Type": "application/json",
            },
        )

        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        self.assertEqual(
            set(result),
            {"request_id", "status", "reason", "policy_version"},
        )
        self.assertEqual(result["status"], "approved")

    def test_api_auto_approves_event_with_complete_approval_evidence(self):
        response = self.url_open(
            "/giftguard/v1/evaluate",
            data=json.dumps({
                "organisation_id": self.organisation.id,
                "recipient_ref": "api-event-recipient",
                "gift_description": "Event ticket",
                "category": "events",
                "amount": 20,
                "currency": self.env.company.currency_id.name,
                "gift_direction": "giving",
                "gift_purpose": "corporate",
                "recipient_type": "individual",
                "gift_type": "ticket",
                "gift_date": fields.Date.to_string(
                    fields.Date.context_today(self.env.user)
                ),
                "marketing_approval": "approved",
                "associate_attending": "yes",
            }),
            headers={
                "Authorization": "Bearer giftguard-test-token",
                "Content-Type": "application/json",
            },
        )

        self.assertEqual(response.status_code, 200)
        result = json.loads(response.content)
        self.assertEqual(result["status"], "approved")
