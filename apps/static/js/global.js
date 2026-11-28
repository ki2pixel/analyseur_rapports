window.App = {
  /**
   * Affiche une notification toast (style Vuexy, CSP-safe).
   * @param {string} title - Titre du toast
   * @param {string} message - Message optionnel
   * @param {string} type - 'success', 'error', ou 'info'
   * @param {number} duration - Durée en ms avant disparition (défaut 5000)
   */
  showToast: function (title, message = "", type = "info", duration = 5000) {
    const container = document.getElementById("toast-container");
    if (!container) return;

    const iconMap = {
      success: "tabler-circle-check text-success",
      error: "tabler-alert-circle text-danger",
      info: "tabler-info-circle text-info",
    };

    const toast = document.createElement("div");
    toast.className = `bs-toast toast show toast--${type}`;
    toast.setAttribute("role", "alert");

    const head = document.createElement("div");
    head.className = "toast__head";

    const icon = document.createElement("i");
    icon.className = `icon-base ti ${iconMap[type] || iconMap.info} icon-sm`;
    icon.setAttribute("aria-hidden", "true");
    head.appendChild(icon);

    const titleEl = document.createElement("span");
    titleEl.className = "toast__title";
    titleEl.textContent = title;
    head.appendChild(titleEl);
    toast.appendChild(head);

    if (message) {
      const msgEl = document.createElement("div");
      msgEl.className = "toast__message";
      msgEl.textContent = message;
      toast.appendChild(msgEl);
    }

    container.appendChild(toast);

    setTimeout(() => {
      toast.classList.add("toast--closing");
      toast.addEventListener(
        "animationend",
        () => {
          toast.remove();
        },
        { once: true }
      );
      setTimeout(() => {
        if (toast.isConnected) toast.remove();
      }, 400);
    }, duration);
  },

  getCsrfToken: function () {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  },

  authHeaders: function (extra = {}) {
    const headers = Object.assign({}, extra);
    const csrf = window.App.getCsrfToken();
    if (csrf) {
      headers["X-CSRFToken"] = csrf;
    }
    return headers;
  },

  /**
   * fetch + JSON parse + CSRF + toast d'erreur générique.
   * @returns {Promise<{ok: boolean, status: number, data: any}>}
   */
  fetchJson: async function (url, options = {}) {
    const opts = Object.assign({}, options);
    const method = (opts.method || "GET").toUpperCase();
    opts.headers = window.App.authHeaders(opts.headers || {});

    let response;
    try {
      response = await fetch(url, opts);
    } catch (err) {
      const message = err && err.message ? err.message : "Erreur réseau";
      if (window.App.showToast) {
        window.App.showToast("Erreur réseau", message, "error");
      }
      throw err;
    }

    let data = null;
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      try {
        data = await response.json();
      } catch (err) {
        const message = "Réponse JSON invalide";
        if (window.App.showToast && method !== "GET") {
          window.App.showToast("Erreur", message, "error");
        }
        const error = new Error(message);
        error.response = response;
        throw error;
      }
    } else {
      try {
        data = await response.json();
      } catch (_err) {
        data = null;
      }
    }

    if (!response.ok) {
      const message =
        (data && (data.error || data.message)) ||
        `Erreur HTTP ${response.status}`;
      if (window.App.showToast && options.toastOnError !== false) {
        window.App.showToast("Erreur", message, "error");
      }
      const error = new Error(message);
      error.response = response;
      error.data = data;
      throw error;
    }

    return { ok: true, status: response.status, data: data };
  },

  initMobileNav: function () {
    const root = document.documentElement;
    const menu = document.getElementById("layout-menu");
    const toggle = document.getElementById("navToggle");
    const collapseBtn = document.getElementById("navCollapse");
    const backdrop = document.getElementById("navBackdrop");
    if (!menu) return;

    const COLLAPSE_KEY = "camille:sidebar-collapsed";
    const isDesktop = () => window.innerWidth >= 1200;

    try {
      if (isDesktop() && localStorage.getItem(COLLAPSE_KEY) === "1") {
        root.classList.add("layout-menu-collapsed");
      }
    } catch (_err) { }

    function setMobileOpen(open) {
      root.classList.toggle("layout-menu-expanded", open);
      document.body.classList.toggle("nav-open", open);
      if (toggle) {
        toggle.setAttribute("aria-expanded", open ? "true" : "false");
        toggle.setAttribute("aria-label", open ? "Fermer le menu" : "Ouvrir le menu");
      }
      if (backdrop) {
        if (open) {
          backdrop.removeAttribute("hidden");
        } else {
          backdrop.setAttribute("hidden", "");
        }
      }
    }

    function closeMobile() {
      setMobileOpen(false);
    }

    if (toggle) {
      toggle.addEventListener("click", function () {
        const isOpen = root.classList.contains("layout-menu-expanded");
        setMobileOpen(!isOpen);
      });
    }

    if (collapseBtn) {
      collapseBtn.addEventListener("click", function () {
        if (isDesktop()) {
          const collapsed = root.classList.toggle("layout-menu-collapsed");
          root.classList.remove("layout-menu-hover");
          try {
            localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0");
          } catch (_err) { }
        } else {
          closeMobile();
        }
      });
    }

    menu.addEventListener("mouseenter", function () {
      if (isDesktop() && root.classList.contains("layout-menu-collapsed")) {
        root.classList.add("layout-menu-hover");
      }
    });

    menu.addEventListener("mouseleave", function () {
      root.classList.remove("layout-menu-hover");
    });

    if (backdrop) {
      backdrop.addEventListener("click", closeMobile);
    }

    menu.querySelectorAll("a.menu-link").forEach(function (link) {
      link.addEventListener("click", function () {
        if (!isDesktop()) closeMobile();
      });
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        closeMobile();
      }
    });
  },

  initScrollHeader: function () {
    const page = document.querySelector(".layout-page");
    if (!page) return;
    function onScroll() {
      page.classList.toggle("window-scrolled", window.scrollY > 4);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  },

  initMonthSelector: function () {
    const form = document.querySelector("[data-month-form]");
    if (!form) return;
    const input = form.querySelector('input[type="month"]');
    if (!input) return;
    input.addEventListener("change", function () {
      if (input.value) {
        form.submit();
      }
    });
  },

  initPasswordToggles: function () {
    document.querySelectorAll("[data-password-toggle]").forEach(function (btn) {
      const targetId = btn.getAttribute("data-password-toggle");
      const input = targetId ? document.getElementById(targetId) : null;
      const icon = btn.querySelector("i");
      if (!input) return;
      btn.addEventListener("click", function () {
        const show = input.getAttribute("type") === "password";
        input.setAttribute("type", show ? "text" : "password");
        if (icon) {
          icon.classList.toggle("tabler-eye", show);
          icon.classList.toggle("tabler-eye-off", !show);
        }
      });
    });
  },
};

document.addEventListener("DOMContentLoaded", function () {
  if (window.App) {
    window.App.initMobileNav();
    window.App.initScrollHeader();
    window.App.initMonthSelector();
    window.App.initPasswordToggles();
  }
});
