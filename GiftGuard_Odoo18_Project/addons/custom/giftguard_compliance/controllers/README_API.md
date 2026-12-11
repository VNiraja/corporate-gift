# API example

Configure a demo token in Odoo System Parameters:
- Key: `giftguard.api_token`
- Value: use a long random secret for local testing only.

POST `/giftguard/v1/evaluate`

Headers:
`Authorization: Bearer <token>`
`Content-Type: application/json`

Example body:
```json
{
  "organisation_id": 1,
  "recipient_ref": "crm-contact-ref-123",
  "recipient_email": "recipient@example.org",
  "gift_description": "Branded notebook set",
  "category": "stationery",
  "amount": 2500,
  "currency": "INR",
  "deal_stage": "negotiation",
  "gift_direction": "giving",
  "gift_purpose": "corporate",
  "recipient_type": "individual",
  "gift_type": "gift",
  "gift_date": "2026-11-26"
}
```

For event tickets or passes, also provide `marketing_approval` (`approved` or
`rejected`) and `associate_attending` (`yes` or `no`). For government officials,
provide `legal_approval` (`approved` or `rejected`). A compliance reviewer must
record approval evidence. With complete, positive evidence and a current
verified policy, GiftGuard evaluates the request automatically. An explicit
Legal or Marketing rejection, or a confirmed lack of event attendance, blocks
the request. Missing required facts or approval evidence, an expired or
unverified policy, and currency mismatches still require review; they are never
assumed safe.
Set the company's GiftGuard fiscal-year start and work calendar before using
company-financial-year cumulative limits or declaration deadlines. A calendar-
year rule uses January through December only when the policy explicitly says
calendar year. A rule whose annual period is unspecified cannot be verified
until its policy owner clarifies it. Rules are attached to the selected
organisation's verified, in-date policy; no organisation's rules are applied
globally.

Possible response:
```json
{
  "request_id": "GG/2026/00001",
  "status": "approved",
  "reason": "All configured rules passed.",
  "policy_version": 1
}
```

This API uses a single demo token and `sudo()` for the prototype. Do not expose it publicly or use it for production. Implement per-client credentials, token hashing/rotation, rate limits, idempotency keys, strict payload validation, audit of API callers and security review before any pilot.

The endpoint accepts only positive integer organisation IDs, non-negative finite numeric amounts, and non-empty strings for recipient reference, gift description, and category. The organisation must be active and belong to one of the request environment's allowed companies. Currency conversion is not performed; a request whose currency differs from an amount rule is routed to review.
