import hmac
import json
import math

from odoo import fields, http
from odoo.http import request


class GiftGuardAPI(http.Controller):
    @http.route("/giftguard/v1/session-role", type="http", auth="user", methods=["GET"], csrf=False)
    def session_role(self, **kwargs):
        user = request.env.user
        is_manager = user.has_group("giftguard_compliance.group_giftguard_manager")
        is_user = user.has_group("giftguard_compliance.group_giftguard_user")
        dashboard_action_id = False
        if is_manager:
            dashboard_action_id = request.env.ref(
                "giftguard_compliance.action_giftguard_admin_dashboard"
            ).sudo().id
        elif is_user:
            dashboard_action_id = request.env.ref(
                "giftguard_compliance.action_giftguard_dashboard"
            ).sudo().id
        return request.make_json_response({
            "uid": user.id,
            "is_manager": is_manager,
            "is_reviewer": user.has_group("giftguard_compliance.group_giftguard_reviewer"),
            "is_user": is_user,
            "dashboard_action_id": dashboard_action_id,
        })

    @http.route("/giftguard/v1/evaluate", type="http", auth="public", methods=["POST"], csrf=False)
    def evaluate(self, **kwargs):
        # Demo-only bearer token. Replace with per-integration credentials, hashed storage,
        # rotation, rate limiting and request signing before production.
        expected = request.env["ir.config_parameter"].sudo().get_param("giftguard.api_token")
        auth = request.httprequest.headers.get("Authorization", "")
        if not expected or not hmac.compare_digest(auth, f"Bearer {expected}"):
            return request.make_json_response({"error": "unauthorized"}, status=401)

        try:
            payload = json.loads(request.httprequest.data or b"{}")
            if not isinstance(payload, dict):
                return request.make_json_response({"error": "invalid_request"}, status=400)

            required = ["organisation_id", "recipient_ref", "gift_description", "category", "amount"]
            missing = [key for key in required if key not in payload]
            if missing:
                return request.make_json_response({"error": "missing_fields", "fields": missing}, status=400)

            organisation_id = payload["organisation_id"]
            if (
                isinstance(organisation_id, bool)
                or not isinstance(organisation_id, int)
                or organisation_id <= 0
            ):
                return request.make_json_response({"error": "invalid_organisation_id"}, status=400)

            amount = payload["amount"]
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                return request.make_json_response({"error": "invalid_amount"}, status=400)
            try:
                amount = float(amount)
            except (OverflowError, ValueError):
                return request.make_json_response({"error": "invalid_amount"}, status=400)
            if not math.isfinite(amount) or amount < 0:
                return request.make_json_response({"error": "invalid_amount"}, status=400)

            string_fields = ("recipient_ref", "gift_description", "category")
            if any(
                not isinstance(payload[field], str) or not payload[field].strip()
                for field in string_fields
            ):
                return request.make_json_response({"error": "invalid_request"}, status=400)
            for field in ("recipient_email", "deal_stage"):
                if payload.get(field) is not None and not isinstance(payload[field], str):
                    return request.make_json_response({"error": "invalid_request"}, status=400)

            enum_fields = {
                "gift_direction": {"giving", "receiving"},
                "gift_purpose": {"corporate", "marriage", "childbirth", "birthday"},
                "recipient_type": {"individual", "government_official"},
                "gift_type": {"gift", "ticket", "event_pass"},
                "legal_approval": {"approved", "rejected"},
                "marketing_approval": {"approved", "rejected"},
                "associate_attending": {"yes", "no"},
            }
            for field, allowed_values in enum_fields.items():
                value = payload.get(field)
                if value is not None and (
                    not isinstance(value, str) or value not in allowed_values
                ):
                    return request.make_json_response({"error": "invalid_request"}, status=400)

            gift_date = False
            if payload.get("gift_date") is not None:
                if not isinstance(payload["gift_date"], str):
                    return request.make_json_response({"error": "invalid_request"}, status=400)
                try:
                    gift_date = fields.Date.to_date(payload["gift_date"])
                except (TypeError, ValueError):
                    return request.make_json_response({"error": "invalid_request"}, status=400)
                if not gift_date:
                    return request.make_json_response({"error": "invalid_request"}, status=400)

            org = request.env["giftguard.organisation"].sudo().browse(organisation_id).exists()
            if not org or not org.active:
                return request.make_json_response({"error": "organisation_not_found"}, status=404)
            if org.company_id not in request.env.companies:
                return request.make_json_response({"error": "organisation_not_found"}, status=404)

            currency_name = payload.get("currency", org.company_id.currency_id.name)
            if not isinstance(currency_name, str) or not currency_name.strip():
                return request.make_json_response({"error": "unsupported_currency"}, status=400)
            currency = request.env["res.currency"].sudo().search(
                [("name", "=", currency_name.strip().upper())],
                limit=1,
            )
            if not currency:
                return request.make_json_response({"error": "unsupported_currency"}, status=400)

            vals = {
                "organisation_id": org.id,
                "recipient_ref": payload["recipient_ref"].strip(),
                "recipient_email": (payload.get("recipient_email") or "").strip() or False,
                "gift_description": payload["gift_description"].strip(),
                "category": payload["category"].strip(),
                "amount": amount,
                "currency_id": currency.id,
                "deal_stage": (payload.get("deal_stage") or "").strip() or False,
                "gift_direction": payload.get("gift_direction") or False,
                "gift_purpose": payload.get("gift_purpose") or False,
                "recipient_type": payload.get("recipient_type") or False,
                "gift_type": payload.get("gift_type") or False,
                "legal_approval": payload.get("legal_approval") or False,
                "marketing_approval": payload.get("marketing_approval") or False,
                "associate_attending": payload.get("associate_attending") or False,
                "gift_date": gift_date,
            }
            rec = request.env["giftguard.request"].sudo().create(vals)
            rec.action_evaluate()
            return request.make_json_response({
                "request_id": rec.name,
                "status": rec.status,
                "reason": rec.decision_reason,
                "policy_version": rec.policy_version,
            }, status=200)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            return request.make_json_response({"error": "invalid_request"}, status=400)
