from rest_framework.permissions import BasePermission
from .models import Profile


class IsAdminOrLibrarian(BasePermission):
    """
    Custom permission class that allows access only to authenticated users
    with ADMIN or LIBRARIAN roles.
    
    Access is granted if:
    - The user is authenticated
    - The user has a profile with role ADMIN or LIBRARIAN
    
    Usage:
        @permission_classes([IsAdminOrLibrarian])
        def my_view(request):
            ...
    """
    
    def has_permission(self, request, view):
        """
        Check if the user is authenticated and has ADMIN or LIBRARIAN role.
        """
        if not request.user or not request.user.is_authenticated:
            return False
        
        try:
            profile = request.user.profile
            return profile.role in [Profile.Role.ADMIN, Profile.Role.LIBRARIAN]
        except Profile.DoesNotExist:
            return False
