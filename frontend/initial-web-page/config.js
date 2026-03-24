// Frontend integration config for backend APIs.
// In local dev, default API is 127.0.0.1:5600.
// In deployed environments, default API is same-origin.
(function () {
  const protocol = window.location.protocol || "";
  const host = window.location.hostname;
  const port = window.location.port || "";
  const isLocalHost = !host || host === "127.0.0.1" || host === "localhost";
  const isFileProtocol = protocol === "file:";
  const isFrontendDevServer = isLocalHost && (port === "5500" || port === "5501");
  const isLocalWebRoot = isLocalHost && !isFileProtocol && (port === "" || port === "80" || port === "443");

  // Local static dev server (5500/5501) talks directly to Django on 5600.
  // Docker/Caddy local run (80/443) should stay same-origin.
  const defaultApiBase =
    (isFrontendDevServer || isFileProtocol)
      ? "http://127.0.0.1:5600"
      : (isLocalWebRoot ? window.location.origin : window.location.origin);

  const localFallbackCandidates = (isFrontendDevServer || isFileProtocol)
    ? ["http://127.0.0.1:5600", "http://127.0.0.1:8000"]
    : [];

  const existing = window.APP_CONFIG || {};
  window.APP_CONFIG = {
    apiBase: existing.apiBase || defaultApiBase,
    apiBaseCandidates: existing.apiBaseCandidates || localFallbackCandidates,
    authMode: existing.authMode || "api", // "local" | "api"
    storage: {
      accessToken: "accessToken",
      refreshToken: "refreshToken",
      currentUser: "currentUser",
      ...(existing.storage || {}),
    },
  };
})();
