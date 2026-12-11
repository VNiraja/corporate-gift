# GiftGuard Odoo 18

GiftGuard is an Odoo 18 add-on for checking corporate gift requests against
organisation-authorised policies. It records an explainable decision and sends
exceptions to a compliance reviewer. It is a prototype, not legal advice or a
compliance certification.

## Project layout

```text
GiftGuard_Odoo18_Project/
├── addons/
│   ├── custom/
│   │   └── giftguard_compliance/
│   └── oca/
├── config/
│   └── odoo.conf
├── docs/
├── scripts/
├── tools/
├── Dockerfile
└── compose.yml
```

## Start the local development stack

Requirements: Docker Desktop with Docker Compose.

1. Copy `.env.example` to `.env` and replace both development passwords.
2. From this directory, run `docker compose up --build -d`.
3. Open `http://localhost:8069` and choose Admin or Client to sign in.
   The no-login sample workflow demo is available from the welcome page.
   The Odoo backend is available directly at `http://localhost:8070`.
   Create a database named `giftguard` there if one does not already exist.
   Use `ODOO_MASTER_PASSWORD` from `.env` as the master password.
4. Update the Apps list and install **GiftGuard Compliance**.

View logs with `docker compose logs -f odoo`; stop the stack with
`docker compose down`. The named PostgreSQL and Odoo volumes are retained.
Use `docker compose down -v` only when you intentionally want to erase local
database and Odoo data.

The database and application ports are for local development. Do not reuse the
sample passwords or expose this stack publicly.

## Validate and test

Run the dependency-free structural checks:

```powershell
python tools/validate_addon.py
```

Run Odoo's module tests in the Docker stack:

```powershell
Copy-Item .env.example .env
# Set real local-only values in .env before continuing.
docker compose --profile test run --rm odoo-test
```

The test service installs `giftguard_compliance` into a separate
`giftguard_test` database and exits after the test run.

## Add GiftGuard to an existing Odoo system

The welcome page at `http://localhost:8069` offers separate Admin and Client
sign-in pages. Both authenticate through Odoo and check the selected GiftGuard
role before opening the dashboard. A no-login browser-only sample workflow is
available there as a separate demo. The Odoo backend is at
`http://localhost:8070`; its dashboard runs checks against configured policy
rules and records decisions for review.

The Client sign-in page lets people create a GiftGuard User account; usernames
must be unique and passwords must contain at least 12 characters. The Admin
sign-in page accepts admin-access requests, but new manager accounts remain
inactive until an existing GiftGuard Manager approves them from **Admin
Registration Requests**. Registration does not delete or reset existing
accounts or GiftGuard records.

GiftGuard Managers also get a policy-document intake section on that dashboard.
It accepts searchable PDF or UTF-8 text files, extracts candidate rules into a
Draft policy, and requires a manager to review the source and candidate rules
before verification. Scanned PDFs need OCR first; text extraction does not
replace human policy interpretation.

GiftGuard Managers can permanently delete GiftGuard records from their list or
form actions. This removes audit history, so use it carefully. Related records
must be deleted first: delete requests before their policies or organisations,
then delete policies before organisations. Deleting a policy also deletes its
rules. Deleting a pending admin registration removes its inactive pending
account; deleting an approved registration does not delete the active user.

An Ansible playbook is provided for copying the add-on to an existing Odoo 18
server and installing or upgrading it: see [ansible/README.md](ansible/README.md).
Set the playbook variables to match that server's add-ons path, service, CLI,
configuration file, database, and Odoo operating-system user.

The local PostgreSQL databases are `giftguard` (application), `giftguard_test`
(test runs), and `postgres` (maintenance). PostgreSQL does not impose a fixed
Odoo record-count cap; available storage is limited by free disk space for the
Docker `postgres-data` volume. Current database sizes vary as records and
attachments are added.

## Documentation

- [Development and module installation](docs/DEVELOPMENT.md)
- [Architecture and data flow](docs/ARCHITECTURE.md)
- [Security and deployment limitations](docs/SECURITY.md)
- [Add-on README](addons/custom/giftguard_compliance/README.md)
- [Add-on installation steps](addons/custom/giftguard_compliance/INSTALL.md)
