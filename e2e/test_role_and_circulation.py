import re
import time

from playwright.sync_api import expect


FRONTEND_BASE = "http://127.0.0.1:5500"
BACKEND_BASE = "http://127.0.0.1:8000"
ADMIN_USERNAME = "admin_frontend_live"
ADMIN_PASSWORD = "AdminPass123"
STUDENT_USERNAME = "21887064"
STUDENT_PASSWORD = "StudentPass123"
LIBRARIAN_USERNAME = "librarian_frontend_live"
LIBRARIAN_PASSWORD = "LibrarianPass123"


def _login(page, username, password):
    page.goto(f"{FRONTEND_BASE}/login.html")
    page.fill("#loginEmail", username)
    page.fill("#loginPassword", password)
    page.click("button[type='submit']")


def test_student_route_guard_and_dashboard_load(page):
    _login(page, STUDENT_USERNAME, STUDENT_PASSWORD)

    expect(page).to_have_url(re.compile(r"user-dashboard\.html$"), timeout=20000)
    expect(page.locator("#profileRole")).to_contain_text("STUDENT", timeout=15000)
    expect(page.locator("#loansBody")).not_to_contain_text("Loading...", timeout=15000)


def test_admin_circulation_flow_via_authenticated_api(page):
    uniq = str(int(time.time()))
    _login(page, ADMIN_USERNAME, ADMIN_PASSWORD)

    expect(page).to_have_url(re.compile(r"admin-dashboard\.html$"), timeout=20000)

    token = page.evaluate("localStorage.getItem('accessToken')")
    assert token, "Missing access token after admin login"
    headers = {"Authorization": f"Bearer {token}"}

    # Create a temporary borrower account (student role by default).
    email = f"circulation.e2e.{uniq}@example.com"
    create_user = page.request.post(
        f"{BACKEND_BASE}/api/users/",
        headers=headers,
        data={"fullName": f"Circulation User {uniq}", "email": email},
    )
    assert create_user.ok, create_user.text()
    borrower = create_user.json()
    borrower_id = borrower["id"]

    # Find a currently available copy.
    books_res = page.request.get(f"{BACKEND_BASE}/api/v1/catalog/books/", headers=headers)
    assert books_res.ok, books_res.text()
    books = books_res.json()
    available_copy_id = None
    for book in books:
        for copy in book.get("copies", []):
            if copy.get("status") == "ON_SHELF":
                available_copy_id = copy.get("id")
                break
        if available_copy_id:
            break
    assert available_copy_id, "No ON_SHELF copy found for circulation test"

    borrow_res = page.request.post(
        f"{BACKEND_BASE}/api/loans/borrow/",
        headers=headers,
        data={"copy_id": available_copy_id, "user_id": borrower_id},
    )
    assert borrow_res.status == 201, borrow_res.text()
    loan = borrow_res.json()

    return_res = page.request.post(
        f"{BACKEND_BASE}/api/loans/loans/{loan['id']}/return/",
        headers=headers,
    )
    assert return_res.status == 200, return_res.text()


def test_librarian_route_guard_and_dashboard_load(page):
    _login(page, LIBRARIAN_USERNAME, LIBRARIAN_PASSWORD)

    expect(page).to_have_url(re.compile(r"user-dashboard\.html$"), timeout=20000)
    expect(page.locator("#profileRole")).to_contain_text("LIBRARIAN", timeout=15000)
    expect(page.locator("#librarianPanel")).to_be_visible(timeout=15000)
