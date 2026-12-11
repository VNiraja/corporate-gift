(() => {
    const root = document.querySelector(".o_giftguard_public_demo");
    if (!root) return;

    const totals = { approved: 0, review_required: 0, blocked: 0, rejected: 0 };
    const approvedByRecipient = new Map();
    let sequence = 0;
    let current = null;

    const byId = (id) => document.getElementById(id);
    const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (char) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[char]));
    const labels = {
        approved: "Approved",
        review_required: "Needs review",
        blocked: "Blocked",
        rejected: "Rejected",
    };

    function updateCounts() {
        byId("gg-total").textContent = Object.values(totals).reduce((sum, count) => sum + count, 0);
        byId("gg-approved-count").textContent = totals.approved;
        byId("gg-review-count").textContent = totals.review_required;
        byId("gg-blocked-count").textContent = totals.blocked + totals.rejected;
    }

    function addHistory(item) {
        const history = byId("gg-history");
        if (history.querySelector(".gg-muted")) history.replaceChildren();
        const row = document.createElement("div");
        row.className = "gg-history-row";
        row.dataset.request = item.id;
        row.innerHTML = `<div><strong>${escapeHtml(item.id)}</strong><span>${escapeHtml(item.description)}</span></div><b class="gg-status-pill is-${item.status}">${labels[item.status]}</b>`;
        history.prepend(row);
    }

    function updateHistory(item) {
        const row = byId("gg-history").querySelector(`[data-request="${item.id}"]`);
        if (!row) return;
        const badge = row.querySelector(".gg-status-pill");
        badge.className = `gg-status-pill is-${item.status}`;
        badge.textContent = labels[item.status];
    }

    function showResult(item) {
        const result = byId("gg-result");
        result.hidden = false;
        result.className = `gg-result is-${item.status}`;
        byId("gg-result-status").textContent = labels[item.status];
        byId("gg-result-reason").textContent = item.reason;
        byId("gg-result-icon").textContent = item.status === "approved" ? "✓" : item.status === "blocked" ? "×" : "!";
        byId("gg-request-ref").textContent = item.id;
        byId("gg-audit-details").innerHTML = `
            <span><b>Organisation</b> Northstar Demo Ltd</span>
            <span><b>Gift</b> ${escapeHtml(item.description)}</span>
            <span><b>Amount</b> INR ${item.amount.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</span>
            <span><b>Policy</b> GiftGuard Demo Policy · v1</span>
            <span><b>Checked</b> ${new Date().toLocaleString()}</span>`;
        byId("gg-review").hidden = item.status !== "review_required";
        byId("gg-note").value = "";
        result.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function runCheck() {
        const recipient = byId("gg-recipient").value.trim();
        const description = byId("gg-description").value.trim();
        const category = byId("gg-category").value.trim();
        const amount = Number(byId("gg-amount").value);
        const stage = byId("gg-stage").value.trim().toLowerCase();
        if (!recipient || !description || !category || !Number.isFinite(amount) || amount < 0) {
            window.alert("Enter a recipient reference, gift, category, and non-negative value.");
            return;
        }

        const blocks = [];
        const reviews = [];
        if (amount > 10000) blocks.push("Gift value exceeds the sample maximum of INR 10,000.");
        if (category.toLowerCase() === "alcohol") blocks.push("The sample policy prohibits alcohol gifts.");
        if ((approvedByRecipient.get(recipient) || 0) >= 3) blocks.push("Recipient limit reached: 3 approved requests in this demo.");
        if (amount > 5000 && amount <= 10000) reviews.push("Gift exceeds the INR 5,000 approval threshold.");
        if (stage === "negotiation") reviews.push("Gifts during negotiation require compliance review.");

        sequence += 1;
        const status = blocks.length ? "blocked" : reviews.length ? "review_required" : "approved";
        current = {
            id: `DEMO-${String(sequence).padStart(4, "0")}`,
            recipient,
            description,
            amount,
            status,
            reason: blocks.length ? blocks.join(" ") : reviews.length ? reviews.join(" ") : "All sample policy rules passed.",
        };
        totals[status] += 1;
        if (status === "approved") approvedByRecipient.set(recipient, (approvedByRecipient.get(recipient) || 0) + 1);
        updateCounts();
        addHistory(current);
        showResult(current);
    }

    function resolveReview(status) {
        const note = byId("gg-note").value.trim();
        if (!current || current.status !== "review_required") return;
        if (!note) {
            window.alert("Add a reviewer note before resolving this request.");
            byId("gg-note").focus();
            return;
        }
        totals.review_required -= 1;
        totals[status] += 1;
        if (status === "approved") approvedByRecipient.set(current.recipient, (approvedByRecipient.get(current.recipient) || 0) + 1);
        current.status = status;
        current.reason = `${status === "approved" ? "Approved" : "Rejected"} by demo reviewer. Note: ${note}`;
        updateCounts();
        updateHistory(current);
        showResult(current);
    }

    root.addEventListener("click", (event) => {
        const sample = event.target.closest("[data-sample]");
        if (sample) {
            const examples = {
                standard: ["Branded stationery set", "stationery", "2500", ""],
                high: ["Premium executive gift basket", "gift basket", "250000", ""],
                negotiation: ["Client appreciation gift", "stationery", "2500", "negotiation"],
            };
            const [description, category, amount, stage] = examples[sample.dataset.sample];
            byId("gg-description").value = description;
            byId("gg-category").value = category;
            byId("gg-amount").value = amount;
            byId("gg-stage").value = stage;
        }
    });
    byId("gg-check").addEventListener("click", runCheck);
    byId("gg-approve").addEventListener("click", () => resolveReview("approved"));
    byId("gg-reject").addEventListener("click", () => resolveReview("rejected"));
    updateCounts();
})();
