// Frontend integration config for backend APIs.
// Switch authMode to "api" to use Django JWT endpoints.
window.APP_CONFIG = {
  apiBase: "http://127.0.0.1:8000",
  authMode: "local", // "local" | "api"
  storage: {
    accessToken: "accessToken",
    refreshToken: "refreshToken",
    currentUser: "currentUser"
  }
};
