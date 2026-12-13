ROLE_PERMISSIONS = {
    "employee": {
        "view_own_competency",
        "view_own_plan"
    },
    "manager": {
        "view_team_competency",
        "view_team_plan",
        "review_plan"
    },
    "ld_admin": {
        "view_all_plans",
        "view_quality_report",
        "run_pipeline",
        "view_monitoring",
        "review_plan"
    },
    "sme": {
        "review_assessment",
        "view_assigned_modules"
    }
}

PROHIBITED_ACTIONS = {
    "auto_approve_promotion",
    "auto_fail_probation",
    "auto_reject_employee",
    "expose_raw_pii"
}


def is_authorized(role, action):
    if action in PROHIBITED_ACTIONS:
        return False

    return action in ROLE_PERMISSIONS.get(role, set())


def require_permission(role, action):
    if not is_authorized(role, action):
        raise PermissionError(
            f"Access denied: {role} cannot {action}"
        )
