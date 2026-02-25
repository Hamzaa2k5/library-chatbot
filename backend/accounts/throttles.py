from rest_framework.throttling import SimpleRateThrottle


class ScopedIdentRateThrottle(SimpleRateThrottle):
    """
    Uses authenticated user id when available, otherwise client IP.
    Rate is resolved from REST_FRAMEWORK.DEFAULT_THROTTLE_RATES via scope.
    """

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = f"user:{request.user.pk}"
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class AuthLoginRateThrottle(ScopedIdentRateThrottle):
    scope = "auth_login"


class AuthRegisterRateThrottle(ScopedIdentRateThrottle):
    scope = "auth_register"


class AuthRefreshRateThrottle(ScopedIdentRateThrottle):
    scope = "auth_refresh"


class AdminReportsRateThrottle(ScopedIdentRateThrottle):
    scope = "admin_reports"


class AdminAuditRateThrottle(ScopedIdentRateThrottle):
    scope = "admin_audit"

# Compatibility alias for code/tests that reference LoginThrottle.
class LoginThrottle(AuthLoginRateThrottle):
    pass
