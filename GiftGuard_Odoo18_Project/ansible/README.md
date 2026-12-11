# Deploy GiftGuard with Ansible

This playbook copies the GiftGuard add-on into an existing Odoo 18 server and
installs or upgrades it in the selected database. Users sign in through Odoo's
native login; GiftGuard's User, Reviewer, and Manager groups control access.

## Configure

Create an inventory with an `odoo` host group, configure SSH access and privilege
escalation, then override these defaults in `group_vars/odoo.yml` as needed:

- `odoo_addons_dir`: custom add-ons directory already present in `addons_path`.
- `odoo_service_name`: systemd service name for the existing Odoo instance.
- `odoo_cli`: Odoo command-line executable.
- `odoo_config`: Odoo configuration file.
- `odoo_database`: existing database to update.
- `odoo_system_user`: operating-system account that runs Odoo.

Run it from this project so Ansible can find the add-on source:

    ansible-playbook -i inventory.ini ansible/deploy_giftguard.yml

After deployment, assign users to the GiftGuard groups in Odoo. A manager adds
the recipient organisation and its policy rules, then verifies the active
policy. Users can submit gift requests; GiftGuard evaluates each against the
current verified policy and sends ambiguous cases to a reviewer.
