import json
import hashlib
from datetime import datetime, timezone

RULE_VERSION = "1.0.0"


def generate_learning_plan(feature, catalogue, events=None):
    events = events or []

    modules = {
        m["module_id"]: m for m in catalogue
    }

    employee_id = feature["employee_id"]
    weekly_hours = feature["weekly_learning_hours"]
    deadline = feature["deadline_weeks"]

    applicable_events = [
        e for e in events
        if e["employee_id"] == employee_id
    ]

    for event in applicable_events:
        if not 0 <= event["updated_weekly_hours"] <= 40:
            raise ValueError("Invalid event capacity")

        if event["start_week"] < 1:
            raise ValueError("Invalid event start week")

        if event["duration_weeks"] < 1:
            raise ValueError("Invalid event duration")

    def capacity_for_week(week):
        capacity = weekly_hours

        for event in applicable_events:
            start = event["start_week"]
            end = start + event["duration_weeks"]

            if start <= week < end:
                capacity = min(
                    capacity,
                    event["updated_weekly_hours"]
                )

        return capacity

    week = 1
    used_hours = 0.0
    plan_modules = []

    for module_id in feature["ordered_module_ids"]:
        module = modules[module_id]

        remaining = float(module["hours"])
        allocations = []

        while remaining > 0 and week <= deadline:
            available = max(
                0,
                capacity_for_week(week) - used_hours
            )

            if available <= 0:
                week += 1
                used_hours = 0.0
                continue

            allocated = min(remaining, available)

            allocations.append({
                "week": week,
                "hours": round(allocated, 2)
            })

            remaining = round(remaining - allocated, 8)
            used_hours += allocated

        plan_modules.append({
            "module_id": module_id,
            "skill": module["skill"],
            "required_hours": module["hours"],
            "prerequisites": module["prerequisites"],
            "start_week": (
                allocations[0]["week"]
                if allocations else None
            ),
            "completion_week": (
                allocations[-1]["week"]
                if allocations and remaining == 0
                else None
            ),
            "weekly_allocations": allocations,
            "unscheduled_hours": remaining,
            "hands_on_task": module["task"],
            "pass_threshold": module["pass_threshold"],
            "reviewer": module["reviewer"],
            "rubric_version": module["rubric_version"],
            "assessment_status": "pending",
            "approval_status": "pending_human_review"
        })

    completion_weeks = [
        m["completion_week"]
        for m in plan_modules
        if m["completion_week"] is not None
    ]

    unscheduled = sum(
        m["unscheduled_hours"]
        for m in plan_modules
    )

    total_capacity = sum(
        capacity_for_week(w)
        for w in range(1, deadline + 1)
    )

    feasible = (
        unscheduled == 0
        and not feature["missing_catalogue_skills"]
    )

    version_payload = {
        "source_version": feature["source_version"],
        "feature_version": feature["feature_version"],
        "rule_version": RULE_VERSION,
        "events": applicable_events,
        "modules": plan_modules
    }

    plan_version = hashlib.sha256(
        json.dumps(
            version_payload,
            sort_keys=True
        ).encode()
    ).hexdigest()[:12]

    return {
        "employee_id": employee_id,
        "journey": feature["journey"],
        "target_role": feature["target_role"],
        "plan_version": plan_version,
        "rule_version": RULE_VERSION,
        "feature_version": feature["feature_version"],
        "source_version": feature["source_version"],
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "urgency_score": feature["urgency_score"],
        "deadline_weeks": deadline,
        "total_required_hours": feature["required_learning_hours"],
        "available_hours": total_capacity,
        "completion_week": (
            max(completion_weeks, default=0)
            if feasible else None
        ),
        "unscheduled_hours": unscheduled,
        "deadline_feasible": feasible,
        "missing_catalogue_skills": feature["missing_catalogue_skills"],
        "schedule_events": applicable_events,
        "modules": plan_modules,
        "status": "draft_pending_human_approval",
        "recommendation_only": True
    }
