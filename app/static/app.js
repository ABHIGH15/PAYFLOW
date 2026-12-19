(function () {
  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

  const sidebar = document.getElementById("sidebar");
  const menuToggle = document.getElementById("menuToggle");
  if (menuToggle && sidebar) {
    menuToggle.addEventListener("click", () => {
      sidebar.classList.toggle("open");
    });
  }

  function showToast(message, type) {
    const area = document.getElementById("toastArea");
    if (!area) return;
    area.innerHTML = "";
    const box = document.createElement("div");
    box.className = "alert " + (type === "error" ? "alert-error" : "alert-success");
    box.textContent = message;
    area.appendChild(box);
  }

  function setBadge(id, text, variant) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
    el.className = "badge badge-" + variant;
  }

  function formatAmount(amount, currency) {
    const value = (Number(amount) / 100).toFixed(2);
    return `${value} ${currency || "USD"}`;
  }

  function formatTime(isoString) {
    if (!isoString) return "—";
    const d = new Date(isoString);
    return Number.isNaN(d.getTime()) ? isoString : d.toLocaleString();
  }

  function makeCell(text, className) {
    const td = document.createElement("td");
    if (className) td.className = className;
    td.textContent = text;
    return td;
  }

  function makeBadge(text, variant) {
    const span = document.createElement("span");
    span.className = "badge badge-" + variant;
    span.textContent = text;
    return span;
  }

  function makeBadgeCell(text, variant) {
    const td = document.createElement("td");
    td.appendChild(makeBadge(text, variant));
    return td;
  }

  function deliveryVariant(status) {
    if (status === "accepted") return "success";
    if (status === "failed") return "danger";
    return "warn";
  }

  async function apiRequest(url, options) {
    const opts = Object.assign({}, options || {});
    const headers = Object.assign(
      {
        Accept: "application/json",
        "X-CSRF-Token": csrfToken,
      },
      opts.headers || {}
    );
    if (opts.body && typeof opts.body === "object") {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    opts.headers = headers;
    opts.credentials = "same-origin";

    const res = await fetch(url, opts);
    if (res.status === 401) {
      window.location.href = "/login";
      throw new Error("Session expired. Redirecting to login.");
    }

    const raw = await res.text();
    let data = null;
    try {
      data = raw ? JSON.parse(raw) : null;
    } catch (_e) {
      data = null;
    }

    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      if (data && typeof data.detail === "string") {
        msg = data.detail;
      } else if (data && Array.isArray(data.detail)) {
        msg = data.detail.map((d) => `${(d.loc || []).join(".")}: ${d.msg}`).join("; ");
      }
      throw new Error(msg);
    }
    return data;
  }

  async function refreshHeaderHealth() {
    try {
      const res = await fetch("/health", { headers: { Accept: "application/json" } });
      if (res.ok) {
        setBadge("headerHealthBadge", "System Healthy", "success");
      } else {
        setBadge("headerHealthBadge", "DB Disconnected", "danger");
      }
    } catch (_e) {
      setBadge("headerHealthBadge", "API Offline", "danger");
    }
  }

  function addDetailRow(grid, label, value, isMono) {
    const l = document.createElement("div");
    l.className = "detail-label";
    l.textContent = label;
    const v = document.createElement("div");
    if (isMono) v.className = "mono";
    v.textContent = value || "—";
    grid.appendChild(l);
    grid.appendChild(v);
  }

  // -------------------- OVERVIEW PAGE --------------------
  function renderOverviewPayments(payments) {
    const tbody = document.getElementById("recentPaymentsBody");
    if (!tbody) return;
    tbody.innerHTML = "";
    if (!payments.length) {
      const tr = document.createElement("tr");
      const td = makeCell("No payments recorded yet.", "empty-cell");
      td.colSpan = 5;
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }
    payments.forEach((p) => {
      const tr = document.createElement("tr");
      tr.appendChild(makeCell(p.id, "mono"));
      tr.appendChild(makeCell(p.merchant_id, "mono"));
      tr.appendChild(makeCell(formatAmount(p.amount, p.currency)));
      tr.appendChild(makeBadgeCell(p.status, p.status === "succeeded" ? "success" : "danger"));
      tr.appendChild(makeCell(formatTime(p.created_at)));
      tbody.appendChild(tr);
    });
  }

  function renderOverviewEvents(events) {
    const tbody = document.getElementById("recentEventsBody");
    if (!tbody) return;
    tbody.innerHTML = "";
    if (!events.length) {
      const tr = document.createElement("tr");
      const td = makeCell("No automation events recorded yet.", "empty-cell");
      td.colSpan = 5;
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }
    events.forEach((e) => {
      const tr = document.createElement("tr");
      tr.appendChild(makeCell(e.id, "mono"));
      tr.appendChild(makeCell(e.event_type, "mono"));
      tr.appendChild(makeBadgeCell(e.delivery_status, deliveryVariant(e.delivery_status)));
      tr.appendChild(makeCell(e.http_status_code ? String(e.http_status_code) : "—"));
      tr.appendChild(makeCell(formatTime(e.created_at)));
      tbody.appendChild(tr);
    });
  }

  async function loadOverview() {
    try {
      const data = await apiRequest("/api/overview");
      const dbHealthy = data.health.database === "connected";
      setBadge("apiStatus", "Online", "success");
      setBadge("dbStatus", dbHealthy ? "Connected" : "Disconnected", dbHealthy ? "success" : "danger");
      setBadge(
        "webhookConfigStatus",
        data.health.webhook_configured ? "Configured" : "Not Configured",
        data.health.webhook_configured ? "success" : "warn"
      );
      setBadge("headerHealthBadge", dbHealthy ? "System Healthy" : "DB Disconnected", dbHealthy ? "success" : "danger");

      document.getElementById("kpiMerchants").textContent = data.kpis.total_merchants;
      document.getElementById("kpiCustomers").textContent = data.kpis.total_customers;
      document.getElementById("kpiPayments").textContent = data.kpis.total_payments;
      document.getElementById("kpiSucceeded").textContent = data.kpis.succeeded_payments;
      document.getElementById("kpiFailed").textContent = data.kpis.failed_payments;

      renderOverviewPayments(data.recent_payments);
      renderOverviewEvents(data.recent_webhook_events);
    } catch (err) {
      setBadge("headerHealthBadge", "Error", "danger");
      showToast(`Failed to load overview: ${err.message}`, "error");
    }
  }

  // -------------------- MERCHANTS PAGE --------------------
  async function loadMerchants(query) {
    const tbody = document.getElementById("merchantsTableBody");
    if (!tbody) return;
    try {
      const url = query ? `/merchants?q=${encodeURIComponent(query)}` : "/merchants";
      const rows = await apiRequest(url);
      tbody.innerHTML = "";
      if (!rows.length) {
        const tr = document.createElement("tr");
        const td = makeCell("No merchants found.", "empty-cell");
        td.colSpan = 5;
        tr.appendChild(td);
        tbody.appendChild(tr);
        return;
      }
      rows.forEach((m) => {
        const tr = document.createElement("tr");
        tr.appendChild(makeCell(m.id, "mono"));
        tr.appendChild(makeCell(m.name));
        tr.appendChild(makeCell(m.email));
        tr.appendChild(makeCell(formatTime(m.created_at)));

        const actionTd = document.createElement("td");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary btn-sm";
        btn.textContent = "Inspect";
        btn.addEventListener("click", () => inspectMerchant(m.id));
        actionTd.appendChild(btn);
        tr.appendChild(actionTd);
        tbody.appendChild(tr);
      });
    } catch (err) {
      showToast(`Failed to load merchants: ${err.message}`, "error");
    }
  }

  async function inspectMerchant(merchantId) {
    const body = document.getElementById("merchantDetailBody");
    const idLabel = document.getElementById("merchantDetailId");
    if (!body || !idLabel) return;
    idLabel.textContent = merchantId;
    body.textContent = "Loading merchant details...";

    try {
      const data = await apiRequest(`/api/merchants/${encodeURIComponent(merchantId)}`);
      body.innerHTML = "";
      const grid = document.createElement("div");
      grid.className = "detail-list";
      addDetailRow(grid, "Name", data.merchant.name);
      addDetailRow(grid, "Email", data.merchant.email);
      addDetailRow(grid, "Created", formatTime(data.merchant.created_at));
      body.appendChild(grid);

      const cTitle = document.createElement("div");
      cTitle.className = "sub-heading";
      cTitle.textContent = `Customers (${data.customers.length})`;
      body.appendChild(cTitle);

      const cList = document.createElement("div");
      cList.className = "mini-list";
      if (!data.customers.length) {
        const p = document.createElement("p");
        p.className = "muted-text";
        p.textContent = "No customers linked to this merchant yet.";
        cList.appendChild(p);
      } else {
        data.customers.forEach((c) => {
          const item = document.createElement("div");
          item.className = "mini-item";
          const left = document.createElement("span");
          left.textContent = `${c.name} (${c.email})`;
          const right = document.createElement("span");
          right.className = "mono";
          right.textContent = c.id;
          item.appendChild(left);
          item.appendChild(right);
          cList.appendChild(item);
        });
      }
      body.appendChild(cList);

      const pTitle = document.createElement("div");
      pTitle.className = "sub-heading";
      pTitle.textContent = `Payments (${data.payments.length})`;
      body.appendChild(pTitle);

      const pList = document.createElement("div");
      pList.className = "mini-list";
      if (!data.payments.length) {
        const p = document.createElement("p");
        p.className = "muted-text";
        p.textContent = "No payments for this merchant yet.";
        pList.appendChild(p);
      } else {
        data.payments.forEach((p) => {
          const item = document.createElement("div");
          item.className = "mini-item";
          const left = document.createElement("span");
          left.className = "mono";
          left.textContent = `${p.id} · ${formatAmount(p.amount, p.currency)}`;
          item.appendChild(left);
          item.appendChild(makeBadge(p.status, p.status === "succeeded" ? "success" : "danger"));
          pList.appendChild(item);
        });
      }
      body.appendChild(pList);
    } catch (err) {
      body.textContent = `Error: ${err.message}`;
    }
  }

  function initMerchantsPage() {
    const form = document.getElementById("createMerchantForm");
    const searchForm = document.getElementById("merchantSearchForm");
    const searchInput = document.getElementById("merchantSearchInput");
    const clearBtn = document.getElementById("merchantClearSearch");

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("createMerchantBtn");
      btn.disabled = true;
      try {
        const created = await apiRequest("/merchants", {
          method: "POST",
          body: {
            name: document.getElementById("merchantName").value.trim(),
            email: document.getElementById("merchantEmail").value.trim(),
          },
        });
        form.reset();
        showToast(`Created merchant ${created.name} (${created.id})`, "success");
        await loadMerchants(searchInput.value.trim());
        await inspectMerchant(created.id);
      } catch (err) {
        showToast(`Could not create merchant: ${err.message}`, "error");
      } finally {
        btn.disabled = false;
      }
    });

    searchForm.addEventListener("submit", (e) => {
      e.preventDefault();
      loadMerchants(searchInput.value.trim());
    });

    clearBtn.addEventListener("click", () => {
      searchInput.value = "";
      loadMerchants("");
    });

    loadMerchants("");
  }

  // -------------------- CUSTOMERS PAGE --------------------
  async function populateMerchantSelect(selectEl, placeholderText) {
    const merchants = await apiRequest("/merchants");
    selectEl.innerHTML = "";
    const first = document.createElement("option");
    first.value = "";
    first.textContent = merchants.length ? placeholderText : "Create a merchant first";
    selectEl.appendChild(first);
    merchants.forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m.id;
      opt.textContent = `${m.name} (${m.id})`;
      selectEl.appendChild(opt);
    });
    return merchants;
  }

  async function loadCustomers(merchantId) {
    const tbody = document.getElementById("customersTableBody");
    if (!tbody) return;
    try {
      const url = merchantId ? `/customers?merchant_id=${encodeURIComponent(merchantId)}` : "/customers";
      const rows = await apiRequest(url);
      tbody.innerHTML = "";
      if (!rows.length) {
        const tr = document.createElement("tr");
        const td = makeCell("No customers found.", "empty-cell");
        td.colSpan = 6;
        tr.appendChild(td);
        tbody.appendChild(tr);
        return;
      }
      rows.forEach((c) => {
        const tr = document.createElement("tr");
        tr.appendChild(makeCell(c.id, "mono"));
        tr.appendChild(makeCell(c.name));
        tr.appendChild(makeCell(c.email));
        tr.appendChild(makeCell(c.merchant_id, "mono"));
        tr.appendChild(makeCell(formatTime(c.created_at)));

        const td = document.createElement("td");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary btn-sm";
        btn.textContent = "Inspect";
        btn.addEventListener("click", () => inspectCustomer(c.id));
        td.appendChild(btn);
        tr.appendChild(td);
        tbody.appendChild(tr);
      });
    } catch (err) {
      showToast(`Failed to load customers: ${err.message}`, "error");
    }
  }

  async function inspectCustomer(customerId) {
    const body = document.getElementById("customerDetailBody");
    const idLabel = document.getElementById("customerDetailId");
    if (!body || !idLabel) return;
    idLabel.textContent = customerId;
    body.textContent = "Loading customer details...";

    try {
      const data = await apiRequest(`/api/customers/${encodeURIComponent(customerId)}`);
      body.innerHTML = "";
      const grid = document.createElement("div");
      grid.className = "detail-list";
      addDetailRow(grid, "Name", data.customer.name);
      addDetailRow(grid, "Email", data.customer.email);
      addDetailRow(grid, "Merchant", `${data.customer.merchant_name} (${data.customer.merchant_id})`);
      addDetailRow(grid, "Created", formatTime(data.customer.created_at));
      body.appendChild(grid);

      const pTitle = document.createElement("div");
      pTitle.className = "sub-heading";
      pTitle.textContent = `Payment History (${data.payments.length})`;
      body.appendChild(pTitle);

      const list = document.createElement("div");
      list.className = "mini-list";
      if (!data.payments.length) {
        const p = document.createElement("p");
        p.className = "muted-text";
        p.textContent = "No payments for this customer yet.";
        list.appendChild(p);
      } else {
        data.payments.forEach((p) => {
          const item = document.createElement("div");
          item.className = "mini-item";
          const left = document.createElement("span");
          left.className = "mono";
          left.textContent = `${p.id} · ${formatAmount(p.amount, p.currency)}`;
          item.appendChild(left);
          item.appendChild(makeBadge(p.status, p.status === "succeeded" ? "success" : "danger"));
          list.appendChild(item);
        });
      }
      body.appendChild(list);
    } catch (err) {
      body.textContent = `Error: ${err.message}`;
    }
  }

  async function initCustomersPage() {
    const form = document.getElementById("createCustomerForm");
    const merchantSelect = document.getElementById("customerMerchantId");
    const filterSelect = document.getElementById("customerFilterMerchant");

    try {
      await populateMerchantSelect(merchantSelect, "Select a merchant...");
      await populateMerchantSelect(filterSelect, "All Merchants");
    } catch (err) {
      showToast(`Failed to load merchants: ${err.message}`, "error");
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("createCustomerBtn");
      btn.disabled = true;
      try {
        const created = await apiRequest("/customers", {
          method: "POST",
          body: {
            merchant_id: merchantSelect.value,
            name: document.getElementById("customerName").value.trim(),
            email: document.getElementById("customerEmail").value.trim(),
          },
        });
        document.getElementById("customerName").value = "";
        document.getElementById("customerEmail").value = "";
        showToast(`Created customer ${created.name} (${created.id})`, "success");
        await loadCustomers(filterSelect.value);
        await inspectCustomer(created.id);
      } catch (err) {
        showToast(`Could not create customer: ${err.message}`, "error");
      } finally {
        btn.disabled = false;
      }
    });

    filterSelect.addEventListener("change", () => {
      loadCustomers(filterSelect.value);
    });

    loadCustomers("");
  }

  // -------------------- PAYMENTS SIMULATOR PAGE --------------------
  function buildSimulatorPayload() {
    const merchantId = document.getElementById("payMerchantId").value;
    const customerId = document.getElementById("payCustomerId").value;
    const amountRaw = Number(document.getElementById("payAmount").value || 0);
    const amount = Math.round(amountRaw * 100);
    const currency = document.getElementById("payCurrency").value || "USD";
    const outcomeEl = document.querySelector('input[name="outcome"]:checked');
    const outcome = outcomeEl ? outcomeEl.value : "succeeded";
    const failureReason =
      outcome === "failed"
        ? document.getElementById("payFailureCustom").value.trim() || null
        : null;
    const description = document.getElementById("payDescription").value.trim() || null;

    return {
      merchant_id: merchantId,
      customer_id: customerId,
      amount,
      currency,
      outcome,
      description,
      failure_reason: failureReason,
    };
  }

  function updateSimulatorPreview() {
    const payload = buildSimulatorPayload();
    const hint = document.getElementById("amountCentsHint");
    const preview = document.getElementById("payPayloadPreview");
    if (hint) {
      hint.textContent = `Sent to API as ${payload.amount > 0 ? payload.amount : 0} smallest units`;
    }
    if (preview) {
      preview.textContent = JSON.stringify(payload, null, 2);
    }
  }

  async function loadCustomersForMerchant(merchantId) {
    const customerSelect = document.getElementById("payCustomerId");
    if (!customerSelect) return;
    customerSelect.innerHTML = "";
    if (!merchantId) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "Select a merchant first";
      customerSelect.appendChild(opt);
      updateSimulatorPreview();
      return;
    }
    const customers = await apiRequest(`/customers?merchant_id=${encodeURIComponent(merchantId)}`);
    if (!customers.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "No customers for this merchant yet";
      customerSelect.appendChild(opt);
    } else {
      customers.forEach((c) => {
        const opt = document.createElement("option");
        opt.value = c.id;
        opt.textContent = `${c.name} (${c.id})`;
        customerSelect.appendChild(opt);
      });
    }
    updateSimulatorPreview();
  }

  async function loadPayments(statusFilter) {
    const tbody = document.getElementById("paymentsTableBody");
    if (!tbody) return;
    try {
      const url = statusFilter ? `/payments?status=${encodeURIComponent(statusFilter)}` : "/payments";
      const rows = await apiRequest(url);
      tbody.innerHTML = "";
      if (!rows.length) {
        const tr = document.createElement("tr");
        const td = makeCell("No payments found.", "empty-cell");
        td.colSpan = 8;
        tr.appendChild(td);
        tbody.appendChild(tr);
        return;
      }
      rows.forEach((p) => {
        const tr = document.createElement("tr");
        tr.appendChild(makeCell(p.id, "mono"));
        tr.appendChild(makeCell(p.merchant_id, "mono"));
        tr.appendChild(makeCell(p.customer_id, "mono"));
        tr.appendChild(makeCell(formatAmount(p.amount, p.currency)));
        tr.appendChild(makeBadgeCell(p.status, p.status === "succeeded" ? "success" : "danger"));
        tr.appendChild(makeCell(p.failure_reason || p.description || "—"));
        tr.appendChild(makeCell(formatTime(p.created_at)));

        const td = document.createElement("td");
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary btn-sm";
        btn.textContent = "Inspect";
        btn.addEventListener("click", () => inspectPayment(p.id));
        td.appendChild(btn);
        tr.appendChild(td);
        tbody.appendChild(tr);
      });
    } catch (err) {
      showToast(`Failed to load payments: ${err.message}`, "error");
    }
  }

  async function inspectPayment(paymentId) {
    const body = document.getElementById("paymentDetailBody");
    const idLabel = document.getElementById("paymentDetailId");
    if (!body || !idLabel) return;
    idLabel.textContent = paymentId;
    body.textContent = "Loading payment & webhook event...";

    try {
      const data = await apiRequest(`/api/payments/${encodeURIComponent(paymentId)}`);
      const p = data.payment;
      body.innerHTML = "";

      const grid = document.createElement("div");
      grid.className = "detail-list";
      addDetailRow(grid, "Status", p.status);
      addDetailRow(grid, "Amount", formatAmount(p.amount, p.currency));
      addDetailRow(grid, "Merchant", `${p.merchant_name} (${p.merchant_id})`);
      addDetailRow(grid, "Customer", `${p.customer_name} (${p.customer_id})`);
      addDetailRow(grid, "Description", p.description);
      addDetailRow(grid, "Failure Reason", p.failure_reason);
      addDetailRow(grid, "Created", formatTime(p.created_at));
      body.appendChild(grid);

      const eTitle = document.createElement("div");
      eTitle.className = "sub-heading";
      eTitle.textContent = `Generated Webhook Events (${data.webhook_events.length})`;
      body.appendChild(eTitle);

      const list = document.createElement("div");
      list.className = "mini-list";
      if (!data.webhook_events.length) {
        const msg = document.createElement("p");
        msg.className = "muted-text";
        msg.textContent = "No webhook delivery log recorded for this payment.";
        list.appendChild(msg);
      } else {
        data.webhook_events.forEach((ev) => {
          const item = document.createElement("div");
          item.className = "mini-item";
          const left = document.createElement("div");
          left.className = "mono";
          const httpPart = ev.http_status_code ? ` · HTTP ${ev.http_status_code}` : "";
          left.textContent = `${ev.id} · ${ev.event_type}${httpPart}`;
          item.appendChild(left);
          item.appendChild(makeBadge(ev.delivery_status, deliveryVariant(ev.delivery_status)));
          list.appendChild(item);

          if (ev.error_message) {
            const note = document.createElement("p");
            note.className = "muted-text";
            note.textContent = `Note: ${ev.error_message}`;
            list.appendChild(note);
          }
        });
      }
      body.appendChild(list);
    } catch (err) {
      body.textContent = `Error: ${err.message}`;
    }
  }

  async function initPaymentsPage() {
    const form = document.getElementById("simulatePaymentForm");
    const merchantSelect = document.getElementById("payMerchantId");
    const customerSelect = document.getElementById("payCustomerId");
    const failureGroup = document.getElementById("failureReasonGroup");
    const failurePreset = document.getElementById("payFailurePreset");
    const failureCustom = document.getElementById("payFailureCustom");
    const statusFilter = document.getElementById("paymentStatusFilter");

    try {
      const merchants = await populateMerchantSelect(merchantSelect, "Select a merchant...");
      if (merchants.length) {
        merchantSelect.value = merchants[0].id;
        await loadCustomersForMerchant(merchants[0].id);
      }
    } catch (err) {
      showToast(`Failed to load merchants: ${err.message}`, "error");
    }

    merchantSelect.addEventListener("change", () => {
      loadCustomersForMerchant(merchantSelect.value);
    });

    document.querySelectorAll('input[name="outcome"]').forEach((radio) => {
      radio.addEventListener("change", () => {
        const isFailed = radio.value === "failed" && radio.checked;
        failureGroup.classList.toggle("hidden", !isFailed);
        updateSimulatorPreview();
      });
    });

    failurePreset.addEventListener("change", () => {
      if (failurePreset.value !== "custom") {
        failureCustom.value = failurePreset.value;
      } else {
        failureCustom.value = "";
        failureCustom.focus();
      }
      updateSimulatorPreview();
    });

    [customerSelect, document.getElementById("payAmount"), document.getElementById("payCurrency"), failureCustom, document.getElementById("payDescription")].forEach(
      (el) => el.addEventListener("input", updateSimulatorPreview)
    );

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("simulatePaymentBtn");
      const payload = buildSimulatorPayload();
      if (!payload.merchant_id || !payload.customer_id) {
        showToast("Please select both a merchant and a customer.", "error");
        return;
      }
      if (payload.amount <= 0) {
        showToast("Amount must be greater than zero.", "error");
        return;
      }

      btn.disabled = true;
      try {
        const created = await apiRequest("/payments", {
          method: "POST",
          body: payload,
        });
        showToast(
          `Simulated ${created.status} payment ${created.id} (${formatAmount(created.amount, created.currency)})`,
          "success"
        );
        await loadPayments(statusFilter.value);
        await inspectPayment(created.id);
      } catch (err) {
        showToast(`Payment simulation failed: ${err.message}`, "error");
      } finally {
        btn.disabled = false;
      }
    });

    statusFilter.addEventListener("change", () => {
      loadPayments(statusFilter.value);
    });

    updateSimulatorPreview();
    loadPayments("");
  }

  // -------------------- AUTOMATION CENTER PAGE --------------------
  async function loadAutomationEvents() {
    const tbody = document.getElementById("automationEventsBody");
    if (!tbody) return;
    try {
      const data = await apiRequest("/api/webhook-events");
      setBadge(
        "automationWebhookConfig",
        data.webhook_configured ? "Webhook Configured" : "Webhook Not Configured",
        data.webhook_configured ? "success" : "warn"
      );

      tbody.innerHTML = "";
      if (!data.events.length) {
        const tr = document.createElement("tr");
        const td = makeCell("No webhook events recorded yet. Click 'Run Test Automation' to trigger one.", "empty-cell");
        td.colSpan = 7;
        tr.appendChild(td);
        tbody.appendChild(tr);
        return;
      }

      data.events.forEach((ev) => {
        const tr = document.createElement("tr");
        tr.appendChild(makeCell(ev.id, "mono"));
        tr.appendChild(makeCell(ev.event_type, "mono"));
        tr.appendChild(makeCell(ev.entity_id || ev.payment_id || "—", "mono"));
        tr.appendChild(makeBadgeCell(ev.delivery_status, deliveryVariant(ev.delivery_status)));
        tr.appendChild(makeCell(ev.http_status_code ? String(ev.http_status_code) : "—"));
        tr.appendChild(makeCell(ev.error_message || "—"));
        tr.appendChild(makeCell(formatTime(ev.created_at)));
        tbody.appendChild(tr);
      });
    } catch (err) {
      showToast(`Failed to load automation events: ${err.message}`, "error");
    }
  }

  function initAutomationPage() {
    const runBtn = document.getElementById("runTestAutomationBtn");
    if (runBtn) {
      runBtn.addEventListener("click", async () => {
        runBtn.disabled = true;
        runBtn.textContent = "Triggering...";
        try {
          const result = await apiRequest("/api/automation/test", { method: "POST" });
          const ev = result.webhook_event;
          const msg = `Created ${result.payment.id} → ${ev.id} (${ev.delivery_status})`;
          showToast(msg, ev.delivery_status === "failed" ? "error" : "success");
          await loadAutomationEvents();
        } catch (err) {
          showToast(`Test automation failed: ${err.message}`, "error");
        } finally {
          runBtn.disabled = false;
          runBtn.textContent = "Run Test Automation";
        }
      });
    }
    loadAutomationEvents();
  }

  // -------------------- PAGE BOOTSTRAP --------------------
  const refreshBtn = document.getElementById("refreshBtn");

  if (document.getElementById("kpiMerchants")) {
    if (refreshBtn) refreshBtn.addEventListener("click", loadOverview);
    loadOverview();
  } else if (document.getElementById("merchantsPage")) {
    refreshHeaderHealth();
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () =>
        loadMerchants(document.getElementById("merchantSearchInput").value.trim())
      );
    }
    initMerchantsPage();
  } else if (document.getElementById("customersPage")) {
    refreshHeaderHealth();
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () =>
        loadCustomers(document.getElementById("customerFilterMerchant").value)
      );
    }
    initCustomersPage();
  } else if (document.getElementById("paymentsPage")) {
    refreshHeaderHealth();
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () =>
        loadPayments(document.getElementById("paymentStatusFilter").value)
      );
    }
    initPaymentsPage();
  } else if (document.getElementById("automationPage")) {
    refreshHeaderHealth();
    if (refreshBtn) {
      refreshBtn.addEventListener("click", loadAutomationEvents);
    }
    initAutomationPage();
  }
})();
