import json
import hashlib
from datetime import datetime, timezone

FEATURE_VERSION = "1.0.0"


def calculate_features(employee, catalogue):
    current = {
        s.casefold() for s in employee["current_skills"]
    }

    required = {
        s.casefold(): s for s in employee["required_skills"]
    }

    matched = [
        s for k, s in required.items() if k in current
    ]

    gaps = [
        s for k, s in required.items() if k not in current
    ]

    unsaid = [
        s for s in employee.get("week1_expectations", [])
        if s.casefold() not in current
        and s.casefold() not in required
    ]

    learning_skills = list(dict.fromkeys(gaps + unsaid))

    module_map = {
        m["skill"].casefold(): m for m in catalogue
    }

    selected = {}
    visiting = set()
    missing_modules = set()

    def include_skill(skill):
        key = skill.casefold()

        if key in current or key in selected:
            return

        if key in visiting:
            raise ValueError("Circular prerequisite detected")

        module = module_map.get(key)

        if module is None:
            missing_modules.add(skill)
            return

        visiting.add(key)

        for prerequisite in module["prerequisites"]:
            include_skill(prerequisite)

        visiting.remove(key)
        selected[key] = module

    for skill in learning_skills:
        include_skill(skill)

    required_hours = sum(
        m["hours"] for m in selected.values()
    )

    weekly_hours = employee["weekly_learning_hours"]
    deadline = employee["deadline_weeks"]
    severity = employee["improvement_severity"]
    capacity = weekly_hours * deadline
    journey = employee["journey"]

    urgency = round(min(
        100,
        50 * severity / 5
        + 30 * min(len(learning_skills) / 6, 1)
        + 20 * min(6 / deadline, 1)
    ), 2)

    source_version = hashlib.sha256(
        json.dumps(
            {"employee": employee, "catalogue": catalogue},
            sort_keys=True
        ).encode()
    ).hexdigest()[:12]

    return {
        "employee_id": employee["employee_id"],
        "journey": journey,
        "target_role": employee["target_role"],
        "fitment_score": round(
            len(matched) / max(len(required), 1) * 100, 2
        ),
        "matched_skills": matched,
        "skill_gaps": gaps,
        "skill_gap_count": len(gaps),
        "feedback_severity": severity,
        "unsaid_expectation_delta": unsaid,
        "promotion_gap": gaps if journey == "promotion" else [],
        "stack_delta": gaps if journey == "stack_shift" else [],
        "learning_skills": learning_skills,
        "ordered_module_ids": [
            m["module_id"] for m in selected.values()
        ],
        "missing_catalogue_skills": sorted(missing_modules),
        "urgency_score": urgency,
        "weekly_learning_hours": weekly_hours,
        "deadline_weeks": deadline,
        "required_learning_hours": required_hours,
        "total_learning_capacity": capacity,
        "capacity_deficit": max(0, required_hours - capacity),
        "feature_version": FEATURE_VERSION,
        "source_version": source_version,
        "generated_at": datetime.now(timezone.utc).isoformat()
    }


def generate_features(employees, catalogue):
    return [
        calculate_features(e, catalogue)
        for e in employees
    ]
