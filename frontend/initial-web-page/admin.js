// admin.js
// All dashboard JS extracted from HTML.
// Front-end only: backend will connect API endpoints listed in TODO comments.

(function () {
    // ============================
    // Theme system (NO localStorage)
    // ============================
    const root = document.documentElement;
    const themeToggle = document.getElementById("themeToggle");
    const themeIcon = document.getElementById("themeIcon");
  
    function setTheme(theme) {
      const safe = (theme === "dark" || theme === "light") ? theme : "light";
      root.setAttribute("data-bs-theme", safe);
      if (themeIcon) themeIcon.textContent = safe === "dark" ? "☀️" : "🌙";
      if (themeToggle) themeToggle.setAttribute("aria-pressed", String(safe === "dark"));
    }
  
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    setTheme(prefersDark ? "dark" : "light");
  
    themeToggle?.addEventListener("click", () => {
      const current = root.getAttribute("data-bs-theme") === "dark" ? "dark" : "light";
      setTheme(current === "dark" ? "light" : "dark");
    });
  
    // ============================
    // Helpers
    // ============================
    const adminAlert = document.getElementById("adminAlert");
  
    function showAlert(type, msg) {
      if (!adminAlert) return;
      adminAlert.className = "alert alert-" + type;
      adminAlert.textContent = msg;
      adminAlert.classList.remove("d-none");
      setTimeout(() => adminAlert.classList.add("d-none"), 2500);
    }
  
    function escapeHtml(str) {
      return String(str ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
    }
  
    function getRowBookData(row) {
      const tds = row.querySelectorAll("td");
      const id = (tds[0]?.textContent || "").trim();
      const title = (tds[1]?.textContent || "").trim();
      const author = (tds[2]?.textContent || "").trim();
      const status = (tds[3]?.textContent || "").replace(/\s+/g, " ").trim();
      return { id, title, author, status };
    }
  
    // ============================
    // Book Search (UI only)
    // ============================
    const bookSearch = document.getElementById("bookSearch");
    const booksTable = document.getElementById("booksTable");
  
    if (bookSearch && booksTable) {
      bookSearch.addEventListener("input", () => {
        const q = bookSearch.value.toLowerCase().trim();
        [...booksTable.querySelectorAll("tr")].forEach(row => {
          row.style.display = row.innerText.toLowerCase().includes(q) ? "" : "none";
        });
      });
    }
  
    // ============================
    // Book CRUD UI actions
    // ============================
    const viewBookModalEl = document.getElementById("viewBookModal");
    const editBookModalEl = document.getElementById("editBookModal");
    const deleteBookModalEl = document.getElementById("deleteBookModal");
  
    const viewBookModal = viewBookModalEl ? new bootstrap.Modal(viewBookModalEl) : null;
    const editBookModal = editBookModalEl ? new bootstrap.Modal(editBookModalEl) : null;
    const deleteBookModal = deleteBookModalEl ? new bootstrap.Modal(deleteBookModalEl) : null;
  
    let selectedDeleteBookId = null;
  
    booksTable?.addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (!btn) return;
  
      const row = e.target.closest("tr");
      if (!row) return;
  
      const book = getRowBookData(row);
  
      if (btn.classList.contains("js-view-book")) {
        document.getElementById("viewBookId").textContent = book.id || "-";
        document.getElementById("viewBookTitle").textContent = book.title || "-";
        document.getElementById("viewBookAuthor").textContent = book.author || "-";
        document.getElementById("viewBookStatus").textContent = book.status || "-";
        viewBookModal?.show();
        return;
      }
  
      if (btn.classList.contains("js-edit-book")) {
        document.getElementById("editBookId").value = book.id || "";
        document.getElementById("editBookTitle").value = book.title || "";
        document.getElementById("editBookAuthor").value = book.author || "";
        document.getElementById("editBookStatus").value = (book.status === "Issued" ? "Issued" : "Available");
        editBookModal?.show();
        return;
      }
  
      if (btn.classList.contains("js-delete-book")) {
        selectedDeleteBookId = book.id || null;
        document.getElementById("deleteBookName").textContent = book.title || "-";
        document.getElementById("deleteBookId").textContent = book.id || "-";
        deleteBookModal?.show();
        return;
      }
    });
  
    document.querySelector(".js-open-edit-from-view")?.addEventListener("click", () => {
      const id = document.getElementById("viewBookId")?.textContent?.trim() || "";
      const title = document.getElementById("viewBookTitle")?.textContent?.trim() || "";
      const author = document.getElementById("viewBookAuthor")?.textContent?.trim() || "";
      const status = document.getElementById("viewBookStatus")?.textContent?.trim() || "Available";
  
      document.getElementById("editBookId").value = id;
      document.getElementById("editBookTitle").value = title;
      document.getElementById("editBookAuthor").value = author;
      document.getElementById("editBookStatus").value = (status === "Issued" ? "Issued" : "Available");
  
      viewBookModal?.hide();
      editBookModal?.show();
    });
  
    document.getElementById("addBookForm")?.addEventListener("submit", (e) => {
      e.preventDefault();
      showAlert("success", "Create Book request (UI ready). Backend will connect API.");
      e.target.reset();
  
      const modalEl = document.getElementById("addBookModal");
      const modal = bootstrap.Modal.getInstance(modalEl);
      modal?.hide();
    });
  
    document.getElementById("editBookForm")?.addEventListener("submit", (e) => {
      e.preventDefault();
  
      const payload = {
        id: document.getElementById("editBookId")?.value?.trim(),
        title: document.getElementById("editBookTitle")?.value?.trim(),
        author: document.getElementById("editBookAuthor")?.value?.trim(),
        status: document.getElementById("editBookStatus")?.value?.trim(),
      };
  
      console.log("UPDATE_BOOK_PAYLOAD (send to backend):", payload);
      showAlert("success", "Update Book request (UI ready). Backend will connect API.");
  
      const modalEl = document.getElementById("editBookModal");
      const modal = bootstrap.Modal.getInstance(modalEl);
      modal?.hide();
    });
  
    document.getElementById("confirmDeleteBookBtn")?.addEventListener("click", () => {
      if (!selectedDeleteBookId) {
        showAlert("warning", "No book selected to delete.");
        return;
      }
  
      console.log("DELETE_BOOK_ID (send to backend):", selectedDeleteBookId);
      showAlert("danger", "Delete Book request (UI ready). Backend will connect API.");
  
      selectedDeleteBookId = null;
      const modalEl = document.getElementById("deleteBookModal");
      const modal = bootstrap.Modal.getInstance(modalEl);
      modal?.hide();
    });
  
    // ============================
    // Student Lookup + Tabs (UI placeholder)
    // ============================
    const studentNumberInput = document.getElementById("studentNumberInput");
    const studentSearchBtn = document.getElementById("studentSearchBtn");
    const studentResult = document.getElementById("studentResult");
    const studentProfileTabs = document.getElementById("studentProfileTabs");
  
    const loansTable = document.getElementById("loansTable");
    const historyTable = document.getElementById("historyTable");
    const finesTable = document.getElementById("finesTable");
    const notesList = document.getElementById("notesList");
  
    let selectedStudentNumber = null;
  
    function renderDemoStudentTabs(studentNumber) {
      // Demo Loans
      if (loansTable) {
        loansTable.innerHTML = `
          <tr>
            <td>
              <div class="fw-semibold">#B102</div>
              <div class="text-muted small">Database System Concepts</div>
            </td>
            <td><span class="badge text-bg-warning">2026-03-10</span></td>
            <td class="text-end">
              <button class="btn btn-outline-danger btn-sm js-return-loan" data-tx="TX1001">Return</button>
            </td>
          </tr>
          <tr>
            <td>
              <div class="fw-semibold">#B101</div>
              <div class="text-muted small">Operating Systems Concepts</div>
            </td>
            <td><span class="badge text-bg-success">2026-03-20</span></td>
            <td class="text-end">
              <button class="btn btn-outline-danger btn-sm js-return-loan" data-tx="TX1002">Return</button>
            </td>
          </tr>
        `;
      }
  
      // Demo History
      if (historyTable) {
        historyTable.innerHTML = `
          <tr>
            <td>
              <div class="fw-semibold">#B088</div>
              <div class="text-muted small">Clean Code</div>
            </td>
            <td>2026-01-12</td>
            <td>2026-01-26</td>
            <td><span class="badge text-bg-secondary">Returned</span></td>
          </tr>
          <tr>
            <td>
              <div class="fw-semibold">#B071</div>
              <div class="text-muted small">Intro to Algorithms</div>
            </td>
            <td>2025-12-02</td>
            <td>-</td>
            <td><span class="badge text-bg-warning">Issued</span></td>
          </tr>
        `;
      }
  
      // Demo Fines
      if (finesTable) {
        finesTable.innerHTML = `
          <tr>
            <td>F-901</td>
            <td>20 AED</td>
            <td><span class="badge text-bg-danger">UNPAID</span></td>
            <td class="text-end">
              <button class="btn btn-outline-success btn-sm js-mark-fine-paid" data-fine="F-901">Mark Paid</button>
            </td>
          </tr>
          <tr>
            <td>F-877</td>
            <td>5 AED</td>
            <td><span class="badge text-bg-secondary">PAID</span></td>
            <td class="text-end">
              <button class="btn btn-outline-secondary btn-sm" disabled>Paid</button>
            </td>
          </tr>
        `;
      }
  
      // Demo Notes
      if (notesList) {
        notesList.innerHTML = `
          <div class="border rounded p-2 mb-2">
            <div class="d-flex justify-content-between">
              <div class="fw-semibold">Admin</div>
              <div class="text-muted small">2026-02-28</div>
            </div>
            <div class="text-muted small">Student requested extension due to medical reason.</div>
          </div>
          <div class="border rounded p-2">
            <div class="d-flex justify-content-between">
              <div class="fw-semibold">Admin</div>
              <div class="text-muted small">2026-01-20</div>
            </div>
            <div class="text-muted small">Warned about repeated late returns.</div>
          </div>
        `;
      }
    }
  
    // Handle demo actions (delegation)
    loansTable?.addEventListener("click", (e) => {
      const btn = e.target.closest(".js-return-loan");
      if (!btn) return;
      const tx = btn.getAttribute("data-tx");
      console.log("RETURN_TRANSACTION (send to backend):", { studentNumber: selectedStudentNumber, transactionId: tx });
      showAlert("success", `Return prepared for ${selectedStudentNumber} (TX: ${tx}). Backend will process.`);
    });
  
    finesTable?.addEventListener("click", (e) => {
      const btn = e.target.closest(".js-mark-fine-paid");
      if (!btn) return;
      const fineId = btn.getAttribute("data-fine");
      console.log("MARK_FINE_PAID (send to backend):", { fineId });
      showAlert("success", `Fine ${fineId} marked as PAID (demo). Backend will update.`);
  
      btn.disabled = true;
      btn.textContent = "Paid";
      btn.classList.remove("btn-outline-success");
      btn.classList.add("btn-outline-secondary");
    });
  
    function renderStudentResult(state, data = null) {
      if (!studentResult) return;
  
      if (state === "idle") {
        studentResult.innerHTML = `<div class="text-muted">No student selected.</div>`;
        selectedStudentNumber = null;
        studentProfileTabs?.classList.add("d-none");
        return;
      }
  
      if (state === "loading") {
        studentResult.innerHTML = `
          <div class="d-flex align-items-center gap-2">
            <div class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></div>
            <div class="text-muted">Searching... (backend will fetch real details)</div>
          </div>
        `;
        studentProfileTabs?.classList.add("d-none");
        return;
      }
  
      if (state === "notfound") {
        studentResult.innerHTML = `
          <div class="alert alert-warning py-2 mb-0">
            No student found (demo UI).
          </div>
          <div class="text-muted small mt-2">
            TODO (Backend): GET /api/students/:studentNumber and return a student object for this UI.
          </div>
        `;
        selectedStudentNumber = null;
        studentProfileTabs?.classList.add("d-none");
        return;
      }
  
      if (state === "found" && data) {
        selectedStudentNumber = data.studentNumber || null;
  
        studentResult.innerHTML = `
          <div class="alert alert-success py-2 mb-3">
            Student loaded (UI ready).
          </div>
  
          <div class="table-responsive">
            <table class="table table-sm align-middle mb-0">
              <tbody>
                <tr><th style="width: 40%;">Student Number</th><td>${escapeHtml(data.studentNumber)}</td></tr>
                <tr><th>Full Name</th><td>${escapeHtml(data.fullName)}</td></tr>
                <tr><th>Email</th><td>${escapeHtml(data.email)}</td></tr>
                <tr><th>Phone</th><td>${escapeHtml(data.phone)}</td></tr>
                <tr><th>Course</th><td>${escapeHtml(data.course)}</td></tr>
                <tr><th>Status</th><td>${escapeHtml(data.status)}</td></tr>
              </tbody>
            </table>
          </div>
  
          <div class="text-muted small mt-2">
            TODO (Backend): Replace demo fields with real API response (same keys or map accordingly).
          </div>
        `;
  
        studentProfileTabs?.classList.remove("d-none");
  
        // Default status selector based on loaded status
        const statusSelect = document.getElementById("studentStatusSelect");
        if (statusSelect) {
          statusSelect.value = (String(data.status).toUpperCase().includes("SUSP") ? "SUSPENDED" : "ACTIVE");
        }
  
        renderDemoStudentTabs(selectedStudentNumber);
      }
    }
  
    async function handleStudentSearch() {
      const q = (studentNumberInput?.value || "").trim();
      if (!q) {
        showAlert("warning", "Please enter a student number.");
        renderStudentResult("idle");
        return;
      }
  
      renderStudentResult("loading");
  
      // ============================
      // TODO (Backend):
      //   const res = await fetch(`/api/students/${encodeURIComponent(q)}`);
      //   const data = await res.json();
      //   if (!res.ok) renderStudentResult("notfound");
      //   else renderStudentResult("found", data);
      //
      // Then fetch tabs data:
      //   GET /api/students/:studentNumber/loans?status=ACTIVE
      //   GET /api/students/:studentNumber/history
      //   GET /api/students/:studentNumber/fines
      //   GET /api/students/:studentNumber/notes
      // ============================
  
      // Demo-only
      setTimeout(() => {
        if (q === "S12345" || q === "21887064") {
          renderStudentResult("found", {
            studentNumber: q,
            fullName: "Student Name Here",
            email: "student@example.com",
            phone: "+971 50 000 0000",
            course: "BSc IT",
            status: "ACTIVE",
          });
          showAlert("success", "Student profile displayed (tabs enabled).");
        } else {
          renderStudentResult("notfound");
          showAlert("warning", "No student found (demo UI).");
        }
      }, 500);
    }
  
    studentSearchBtn?.addEventListener("click", handleStudentSearch);
    studentNumberInput?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        handleStudentSearch();
      }
    });
  
    // Refresh buttons (demo placeholders)
    document.getElementById("refreshLoansBtn")?.addEventListener("click", () => {
      if (!selectedStudentNumber) return showAlert("warning", "Load a student first.");
      showAlert("secondary", "Loans refreshed (demo). Backend can refetch loans here.");
      renderDemoStudentTabs(selectedStudentNumber);
    });
  
    document.getElementById("refreshFinesBtn")?.addEventListener("click", () => {
      if (!selectedStudentNumber) return showAlert("warning", "Load a student first.");
      showAlert("secondary", "Fines refreshed (demo). Backend can refetch fines here.");
      renderDemoStudentTabs(selectedStudentNumber);
    });
  
    document.getElementById("refreshNotesBtn")?.addEventListener("click", () => {
      if (!selectedStudentNumber) return showAlert("warning", "Load a student first.");
      showAlert("secondary", "Notes refreshed (demo). Backend can refetch notes here.");
      renderDemoStudentTabs(selectedStudentNumber);
    });
  
    // ============================
    // Student Actions: Add Fine
    // ============================
    document.getElementById("applyFineBtn")?.addEventListener("click", async () => {
      if (!selectedStudentNumber) {
        showAlert("warning", "Search and load a student first.");
        return;
      }
  
      const amount = Number(document.getElementById("fineAmount")?.value || 0);
      const reason = document.getElementById("fineReason")?.value || "OVERDUE";
      const comment = document.getElementById("fineComment")?.value?.trim() || "";
  
      if (!amount || amount < 0) {
        showAlert("warning", "Enter a valid fine amount.");
        return;
      }
  
      const payload = {
        studentNumber: selectedStudentNumber,
        amount,
        currency: "AED",
        reason,
        comment,
      };
  
      // TODO (Backend): POST /api/students/:studentNumber/fines
      console.log("APPLY_FINE_PAYLOAD (send to backend):", payload);
      showAlert("success", `Fine prepared for ${selectedStudentNumber} (backend will save).`);
  
      document.getElementById("fineAmount").value = "";
      document.getElementById("fineComment").value = "";
      document.getElementById("fineReason").value = "OVERDUE";
    });
  
    // ============================
    // Student Actions: Save Note
    // ============================
    document.getElementById("saveNoteBtn")?.addEventListener("click", async () => {
      if (!selectedStudentNumber) {
        showAlert("warning", "Search and load a student first.");
        return;
      }
  
      const note = document.getElementById("adminNote")?.value?.trim() || "";
      if (!note) {
        showAlert("warning", "Write a note first.");
        return;
      }
  
      const payload = { studentNumber: selectedStudentNumber, note };
  
      // TODO (Backend): POST /api/students/:studentNumber/notes
      console.log("SAVE_NOTE_PAYLOAD (send to backend):", payload);
      showAlert("success", `Note prepared for ${selectedStudentNumber} (backend will save).`);
      document.getElementById("adminNote").value = "";
    });
  
    // ============================
    // Student Actions: Update Status
    // ============================
    document.getElementById("updateStatusBtn")?.addEventListener("click", async () => {
      if (!selectedStudentNumber) {
        showAlert("warning", "Search and load a student first.");
        return;
      }
  
      const status = document.getElementById("studentStatusSelect")?.value || "ACTIVE";
      const payload = { studentNumber: selectedStudentNumber, status };
  
      // TODO (Backend): PATCH /api/students/:studentNumber
      console.log("UPDATE_STUDENT_STATUS_PAYLOAD (send to backend):", payload);
      showAlert("success", `Status update prepared for ${selectedStudentNumber} (backend will save).`);
    });
  
    // ============================
    // Demo forms: Add user
    // ============================
    document.getElementById("addUserForm")?.addEventListener("submit", (e) => {
      e.preventDefault();
      showAlert("success", "Create User request (UI ready). Backend will connect API.");
      e.target.reset();
      const modalEl = document.getElementById("addUserModal");
      const modal = bootstrap.Modal.getInstance(modalEl);
      modal?.hide();
    });
  
    // ============================
    // Export Report to PDF (Books current view)
    // ============================
    function exportReportToPDF() {
      try {
        const hasJsPdf = window.jspdf && window.jspdf.jsPDF;
        if (!hasJsPdf) throw new Error("jsPDF not loaded");
  
        const { jsPDF } = window.jspdf;
        const doc = new jsPDF({ unit: "pt", format: "a4" });
  
        const now = new Date();
        const title = "LibManage - Admin Report";
        const subtitle = `Generated: ${now.toLocaleString()}`;
  
        doc.setFont("helvetica", "bold");
        doc.setFontSize(16);
        doc.text(title, 40, 50);
        doc.setFont("helvetica", "normal");
        doc.setFontSize(10);
        doc.text(subtitle, 40, 70);
  
        const rows = [...document.querySelectorAll("#booksTable tr")]
          .filter(r => r.style.display !== "none")
          .map(r => {
            const tds = r.querySelectorAll("td");
            return [
              (tds[0]?.textContent || "").trim(),
              (tds[1]?.textContent || "").trim(),
              (tds[2]?.textContent || "").trim(),
              (tds[3]?.innerText || "").replace(/\s+/g, " ").trim(),
            ];
          });
  
        doc.setFont("helvetica", "bold");
        doc.setFontSize(12);
        doc.text("Books (Current View)", 40, 105);
  
        if (doc.autoTable) {
          doc.autoTable({
            startY: 115,
            head: [["ID", "Title", "Author", "Status"]],
            body: rows.length ? rows : [["-", "-", "-", "-"]],
            styles: { font: "helvetica", fontSize: 9 },
            theme: "grid",
            margin: { left: 40, right: 40 },
          });
        }
  
        doc.save(`LibManage_Admin_Report_${now.toISOString().slice(0,10)}.pdf`);
        showAlert("success", "PDF downloaded successfully.");
      } catch (err) {
        console.error(err);
        showAlert("warning", "PDF export unavailable. Opening print dialog instead...");
        window.print();
      }
    }
  
    document.getElementById("exportBtn")?.addEventListener("click", exportReportToPDF);
  
    document.getElementById("refreshBtn")?.addEventListener("click", () => {
      showAlert("secondary", "Refreshed (demo). Backend can refetch data here.");
    });
  })();


  /* =========================
   CHATBOT LOGIC (FRONTEND ONLY)
   ========================= */

