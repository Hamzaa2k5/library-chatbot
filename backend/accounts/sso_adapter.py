import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

import jwt
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ImproperlyConfigured

from .models import Profile


class SSOAdapter:
    """OIDC-based SSO adapter for provider discovery, code exchange, and identity mapping."""

    def __init__(self):
        self.client_id = getattr(settings, "SSO_CLIENT_ID", "").strip()
        self.client_secret = getattr(settings, "SSO_CLIENT_SECRET", "").strip()
        self.issuer_url = getattr(settings, "SSO_ISSUER_URL", "").strip().rstrip("/")
        self.redirect_uri = getattr(settings, "SSO_REDIRECT_URI", "").strip()
        self.scopes = getattr(settings, "SSO_SCOPES", "openid profile email").strip()
        self.audience = getattr(settings, "SSO_AUDIENCE", "").strip()
        self._discovery_doc = None
        self._jwk_client = None

    @property
    def is_configured(self):
        return all([self.client_id, self.client_secret, self.issuer_url, self.redirect_uri])

    def _ensure_configured(self):
        if not self.is_configured:
            raise ImproperlyConfigured(
                "SSO is not fully configured. Set SSO_CLIENT_ID, SSO_CLIENT_SECRET, "
                "SSO_ISSUER_URL, and SSO_REDIRECT_URI."
            )

    def _fetch_json(self, url, method="GET", data=None, headers=None):
        req = Request(url, method=method, headers=headers or {})
        if data is not None:
            req.data = data
        try:
            with urlopen(req, timeout=10) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read().decode("utf-8") if exc.fp else ""
            raise ValueError(f"SSO provider HTTP {exc.code}: {body}") from exc
        except URLError as exc:
            raise ValueError(f"Unable to reach SSO provider: {exc}") from exc

    def discover(self):
        self._ensure_configured()
        if self._discovery_doc is not None:
            return self._discovery_doc
        well_known = f"{self.issuer_url}/.well-known/openid-configuration"
        self._discovery_doc = self._fetch_json(well_known)
        return self._discovery_doc

    def build_authorize_url(self, state, nonce):
        discovery = self.discover()
        authorization_endpoint = discovery.get("authorization_endpoint")
        if not authorization_endpoint:
            raise ValueError("SSO discovery is missing authorization_endpoint.")

        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "scope": self.scopes or "openid profile email",
            "state": state,
            "nonce": nonce,
        }
        if self.audience:
            params["audience"] = self.audience
        return f"{authorization_endpoint}?{urlencode(params)}"

    def exchange_code_for_tokens(self, code):
        discovery = self.discover()
        token_endpoint = discovery.get("token_endpoint")
        if not token_endpoint:
            raise ValueError("SSO discovery is missing token_endpoint.")

        payload = urlencode(
            {
                "grant_type": "authorization_code",
                "code": code,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "redirect_uri": self.redirect_uri,
            }
        ).encode("utf-8")
        return self._fetch_json(
            token_endpoint,
            method="POST",
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    def validate_token(self, token):
        """Validate provider id_token and return decoded claims."""
        if not token:
            raise ValueError("id_token is required for validation.")

        discovery = self.discover()
        jwks_uri = discovery.get("jwks_uri")
        if not jwks_uri:
            raise ValueError("SSO discovery is missing jwks_uri.")

        if self._jwk_client is None:
            self._jwk_client = jwt.PyJWKClient(jwks_uri)

        signing_key = self._jwk_client.get_signing_key_from_jwt(token).key
        return jwt.decode(
            token,
            signing_key,
            algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "HS256"],
            audience=self.client_id,
            issuer=self.issuer_url,
        )

    def get_user_info(self, token):
        """Fetch user information from SSO provider userinfo endpoint using access token."""
        if not token:
            raise ValueError("access_token is required for userinfo lookup.")
        discovery = self.discover()
        userinfo_endpoint = discovery.get("userinfo_endpoint")
        if not userinfo_endpoint:
            raise ValueError("SSO discovery is missing userinfo_endpoint.")
        return self._fetch_json(
            userinfo_endpoint,
            method="GET",
            headers={"Authorization": f"Bearer {token}"},
        )

    def create_or_update_user(self, user_data):
        """Create or update a local user/profile from SSO claims and return the profile."""
        email = (user_data.get("email") or "").strip().lower()
        if not email:
            raise ValueError("SSO claims must include an email.")

        username = (
            user_data.get("preferred_username")
            or user_data.get("username")
            or email.split("@")[0]
            or email
        )
        username = str(username).strip()
        first_name = (
            user_data.get("given_name")
            or user_data.get("first_name")
            or ""
        )
        last_name = (
            user_data.get("family_name")
            or user_data.get("last_name")
            or ""
        )
        first_name = str(first_name).strip()
        last_name = str(last_name).strip()

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            base_username = username or email
            suffix = 1
            candidate = base_username
            while User.objects.filter(username=candidate).exists():
                suffix += 1
                candidate = f"{base_username}{suffix}"
            user = User.objects.create_user(
                username=candidate,
                email=email,
                first_name=first_name,
                last_name=last_name,
            )
        else:
            changed_fields = []
            if first_name and user.first_name != first_name:
                user.first_name = first_name
                changed_fields.append("first_name")
            if last_name and user.last_name != last_name:
                user.last_name = last_name
                changed_fields.append("last_name")
            if changed_fields:
                user.save(update_fields=changed_fields)

        profile, _ = Profile.objects.get_or_create(user=user)
        return profile
