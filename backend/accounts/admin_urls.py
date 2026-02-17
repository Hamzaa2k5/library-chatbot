from django.urls import path

from .views import (
    admin_user_borrow_block_view,
    admin_user_role_update_view,
    admin_users_list_view,
)

urlpatterns = [
    path("users/", admin_users_list_view),
    path("users/<int:user_id>/role/", admin_user_role_update_view),
    path("users/<int:user_id>/borrow-block/", admin_user_borrow_block_view),
]
