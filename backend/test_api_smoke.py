import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


API_BASE = "http://127.0.0.1:8000"


def _post(path, payload, token=None):
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        data=data,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            if not body:
                return resp.status, {}
            try:
                return resp.status, json.loads(body)
            except json.JSONDecodeError:
                return resp.status, {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8") if exc.fp else ""
        try:
            return exc.code, json.loads(body) if body else {}
        except json.JSONDecodeError:
            return exc.code, {"detail": body}


def _get_json(path, token=None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{API_BASE}{path}", headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            if not body:
                return resp.status, {}
            try:
                return resp.status, json.loads(body)
            except json.JSONDecodeError:
                return resp.status, {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8") if exc.fp else ""
        try:
            return exc.code, json.loads(body) if body else {}
        except json.JSONDecodeError:
            return exc.code, {"detail": body}


def _get_raw(path, token=None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{API_BASE}{path}", headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status, resp.read()


def _ensure_profile_role(user, role):
    try:
        from accounts.models import Profile
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.role = role
        profile.save(update_fields=["role"])
    except Exception:
        pass


def _run_migrate_if_local():
    backend_dir = Path(__file__).resolve().parent
    manage_py = backend_dir / "manage.py"
    if not manage_py.exists():
        return
    try:
        subprocess.run(
            [sys.executable, str(manage_py), "migrate"],
            cwd=str(backend_dir),
            check=False,
            capture_output=True,
            text=True,
        )
    except Exception:
        pass


def _ensure_admin_user(username, password, email):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        import django
        django.setup()
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"email": email},
        )
        if created or not user.is_staff or not user.is_superuser:
            user.is_staff = True
            user.is_superuser = True
            user.set_password(password)
            user.save()
        _ensure_profile_role(user, "ADMIN")
    except Exception:
        # If ORM setup fails, skip admin creation and let login fail.
        pass


def _ensure_librarian_user(username, password, email):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        import django
        django.setup()
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=username,
            defaults={"email": email},
        )
        if created:
            user.set_password(password)
            user.save()
        _ensure_profile_role(user, "LIBRARIAN")
    except Exception:
        pass


def main():
    unique = str(int(time.time()))
    username = f"smoke_{unique}"
    email = f"{username}@example.com"
    password = "SmokePass123"
    admin_user = f"admin_smoke_{unique}"
    admin_pass = "AdminPass123"
    admin_email = f"{admin_user}@example.com"
    librarian_user = f"librarian_smoke_{unique}"
    librarian_pass = "LibrarianPass123"
    librarian_email = f"{librarian_user}@example.com"

    _run_migrate_if_local()
    _ensure_admin_user(admin_user, admin_pass, admin_email)
    _ensure_librarian_user(librarian_user, librarian_pass, librarian_email)

    print("1) Register (student)...")
    status, _ = _post("/api/auth/register/", {
        "username": username,
        "email": email,
        "password": password,
    })
    print("   status:", status)

    print("1b) Register duplicate username (expect 400)...")
    status, dup = _post("/api/auth/register/", {
        "username": username,
        "email": f"dup_{email}",
        "password": password,
    })
    print("   status:", status, "detail:", dup.get("username") or dup.get("detail"))

    print("2) Login (student)...")
    status, login = _post("/api/auth/login/", {
        "username": username,
        "password": password,
    })
    print("   status:", status)
    access = login.get("access")
    if not access:
        raise SystemExit("No access token returned for student.")

    print("3) /api/me ...")
    status, me = _get_json("/api/me/", token=access)
    print("   status:", status, "user:", me.get("username"))

    print("2b) Login wrong password (expect 401)...")
    status, _ = _post("/api/auth/login/", {
        "username": username,
        "password": "WrongPass123",
    })
    print("   status:", status)

    print("3b) Refresh token...")
    initial_refresh_token = login.get("refresh")
    status, refresh = _post("/api/auth/refresh/", {"refresh": initial_refresh_token})
    print("   status:", status, "access:", bool(refresh.get("access")))

    print("3c) Logout + refresh revoke check...")
    status, _ = _post(
        "/api/auth/logout/",
        {"refresh": initial_refresh_token},
        token=access,
    )
    print("   logout status:", status)
    status, _ = _post("/api/auth/refresh/", {"refresh": initial_refresh_token})
    print("   refresh after logout status (expect 401):", status)

    print("4) Login (admin)...")
    status, admin_login = _post("/api/auth/login/", {
        "username": admin_user,
        "password": admin_pass,
    })
    print("   status:", status)
    admin_access = admin_login.get("access")
    if not admin_access:
        raise SystemExit("No access token returned for admin.")

    print("4b) Login (librarian)...")
    status, librarian_login = _post("/api/auth/login/", {
        "username": librarian_user,
        "password": librarian_pass,
    })
    print("   status:", status)
    librarian_access = librarian_login.get("access")
    if not librarian_access:
        raise SystemExit("No access token returned for librarian.")

    print("5) Create book (admin)...")
    book_payload = {
        "title": f"Smoke Book {unique}",
        "author": "Smoke Tester",
        "isbn": f"978000{unique[-7:]}",
        "format": "Paperback",
        "summary": "Smoke test book",
    }
    status, book = _post("/api/v1/catalog/books/", book_payload, token=admin_access)
    print("   status:", status, "book_id:", book.get("id"))
    book_id = book.get("id")

    print("5b) Create duplicate book (expect 409)...")
    status, dup_book = _post("/api/v1/catalog/books/", book_payload, token=admin_access)
    print("   status:", status, "error:", dup_book.get("error"))

    print("6) Create copy (admin)...")
    copy_payload = {
        "barcode": f"SMOKE-{unique}",
        "status": "ON_SHELF",
        "condition": "New",
    }
    status, copy = _post(f"/api/v1/catalog/books/{book_id}/copies/", copy_payload, token=admin_access)
    print("   status:", status, "copy_id:", copy.get("id"))
    copy_id = copy.get("id")

    print("7) Get copy (admin)...")
    status, _ = _get_json(f"/api/v1/catalog/copies/{copy_id}/", token=admin_access)
    print("   status:", status)

    print("7b) Create copy as student (expect 403)...")
    status, _ = _post(f"/api/v1/catalog/books/{book_id}/copies/", copy_payload, token=access)
    print("   status:", status)

    print("8) Catalog search...")
    status, search = _get_json("/api/v1/catalog/search/?q=Smoke")
    print("   status:", status, "total:", search.get("meta", {}).get("total"))

    print("9) New arrivals & trending...")
    status, _ = _get_json("/api/v1/catalog/feeds/new-arrivals/")
    print("   new arrivals status:", status)
    status, _ = _get_json("/api/v1/catalog/feeds/trending/")
    print("   trending status:", status)

    print("10) Scan + ISBN lookup...")
    status, _ = _get_json(f"/api/v1/catalog/scan/?code=SMOKE-{unique}")
    print("   scan status:", status)
    status, _ = _get_json("/api/v1/catalog/isbn-lookup/?isbn=9780143127550")
    print("   isbn lookup status:", status)

    print("11) Borrow (admin) + my loans (admin)...")
    status, _ = _post("/api/loans/borrow/", {"copy_id": copy_id}, token=admin_access)
    print("   borrow status:", status)
    status, loans = _get_json("/api/loans/me/", token=admin_access)
    print("   my loans status:", status, "count:", len(loans))

    print("11b) Borrow as student (expect 403)...")
    status, _ = _post("/api/loans/borrow/", {"copy_id": copy_id}, token=access)
    print("   status:", status)

    if loans:
        loan_id = loans[0].get("id")
        print("11c) Renew loan (admin user)...")
        status, _ = _post(f"/api/loans/loans/{loan_id}/renew/", {}, token=admin_access)
        print("   status:", status)

        print("11d) Return loan (admin user)...")
        status, _ = _post(f"/api/loans/loans/{loan_id}/return/", {}, token=admin_access)
        print("   status:", status)

        print("11e) Return again (idempotent: expect 200 or 400 depending on backend policy)...")
        status, _ = _post(f"/api/loans/loans/{loan_id}/return/", {}, token=admin_access)
        print("   status:", status)

    print("12) Dashboards...")
    status, _ = _get_json("/api/v1/dashboard/student/", token=access)
    print("   student dashboard status:", status)
    status, _ = _get_json("/api/v1/dashboard/librarian/", token=librarian_access)
    print("   librarian dashboard status:", status)
    status, _ = _get_json("/api/v1/dashboard/admin/", token=admin_access)
    print("   admin dashboard status:", status)

    print("12b) Admin users/reports/audit...")
    status, users = _get_json("/api/v1/admin/users/?q=smoke_", token=admin_access)
    print("   admin users status:", status, "matched:", len(users) if isinstance(users, list) else "n/a")
    status, rpt_overdues = _get_json("/api/v1/admin/reports/overdues/?page=1&page_size=5", token=admin_access)
    print("   overdues report status:", status, "returned:", rpt_overdues.get("meta", {}).get("returned"))
    status, rpt_holds = _get_json("/api/v1/admin/reports/holds/?status=QUEUED&page=1&page_size=5", token=admin_access)
    print("   holds report status:", status, "returned:", rpt_holds.get("meta", {}).get("returned"))
    status, rpt_inv = _get_json("/api/v1/admin/reports/inventory/?page=1&page_size=5", token=admin_access)
    print("   inventory report status:", status, "returned:", rpt_inv.get("meta", {}).get("returned"))
    status, rpt_pop = _get_json("/api/v1/admin/reports/popular-titles/?top=5", token=admin_access)
    print("   popular report status:", status, "returned:", rpt_pop.get("meta", {}).get("returned"))
    status, audit = _get_json("/api/v1/admin/audit-logs/?target_model=Loan&page=1&page_size=5", token=admin_access)
    print("   audit logs status:", status, "returned:", audit.get("meta", {}).get("returned"))
    status, _ = _get_raw("/api/v1/admin/audit-logs/?export=csv", token=admin_access)
    print("   audit csv status:", status)

    print("13) API schema + docs + health...")
    status, _ = _get_json("/api/schema/")
    print("   schema status:", status)
    status, _ = _get_raw("/api/docs/")
    print("   docs status:", status)
    status, health = _get_json("/api/health/")
    print("   health status:", status, "health:", health.get("status"))

    print("Smoke test OK")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8") if exc.fp else ""
        print("HTTPError", exc.code, body)
        raise
