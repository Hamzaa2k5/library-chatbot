from django.conf import settings
from django.contrib.auth.models import User

from .models import Profile


class SSOAdapter:
    """Minimal adapter skeleton for future SSO integration."""

    def __init__(self):
        self.client_id = getattr(settings, "SSO_CLIENT_ID", None)
        self.client_secret = getattr(settings, "SSO_CLIENT_SECRET", None)
        self.issuer_url = getattr(settings, "SSO_ISSUER_URL", None)

    def validate_token(self, token):
        """Validate an incoming SSO token and return decoded claims."""
        raise NotImplementedError("Token validation is not implemented yet.")

    def get_user_info(self, token):
        """Fetch user information from the SSO provider using a token."""
        raise NotImplementedError("User info retrieval is not implemented yet.")

    def create_or_update_user(self, user_data):
        """Create or update a local user/profile from SSO user payload and return the profile."""
        email = (user_data.get("email") or "").strip().lower()
        if not email:
            raise ValueError("user_data must include an email.")

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            username = (user_data.get("username") or email.split("@")[0]).strip() or email
            base_username = username
            suffix = 1
            while User.objects.filter(username=username).exists():
                suffix += 1
                username = f"{base_username}{suffix}"

            user = User.objects.create_user(
                username=username,
                email=email,
                first_name=(user_data.get("first_name") or "").strip(),
                last_name=(user_data.get("last_name") or "").strip(),
            )
        else:
            changed_fields = []
            first_name = (user_data.get("first_name") or "").strip()
            last_name = (user_data.get("last_name") or "").strip()

            if user.first_name != first_name:
                user.first_name = first_name
                changed_fields.append("first_name")
            if user.last_name != last_name:
                user.last_name = last_name
                changed_fields.append("last_name")

            if changed_fields:
                user.save(update_fields=changed_fields)

        profile, _ = Profile.objects.get_or_create(user=user)
        return profile
