"""
Custom throttling classes for accounts app.
"""

from rest_framework.throttling import SimpleRateThrottle


class LoginThrottle(SimpleRateThrottle):
    """
    IP-based throttle for login attempts.
    Limits login attempts per IP address to prevent brute-force attacks.
    """
    scope = "login"

    def get_ident(self, request):
        """
        Identify the machine making the request by using the IP address.
        Handles X-Forwarded-For header for proxied requests.
        """
        xff = request.META.get('HTTP_X_FORWARDED_FOR')
        remote_addr = request.META.get('REMOTE_ADDR')
        num_proxies = 1

        client_addr = ''
        if xff:
            # X-Forwarded-For can be a comma separated list of IPs
            # Get the client's original IP (the first one in the list)
            addrs = [ip.strip() for ip in xff.split(',')]
            client_addr = addrs[0] if addrs else remote_addr
        else:
            client_addr = remote_addr

        return client_addr
