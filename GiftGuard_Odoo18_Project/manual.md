# GiftGuard Odoo 18 — User Manual

This manual explains what GiftGuard does, how to start the local project, and
how to use it from account registration through a policy decision and review.
It is saved outside the project folder at `Downloads\GiftGuard_Usage_Manual.md`.

## 1. What GiftGuard does

GiftGuard is an Odoo 18 add-on for checking corporate gift requests against a
recipient organisation's verified policy. A manager maintains the policy and
its rules; a client submits a gift request; GiftGuard records an explainable
decision:

- **Approved** — configured rules allow the gift.
- **Blocked** — a rule prohibits the gift or its value exceeds a hard limit.
- **Needs review** — a reviewer must make a decision, for example when a gift
  exceeds an approval threshold.

The project is rule-based. “Prediction” means evaluating a request against
configured rules; it is not a machine-learning forecast or legal advice. A
decision is not a compliance certification.

The two workspaces have different jobs:

| Workspace | Main tasks |
|---|---|
| **Admin** | Create recipient organisations, upload and verify policies, maintain rules, review requests, and approve/reject admin-access requests. |
| **Client** | Create a client account, submit a gift request, and see the decision and its reason. |

## 2. Requirements and local accounts

- Windows with Docker Desktop and Docker Compose.
- The project folder: `C:\Users\DELL\Downloads\GiftGuard_Odoo18_Project`.
- Enough disk space for the PostgreSQL and Odoo Docker volumes.

For the already configured local database, the admin login is:

- **Username:** `admin`
- **Password:** `GiftGuard@2026`

For a ready-to-use client showcase account:

- **Username:** `democlient`
- **Password:** `DemoClient@2026`

These are local demonstration credentials, not production credentials. On a
new database, use the administrator password chosen during database creation.
The Odoo database-manager master password is separate from the `admin` login:
it is the `admin_passwd` value in `config\odoo.conf`. The example `.env` uses
the same default, but changing `.env` alone does not update that Odoo
configuration value.

## 3. Start the project

Open PowerShell and run:

