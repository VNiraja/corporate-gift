(() => {
    const box = document.querySelector(".box[data-role]");
    const form = document.querySelector(".gg-auth-form");
    if (!box || !form) return;

    const role = box.dataset.role;
    const group = role === "admin"
        ? "giftguard_compliance.group_giftguard_manager"
        : "giftguard_compliance.group_giftguard_user";
    const errorBox = form.querySelector(".error");
    const button = form.querySelector("button[type=submit]");
    const registrationToggle = document.querySelector(".register-toggle");
    const registrationPanel = document.querySelector(".registration");
    const registrationForm = document.querySelector(".gg-registration-form");

    if (registrationToggle && registrationPanel && registrationForm) {
        registrationToggle.addEventListener("click", () => {
            registrationPanel.hidden = !registrationPanel.hidden;
            registrationToggle.setAttribute("aria-expanded", String(!registrationPanel.hidden));
        });

        registrationForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const registerButton = registrationForm.querySelector("button[type=submit]");
            const registrationError = registrationForm.querySelector(".error");
            const registrationMessage = registrationForm.querySelector(".registration-message");
            const formData = new FormData(registrationForm);
            registrationError.textContent = "";
            registrationMessage.textContent = "";
            registerButton.disabled = true;
            registerButton.textContent = "Submitting...";
            try {
                const csrf = await rpc("/giftguard/v1/csrf-token", {});
                if (!csrf?.token) throw new Error("Could not start a secure registration session.");
                const result = await rpc("/giftguard/v1/register", {
                    csrf_token: csrf.token,
                    role,
                    name: String(formData.get("name") || ""),
                    email: String(formData.get("email") || ""),
                    login: String(formData.get("login") || ""),
                    password: String(formData.get("password") || ""),
                    confirm_password: String(formData.get("confirm_password") || ""),
                });
                registrationMessage.textContent = result.status === "pending"
                    ? "Request submitted. An existing GiftGuard Manager must approve it before you can sign in."
                    : "Account created. You can now sign in with your new credentials.";
                registrationForm.reset();
            } catch (error) {
                registrationError.textContent = error.message || "Registration failed. Please try again.";
            } finally {
                registerButton.disabled = false;
                registerButton.textContent = role === "admin"
                    ? "Submit access request"
                    : "Create client account";
            }
        });
    }

    async function rpc(url, params) {
        const callKw = url.match(/\/web\/dataset\/call_kw\/([^/]+)\/([^/?]+)/);
        const rpcParams = callKw
            ? { model: decodeURIComponent(callKw[1]), method: decodeURIComponent(callKw[2]), ...params }
            : params;
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ jsonrpc: "2.0", method: "call", params: rpcParams, id: Date.now() }),
        });
        const payload = await response.json();
        if (payload.error) {
            throw new Error(payload.error.data?.message || payload.error.message || "Sign-in failed.");
        }
        return payload.result;
    }

    async function clearSession() {
        try { await rpc("/web/session/destroy", {}); } catch (_error) { /* Session may already be empty. */ }
    }

    async function getOdooDatabase() {
        try {
            const response = await fetch("/web/database/list", {
                method: "GET",
                credentials: "same-origin",
                headers: { "Accept": "application/json" },
            });
            if (response.ok) {
                const payload = await response.json();
                const databases = Array.isArray(payload)
                    ? payload
                    : (payload.result?.databases || payload.result || []);
                if (databases.includes("giftguard")) return "giftguard";
                if (databases.length === 1) return databases[0];
            }
        } catch (_error) {
            // Fall back to the configured showcase database.
        }
        return "giftguard";
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        errorBox.textContent = "";
        button.disabled = true;
        button.textContent = "Signing in...";
        let authenticated = false;
        const formData = new FormData(form);
        try {
            const database = await getOdooDatabase();
            const session = await rpc("/web/session/authenticate", {
                db: database,
                login: String(formData.get("login") || "").trim(),
                password: String(formData.get("password") || ""),
            });
            if (!session?.uid) throw new Error("The username or password was not accepted.");
            authenticated = true;

            const roleResponse = await fetch("/giftguard/v1/session-role", {
                method: "GET",
                credentials: "same-origin",
                headers: { "Accept": "application/json" },
            });
            if (!roleResponse.ok) throw new Error("Could not verify the GiftGuard role.");
            const roleData = await roleResponse.json();
            const hasRole = role === "admin"
                ? roleData.is_manager
                : roleData.is_user;
            if (!hasRole) {
                await clearSession();
                throw new Error(role === "admin"
                    ? "This account needs the GiftGuard Manager role."
                    : "This account needs the GiftGuard User role.");
            }

            const actionId = roleData.dashboard_action_id;
            if (!actionId) throw new Error("The requested GiftGuard dashboard is not installed.");
            window.location.assign(`/web?db=giftguard#action=${actionId}`);
        } catch (error) {
            if (authenticated) await clearSession();
            errorBox.textContent = error.message || "Could not sign in. Please try again.";
            form.querySelector("input[type=password]").value = "";
            button.disabled = false;
            button.textContent = role === "admin" ? "Sign in as Admin" : "Sign in as Client";
        }
    });
})();
