// Frontend integration config for backend APIs.
// In local dev, default API is 127.0.0.1:8000.
// In deployed environments, default API is same-origin.
(function () {
  const host = window.location.hostname;
  const isLocal = !host || host === "127.0.0.1" || host === "localhost";
  const defaultApiBase = isLocal ? "http://127.0.0.1:8000" : window.location.origin;

  const existing = window.APP_CONFIG || {};
  window.APP_CONFIG = {
    apiBase: existing.apiBase || defaultApiBase,
    authMode: existing.authMode || "api", // "local" | "api"
    storage: {
      accessToken: "accessToken",
      refreshToken: "refreshToken",
      currentUser: "currentUser",
      ...(existing.storage || {}),
    },
  };
})();
