/** @odoo-module */

import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const STATUSES = [
    { key: "draft", label: "Draft" },
    { key: "approved", label: "Approved" },
    { key: "review_required", label: "Needs review" },
    { key: "blocked", label: "Blocked" },
    { key: "rejected", label: "Rejected" },
];

const STATUS_LABELS = Object.fromEntries(
    STATUSES.map((status) => [status.key, status.label])
);

class GiftGuardDashboard extends Component {
    static template = "giftguard_compliance.GiftGuardDashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.demoRef = useRef("demoPanel");
        this.statuses = STATUSES;
        const reviewBy = new Date();
        reviewBy.setFullYear(reviewBy.getFullYear() + 1);
        const defaultReviewDate = [
            reviewBy.getFullYear(),
            String(reviewBy.getMonth() + 1).padStart(2, "0"),
            String(reviewBy.getDate()).padStart(2, "0"),
        ].join("-");
        this.state = useState({
            loading: true,
            isManager: false,
            metrics: {},
            organisations: [],
            recentRequests: [],
            demoBusy: false,
            demoNote: "",
            demoResult: null,
            policyIntake: {
                organisationId: "",
                name: "Imported receiver policy",
                ownerName: "Compliance team",
                reviewDate: defaultReviewDate,
                filename: "",
                fileData: "",
                busy: false,
                result: null,
            },
            demo: {
                organisationId: "",
                recipientRef: "demo-recipient-001",
                giftDescription: "Branded stationery set",
                category: "stationery",
                amount: "2500",
                dealStage: "",
            },
        });
        onWillStart(() => this.loadDashboard());
    }

    async loadDashboard() {
        this.state.loading = true;
        try {
            const [statusCounts, organisationCount, verifiedPolicyCount, requests, organisations] =
                await Promise.all([
                    Promise.all(
                        STATUSES.map((status) =>
                            this.orm.searchCount("giftguard.request", [
                                ["status", "=", status.key],
                            ])
                        )
                    ),
                    this.orm.searchCount("giftguard.organisation", [["active", "=", true]]),
                    this.orm.searchCount("giftguard.policy", [["state", "=", "verified"]]),
                    this.orm.searchRead(
                        "giftguard.request",
                        [],
                        ["name", "organisation_id", "gift_description", "status", "write_date"],
                        { limit: 5, order: "write_date desc" }
                    ),
                    this.orm.searchRead(
                        "giftguard.organisation",
                        [["active", "=", true]],
                        ["name"],
                        { limit: 100, order: "name asc" }
                    ),
                ]);

            const requestCounts = {};
            STATUSES.forEach((status, index) => {
                requestCounts[status.key] = statusCounts[index];
            });
            this.state.metrics = {
                ...requestCounts,
                totalRequests: statusCounts.reduce((total, count) => total + count, 0),
                activeOrganisations: organisationCount,
                verifiedPolicies: verifiedPolicyCount,
            };
            this.state.organisations = organisations;
            const roleResponse = await fetch("/giftguard/v1/session-role", {
                credentials: "same-origin",
                headers: { Accept: "application/json" },
            });
            if (!roleResponse.ok) {
                throw new Error("Could not verify the current GiftGuard role.");
            }
            const roleData = await roleResponse.json();
            this.state.isManager = Boolean(roleData.is_manager);
            if (!organisations.some((org) => org.id === Number(this.state.demo.organisationId))) {
                this.state.demo.organisationId = organisations[0]?.id || "";
            }
            if (!organisations.some((org) => org.id === Number(this.state.policyIntake.organisationId))) {
                this.state.policyIntake.organisationId = organisations[0]?.id || "";
            }
            this.state.recentRequests = requests.map((request) => ({
                ...request,
                organisationName: request.organisation_id ? request.organisation_id[1] : "",
                statusLabel: STATUS_LABELS[request.status] || request.status,
            }));
        } catch (error) {
            this.notification.add(error.message || "Could not load GiftGuard activity.", {
                type: "danger",
            });
        } finally {
            this.state.loading = false;
        }
    }

    focusDemo() {
        this.demoRef.el?.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    openRequests(status) {
        const domain = status ? [["status", "=", status]] : [];
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: status ? STATUS_LABELS[status] : "Gift Requests",
            res_model: "giftguard.request",
            views: [[false, "list"], [false, "form"]],
            domain,
            target: "current",
        });
    }

    openRequest(requestId) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: "Gift Request",
            res_model: "giftguard.request",
            res_id: requestId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAction(xmlId) {
        return this.action.doAction(xmlId);
    }

    onPolicyFileChange(event) {
        const file = event.target.files?.[0];
        if (!file) return;
        if (file.size > 5 * 1024 * 1024) {
            this.notification.add("Policy documents must be 5 MB or smaller.", { type: "warning" });
            event.target.value = "";
            return;
        }
        if (!/\.(pdf|txt)$/i.test(file.name)) {
            this.notification.add("Upload a searchable PDF or UTF-8 text file.", { type: "warning" });
            event.target.value = "";
            return;
        }
        const reader = new FileReader();
        reader.onload = () => {
            this.state.policyIntake.filename = file.name;
            this.state.policyIntake.fileData = String(reader.result).split(",")[1] || "";
            this.state.policyIntake.result = null;
        };
        reader.onerror = () => this.notification.add("Could not read the selected file.", { type: "danger" });
        reader.readAsDataURL(file);
    }

    async receivePolicyDocument() {
        const intake = this.state.policyIntake;
        if (!intake.organisationId || !intake.filename || !intake.fileData || !intake.name.trim()) {
            this.notification.add("Choose an organisation, enter a policy name, and select a document.", {
                type: "warning",
            });
            return;
        }
        intake.busy = true;
        try {
            const [policyId] = await this.orm.create("giftguard.policy", [{
                name: intake.name.trim(),
                organisation_id: Number(intake.organisationId),
                source_reference: intake.filename,
                owner_name: intake.ownerName.trim() || "Compliance team",
                review_date: intake.reviewDate,
                document_file: intake.fileData,
                document_filename: intake.filename,
            }]);
            const result = await this.orm.call("giftguard.policy", "action_extract_document", [[policyId]]);
            intake.result = result;
            await this.loadDashboard();
            this.notification.add(
                `${result.candidate_rule_count} candidate rule(s) extracted. Review them against the original before verification.`,
                { type: "success" }
            );
        } catch (error) {
            this.notification.add(
                error.message || "The policy document could not be processed.",
                { type: "danger" }
            );
        } finally {
            intake.busy = false;
        }
    }

    openPolicy(policyId) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: "Review extracted policy rules",
            res_model: "giftguard.policy",
            res_id: policyId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async createDemoSetup() {
        this.state.demoBusy = true;
        try {
            const organisationName = "GiftGuard Demo Recipient";
            const [existingOrganisation] = await this.orm.searchRead(
                "giftguard.organisation",
                [["name", "=", organisationName], ["active", "=", true]],
                ["name"],
                { limit: 1 }
            );
            const organisationId = existingOrganisation
                ? existingOrganisation.id
                : (await this.orm.create("giftguard.organisation", [{
                    name: organisationName,
                    policy_owner: "GiftGuard Demo Policy Owner",
                    domain: "demo-recipient.example",
                }]))[0];

            const [organisation] = await this.orm.read(
                "giftguard.organisation", [organisationId], ["company_id"]
            );
            const [company] = await this.orm.read(
                "res.company", [organisation.company_id[0]], ["currency_id"]
            );
            const currencyId = company.currency_id[0];
            const now = new Date();
            const dateText = (date) => [
                date.getFullYear(),
                String(date.getMonth() + 1).padStart(2, "0"),
                String(date.getDate()).padStart(2, "0"),
            ].join("-");
            const today = dateText(now);
            const reviewDate = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 365);
            const [currentPolicy] = await this.orm.searchRead(
                "giftguard.policy",
                [
                    ["organisation_id", "=", organisationId],
                        ["name", "=", "GiftGuard Demo Policy"],
                    ["state", "=", "verified"],
                    ["effective_date", "<=", today],
                    ["review_date", ">=", today],
                ],
                ["id"],
                { limit: 1, order: "effective_date desc, id desc" }
            );

            if (!currentPolicy) {
                const [policyId] = await this.orm.create("giftguard.policy", [{
                    name: "GiftGuard Demo Policy",
                    organisation_id: organisationId,
                    source_reference: "Dashboard demonstration policy",
                    owner_name: "GiftGuard Demo Policy Owner",
                    review_date: dateText(reviewDate),
                    rule_ids: [
                        [0, 0, {
                            rule_type: "max_value", currency_id: currencyId, amount: 10000,
                            description: "Block gifts above 10,000 in company currency.",
                        }],
                        [0, 0, {
                            rule_type: "approval_threshold", currency_id: currencyId, amount: 5000,
                            description: "Review gifts above 5,000 in company currency.",
                        }],
                        [0, 0, {
                            rule_type: "prohibited_category", category: "alcohol",
                            description: "Alcohol gifts are prohibited.",
                        }],
                        [0, 0, {
                            rule_type: "deal_stage", deal_stage: "negotiation",
                            description: "Review gifts during negotiation.",
                        }],
                        [0, 0, {
                            rule_type: "recipient_limit", max_sends: 3, period_days: 30,
                            description: "Limit to three approved requests in 30 days.",
                        }],
                    ],
                }]);
                await this.orm.call("giftguard.policy", "action_verify", [[policyId]]);
            }

            await this.loadDashboard();
            this.state.demo.organisationId = organisationId;
            this.notification.add("The sample recipient and verified policy are ready for the demo.", {
                type: "success",
            });
        } catch (error) {
            this.notification.add(
                error.message || "A GiftGuard manager is needed to prepare the verified sample policy.",
                { type: "danger" }
            );
        } finally {
            this.state.demoBusy = false;
        }
    }

    useSample(kind) {
        const samples = {
            standard: {
                giftDescription: "Branded stationery set",
                category: "stationery",
                amount: "2500",
                dealStage: "",
            },
            highValue: {
                giftDescription: "Premium executive gift basket",
                category: "gift basket",
                amount: "250000",
                dealStage: "",
            },
            negotiation: {
                giftDescription: "Client appreciation gift",
                category: "stationery",
                amount: "2500",
                dealStage: "negotiation",
            },
        };
        Object.assign(this.state.demo, samples[kind] || samples.standard);
        this.state.demoNote = "";
        this.state.demoResult = null;
    }

    async runDemo() {
        const demo = this.state.demo;
        const amount = Number(demo.amount);
        if (!demo.organisationId || !demo.recipientRef.trim() || !demo.giftDescription.trim() ||
            !demo.category.trim() || !Number.isFinite(amount) || amount < 0) {
            this.notification.add("Choose an organisation and complete the required gift details.", {
                type: "warning",
            });
            return;
        }

        this.state.demoBusy = true;
        this.state.demoResult = null;
        try {
            const [requestId] = await this.orm.create("giftguard.request", [{
                organisation_id: Number(demo.organisationId),
                recipient_ref: demo.recipientRef.trim(),
                gift_description: demo.giftDescription.trim(),
                category: demo.category.trim(),
                amount,
                deal_stage: demo.dealStage.trim() || false,
            }]);
            await this.orm.call("giftguard.request", "action_evaluate", [[requestId]]);
            await this.loadDemoResult(requestId);
            await this.loadDashboard();
        } catch (error) {
            this.notification.add(error.message || "The policy check could not be completed.", {
                type: "danger",
            });
        } finally {
            this.state.demoBusy = false;
        }
    }

    async loadDemoResult(requestId) {
        const [record] = await this.orm.read("giftguard.request", [requestId], [
            "name", "organisation_id", "status", "decision_reason", "policy_id",
            "policy_version", "evaluated_at", "amount", "currency_id", "gift_description",
            "reviewer_note",
        ]);
        this.state.demoResult = {
            ...record,
            statusLabel: STATUS_LABELS[record.status] || record.status,
            organisationName: record.organisation_id ? record.organisation_id[1] : "",
            policyName: record.policy_id ? record.policy_id[1] : "No current verified policy",
        };
        this.state.demoNote = "";
    }

    async resolveDemoReview(action) {
        const result = this.state.demoResult;
        const note = this.state.demoNote.trim();
        if (!result || result.status !== "review_required" || !note) {
            this.notification.add("Add a reviewer note before resolving this request.", {
                type: "warning",
            });
            return;
        }
        this.state.demoBusy = true;
        try {
            await this.orm.write("giftguard.request", [result.id], { reviewer_note: note });
            await this.orm.call("giftguard.request", action, [[result.id]]);
            await this.loadDemoResult(result.id);
            await this.loadDashboard();
        } catch (error) {
            this.notification.add(error.message || "Only an authorised reviewer can resolve this request.", {
                type: "danger",
            });
        } finally {
            this.state.demoBusy = false;
        }
    }
}

registry.category("actions").add("giftguard_compliance.dashboard", GiftGuardDashboard);
registry.category("actions").add("giftguard_compliance.admin_dashboard", GiftGuardDashboard);
