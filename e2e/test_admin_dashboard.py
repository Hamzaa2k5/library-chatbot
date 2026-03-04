import re
import time

from playwright.sync_api import expect


FRONTEND_BASE = "http://127.0.0.1:5500"
ADMIN_USERNAME = "admin_frontend_live"
ADMIN_PASSWORD = "AdminPass123"
STUDENT_NUMBER = "21887064"


def test_admin_dashboard_core_flow(page):
    uniq = str(int(time.time()))
    book_title = f"E2E Book {uniq}"
    user_email = f"e2e.user.{uniq}@example.com"

    page.goto(f"{FRONTEND_BASE}/admin-login.html")
    page.fill("#adminEmail", ADMIN_USERNAME)
    page.fill("#adminPassword", ADMIN_PASSWORD)
    page.click("button[type='submit']")

    expect(page).to_have_url(re.compile(r"admin-dashboard\.html$"), timeout=20000)
    page.wait_for_selector("#booksTable tr[data-book-ref]", timeout=20000)

    # Create book
    page.click("button[data-bs-target='#addBookModal']")
    page.fill("#newBookTitle", book_title)
    page.fill("#newBookAuthor", "E2E Automation")
    page.select_option("#newBookStatus", "Available")
    page.click("#addBookForm button[type='submit']")
    expect(page.locator("#adminAlert")).to_contain_text("Book created", timeout=15000)

    # Search created book
    page.fill("#bookSearch", book_title)
    row = page.locator("#booksTable tr", has_text=book_title).first
    expect(row).to_be_visible(timeout=15000)

    # Delete created book
    row.locator(".js-delete-book").click()
    page.click("#confirmDeleteBookBtn")
    expect(page.locator("#adminAlert")).to_contain_text("Book deleted", timeout=15000)

    # Student search
    page.fill("#studentNumberInput", STUDENT_NUMBER)
    page.click("#studentSearchBtn")
    expect(page.locator("#studentResult")).to_contain_text("Student loaded", timeout=15000)

    # Save admin note
    page.fill("#adminNote", f"E2E note {uniq}")
    page.click("#saveNoteBtn")
    expect(page.locator("#adminAlert")).to_contain_text("Note saved", timeout=15000)

    # Add user quick action
    page.click("button[data-bs-target='#addUserModal']")
    page.fill("#newUserName", f"E2E User {uniq}")
    page.fill("#newUserEmail", user_email)
    page.click("#addUserForm button[type='submit']")
    expect(page.locator("#adminAlert")).to_contain_text("User created", timeout=15000)

    # Save system settings
    page.click("button[data-bs-target='#systemModal']")
    page.wait_for_selector("#libraryNameInput", timeout=15000)
    page.fill("#libraryNameInput", f"LibManage E2E {uniq}")
    page.fill("#overdueDaysInput", "21")
    page.click("#saveSystemSettingsBtn")
    expect(page.locator("#adminAlert")).to_contain_text("Settings updated", timeout=15000)

    # Activity feed is API-backed
    expect(page.locator("#activityList")).not_to_contain_text("Loading recent activity...", timeout=15000)
