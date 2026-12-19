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
    box.className = type === "error" ? "alert alert-error" : "alert";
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

  function makeBadgeCell(text, variant) {
    const td = document.createElement("td");
    const span = document.createElement("span");
    span.className = "badge badge-" + variant;
    span.textContent = text;
    td.appendChild(span);
    return td;
  }

  function renderPayments(payments) {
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
      tr.appendChild(
        makeBadgeCell(p.status, p.status === "succeeded" ? "success" : "danger")
      );
      tr.appendChild(makeCell(formatTime(p.created_at)));
      tbody.appendChild(tr);
    });
  }

  function renderEvents(events) {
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

      let variant = "warn";
      if (e.delivery_status === "accepted") variant = "success";
      if (e.delivery_status === "failed") variant = "danger";
      tr.appendChild(makeBadgeCell(e.delivery_status, variant));

      tr.appendChild(makeCell(e.http_status_code ? String(e.http_status_code) : "—"));
      tr.appendChild(makeCell(formatTime(e.created_at)));
      tbody.appendChild(tr);
    });
  }

  async function loadOverview() {
    const refreshBtn = document.getElementById("refreshBtn");
    if (refreshBtn) refreshBtn.disabled = true;

    try {
      const res = await fetch("/api/overview", {
        method: "GET",
        headers: {
          Accept: "application/json",
          "X-CSRF-Token": csrfToken,
        },
        credentials: "same-origin",
      });

      if (res.status === 401) {
        window.location.href = "/login";
        return;
      }
      if (!res.ok) {
        throw new Error(`Server returned HTTP ${res.status}`);
      }

      const data = await res.json();

      const dbHealthy = data.health.database === "connected";
      setBadge("apiStatus", "Online", "success");
      setBadge("dbStatus", dbHealthy ? "Connected" : "Disconnected", dbHealthy ? "success" : "danger");
      setBadge(
        "webhookConfigStatus",
        data.health.webhook_configured ? "Configured" : "Not Configured",
        data.health.webhook_configured ? "success" : "warn"
      );
      setBadge(
        "headerHealthBadge",
        dbHealthy ? "System Healthy" : "DB Disconnected",
        dbHealthy ? "success" : "danger"
      );

      document.getElementById("kpiMerchants").textContent = data.kpis.total_merchants;
      document.getElementById("kpiCustomers").textContent = data.kpis.total_customers;
      document.getElementById("kpiPayments").textContent = data.kpis.total_payments;
      document.getElementById("kpiSucceeded").textContent = data.kpis.succeeded_payments;
      document.getElementById("kpiFailed").textContent = data.kpis.failed_payments;

      renderPayments(data.recent_payments);
      renderEvents(data.recent_webhook_events);
    } catch (err) {
      setBadge("headerHealthBadge", "Error loading data", "danger");
      showToast(`Failed to load overview: ${err.message}`, "error");
    } finally {
      if (refreshBtn) refreshBtn.disabled = false;
    }
  }

  const refreshBtn = document.getElementById("refreshBtn");
  if (refreshBtn) {
    refreshBtn.addEventListener("click", loadOverview);
  }

  if (document.getElementById("kpiMerchants")) {
    loadOverview();
  }
})();
