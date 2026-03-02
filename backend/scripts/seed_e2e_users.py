import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.contrib.auth.models import User
from accounts.models import Profile


def ensure_user(username, password, email, role):
    user, _ = User.objects.get_or_create(username=username, defaults={"email": email})
    user.email = email
    user.is_staff = role in {Profile.Role.ADMIN, Profile.Role.LIBRARIAN}
    user.set_password(password)
    user.save()

    profile, _ = Profile.objects.get_or_create(user=user)
    profile.role = role
    profile.save(update_fields=["role"])
    return user


if __name__ == "__main__":
    admin_username = os.getenv("E2E_ADMIN_USERNAME", "admin_frontend_live")
    admin_password = os.getenv("E2E_ADMIN_PASSWORD", "AdminPass123")
    admin_email = os.getenv("E2E_ADMIN_EMAIL", "admin_frontend_live@example.com")

    student_username = os.getenv("E2E_STUDENT_USERNAME", "21887064")
    student_password = os.getenv("E2E_STUDENT_PASSWORD", "StudentPass123")
    student_email = os.getenv("E2E_STUDENT_EMAIL", "student21887064@example.com")

    librarian_username = os.getenv("E2E_LIBRARIAN_USERNAME", "librarian_frontend_live")
    librarian_password = os.getenv("E2E_LIBRARIAN_PASSWORD", "LibrarianPass123")
    librarian_email = os.getenv("E2E_LIBRARIAN_EMAIL", "librarian_frontend_live@example.com")

    ensure_user(admin_username, admin_password, admin_email, Profile.Role.ADMIN)
    ensure_user(librarian_username, librarian_password, librarian_email, Profile.Role.LIBRARIAN)
    ensure_user(student_username, student_password, student_email, Profile.Role.STUDENT)
    print("E2E seed users ready")
