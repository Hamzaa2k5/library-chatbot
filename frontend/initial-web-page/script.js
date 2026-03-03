document.addEventListener("DOMContentLoaded", () => {
    // ---------------- THEME ----------------
    const root = document.documentElement;
    const themeToggle = document.getElementById("themeToggle");
    const themeIcon = document.getElementById("themeIcon");
  
    const savedTheme = localStorage.getItem("theme") || "light";
    root.setAttribute("data-bs-theme", savedTheme);
    setThemeIcon(savedTheme);
  
    themeToggle?.addEventListener("click", () => {
      const current = root.getAttribute("data-bs-theme") || "light";
      const next = current === "dark" ? "light" : "dark";
      root.setAttribute("data-bs-theme", next);
      localStorage.setItem("theme", next);
      setThemeIcon(next);
    });
  
    function setThemeIcon(theme) {
      if (!themeIcon) return;
  
      // if it’s a <span> (login/signup), use emoji
      if (themeIcon.tagName.toLowerCase() === "span") {
        themeIcon.textContent = theme === "dark" ? "☀️" : "🌙";
        return;
      }
  
      // if it’s a bootstrap icon <i> (index)
      themeIcon.className = theme === "dark" ? "bi bi-sun-fill" : "bi bi-moon-fill";
    }
  
    // ---------------- AUTH ----------------
    const config = window.APP_CONFIG || {};
    const API_BASE = config.apiBase || "http://127.0.0.1:8000";
    const AUTH_MODE = config.authMode || "local";
    const USERS_KEY = "users";
    const storageKeys = config.storage || {};
    const CURRENT_KEY = storageKeys.currentUser || "currentUser";
    const ACCESS_KEY = storageKeys.accessToken || "accessToken";
    const REFRESH_KEY = storageKeys.refreshToken || "refreshToken";
  
    const signupForm = document.getElementById("signupForm");
    const loginForm = document.getElementById("loginForm");
    const adminLoginForm = document.getElementById("adminLoginForm");
  
    function getUsers() {
      try {
        return JSON.parse(localStorage.getItem(USERS_KEY)) || [];
      } catch {
        return [];
      }
    }
  
    function saveUsers(users) {
      localStorage.setItem(USERS_KEY, JSON.stringify(users));
    }
  
    function showAlert(id, msg, type) {
      const el = document.getElementById(id);
      if (!el) return;
      el.className = `alert alert-${type}`;
      el.textContent = msg;
      el.classList.remove("d-none");
    }

    function setLoginPlaceholders() {
      const emailEl = document.getElementById("loginEmail");
      if (!emailEl) return;
      if (AUTH_MODE === "api") {
        emailEl.placeholder = "Username (or email if configured)";
      }

      const adminIdentityEl = document.getElementById("adminEmail");
      if (adminIdentityEl && AUTH_MODE === "api") {
        adminIdentityEl.placeholder = "Admin username or email";
      }
    }

    async function refreshAccessToken() {
      const refresh = localStorage.getItem(REFRESH_KEY);
      if (!refresh) return null;
      const res = await fetch(`${API_BASE}/api/auth/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      });
      if (!res.ok) return null;
      const data = await res.json();
      if (data.access) {
        localStorage.setItem(ACCESS_KEY, data.access);
      }
      return data.access || null;
    }

    async function apiFetch(path, options = {}) {
      const headers = options.headers || {};
      const token = localStorage.getItem(ACCESS_KEY);
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
      const res = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers: {
          "Content-Type": "application/json",
          ...headers,
        },
      });
      if (res.status !== 401 || options._retry) return res;
      const refreshed = await refreshAccessToken();
      if (!refreshed) return res;
      return apiFetch(path, { ...options, _retry: true });
    }

    // ---------- SIGNUP ----------
    if (signupForm) {
      signupForm.addEventListener("submit", (e) => {
        e.preventDefault();

        const nameEl = document.getElementById("signupName");
        const emailEl = document.getElementById("signupEmail");
        const passEl = document.getElementById("signupPassword");
        const confirmEl = document.getElementById("signupConfirm");
  
        const name = nameEl.value.trim();
        const email = emailEl.value.trim().toLowerCase();
        const pass = passEl.value;
        const confirm = confirmEl.value;

        if (AUTH_MODE === "api") {
          const nameParts = name.split(" ");
          const firstName = nameParts.shift() || "";
          const lastName = nameParts.join(" ");
          apiFetch("/api/auth/register/", {
            method: "POST",
            body: JSON.stringify({
              username: email,
              email,
              password: pass,
              first_name: firstName,
              last_name: lastName,
            }),
          })
            .then(async (res) => {
              if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                const msg =
                  data.username?.[0] ||
                  data.email?.[0] ||
                  data.detail ||
                  "Signup failed.";
                throw new Error(msg);
              }
              return res.json();
            })
            .then(() => {
              showAlert("signupAlert", "Account created! Redirecting to login...", "success");
              setTimeout(() => (window.location.href = "login.html"), 900);
            })
            .catch((err) => {
              showAlert("signupAlert", err.message || "Signup failed.", "danger");
            });
          return;
        }
  
        if (pass.length < 6) {
          showAlert("signupAlert", "Password must be at least 6 characters.", "danger");
          return;
        }
  
        if (pass !== confirm) {
          showAlert("signupAlert", "Passwords do not match.", "danger");
          return;
        }
  
        const users = getUsers();
  
        if (users.some(u => u.email === email)) {
          showAlert("signupAlert", "Email already exists. Please login.", "warning");
          return;
        }
  
        users.push({ name, email, pass });
        saveUsers(users);
  
        showAlert("signupAlert", "Account created! Redirecting to login...", "success");
        setTimeout(() => (window.location.href = "login.html"), 900);
      });
    }
  
    // ---------- LOGIN ----------
    if (loginForm) {
      setLoginPlaceholders();
      loginForm.addEventListener("submit", (e) => {
        e.preventDefault();

        const emailEl = document.getElementById("loginEmail");
        const passEl = document.getElementById("loginPassword");
  
        const email = emailEl.value.trim().toLowerCase();
        const pass = passEl.value;
  
        if (AUTH_MODE === "api") {
          apiFetch("/api/auth/login/", {
            method: "POST",
            body: JSON.stringify({
              username: email,
              password: pass,
            }),
          })
            .then(async (res) => {
              if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                const msg = data.detail || "Invalid username or password.";
                throw new Error(msg);
              }
              return res.json();
            })
            .then((data) => {
              localStorage.setItem(ACCESS_KEY, data.access || "");
              localStorage.setItem(REFRESH_KEY, data.refresh || "");
              return apiFetch("/api/me/", { method: "GET" });
            })
            .then(async (res) => {
              if (!res.ok) {
                throw new Error("Login succeeded but profile fetch failed.");
              }
              const profile = await res.json();
              localStorage.setItem(CURRENT_KEY, JSON.stringify(profile));
              showAlert("loginAlert", `Welcome ${profile.username || "user"}! Redirecting...`, "success");
              setTimeout(() => (window.location.href = "index.html"), 900);
            })
            .catch((err) => {
              showAlert("loginAlert", err.message || "Login failed.", "danger");
            });
          return;
        }

        const users = getUsers();
        const user = users.find(u => u.email === email && u.pass === pass);

        if (!user) {
          showAlert("loginAlert", "Invalid email or password.", "danger");
          return;
        }

        localStorage.setItem(CURRENT_KEY, JSON.stringify(user));
        showAlert("loginAlert", `Welcome ${user.name}! Redirecting...`, "success");
        setTimeout(() => (window.location.href = "index.html"), 900);
      });
    }

    if (adminLoginForm) {
      setLoginPlaceholders();
      adminLoginForm.addEventListener("submit", (e) => {
        e.preventDefault();

        const identityEl = document.getElementById("adminEmail");
        const passEl = document.getElementById("adminPassword");
        const identity = identityEl?.value?.trim() || "";
        const pass = passEl?.value || "";

        if (!identity || !pass) {
          showAlert("adminLoginAlert", "Enter admin credentials.", "warning");
          return;
        }

        if (AUTH_MODE !== "api") {
          showAlert("adminLoginAlert", "Admin login requires API mode in config.js.", "warning");
          return;
        }

        apiFetch("/api/auth/login/", {
          method: "POST",
          body: JSON.stringify({
            username: identity,
            password: pass,
          }),
        })
          .then(async (res) => {
            if (!res.ok) {
              const data = await res.json().catch(() => ({}));
              throw new Error(data.detail || "Invalid admin credentials.");
            }
            return res.json();
          })
          .then((tokens) => {
            localStorage.setItem(ACCESS_KEY, tokens.access || "");
            localStorage.setItem(REFRESH_KEY, tokens.refresh || "");
            return Promise.all([
              apiFetch("/api/me/", { method: "GET" }),
              apiFetch("/api/v1/dashboard/admin/", { method: "GET" }),
            ]);
          })
          .then(async ([meRes, adminDashRes]) => {
            if (!meRes.ok) {
              throw new Error("Login succeeded but profile fetch failed.");
            }

            if (!adminDashRes.ok) {
              localStorage.removeItem(ACCESS_KEY);
              localStorage.removeItem(REFRESH_KEY);
              localStorage.removeItem(CURRENT_KEY);
              const data = await adminDashRes.json().catch(() => ({}));
              throw new Error(data.detail || "Admin access denied.");
            }

            const profile = await meRes.json();
            localStorage.setItem(CURRENT_KEY, JSON.stringify(profile));
            showAlert("adminLoginAlert", `Welcome ${profile.username || "admin"}! Redirecting...`, "success");
            setTimeout(() => (window.location.href = "admin-dashboard.html"), 900);
          })
          .catch((err) => {
            showAlert("adminLoginAlert", err.message || "Admin login failed.", "danger");
          });
      });
    }

    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
      const current = localStorage.getItem(CURRENT_KEY);
      if (current) {
        logoutBtn.classList.remove("d-none");
      }
      logoutBtn.addEventListener("click", () => {
        localStorage.removeItem(ACCESS_KEY);
        localStorage.removeItem(REFRESH_KEY);
        localStorage.removeItem(CURRENT_KEY);
        window.location.href = "login.html";
      });
    }

    // ---------------- HOME INTEGRATION ----------------
    const searchForm = document.getElementById("homeSearchForm");
    const searchInput = document.getElementById("homeSearchInput");
    const searchResults = document.getElementById("homeSearchResults");
    const searchEmpty = document.getElementById("homeSearchEmpty");
    const newArrivalsList = document.getElementById("newArrivalsList");
    const newArrivalsEmpty = document.getElementById("newArrivalsEmpty");
    const trendingList = document.getElementById("trendingList");
    const trendingEmpty = document.getElementById("trendingEmpty");

    function clearList(container) {
      if (container) container.innerHTML = "";
    }

    function renderBooks(container, books, emptyEl) {
      if (!container) return;
      clearList(container);
      if (!books || books.length === 0) {
        if (emptyEl) emptyEl.classList.remove("d-none");
        return;
      }
      if (emptyEl) emptyEl.classList.add("d-none");
      books.slice(0, 6).forEach((item) => {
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

    function fetchNewArrivals() {
      apiFetch("/api/v1/catalog/feeds/new-arrivals/", { method: "GET" })
        .then((res) => res.ok ? res.json() : Promise.reject())
        .then((data) => renderBooks(newArrivalsList, data.results || [], newArrivalsEmpty))
        .catch(() => {
          if (newArrivalsEmpty) newArrivalsEmpty.classList.remove("d-none");
        });
    }

    function fetchTrending() {
      apiFetch("/api/v1/catalog/feeds/trending/", { method: "GET" })
        .then((res) => res.ok ? res.json() : Promise.reject())
        .then((data) => renderBooks(trendingList, data.results || [], trendingEmpty))
        .catch(() => {
          if (trendingEmpty) trendingEmpty.classList.remove("d-none");
        });
    }

    function searchCatalog(query) {
      if (!query) {
        renderBooks(searchResults, [], searchEmpty);
        return;
      }
      const url = `/api/v1/catalog/search/?q=${encodeURIComponent(query)}`;
      apiFetch(url, { method: "GET" })
        .then((res) => res.ok ? res.json() : Promise.reject())
        .then((data) => renderBooks(searchResults, data.results || [], searchEmpty))
        .catch(() => {
          if (searchEmpty) searchEmpty.classList.remove("d-none");
        });
    }

    if (searchForm && searchInput && searchResults) {
      searchForm.addEventListener("submit", (e) => {
        e.preventDefault();
        searchCatalog(searchInput.value.trim());
      });
    }

    if (newArrivalsList) fetchNewArrivals();
    if (trendingList) fetchTrending();

    // ---------------- COLLECTIONS (SEARCH PAGE) ----------------
    const collectionsSearchForm = document.getElementById("collectionsSearchForm");
    const collectionsResults = document.getElementById("collectionsResults");
    const collectionsResultsEmpty = document.getElementById("collectionsResultsEmpty");
    const collectionsNewArrivals = document.getElementById("collectionsNewArrivals");
    const collectionsNewArrivalsEmpty = document.getElementById("collectionsNewArrivalsEmpty");

    function renderCompactBooks(container, books, emptyEl) {
      if (!container) return;
      clearList(container);
      if (!books || books.length === 0) {
        if (emptyEl) emptyEl.classList.remove("d-none");
        return;
      }
      if (emptyEl) emptyEl.classList.add("d-none");
      books.slice(0, 5).forEach((item) => {
        const book = item.book || item;
        const title = book.title || "Untitled";
        const author = book.author || "Unknown";
        const card = document.createElement("div");
        card.className = "card mb-2";
        card.innerHTML = `
          <div class="card-body">
            <div class="fw-semibold">${title}</div>
            <div class="text-body-secondary small">${author}</div>
          </div>
        `;
        container.appendChild(card);
      });
    }

    function runCollectionsSearch() {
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

      apiFetch(`/api/v1/catalog/search/?${params.toString()}`, { method: "GET" })
        .then((res) => res.ok ? res.json() : Promise.reject())
        .then((data) => renderBooks(collectionsResults, data.results || [], collectionsResultsEmpty))
        .catch(() => {
          if (collectionsResultsEmpty) collectionsResultsEmpty.classList.remove("d-none");
        });
    }

    if (collectionsSearchForm) {
      collectionsSearchForm.addEventListener("submit", (e) => {
        e.preventDefault();
        runCollectionsSearch();
      });
    }

    if (collectionsNewArrivals) {
      apiFetch("/api/v1/catalog/feeds/new-arrivals/", { method: "GET" })
        .then((res) => res.ok ? res.json() : Promise.reject())
        .then((data) => renderCompactBooks(collectionsNewArrivals, data.results || [], collectionsNewArrivalsEmpty))
        .catch(() => {
          if (collectionsNewArrivalsEmpty) collectionsNewArrivalsEmpty.classList.remove("d-none");
        });
    }
  });
  
