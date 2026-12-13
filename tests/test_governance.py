import pytest

from config.governance import (
    is_authorized,
    require_permission
)


def test_employee_permissions():
    assert is_authorized("employee", "view_own_plan")


def test_employee_cannot_run_pipeline():
    assert not is_authorized("employee", "run_pipeline")


def test_admin_permissions():
    assert is_authorized("ld_admin", "run_pipeline")


def test_manager_review():
    assert is_authorized("manager", "review_plan")


@pytest.mark.parametrize(
    "role",
    ["employee", "manager", "ld_admin", "sme"]
)
def test_automatic_promotion_prohibited(role):
    assert not is_authorized(role, "auto_approve_promotion")


def test_unknown_role():
    assert not is_authorized("unknown", "view_all_plans")


def test_access_denied():
    with pytest.raises(PermissionError):
        require_permission("employee", "view_quality_report")
