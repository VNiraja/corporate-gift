# GiftGuard | Project Status and Roadmap

> **Project type:** Odoo 18 prototype and client showcase  
> **Purpose:** Demonstrate gift-policy checks before a gift is approved or sent  
> **Status:** Core policy workflow is running locally; ecommerce, inventory, and
> fulfilment integrations are future work

## 1. GiftGuard in plain language

GiftGuard helps a business check whether a proposed corporate gift follows an
approved policy. A user enters the gift and recipient-organisation details.
GiftGuard checks configured rules and returns one of three outcomes:

| Outcome | Meaning |
|---|---|
| **Approved** | The request passed the configured checks. |
| **Blocked** | A configured rule does not allow the request. |
| **Needs review** | A compliance reviewer must decide what happens next. |

The system records the reason, policy version, and review activity so a team
can understand how the decision was reached.

**Important:** GiftGuard is a software prototype, not legal advice or a
compliance certification. It only checks policies and rules that an
organisation has supplied and authorised. It does not automatically discover
or verify another company's policy.

## 2. What is working now

### A. Odoo application

- Odoo 18 add-on: **GiftGuard Compliance**.
- PostgreSQL records for recipient organisations, policies, rules, and gift
  requests.
- Policy lifecycle: **Draft → Verified → Expired**.
- Rule checks for:
  - maximum gift value and approval thresholds;
  - prohibited gift categories;
  - restricted sales or deal stages;
  - recipient request limits and annual cumulative limits;
  - selected legal approval, event, and occasion workflows.
- Decision outcomes with an explanation and policy-version reference.
- Reviewer actions and notes for requests that need human review.
- Odoo groups for GiftGuard users, reviewers, and managers, with access rules.

### B. Login and dashboards

- Welcome page with separate Admin and Client entry points.
- Admin and Client sign-in pages authenticate against the Odoo backend.
- Login checks that the signed-in account has the required GiftGuard role.
- Client account registration and manager-approved admin access requests.
- Odoo dashboard with request metrics, recent activity, and workflow shortcuts.
- Manager policy-document intake for searchable PDF and UTF-8 text files.
  Extracted rules are drafts and require human review before verification.

### C. Demonstrations

- **Odoo-backed workflow:** creates a request in Odoo and evaluates it against
  configured policy rules.
- **Public sample demo:** demonstrates example decisions in the browser only;
  it does not create Odoo records.
- Sample organisations and a verified sample policy are configured in the
  local `giftguard` database.

### D. Local development setup

- Docker Compose services for Odoo, PostgreSQL, and the showcase web proxy.
- Persistent database and Odoo data volumes.
- Local showcase and backend endpoints:
  - Welcome page: <http://localhost:8069>
  - Odoo backend: <http://localhost:8070>
- Structural validation script checks Python syntax, XML files, manifest paths,
  and access-control references.
- Odoo module test structure and project documentation are present.

## 3. Who could benefit, and how

| Business type | Potential benefit | Example workflow |
|---|---|---|
| **Corporate teams** | Apply consistent controls to customer, partner, and employee gifts. | Check gift value and category before approval. |
| **Sales teams** | Flag gifts during sensitive deal stages. | Send a request for review during contract negotiation. |
| **Compliance and Legal** | Review exceptions and retain decision context. | See the policy version, reason, reviewer, and outcome. |
| **Ecommerce businesses** | Add policy checks to a gift purchase journey. | Check an order before payment or dispatch. |
| **Inventory teams** | Connect approval status to stock reservation and fulfilment. | Reserve a gift bundle only after approval. |
| **Gift shops and fulfilment partners** | Apply agreed rules to business gifting orders. | Validate a corporate order before preparing it for dispatch. |
| **CRM and sales operations** | Include gift decisions in an opportunity workflow. | Check a gift against deal stage before it is sent. |

These are intended use cases, not integrations already included in the current
prototype.

## 4. What is not built yet

The current project does **not** include:

- Ecommerce checkout integration with Shopify, WooCommerce, or an Odoo website.
- Product catalogue, gift bundles, stock reservation, or inventory workflows.
- Payment, shipping-carrier, or fulfilment-provider integrations.
- Recipient address confirmation or delivery tracking.
- Automatic sourcing or verification of recipient-company policies.
- Production-grade integration credentials, rate limiting, or tenant
  provisioning.
- Legal or regulatory certification.

## 5. Recommended build plan

### Phase 1 — Prepare a reliable client pilot

1. Create a guided setup for a pilot company, its users, and its policies.
2. Add clear sample scenarios for approved, blocked, and needs-review outcomes.
3. Add a realistic sample gift catalogue and category mapping for demos.
4. Add automated tests for login, permissions, policy decisions, and reviewer
   actions.
5. Replace local demonstration credentials with securely managed credentials
   before any shared or hosted deployment.

**Deliverable:** A repeatable, easy-to-demo pilot with known test scenarios.

### Phase 2 — Connect products and inventory

1. Define how GiftGuard requests relate to ecommerce orders and Odoo sales
   orders.
2. Store the decision and policy reference on the order.
3. Prevent blocked or pending-review orders from progressing to dispatch.
4. Map products and bundles to policy categories and price limits.
5. Add stock checks, reservations, backorders, and fulfilment locations.

**Deliverable:** An approved gift can progress into the customer's existing
sales and inventory workflow.

### Phase 3 — Add gift-shop and ecommerce connectors

1. Choose the first target platform based on pilot-customer demand.
2. Build and test one connector at a time (for example, Shopify, WooCommerce,
   or an Odoo storefront).
3. Pass only the minimum order and recipient data needed for a policy check.
4. Return a clear decision and reason to the storefront or gift-shop system.

**Deliverable:** A business can check gifts without replacing its current
storefront or fulfilment platform.

### Phase 4 — Production readiness and privacy

1. Add scoped integration credentials, rotation, idempotency, and rate limits.
2. Add currency conversion, concurrency-safe recipient limits, and policy
   change review.
3. Define data retention, audit export, tenant isolation, and monitoring.
4. Evaluate a recipient-address confirmation provider and carrier integration.
5. Complete a security, privacy, and operational review before hosting for
   customers.

**Deliverable:** A hardened service with documented operational controls.

## 6. Suggested client showcase walkthrough

1. Open the welcome page and explain the Admin and Client roles.
2. Sign in as a manager and show the recipient organisation and verified sample
   policy.
3. Open the Client dashboard and submit a standard gift request.
4. Try a high-value or restricted-category example and show why it is blocked
   or needs review.
5. Sign in as a reviewer and demonstrate the review decision and audit record.
6. Explain how a future ecommerce/inventory connector could stop an order
   before dispatch.

Use demonstration data only. Do not enter real recipient personal information
or describe sample outcomes as legal approval.

## 7. Local demo access

- Showcase: <http://localhost:8069>
- Odoo backend: <http://localhost:8070>
- Local demonstration accounts are documented in [manual.md](./manual.md).

These addresses work on the computer running the Docker stack; they are not
public internet links. Use secure, customer-specific accounts for any hosted
demonstration.

## 8. Success criteria for the next milestone

- A new client can understand the product and complete a sample check without
  setup help.
- Approved, blocked, and needs-review cases all produce understandable
  outcomes.
- A reviewer can resolve an exception and see the resulting audit record.
- A pilot ecommerce or gift-shop order can be stopped or released based on the
  GiftGuard decision.
- A customer can provide and maintain the policy rules being evaluated.
- Demo credentials and personal information are not exposed in a shared or
  public environment.