// Elements
const chatbotToggle = document.getElementById("chatbotToggle");
const chatbotBox = document.getElementById("chatbotBox");
const closeChatbot = document.getElementById("closeChatbot");

const chatInput = document.getElementById("chatInput");
const sendChat = document.getElementById("sendChat");
const chatMessages = document.getElementById("chatMessages");

// Open / Close
chatbotToggle.onclick = () => {
  chatbotBox.classList.toggle("d-none");
};

closeChatbot.onclick = () => {
  chatbotBox.classList.add("d-none");
};

// Send message
sendChat.onclick = sendMessage;

chatInput.addEventListener("keypress", function (e) {
  if (e.key === "Enter") {
    sendMessage();
  }
});

function sendMessage() {
  const msg = chatInput.value.trim();
  if (!msg) return;

  addMessage(msg, "user");
  chatInput.value = "";

  // IMPORTANT: Backend team will replace this
  fakeBotResponse(msg);
}

// Show message
function addMessage(text, sender) {
  const div = document.createElement("div");
  div.className = `mb-2 ${sender === "user" ? "text-end" : "text-start"}`;

  div.innerHTML = `
    <span class="badge ${sender === "user" ? "bg-primary" : "bg-secondary"}">
      ${text}
    </span>
  `;

  chatMessages.appendChild(div);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

// TEMP BOT (backend will replace this)
function fakeBotResponse(msg) {
  setTimeout(() => {
    addMessage("AI response will come from backend 🤖", "bot");
  }, 500);
}