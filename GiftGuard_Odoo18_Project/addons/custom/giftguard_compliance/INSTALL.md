# Local installation (development only)

1. Use an Odoo 18 development instance with PostgreSQL.
2. Copy `giftguard_compliance/` into a directory included in `addons_path`.
3. Restart Odoo and update the Apps list.
4. Install **GiftGuard Compliance**.
5. Assign a test user to GiftGuard User, and a separate trusted user to GiftGuard Manager / Compliance Reviewer.
6. On the Odoo company form, configure GiftGuard's fiscal-year start month/day and select the company's work calendar.
7. Create a recipient organisation.
8. For an existing verified or expired policy, click **Create New Draft Version**. Upload or review its source document, then use **Refresh Candidate Rules** to replace draft rules with candidates parsed from that document. Candidate extraction is not authoritative: compare every rule with the source, correct its amount/currency/direction, and explicitly choose the annual period. If the policy says only “per year,” clarify the intended period with its owner; GiftGuard will not assume a calendar year or company financial year.
9. Set the policy's authoritative effective and review dates, then click **Mark Verified**. Use **Annual cumulative value limit** for cumulative yearly totals; retain **Maximum gift value** only for unconditional per-gift blocking.
10. Create a request with its direction, purpose, recipient type, gift type, and gift date where the policy requires them, then click **Evaluate**.

Configure the demo API token in Settings → Technical → System Parameters. The exact menu visibility depends on the Odoo user's technical settings access.

Run tests in an Odoo test database, for example with the Odoo server's `--test-enable` and `--stop-after-init` options and module install/update parameters appropriate to your environment.

## Prototype limitations

- The manifest, XML view compatibility and tests must be verified against the exact Odoo 18 build used by Systema Ops.
- This is a starter implementation, not a production-ready security-reviewed product.
- The API endpoint's shared token + sudo approach is for local demonstration only.
- Recipient limits count approved requests, not gifts confirmed as sent or delivered; counting is not concurrency-safe.
- Currency conversion, policy-source verification, data retention, and production API credentials/rate limiting need further work.
- Company record rules are included, but verify them with the exact Odoo 18 edition, allowed-company setup, and integration user before a pilot.
