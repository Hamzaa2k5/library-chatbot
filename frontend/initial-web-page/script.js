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
  
    // ---------------- AUTH (localStorage demo) ----------------
    const USERS_KEY = "users";
    const CURRENT_KEY = "currentUser";
  
    const signupForm = document.getElementById("signupForm");
    const loginForm = document.getElementById("loginForm");
  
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
      loginForm.addEventListener("submit", (e) => {
        e.preventDefault();
  
        const emailEl = document.getElementById("loginEmail");
        const passEl = document.getElementById("loginPassword");
  
        const email = emailEl.value.trim().toLowerCase();
        const pass = passEl.value;
  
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
  });
  