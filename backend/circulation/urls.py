from django.urls import path


from .views import (
    active_blocks_view,
    apply_block_view,
    borrow_view,
    clear_block_view,
    my_loans_view,
    return_loan_view,
    renew_loan_view,
)

app_name = "circulation"

urlpatterns = [
    path("borrow/", borrow_view, name="borrow"),
    path("me/", my_loans_view, name="my-loans"),
    path("loans/<int:loan_id>/return/", return_loan_view, name="return-loan"),
    path("loans/<int:loan_id>/renew/", renew_loan_view, name="renew-loan"),
    path("blocks/", active_blocks_view, name="active-blocks"),
    path("blocks/apply/", apply_block_view, name="apply-block"),
    path("blocks/clear/", clear_block_view, name="clear-block"),
]