```powershell
Set-Location C:\Users\DELL\Downloads\GiftGuard_Odoo18_Project
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

In `.env`, replace the sample local PostgreSQL password before first use. Keep
the Odoo master password in `.env` and `config\odoo.conf` aligned if you change
it. Do not overwrite an existing `.env` without first preserving its values.

Start the services:

```powershell
docker compose up --build -d
docker compose ps
```

Wait until the database is healthy and Odoo is running, then open:

- **GiftGuard welcome page:** <http://localhost:8069>
- **Odoo backend/database setup:** <http://localhost:8070>

On a first-time installation, create an Odoo database named `giftguard` at the
backend URL. Use the Odoo master password from `config\odoo.conf`. In Odoo,
update the Apps list and install **GiftGuard Compliance** if it is not already
installed. The existing project database is already configured.

## 4. Register or sign in

From the welcome page, choose **Admin workspace** or **Client workspace**.
Sign-in checks that the account has the role for the selected workspace.

### Client registration

1. Choose **Continue as Client**.
2. Select **New client? Create an account**.
3. Enter a full name, email, unique username, and a password of at least 12
   characters, then confirm the password.
4. On successful registration, the GiftGuard User account is active
   immediately. Sign in with the username and password you just chose.
5. The client account opens the gift-prediction dashboard.

Client registration does not create an organisation or policy. An admin must
set up an active recipient organisation and verified policy before there is a
policy to evaluate.

### Admin access request

1. Choose **Continue as Admin**.
2. Select **New admin? Request access** and submit the registration form.
3. The account remains inactive until an existing GiftGuard Manager approves
   the request. There is no automatic approval and no approval email is sent.
4. An existing manager signs in, opens **Admin Registration Requests**, opens
   the pending request, and chooses **Approve** or **Reject**.
5. After approval, sign in using the username and password entered in the
   request form. Rejected pending accounts are removed.

For the initial local setup, use the existing `admin` account to approve later
admin requests.

## 5. Admin: add an organisation and verify a policy

Do this before expecting a client prediction to use a real policy.

1. Sign in to the Admin workspace.
2. Open **Recipient Organisations** and choose **New**.
3. Enter the organisation name and policy owner. Email domain and policy
   contact email are optional. Save the organisation.
4. Return to the admin dashboard and use **Upload a policy document**.
5. Select the recipient organisation; enter the policy name and owner, review
   date, and source document. The upload accepts selectable-text PDFs or
   UTF-8 TXT files up to 5 MB. Scanned PDFs need OCR before upload.
6. Choose **Extract draft rules**. Extraction creates candidate rules; it does
   not decide what the policy means.
7. Open **Review extracted rules and source text**. Compare every candidate
   with the original policy. Correct, add, or remove rules as needed.
8. Choose **Mark Verified** only after a manager has checked the source,
   effective/review dates, currency, and rules.

Only active, in-date verified policies are used for decisions. Supported rules
include maximum gift value, approval threshold, prohibited category, restricted
deal stage, and recipient request limits. If extraction misses a rule, add it
manually before verifying the policy.

## 6. Client: submit and evaluate a gift request

1. Sign in to the Client workspace.
2. Select the recipient organisation.
3. Enter a pseudonymous recipient reference, gift description, category, gift
   value, and optional deal stage. The amount uses the Odoo company currency.
4. Choose **Check policy**.
5. Review the decision, reason, policy/version, and saved audit record.

Examples:

- A gift within all configured limits may be **Approved**.
- A prohibited category or value above a hard maximum is **Blocked**.
- A gift above an approval threshold may be **Needs review**.

Each check creates a Gift Request record. Use pseudonymous references where
possible and avoid storing personal recipient information that the workflow
does not need.

## 7. Manager: review an exception

1. Sign in with a GiftGuard Manager/Compliance Reviewer account.
2. Open **Gift Requests** and find the request marked **Review Required**.
3. Open it and enter a reviewer note.
4. Choose **Approve Review** or **Reject Review**.
5. Confirm the request status, reviewer, note, and audit messages on the record.

Client accounts cannot perform reviewer actions. Odoo checks reviewer
permissions on the server as well as in the interface.

## 8. Data, logout, and cleanup

PostgreSQL records are stored in the `postgres-data` Docker volume; Odoo
attachments are stored in `odoo-data`. Stopping the containers does not erase
these volumes.

- To sign out, use the Odoo user menu or visit
  <http://localhost:8069/web/session/logout?redirect=/>.
- To stop the project while keeping data:

  ```powershell
  docker compose down
  ```

- To start it again:

  ```powershell
  docker compose up -d
  ```

- **Destructive reset:** `docker compose down -v` removes the database and
  Odoo data volumes, including real users, policies, requests, and attachments.
  Use it only when you intentionally want a completely empty installation.

For ordinary cleanup, archive an organisation and expire its policy instead of
trying to delete a verified policy. Verified/expired policies are intentionally
protected as audit records.

## 9. Troubleshooting and validation

### The welcome page shows “502 Bad Gateway”

Odoo may still be starting. Check:

```powershell
docker compose ps
docker compose logs --tail 100 odoo
```

Wait for the Odoo service to become available, then reload the page.

### “Access denied” or the wrong dashboard opens

Use the correct login page for the account's role. A client account needs the
**GiftGuard User** group; an admin account needs **GiftGuard Manager**. An
admin registration request must be approved before that account can sign in.

### There is no policy to evaluate

Sign in as a manager, create an active recipient organisation, upload and
review the policy document, and mark the policy verified. Check that the policy
is in its effective dates and has active rules.

### Policy extraction returns few or no rules

Use a selectable-text PDF or UTF-8 TXT. Extraction is a draft aid, not a full
policy interpreter. Review the source text and add missing rules manually.

### Run the checks

From the project directory:

```powershell
python tools\validate_addon.py
docker compose --profile test run --rm odoo-test
```

The Odoo test service uses a separate `giftguard_test` database.

## 10. Local-demo security note

The Docker ports are bound to localhost for development. Keep the stack local;
do not expose it directly to the internet or reuse its sample passwords. Client
self-registration creates an internal Odoo account, so a public deployment
needs additional controls such as email verification, rate limiting, monitored
account approval, secure password recovery, and a production security review.
