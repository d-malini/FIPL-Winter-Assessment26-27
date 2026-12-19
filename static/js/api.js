/**
 * Thin API client for the ERP Ticket Support Portal.
 * All business actions flow through /api/v1/ endpoints using session auth + CSRF.
 */
const ERP = (() => {
  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(";").shift();
    return "";
  }

  async function request(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = Object.assign(
      { Accept: "application/json" },
      options.headers || {}
    );

    if (method !== "GET" && method !== "HEAD") {
      headers["X-CSRFToken"] = getCookie("csrftoken");
      if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
    }

    const body =
      options.body && typeof options.body === "object" && !(options.body instanceof FormData)
        ? JSON.stringify(options.body)
        : options.body;

    const resp = await fetch(url, {
      method,
      headers,
      body,
      credentials: "same-origin",
    });

    const contentType = resp.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await resp.json() : await resp.text();

    if (!resp.ok) {
      const msg = extractError(data, `Request failed (${resp.status})`);
      const err = new Error(msg);
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function extractError(data, fallback) {
    if (!data) return fallback;
    if (typeof data === "string") return data.slice(0, 240);
    if (data.detail) return data.detail;
    if (data.error) return data.error;
    if (data.non_field_errors) return data.non_field_errors.join(" ");
    const firstKey = Object.keys(data)[0];
    if (firstKey) {
      const val = data[firstKey];
      return `${firstKey}: ${Array.isArray(val) ? val.join(" ") : val}`;
    }
    return fallback;
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function toast(message, type = "success") {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const bgMap = {
      success: "text-bg-success",
      danger: "text-bg-danger",
      warning: "text-bg-warning",
      info: "text-bg-primary",
    };
    const el = document.createElement("div");
    el.className = `toast align-items-center ${bgMap[type] || "text-bg-primary"} border-0 show shadow`;
    el.setAttribute("role", "alert");
    el.innerHTML = `
      <div class="d-flex">
        <div class="toast-body">${escapeHtml(message)}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" aria-label="Close"></button>
      </div>`;
    el.querySelector(".btn-close").addEventListener("click", () => el.remove());
    container.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  const STATUS_META = {
    open: { label: "Open", cls: "badge-soft-slate" },
    ai_analyzed: { label: "AI Analyzed", cls: "badge-soft-blue" },
    suggested_to_client: { label: "AI Suggestion", cls: "badge-soft-blue" },
    awaiting_client_info: { label: "Needs Info", cls: "badge-soft-amber" },
    in_support_review: { label: "Support Review", cls: "badge-soft-amber" },
    assigned_to_support: { label: "Assigned Support", cls: "badge-soft-navy" },
    escalated_to_developer: { label: "Escalated to Dev", cls: "badge-soft-purple" },
    tech_in_progress: { label: "Tech Investigating", cls: "badge-soft-purple" },
    tech_completed: { label: "Tech Completed", cls: "badge-soft-blue" },
    awaiting_client_confirmation: { label: "Confirm Resolution", cls: "badge-soft-amber" },
    resolved: { label: "Resolved", cls: "badge-soft-green" },
    closed: { label: "Closed", cls: "badge-soft-slate" },
    reopened: { label: "Reopened", cls: "badge-soft-red" },
  };

  function statusBadge(status) {
    const m = STATUS_META[status] || { label: status || "Unknown", cls: "badge-soft-slate" };
    return `<span class="badge-soft ${m.cls}">${escapeHtml(m.label)}</span>`;
  }

  function priorityBadge(priority) {
    const cls = {
      P1: "badge-soft-red",
      P2: "badge-soft-amber",
      P3: "badge-soft-blue",
      P4: "badge-soft-slate",
    }[priority] || "badge-soft-slate";
    return `<span class="badge-soft ${cls}">${escapeHtml(priority || "P3")}</span>`;
  }

  function moduleLabel(mod) {
    const labels = {
      finance: "Finance",
      inventory: "Inventory",
      sales: "Sales",
      procurement: "Procurement",
      hr_payroll: "HR & Payroll",
      other: "Other",
    };
    return labels[mod] || (mod ? mod : "Unclassified");
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      return d.toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return iso;
    }
  }

  function ticketDetailUrl(ticketId, role) {
    if (role === "developer") return `/developer/tickets/${encodeURIComponent(ticketId)}/`;
    if (role === "support" || role === "functional" || role === "admin") {
      return `/support/tickets/${encodeURIComponent(ticketId)}/`;
    }
    return `/tickets/${encodeURIComponent(ticketId)}/`;
  }

  async function refreshNotificationBadge() {
    const badge = document.getElementById("notifBadge");
    if (!badge) return;
    try {
      const data = await request("/api/v1/notifications/unread-count/");
      const count = data.unread_count || 0;
      badge.textContent = count > 99 ? "99+" : String(count);
      badge.classList.toggle("d-none", count === 0);
    } catch {
      // silent
    }
  }

  async function logout() {
    try {
      await request("/api/v1/auth/logout/", { method: "POST" });
    } catch {
      // proceed
    }
    window.location.href = "/login/";
  }

  return {
    request,
    escapeHtml,
    toast,
    statusBadge,
    priorityBadge,
    moduleLabel,
    fmtDate,
    ticketDetailUrl,
    refreshNotificationBadge,
    logout,
  };
})();

document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.getElementById("sidebarToggle");
  const sidebar = document.getElementById("erpSidebar");
  const backdrop = document.getElementById("erpBackdrop");
  if (toggle && sidebar && backdrop) {
    const close = () => {
      sidebar.classList.remove("open");
      backdrop.classList.remove("show");
    };
    toggle.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("show");
    });
    backdrop.addEventListener("click", close);
  }
  const logoutBtn = document.getElementById("logoutBtn");
  if (logoutBtn) logoutBtn.addEventListener("click", (e) => { e.preventDefault(); ERP.logout(); });
  if (document.getElementById("notifBadge")) {
    ERP.refreshNotificationBadge();
  }
});
