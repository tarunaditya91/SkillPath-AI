import json
from pathlib import Path
from statistics import mean
from datetime import datetime, timezone

MONITOR_DIR = Path("storage/monitoring")
MONITOR_DIR.mkdir(parents=True, exist_ok=True)

BASELINE = MONITOR_DIR / "baseline.json"


def monitor_drift(features, results):
    current = {
        "employee_count": len(features),
        "average_fitment": mean(
            f["fitment_score"] for f in features
        ),
        "average_urgency": mean(
            f["urgency_score"] for f in features
        ),
        "average_skill_gaps": mean(
            f["skill_gap_count"] for f in features
        ),
        "infeasible_plans": sum(
            not r["after"]["deadline_feasible"]
            for r in results
        )
    }

    alerts = []

    if BASELINE.exists():
        baseline = json.loads(BASELINE.read_text())

        thresholds = {
            "average_fitment": 10,
            "average_urgency": 10,
            "average_skill_gaps": 1
        }

        for metric, threshold in thresholds.items():
            change = abs(current[metric] - baseline[metric])

            if change >= threshold:
                alerts.append({
                    "metric": metric,
                    "baseline": baseline[metric],
                    "current": current[metric],
                    "change": round(change, 2),
                    "action": "Review features and recommendation rules"
                })

        if current["employee_count"] != baseline["employee_count"]:
            alerts.append({
                "metric": "employee_count",
                "action": "Review population change"
            })

    else:
        BASELINE.write_text(json.dumps(current, indent=4))

    if current["infeasible_plans"] > 0:
        alerts.append({
            "metric": "infeasible_plans",
            "action": "Manager and L&D must review learning capacity"
        })

    for result in results:
        if result["diff"]["capacity_reduction"] > 0:
            alerts.append({
                "employee_id": result["after"]["employee_id"],
                "metric": "schedule_capacity_change",
                "action": "Review regenerated learning plan"
            })

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "metrics": current,
        "alerts": alerts,
        "review_required": bool(alerts)
    }

    (MONITOR_DIR / "drift_report.json").write_text(
        json.dumps(report, indent=4)
    )

    return report
