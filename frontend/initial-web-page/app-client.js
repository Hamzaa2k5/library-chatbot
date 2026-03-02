(function () {
  function parseJsonSafe(text) {
    try {
      return JSON.parse(text);
    } catch {
      return null;
    }
  }

  function createClient() {
    const config = window.APP_CONFIG || {};
    const apiBase = config.apiBase || "http://127.0.0.1:8000";
    const storage = config.storage || {};
    const ACCESS_KEY = storage.accessToken || "accessToken";
    const REFRESH_KEY = storage.refreshToken || "refreshToken";
    const CURRENT_KEY = storage.currentUser || "currentUser";

    function getCurrentUser() {
      const raw = localStorage.getItem(CURRENT_KEY);
      if (!raw) return null;
      try {
        return JSON.parse(raw);
      } catch {
        return null;
      }
    }

    function setCurrentUser(profile) {
      if (!profile) return;
      localStorage.setItem(CURRENT_KEY, JSON.stringify(profile));
    }

    function setTokens(accessToken, refreshToken) {
      if (typeof accessToken === "string") {
        localStorage.setItem(ACCESS_KEY, accessToken);
      }
      if (typeof refreshToken === "string") {
        localStorage.setItem(REFRESH_KEY, refreshToken);
      }
    }

    function clearSession() {
      localStorage.removeItem(ACCESS_KEY);
      localStorage.removeItem(REFRESH_KEY);
      localStorage.removeItem(CURRENT_KEY);
    }

    function resolveRole(profile) {
      const raw = String(profile?.role || "UNKNOWN").toUpperCase();
      if (raw === "ADMIN" || raw === "LIBRARIAN" || raw === "STUDENT") {
        return raw;
      }
      if (profile?.is_staff === true || profile?.isStaff === true) {
        return "LIBRARIAN";
      }
      return "UNKNOWN";
    }

    async function refreshAccessToken() {
      const refresh = localStorage.getItem(REFRESH_KEY);
      if (!refresh) return null;

      const res = await fetch(`${apiBase}/api/auth/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      });

      if (!res.ok) return null;
      const data = await res.json().catch(() => ({}));
      if (data.access) {
        localStorage.setItem(ACCESS_KEY, data.access);
      }
      return data.access || null;
    }

    async function apiFetch(path, options = {}) {
      const headers = { ...(options.headers || {}) };
      const token = localStorage.getItem(ACCESS_KEY);
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
      if (!headers["Content-Type"] && options.body !== undefined && !(options.body instanceof FormData)) {
        headers["Content-Type"] = "application/json";
      }

      const res = await fetch(`${apiBase}${path}`, {
        ...options,
        headers,
      });

      if (res.status !== 401 || options._retry) {
        return res;
      }

      const refreshed = await refreshAccessToken();
      if (!refreshed) {
        return res;
      }

      return apiFetch(path, { ...options, _retry: true });
    }

    async function getErrorMessage(res, fallback = "Request failed") {
      const cloned = res.clone();
      const text = await cloned.text().catch(() => "");
      if (!text) return fallback;

      const data = parseJsonSafe(text);
      if (!data) return fallback;

      if (typeof data.detail === "string" && data.detail.trim()) {
        return data.detail;
      }
      if (typeof data.error === "string" && data.error.trim()) {
        return data.error;
      }

      const firstKey = Object.keys(data)[0];
      const firstVal = data[firstKey];
      if (Array.isArray(firstVal) && firstVal.length > 0) {
        return `${firstKey}: ${String(firstVal[0])}`;
      }
      if (typeof firstVal === "string" && firstVal.trim()) {
        return `${firstKey}: ${firstVal}`;
      }
      return fallback;
    }

    async function fetchProfile() {
      const res = await apiFetch("/api/me/", { method: "GET" });
      if (!res.ok) {
        return null;
      }
      const profile = await res.json().catch(() => null);
      if (profile) {
        setCurrentUser(profile);
      }
      return profile;
    }

    function redirectTo(path) {
      window.location.href = path;
    }

    async function ensureRouteAccess(rule = {}) {
      const {
        requireAuth = false,
        allowedRoles = [],
        redirectUnauthenticatedTo = "login.html",
        redirectForbiddenTo = "index.html",
        roleRedirects = {},
      } = rule;

      if (!requireAuth) {
        return { ok: true, profile: getCurrentUser(), role: resolveRole(getCurrentUser()) };
      }

      const token = localStorage.getItem(ACCESS_KEY);
      if (!token) {
        redirectTo(redirectUnauthenticatedTo);
        return { ok: false, reason: "unauthenticated" };
      }

      const profile = await fetchProfile();
      if (!profile) {
        clearSession();
        redirectTo(redirectUnauthenticatedTo);
        return { ok: false, reason: "unauthenticated" };
      }

      const role = resolveRole(profile);
      if (allowedRoles.length > 0 && !allowedRoles.includes(role)) {
        const specificRedirect = roleRedirects[role];
        redirectTo(specificRedirect || redirectForbiddenTo);
        return { ok: false, reason: "forbidden", profile, role };
      }

      return { ok: true, profile, role };
    }

    return {
      apiBase,
      storageKeys: { ACCESS_KEY, REFRESH_KEY, CURRENT_KEY },
      getCurrentUser,
      setCurrentUser,
      setTokens,
      clearSession,
      resolveRole,
      apiFetch,
      getErrorMessage,
      fetchProfile,
      ensureRouteAccess,
    };
  }

  window.APP_CLIENT = {
    create: createClient,
  };
})();
