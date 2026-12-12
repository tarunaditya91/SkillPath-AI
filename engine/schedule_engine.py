import json
import sqlite3
from pathlib import Path

from engine.learning_plan import generate_learning_plan

PLAN_DIR = Path("storage/plans")
PLAN_DIR.mkdir(parents=True, exist_ok=True)


def compare_plans(before, after):
    previous = {
        m["module_id"]: m for m in before["modules"]
    }

    changes = []

    for module in after["modules"]:
        old = previous[module["module_id"]]

        if (
            old["weekly_allocations"]
            != module["weekly_allocations"]
        ):
            changes.append({
                "module_id": module["module_id"],
                "skill": module["skill"],
                "old_start_week": old["start_week"],
                "new_start_week": module["start_week"],
                "old_completion_week": old["completion_week"],
                "new_completion_week": module["completion_week"],
                "old_allocations": old["weekly_allocations"],
                "new_allocations": module["weekly_allocations"]
            })

    old_end = before["completion_week"]
    new_end = after["completion_week"]

    return {
        "employee_id": before["employee_id"],
        "previous_version": before["plan_version"],
        "updated_version": after["plan_version"],
        "previous_capacity": before["available_hours"],
        "updated_capacity": after["available_hours"],
        "capacity_reduction": (
            before["available_hours"]
            - after["available_hours"]
        ),
        "previous_completion_week": old_end,
        "updated_completion_week": new_end,
        "delay_weeks": (
            new_end - old_end
            if old_end is not None and new_end is not None
            else None
        ),
        "deadline_feasible": after["deadline_feasible"],
        "changed_modules": changes,
        "change_reason": after["schedule_events"],
        "requires_human_review": True
    }


def save_plan(plan, label):
    employee_id = plan["employee_id"]
    version = plan["plan_version"]

    path = PLAN_DIR / f"{employee_id}_{label}_{version}.json"

    path.write_text(json.dumps(plan, indent=4))

    return path


def run_schedule_engine(features, catalogue, events):
    results = []

    for feature in features:
        before = generate_learning_plan(
            feature, catalogue
        )

        after = generate_learning_plan(
            feature, catalogue, events
        )

        diff = compare_plans(before, after)

        save_plan(before, "before")
        save_plan(after, "after")

        diff_path = PLAN_DIR / (
            f"{feature['employee_id']}_"
            f"{after['plan_version']}_diff.json"
        )

        diff_path.write_text(
            json.dumps(diff, indent=4)
        )

        results.append({
            "before": before,
            "after": after,
            "diff": diff
        })

    return results


if __name__ == "__main__":
    with sqlite3.connect(
        "storage/feature_store/online_features.db"
    ) as conn:
        features = [
            json.loads(row[0])
            for row in conn.execute(
                "SELECT feature_json FROM features"
            )
        ]

    catalogue = json.loads(
        Path("data/raw/learning_catalogue.json").read_text()
    )

    events = json.loads(
        Path("data/raw/schedule_events.json").read_text()
    )

    results = run_schedule_engine(
        features, catalogue, events
    )

    for result in results:
        before = result["before"]
        after = result["after"]
        diff = result["diff"]

        print("\n" + "=" * 45)
        print("Employee:", before["employee_id"])
        print("Journey:", before["journey"])
        print("Before completion:", before["completion_week"])
        print("After completion:", after["completion_week"])
        print("Delay:", diff["delay_weeks"], "weeks")
        print("Capacity reduction:", diff["capacity_reduction"])
        print("Deadline feasible:", after["deadline_feasible"])

        print("\nUPDATED LEARNING PLAN")

        for module in after["modules"]:
            print(
                module["skill"],
                "| Start:", module["start_week"],
                "| End:", module["completion_week"],
                "| Hours:", module["required_hours"],
                "| Pass:", module["pass_threshold"],
                "| Reviewer:", module["reviewer"]
            )

    print("\nSUCCESS: Learning plans generated")
    print("SUCCESS: Schedule adjustments completed")
    print("SUCCESS: Versioned plan differences saved")
