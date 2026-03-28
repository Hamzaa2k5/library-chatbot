document.addEventListener("DOMContentLoaded", () => {
  const root = document.documentElement;
  const themeToggle = document.getElementById("themeToggle");
  const themeIcon = document.getElementById("themeIcon");
  const navAvatar = document.querySelector("[data-nav-avatar]");
  const navAvatarFallback = document.querySelector("[data-nav-avatar-fallback]");

  const config = window.APP_CONFIG || {};
  const authMode = config.authMode || "api";
  const client = (window.APP_CLIENT && window.APP_CLIENT.create)
    ? window.APP_CLIENT.create()
    : {
        apiFetch: (path, options = {}) => fetch(`${config.apiBase || "http://127.0.0.1:8000"}${path}`, options),
        getErrorMessage: async () => "Request failed",
        clearSession: () => {
          localStorage.removeItem("accessToken");
          localStorage.removeItem("refreshToken");
          localStorage.removeItem("currentUser");
        },
        getCurrentUser: () => null,
        setTokens: () => {},
        fetchProfile: async () => null,
        setCurrentUser: () => {},
        resolveRole: () => "UNKNOWN",
        ensureRouteAccess: async () => ({ ok: true }),
      };

  function setThemeIcon(theme) {
    if (!themeIcon) return;

    if (themeIcon.tagName.toLowerCase() === "span") {
      themeIcon.textContent = theme === "dark" ? "sun" : "moon";
      return;
    }

    themeIcon.className = theme === "dark" ? "bi bi-sun-fill" : "bi bi-moon-fill";
  }

  function isAvatarUrlAllowed(value) {
    const raw = String(value || "").trim().toLowerCase();
    return (
      raw.startsWith("http://") ||
      raw.startsWith("https://") ||
      raw.startsWith("blob:") ||
      raw.startsWith("data:image/") ||
      raw.startsWith("/") ||
      raw.startsWith("media/")
    );
  }

  function toAbsoluteAvatarUrl(value) {
    const raw = String(value || "").trim();
    if (!isAvatarUrlAllowed(raw)) return "";
    const lower = raw.toLowerCase();
    if (
      lower.startsWith("http://") ||
      lower.startsWith("https://") ||
      lower.startsWith("blob:") ||
      lower.startsWith("data:image/")
    ) {
      return raw;
    }

    const apiBase = String(client?.apiBase || config.apiBase || window.location.origin || "").replace(/\/+$/, "");
    if (!apiBase) return raw;
    if (raw.startsWith("/")) return `${apiBase}${raw}`;
    return `${apiBase}/${raw}`;
  }

  function updateNavAvatar(profile) {
    if (!navAvatar || !navAvatarFallback) return;
    const avatarUrl = String(profile?.avatar_url || "").trim();
    if (isAvatarUrlAllowed(avatarUrl)) {
      navAvatar.onerror = () => {
        navAvatar.removeAttribute("src");
        navAvatar.classList.add("d-none");
        navAvatarFallback.classList.remove("d-none");
      };
      navAvatar.src = toAbsoluteAvatarUrl(avatarUrl);
      navAvatar.classList.remove("d-none");
      navAvatarFallback.classList.add("d-none");
    } else {
      navAvatar.removeAttribute("src");
      navAvatar.classList.add("d-none");
      navAvatarFallback.classList.remove("d-none");
    }
  }

  const savedTheme = localStorage.getItem("theme") || "light";
  root.setAttribute("data-bs-theme", savedTheme);
  setThemeIcon(savedTheme);
  window.APP_THEME?.init?.();
  updateNavAvatar(client.getCurrentUser ? client.getCurrentUser() : null);

  themeToggle?.addEventListener("click", () => {
    const current = root.getAttribute("data-bs-theme") || "light";
    const next = current === "dark" ? "light" : "dark";
    root.setAttribute("data-bs-theme", next);
    localStorage.setItem("theme", next);
    setThemeIcon(next);
    window.APP_THEME?.init?.();
  });

  window.addEventListener("storage", (event) => {
    if (event.key === "theme") {
      const theme = localStorage.getItem("theme") || "light";
      root.setAttribute("data-bs-theme", theme);
      setThemeIcon(theme);
    }
    if (event.key === window.APP_THEME?.KEY) {
      window.APP_THEME?.init?.();
    }
  });

  function showAlert(id, msg, type) {
    const el = document.getElementById(id);
    if (!el) return;
    el.className = `alert alert-${type}`;
    el.textContent = msg;
    el.classList.remove("d-none");
  }

  function setLoginPlaceholders() {
    const loginIdentity = document.getElementById("loginEmail");
    if (loginIdentity && authMode === "api") {
      loginIdentity.placeholder = "Username or email";
    }

    const adminIdentity = document.getElementById("adminEmail");
    if (adminIdentity && authMode === "api") {
      adminIdentity.placeholder = "Admin username or email";
    }
  }

  function currentPageName() {
    const parts = window.location.pathname.split("/").filter(Boolean);
    return parts.length ? parts[parts.length - 1] : "index.html";
  }

  async function applyRouteGuard() {
    const page = currentPageName();
    const rules = {
      "user-dashboard.html": {
        requireAuth: true,
        allowedRoles: ["STUDENT", "LIBRARIAN", "ADMIN"],
        redirectUnauthenticatedTo: "login.html",
        redirectForbiddenTo: "index.html",
      },
      "admin-dashboard.html": {
        requireAuth: true,
        allowedRoles: ["ADMIN"],
        redirectUnauthenticatedTo: "admin-login.html",
        redirectForbiddenTo: "index.html",
      },
    };

    if (!rules[page]) return { ok: true };
    return client.ensureRouteAccess(rules[page]);
  }

  function bindLogoutButton() {
    const logoutBtn = document.getElementById("logoutBtn");
    if (!logoutBtn) return;

    if (client.getCurrentUser && client.getCurrentUser()) {
      logoutBtn.classList.remove("d-none");
    }

    logoutBtn.addEventListener("click", () => {
      client.clearSession();
      window.location.href = "login.html";
    });
  }

  async function handleSignup() {
    const form = document.getElementById("signupForm");
    if (!form) return;

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = (document.getElementById("signupName")?.value || "").trim();
      const username = (document.getElementById("signupUsername")?.value || "").trim();
      const email = (document.getElementById("signupEmail")?.value || "").trim().toLowerCase();
      const password = document.getElementById("signupPassword")?.value || "";
      const confirm = document.getElementById("signupConfirm")?.value || "";

      if (!username) {
        showAlert("signupAlert", "Username is required.", "danger");
        return;
      }

      if (password.length < 6) {
        showAlert("signupAlert", "Password must be at least 6 characters.", "danger");
        return;
      }

      if (password !== confirm) {
        showAlert("signupAlert", "Passwords do not match.", "danger");
        return;
      }

      if (authMode !== "api") {
        showAlert("signupAlert", "API auth mode is required.", "warning");
        return;
      }

      const nameParts = name.split(" ").filter(Boolean);
      const firstName = nameParts.shift() || "";
      const lastName = nameParts.join(" ");

      try {
        const res = await client.apiFetch("/api/auth/register/", {
          method: "POST",
          body: JSON.stringify({
            username,
            email,
            password,
            first_name: firstName,
            last_name: lastName,
          }),
        });

        if (!res.ok) {
          showAlert("signupAlert", await client.getErrorMessage(res, "Signup failed."), "danger");
          return;
        }

        const successMessage = "Account created successfully. Redirecting to login...";
        sessionStorage.setItem("signupSuccessMessage", successMessage);
        showAlert("signupAlert", successMessage, "success");
        setTimeout(() => {
          window.location.href = "login.html";
        }, 1200);
      } catch (_err) {
        showAlert("signupAlert", "Signup request failed. Please try again.", "danger");
      }
    });
  }

  function destinationByRole(role) {
    if (role === "ADMIN") return "user-dashboard.html";
    if (role === "LIBRARIAN") return "user-dashboard.html";
    return "user-dashboard.html";
  }

  async function handleLogin() {
    const form = document.getElementById("loginForm");
    if (!form) return;

    setLoginPlaceholders();
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const identity = (document.getElementById("loginEmail")?.value || "").trim();
      const password = document.getElementById("loginPassword")?.value || "";

      if (!identity || !password) {
        showAlert("loginAlert", "Enter credentials.", "warning");
        return;
      }

      if (authMode !== "api") {
        showAlert("loginAlert", "API auth mode is required.", "warning");
        return;
      }

      const loginRes = await client.apiFetch("/api/auth/login/", {
        method: "POST",
        body: JSON.stringify({ username: identity, password }),
      });

      if (!loginRes.ok) {
        showAlert("loginAlert", await client.getErrorMessage(loginRes, "Invalid username or password."), "danger");
        return;
      }

      const tokens = await loginRes.json().catch(() => ({}));
      client.setTokens(tokens.access || "", tokens.refresh || "");

      const profile = await client.fetchProfile();
      if (!profile) {
        client.clearSession();
        showAlert("loginAlert", "Login succeeded but profile fetch failed.", "danger");
        return;
      }

      const role = client.resolveRole(profile);
      showAlert("loginAlert", `Welcome ${profile.username || "user"}. Redirecting...`, "success");
      setTimeout(() => {
        window.location.href = destinationByRole(role);
      }, 900);
    });
  }

  async function handleAdminLogin() {
    const form = document.getElementById("adminLoginForm");
    if (!form) return;

    setLoginPlaceholders();
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const identity = (document.getElementById("adminEmail")?.value || "").trim();
      const password = document.getElementById("adminPassword")?.value || "";

      if (!identity || !password) {
        showAlert("adminLoginAlert", "Enter admin credentials.", "warning");
        return;
      }

      const loginRes = await client.apiFetch("/api/auth/login/", {
        method: "POST",
        body: JSON.stringify({ username: identity, password }),
      });

      if (!loginRes.ok) {
        showAlert("adminLoginAlert", await client.getErrorMessage(loginRes, "Invalid admin credentials."), "danger");
        return;
      }

      const tokens = await loginRes.json().catch(() => ({}));
      client.setTokens(tokens.access || "", tokens.refresh || "");

      const profile = await client.fetchProfile();
      if (!profile) {
        client.clearSession();
        showAlert("adminLoginAlert", "Login succeeded but profile fetch failed.", "danger");
        return;
      }

      if (client.resolveRole(profile) !== "ADMIN") {
        client.clearSession();
        showAlert("adminLoginAlert", "Admin access denied.", "danger");
        return;
      }

      showAlert("adminLoginAlert", `Welcome ${profile.username || "admin"}. Redirecting...`, "success");
      setTimeout(() => {
        window.location.href = "admin-dashboard.html";
      }, 900);
    });
  }

  function renderBooks(container, books, emptyEl, maxItems = 6) {
    if (!container) return;
    container.innerHTML = "";

    if (!Array.isArray(books) || books.length === 0) {
      emptyEl?.classList.remove("d-none");
      return;
    }

    emptyEl?.classList.add("d-none");
    books.slice(0, maxItems).forEach((item) => {
      const book = item.book || item;
      const title = book.title || "Untitled";
      const author = book.author || "Unknown";
      const year = book.year ? ` (${book.year})` : "";
      const card = document.createElement("div");
      card.className = "col-md-6 col-lg-4";
      card.innerHTML = `
        <div class="soft-card bg-body p-3 h-100">
          <div class="fw-semibold">${title}${year}</div>
          <div class="text-body-secondary small">${author}</div>
        </div>
      `;
      container.appendChild(card);
    });
  }

  async function handleHomeData() {
    const searchForm = document.getElementById("homeSearchForm");
    const searchInput = document.getElementById("homeSearchInput");
    const searchResults = document.getElementById("homeSearchResults");
    const searchEmpty = document.getElementById("homeSearchEmpty");
    const newArrivalsList = document.getElementById("newArrivalsList");
    const newArrivalsEmpty = document.getElementById("newArrivalsEmpty");
    const trendingList = document.getElementById("trendingList");
    const trendingEmpty = document.getElementById("trendingEmpty");

    async function fetchFeed(path, target, emptyEl, maxItems = 6) {
      const res = await client.apiFetch(path, { method: "GET" });
      if (!res.ok) {
        emptyEl?.classList.remove("d-none");
        return;
      }
      const data = await res.json().catch(() => ({}));
      renderBooks(target, data.results || [], emptyEl, maxItems);
    }

    async function runSearch(query) {
      if (!searchResults) return;
      if (!query) {
        searchResults.innerHTML = "";
        searchEmpty?.classList.remove("d-none");
        return;
      }

      const res = await client.apiFetch(`/api/v1/catalog/search/?q=${encodeURIComponent(query)}`, { method: "GET" });
      if (!res.ok) {
        searchEmpty?.classList.remove("d-none");
        return;
      }

      const data = await res.json().catch(() => ({}));
      renderBooks(searchResults, data.results || [], searchEmpty, 6);
    }

    if (searchForm && searchInput && searchResults) {
      searchForm.addEventListener("submit", (e) => {
        e.preventDefault();
        runSearch(searchInput.value.trim());
      });
    }

    if (newArrivalsList) {
      fetchFeed("/api/v1/catalog/feeds/new-arrivals/", newArrivalsList, newArrivalsEmpty, 6);
    }
    if (trendingList) {
      fetchFeed("/api/v1/catalog/feeds/trending/", trendingList, trendingEmpty, 6);
    }
  }

  async function handleCollectionsPage() {
    const form = document.getElementById("collectionsSearchForm");
    const results = document.getElementById("collectionsResults");
    const empty = document.getElementById("collectionsResultsEmpty");
    const arrivals = document.getElementById("collectionsNewArrivals");
    const arrivalsEmpty = document.getElementById("collectionsNewArrivalsEmpty");

    async function runSearch() {
      if (!results) return;
      const q = document.getElementById("collectionsQuery")?.value.trim() || "";
      const author = document.getElementById("collectionsAuthor")?.value.trim() || "";
      const year = document.getElementById("collectionsYear")?.value.trim() || "";
      const subject = document.getElementById("collectionsSubject")?.value.trim() || "";
      const format = document.getElementById("collectionsFormat")?.value.trim() || "";
      const sort = document.getElementById("collectionsSort")?.value || "relevance";

      const params = new URLSearchParams();
      if (q) params.set("q", q);
      if (author) params.set("author", author);
      if (year) params.set("year", year);
      if (subject) params.set("subject", subject);
      if (format) params.set("format", format);
      if (sort) params.set("sort", sort);

      const res = await client.apiFetch(`/api/v1/catalog/search/?${params.toString()}`, { method: "GET" });
      if (!res.ok) {
        empty?.classList.remove("d-none");
        results.innerHTML = "";
        return;
      }

      const data = await res.json().catch(() => ({}));
      renderBooks(results, data.results || [], empty, 8);
    }

    if (form) {
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        runSearch();
      });
    }

    if (arrivals) {
      const res = await client.apiFetch("/api/v1/catalog/feeds/new-arrivals/", { method: "GET" });
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        arrivals.innerHTML = "";
        const items = (data.results || []).slice(0, 5);
        if (items.length === 0) {
          arrivalsEmpty?.classList.remove("d-none");
        } else {
          arrivalsEmpty?.classList.add("d-none");
          items.forEach((item) => {
            const book = item.book || item;
            const el = document.createElement("div");
            el.className = "card mb-2";
            el.innerHTML = `
              <div class="card-body py-2">
                <div class="fw-semibold small">${book.title || "Untitled"}</div>
                <div class="text-body-secondary small">${book.author || "Unknown"}</div>
              </div>
            `;
            arrivals.appendChild(el);
          });
        }
      } else {
        arrivalsEmpty?.classList.remove("d-none");
      }
    }
  }

  async function handleEventsPage() {
    const eventsList = document.getElementById("eventsUpcomingList");
    const eventsEmpty = document.getElementById("eventsUpcomingEmpty");
    const eventsRegisterStatus = document.getElementById("eventsRegisterStatus");
    const newsGrid = document.getElementById("eventsNewsGrid");
    const newsEmpty = document.getElementById("eventsNewsEmpty");
    const topSearch = document.getElementById("eventsTopSearch");
    const searchBtn = document.getElementById("eventsSearchBtn");
    const clearBtn = document.getElementById("eventsSearchClearBtn");
    const searchSummary = document.getElementById("eventsSearchSummary");
    if (!eventsList && !newsGrid) return;
    let registeredEventIds = new Set();

    function escapeHtml(value) {
      return String(value || "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll("\"", "&quot;");
    }

    function setRegistrationStatus(message, tone = "muted") {
      if (!eventsRegisterStatus) return;
      if (!message) {
        eventsRegisterStatus.classList.add("d-none");
        eventsRegisterStatus.textContent = "";
        eventsRegisterStatus.className = "list-group-item small d-none";
        return;
      }
      const toneClass = tone === "success"
        ? "text-success"
        : tone === "danger"
          ? "text-danger"
          : tone === "warning"
            ? "text-warning"
            : "text-body-secondary";
      eventsRegisterStatus.className = `list-group-item small ${toneClass}`;
      eventsRegisterStatus.textContent = message;
      eventsRegisterStatus.classList.remove("d-none");
    }

    function norm(value) {
      return String(value || "")
        .toLowerCase()
        .replace(/[^a-z0-9\s]/g, " ")
        .replace(/\s+/g, " ")
        .trim();
    }

    function renderEvents(items) {
      if (!eventsList) return;
      eventsList.innerHTML = "";
      if (!Array.isArray(items) || items.length === 0) {
        eventsEmpty?.classList.remove("d-none");
        return;
      }

      eventsEmpty?.classList.add("d-none");
      items.forEach((event) => {
        const eventId = String(event.id || "");
        const isRegistered = registeredEventIds.has(eventId);
        const item = document.createElement("div");
        item.className = "list-group-item";
        item.innerHTML = `
          <div class="d-flex flex-column flex-md-row justify-content-between align-items-start gap-2">
            <div class="pe-md-3">
              <div class="fw-semibold">${escapeHtml(event.title || "Untitled Event")}</div>
              <div class="small text-body-secondary">
                ${event.date ? new Date(event.date).toLocaleDateString() : "TBA"}${event.location ? ` - ${escapeHtml(event.location)}` : ""}
              </div>
            </div>
            <button
              class="btn btn-sm ${isRegistered ? "btn-success" : "btn-outline-primary"}"
              type="button"
              data-action="register-event"
              data-event-id="${escapeHtml(eventId)}"
              ${isRegistered ? "disabled" : ""}
            >
              <i class="bi ${isRegistered ? "bi-check2-circle" : "bi-calendar-plus"} me-1"></i>${isRegistered ? "Registered" : "Register"}
            </button>
          </div>
          <div class="small mt-1">${escapeHtml(event.summary || "")}</div>
        `;
        eventsList.appendChild(item);
      });
    }

    function renderNews(items) {
      if (!newsGrid) return;
      newsGrid.innerHTML = "";
      if (!Array.isArray(items) || items.length === 0) {
        newsEmpty?.classList.remove("d-none");
        return;
      }

      newsEmpty?.classList.add("d-none");
      items.forEach((item) => {
        const col = document.createElement("div");
        col.className = "col-md-6";
        col.innerHTML = `
          <article class="card h-100 shadow-sm">
            <div class="card-body">
              <h2 class="h6">${item.title || "Untitled News"}</h2>
              <p class="small text-body-secondary mb-2">${item.publishedAt ? new Date(item.publishedAt).toLocaleDateString() : ""}</p>
              <p class="mb-0">${item.summary || ""}</p>
            </div>
          </article>
        `;
        newsGrid.appendChild(col);
      });
    }

    function applySearch(events, news) {
      const query = norm(topSearch?.value || "");
      const baseEvents = events.filter((event) => !event.discoverableOnly);
      const baseNews = news.filter((item) => !item.discoverableOnly);

      if (!query) {
        renderEvents(baseEvents);
        renderNews(baseNews);
        if (eventsEmpty) {
          eventsEmpty.textContent = "No upcoming events available.";
        }
        if (newsEmpty) {
          newsEmpty.textContent = "No news updates available.";
        }
        if (searchSummary) {
          searchSummary.textContent = `Showing ${baseEvents.length} event(s) and ${baseNews.length} update(s).`;
        }
        return;
      }

      const filteredEvents = events.filter((event) => {
        const haystack = norm([
          event.title || "",
          event.summary || "",
          event.location || "",
          event.date ? new Date(event.date).toLocaleDateString() : "",
        ].join(" "));
        return haystack.includes(query);
      });

      const filteredNews = news.filter((item) => {
        const haystack = norm([
          item.title || "",
          item.summary || "",
          item.publishedAt ? new Date(item.publishedAt).toLocaleDateString() : "",
        ].join(" "));
        return haystack.includes(query);
      });

      renderEvents(filteredEvents);
      renderNews(filteredNews);
      if (eventsEmpty) {
        eventsEmpty.textContent = `No matching events for "${topSearch?.value || ""}".`;
      }
      if (newsEmpty) {
        newsEmpty.textContent = `No matching updates for "${topSearch?.value || ""}".`;
      }
      if (searchSummary) {
        searchSummary.textContent = `Found ${filteredEvents.length} event(s) and ${filteredNews.length} update(s) for "${topSearch?.value || ""}".`;
      }
    }

    const res = await client.apiFetch("/api/events-news/", { method: "GET" });
    if (!res.ok) {
      eventsEmpty?.classList.remove("d-none");
      newsEmpty?.classList.remove("d-none");
      return;
    }

    const payload = await res.json().catch(() => ({}));
    const events = Array.isArray(payload.upcomingEvents) ? payload.upcomingEvents : [];
    const news = Array.isArray(payload.news) ? payload.news : [];

    async function loadRegistrations() {
      setRegistrationStatus("", "muted");
      try {
        const registrationRes = await client.apiFetch("/api/events-registrations/", { method: "GET" });
        if (!registrationRes.ok) return;
        const registrationPayload = await registrationRes.json().catch(() => ({}));
        const rows = Array.isArray(registrationPayload.results) ? registrationPayload.results : [];
        registeredEventIds = new Set(
          rows
            .filter((row) => String(row.status || "").toUpperCase() === "REGISTERED")
            .map((row) => String(row.eventId || ""))
            .filter(Boolean)
        );
      } catch (_err) {
        // Keep page usable for public/demo mode without auth.
      }
    }

    await loadRegistrations();

    applySearch(events, news);
    topSearch?.addEventListener("input", () => applySearch(events, news));
    topSearch?.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        applySearch(events, news);
      }
    });
    searchBtn?.addEventListener("click", () => applySearch(events, news));
    clearBtn?.addEventListener("click", () => {
      if (topSearch) topSearch.value = "";
      applySearch(events, news);
    });

    eventsList?.addEventListener("click", async (event) => {
      const button = event.target.closest("button[data-action='register-event']");
      if (!button) return;
      event.preventDefault();

      const eventId = String(button.getAttribute("data-event-id") || "").trim();
      if (!eventId) return;
      const selectedEvent = events.find((row) => String(row.id || "") === eventId);
      if (!selectedEvent) return;

      const originalHtml = button.innerHTML;
      button.disabled = true;
      button.innerHTML = `<i class="bi bi-arrow-repeat me-1"></i>Registering...`;

      try {
        const registerRes = await client.apiFetch("/api/events-registrations/", {
          method: "POST",
          body: JSON.stringify({
            eventId,
            note: "Registered from student events page",
          }),
        });

        if (registerRes.status === 401 || registerRes.status === 403) {
          setRegistrationStatus("Login as a student account to register for events.", "warning");
          button.disabled = false;
          button.innerHTML = originalHtml;
          return;
        }

        if (registerRes.status === 409) {
          registeredEventIds.add(eventId);
          applySearch(events, news);
          setRegistrationStatus(`Already registered for ${selectedEvent.title || "this event"}.`, "warning");
          return;
        }

        if (!registerRes.ok) {
          setRegistrationStatus("Registration failed. Please try again.", "danger");
          button.disabled = false;
          button.innerHTML = originalHtml;
          return;
        }

        registeredEventIds.add(eventId);
        applySearch(events, news);
        setRegistrationStatus(`Registered for ${selectedEvent.title || "event"}.`, "success");
      } catch (_err) {
        setRegistrationStatus("Registration request failed. Please try again.", "danger");
        button.disabled = false;
        button.innerHTML = originalHtml;
      }
    });

    const suggestForm = document.getElementById("eventsSuggestForm");
    const suggestTitle = document.getElementById("eventsSuggestTitle");
    const suggestCategory = document.getElementById("eventsSuggestCategory");
    const suggestDetails = document.getElementById("eventsSuggestDetails");
    const suggestStatus = document.getElementById("eventsSuggestStatus");

    if (suggestForm && suggestTitle && suggestCategory && suggestDetails && suggestStatus) {
      suggestForm.addEventListener("submit", (event) => {
        event.preventDefault();
        const title = (suggestTitle.value || "").trim();
        const details = (suggestDetails.value || "").trim();
        if (!title || !details) {
          suggestStatus.className = "small text-danger";
          suggestStatus.textContent = "Please add both title and details.";
          return;
        }

        const key = "libmanage_suggested_news";
        let existing = [];
        try {
          const raw = JSON.parse(localStorage.getItem(key) || "[]");
          existing = Array.isArray(raw) ? raw : [];
        } catch (_err) {
          existing = [];
        }

        existing.unshift({
          title,
          category: suggestCategory.value || "announcement",
          details,
          createdAt: new Date().toISOString(),
        });
        localStorage.setItem(key, JSON.stringify(existing.slice(0, 100)));
        suggestForm.reset();
        suggestStatus.className = "small text-success";
        suggestStatus.textContent = "Suggestion saved. Thank you.";
      });
    }
  }

  function escapeHtml(value) {
    return String(value || "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll("\"", "&quot;");
  }

  function renderDashboardEvents(items) {
    const panel = document.getElementById("dashboardEventsPanel");
    if (!panel) return;

    const events = Array.isArray(items) ? items.slice(0, 3) : [];
    if (events.length === 0) {
      panel.innerHTML = `<div class="text-body-secondary small">No upcoming events available.</div>`;
      return;
    }

    panel.innerHTML = events.map((event) => {
      const dateLabel = event.date ? new Date(event.date).toLocaleDateString() : "TBA";
      const meta = [dateLabel, event.location].filter(Boolean).map(escapeHtml).join(" | ");
      const badge = event.date
        ? escapeHtml(new Date(event.date).toLocaleDateString(undefined, { month: "short", day: "numeric" }))
        : "TBA";
      return `
        <div class="d-flex justify-content-between align-items-start ${events.indexOf(event) < events.length - 1 ? "mb-3" : ""}">
          <div class="flex-grow-1 me-3">
            <div class="fw-semibold">${escapeHtml(event.title || "Untitled Event")}</div>
            <div class="text-body-secondary small">${meta || "Details coming soon"}</div>
          </div>
          <span class="badge text-bg-primary">${badge}</span>
        </div>
      `;
    }).join("");
  }

  function renderDashboardNews(items) {
    const panel = document.getElementById("dashboardNewsPanel");
    if (!panel) return;

    const news = Array.isArray(items) ? items.slice(0, 3) : [];
    if (news.length === 0) {
      panel.innerHTML = `<div class="text-body-secondary small">No news updates available.</div>`;
      return;
    }

    panel.innerHTML = news.map((item, index) => {
      const published = item.publishedAt ? new Date(item.publishedAt).toLocaleDateString() : "Recently posted";
      const divider = index < news.length - 1 ? "<hr />" : "";
      return `
        <div class="${index < news.length - 1 ? "mb-3" : ""}">
          <div class="fw-semibold">${escapeHtml(item.title || "Untitled News")}</div>
          <div class="text-body-secondary small">${escapeHtml(item.summary || "No summary available.")}</div>
          <div class="text-body-secondary small mt-1"><i class="bi bi-clock me-1"></i>${escapeHtml(published)}</div>
        </div>
        ${divider}
      `;
    }).join("");
  }

  function renderDashboardBooks(items) {
    const panel = document.getElementById("dashboardBooksPanel");
    if (!panel) return;

    const books = Array.isArray(items) ? items.slice(0, 3) : [];
    if (books.length === 0) {
      panel.innerHTML = `<div class="text-body-secondary small">No new books available.</div>`;
      return;
    }

    panel.innerHTML = books.map((item) => {
      const book = item.book || item;
      const meta = [book.genre || book.format, book.author].filter(Boolean).map(escapeHtml).join(" | ");
      return `
        <div class="d-flex align-items-start gap-3 ${books.indexOf(item) < books.length - 1 ? "mb-3" : ""}">
          <div class="icon-box bg-primary-subtle text-primary flex-shrink-0" style="width:44px;height:44px;border-radius:10px;">
            <i class="bi bi-book"></i>
          </div>
          <div class="flex-grow-1">
            <div class="fw-semibold">${escapeHtml(book.title || "Untitled")}</div>
            <div class="text-body-secondary small">${meta || "Catalog item"}</div>
          </div>
        </div>
      `;
    }).join("");
  }

  async function loadStudentDashboardContent() {
    try {
      const [eventsRes, booksRes] = await Promise.all([
        client.apiFetch("/api/events-news/", { method: "GET" }),
        client.apiFetch("/api/v1/catalog/feeds/new-arrivals/", { method: "GET" }),
      ]);

      const eventsPayload = eventsRes.ok ? await eventsRes.json().catch(() => ({})) : {};
      const booksPayload = booksRes.ok ? await booksRes.json().catch(() => ({})) : {};

      renderDashboardEvents(eventsPayload.upcomingEvents || []);
      renderDashboardNews(eventsPayload.news || []);
      renderDashboardBooks(booksPayload.results || []);
    } catch (_err) {
      renderDashboardEvents([]);
      renderDashboardNews([]);
      renderDashboardBooks([]);
    }
  }

  function renderStudentDashboard(data, profile) {
    const profileName = document.getElementById("profileName");
    const profileEmail = document.getElementById("profileEmail");
    const profileUsername = document.getElementById("profileUsername");
    const profileRole = document.getElementById("profileRole");
    const statLoans = document.getElementById("statLoans");
    const statHolds = document.getElementById("statHolds");
    const statFines = document.getElementById("statFines");
    const loansBody = document.getElementById("loansBody");
    const holdsBody = document.getElementById("holdsBody");
    const finesBody = document.getElementById("finesBody");

    if (profileName) profileName.textContent = `${profile.first_name || ""} ${profile.last_name || ""}`.trim() || profile.username || "-";
    if (profileEmail) profileEmail.textContent = profile.email || "-";
    if (profileUsername) profileUsername.textContent = profile.username || "-";
    if (profileRole) profileRole.textContent = client.resolveRole(profile);

    const loans = data.loans || [];
    const holds = data.holds || [];
    const fines = data.fines?.items || [];

    if (statLoans) statLoans.textContent = String(loans.length);
    if (statHolds) statHolds.textContent = String(holds.length);
    if (statFines) statFines.textContent = `${Number(data.fines?.total || 0).toFixed(2)} AED`;

    if (loansBody) {
      loansBody.innerHTML = "";
      if (loans.length === 0) {
        loansBody.innerHTML = `<tr><td colspan="3" class="text-body-secondary">No active loans.</td></tr>`;
      } else {
        loans.forEach((loan) => {
          const tr = document.createElement("tr");
          tr.innerHTML = `
            <td>${loan.title || "-"}</td>
            <td>${loan.due_date ? new Date(loan.due_date).toLocaleDateString() : "-"}</td>
            <td>${loan.status || "-"}</td>
          `;
          loansBody.appendChild(tr);
        });
      }
    }

    if (holdsBody) {
      holdsBody.innerHTML = "";
      if (holds.length === 0) {
        holdsBody.innerHTML = `<tr><td colspan="2" class="text-body-secondary">No holds.</td></tr>`;
      } else {
        holds.forEach((hold) => {
          const tr = document.createElement("tr");
          tr.innerHTML = `<td>${hold.title || "-"}</td><td>${hold.status || "-"}</td>`;
          holdsBody.appendChild(tr);
        });
      }
    }

    if (finesBody) {
      finesBody.innerHTML = "";
      if (fines.length === 0) {
        finesBody.innerHTML = `<tr><td colspan="3" class="text-body-secondary">No unpaid fines.</td></tr>`;
      } else {
        fines.forEach((fine) => {
          const tr = document.createElement("tr");
          tr.innerHTML = `
            <td>${fine.reason || "-"}</td>
            <td>${Number(fine.amount || 0).toFixed(2)} AED</td>
            <td>${fine.paid ? "Paid" : "Unpaid"}</td>
          `;
          finesBody.appendChild(tr);
        });
      }
    }
  }

  function renderLibrarianDashboard(data, profile) {
    const profileName = document.getElementById("profileName");
    const profileEmail = document.getElementById("profileEmail");
    const profileUsername = document.getElementById("profileUsername");
    const profileRole = document.getElementById("profileRole");
    const statLoans = document.getElementById("statLoans");
    const statHolds = document.getElementById("statHolds");
    const statFines = document.getElementById("statFines");
    const librarianPanel = document.getElementById("librarianPanel");

    if (profileName) profileName.textContent = `${profile.first_name || ""} ${profile.last_name || ""}`.trim() || profile.username || "-";
    if (profileEmail) profileEmail.textContent = profile.email || "-";
    if (profileUsername) profileUsername.textContent = profile.username || "-";
    if (profileRole) profileRole.textContent = "LIBRARIAN";

    if (statLoans) statLoans.textContent = String(data.counts?.due_today ?? 0);
    if (statHolds) statHolds.textContent = String(data.counts?.holds_ready ?? 0);
    if (statFines) statFines.textContent = String(data.counts?.overdues ?? 0);

    if (librarianPanel) {
      librarianPanel.classList.remove("d-none");
      librarianPanel.innerHTML = `
        <div class="card shadow-sm mt-3">
          <div class="card-header bg-body fw-semibold">Librarian Metrics</div>
          <div class="card-body">
            <div class="row g-3">
              <div class="col-md-6"><div class="border rounded p-3"><div class="text-body-secondary small">Due Today</div><div class="fs-4 fw-semibold">${data.counts?.due_today ?? 0}</div></div></div>
              <div class="col-md-6"><div class="border rounded p-3"><div class="text-body-secondary small">Overdues</div><div class="fs-4 fw-semibold">${data.counts?.overdues ?? 0}</div></div></div>
              <div class="col-md-6"><div class="border rounded p-3"><div class="text-body-secondary small">Holds Ready</div><div class="fs-4 fw-semibold">${data.counts?.holds_ready ?? 0}</div></div></div>
              <div class="col-md-6"><div class="border rounded p-3"><div class="text-body-secondary small">On Shelf</div><div class="fs-4 fw-semibold">${data.counts?.on_shelf ?? 0}</div></div></div>
            </div>
          </div>
        </div>
      `;
    }
  }

  function bindDashboardSearch() {
    const input = document.getElementById("dashboardSearchInput");
    const scope = document.getElementById("dashboardMain");
    if (!input || !scope) return;

    const searchablePanels = Array.from(
      scope.querySelectorAll("#dashboardContentGrid > div, #loans > div")
    );
    if (searchablePanels.length === 0) return;

    const applyFilter = () => {
      const query = (input.value || "").trim().toLowerCase();
      searchablePanels.forEach((panel) => {
        if (!query) {
          panel.classList.remove("d-none");
          return;
        }
        const matches = (panel.textContent || "").toLowerCase().includes(query);
        panel.classList.toggle("d-none", !matches);
      });
    };

    input.addEventListener("input", applyFilter);
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter") event.preventDefault();
    });
  }

  async function handleUserDashboard() {
    const container = document.getElementById("userDashboardPage");
    if (!container) return;

    const profile = await client.fetchProfile();
    if (!profile) {
      client.clearSession();
      window.location.href = "login.html";
      return;
    }
    updateNavAvatar(profile);

    const role = client.resolveRole(profile);
    if (role === "LIBRARIAN") {
      const res = await client.apiFetch("/api/v1/dashboard/librarian/", { method: "GET" });
      if (!res.ok) {
        showAlert("userDashAlert", await client.getErrorMessage(res, "Unable to load librarian dashboard."), "danger");
        return;
      }
      const data = await res.json().catch(() => ({}));
      renderLibrarianDashboard(data, profile);
      bindDashboardSearch();
      return;
    }

    const res = await client.apiFetch("/api/v1/dashboard/student/", { method: "GET" });
    if (!res.ok) {
      showAlert("userDashAlert", await client.getErrorMessage(res, "Unable to load student dashboard."), "danger");
      return;
    }

    const data = await res.json().catch(() => ({}));
    renderStudentDashboard(data, profile);
    await loadStudentDashboardContent();
    bindDashboardSearch();
  }

  (async function init() {
    const access = await applyRouteGuard();
    if (!access.ok) return;
    if (access.profile) {
      updateNavAvatar(access.profile);
    } else if (localStorage.getItem(client.storageKeys.ACCESS_KEY)) {
      const profile = await client.fetchProfile();
      if (profile) updateNavAvatar(profile);
    }

    bindLogoutButton();
    await handleSignup();
    await handleLogin();
    await handleAdminLogin();
    await handleHomeData();
    await handleCollectionsPage();
    await handleEventsPage();
    await handleUserDashboard();
  })();
});
