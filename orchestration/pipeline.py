import json
import logging
import hashlib
import argparse
import time
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

from ingestion.storage_manager import run_storage_pipeline
from features.feature_store import build_feature_store
from engine.schedule_engine import run_schedule_engine
from orchestration.drift_monitor import monitor_drift

Path("logs").mkdir(exist_ok=True)
Path("storage/runs").mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler("logs/orchestration.log"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)


def dataset_versions():
    return {
        path.name: hashlib.sha256(
            path.read_bytes()
        ).hexdigest()[:12]
        for path in sorted(Path("data/raw").glob("*.json"))
    }


def validate_events(events, employees):
    employee_map = {
        e["employee_id"]: e for e in employees
    }

    seen = set()

    for event in events:
        event_id = event["event_id"]

        if event_id in seen:
            raise ValueError("Duplicate schedule event")

        seen.add(event_id)

        employee = employee_map.get(event["employee_id"])

        if employee is None:
            raise ValueError("Unknown employee in event")

        if event["previous_weekly_hours"] != employee["weekly_learning_hours"]:
            raise ValueError("Schedule capacity conflict")

        if not 0 <= event["updated_weekly_hours"] <= 40:
            raise ValueError("Invalid learning capacity")

        if event["start_week"] < 1 or event["duration_weeks"] < 1:
            raise ValueError("Invalid event period")

    return events


def run_pipeline(mode="batch"):
    run_id = str(uuid4())[:12]
    started = time.perf_counter()

    manifest = {
        "run_id": run_id,
        "execution_mode": mode,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "dataset_versions": dataset_versions(),
        "stages": [],
        "status": "running"
    }

    def stage(name, function, *args):
        logger.info("START | %s | %s", run_id, name)
        start = time.perf_counter()

        result = function(*args)

        manifest["stages"].append({
            "stage": name,
            "status": "success",
            "duration_seconds": round(
                time.perf_counter() - start, 3
            )
        })

        logger.info("COMPLETE | %s | %s", run_id, name)
        return result

    try:
        employees, catalogue, events = stage(
            "ingestion_validation_storage",
            run_storage_pipeline
        )

        events = stage(
            "schedule_event_validation",
            validate_events,
            events,
            employees
        )

        features = stage(
            "feature_engineering",
            build_feature_store,
            employees,
            catalogue
        )

        results = stage(
            "learning_plan_generation",
            run_schedule_engine,
            features,
            catalogue,
            events
        )

        drift = stage(
            "drift_monitoring",
            monitor_drift,
            features,
            results
        )

        manifest.update({
            "status": "success",
            "valid_employees": len(employees),
            "feature_records": len(features),
            "feature_version": features[0]["feature_version"],
            "rule_version": results[0]["after"]["rule_version"],
            "prompt_version": "not_applicable_rule_based",
            "plan_versions": {
                r["after"]["employee_id"]: {
                    "before": r["before"]["plan_version"],
                    "after": r["after"]["plan_version"]
                }
                for r in results
            },
            "monitoring_alerts": len(drift["alerts"])
        })

        print("\nPIPELINE COMPLETED SUCCESSFULLY")
        print("Run ID:", run_id)
        print("Execution mode:", mode)
        print("Valid employees:", len(employees))
        print("Learning plans:", len(results))
        print("Monitoring alerts:", len(drift["alerts"]))

        return results

    except Exception as error:
        manifest["status"] = "failed"
        manifest["error_type"] = type(error).__name__
        logger.exception("PIPELINE FAILED | %s", run_id)
        raise

    finally:
        manifest["completed_at"] = datetime.now(
            timezone.utc
        ).isoformat()

        manifest["duration_seconds"] = round(
            time.perf_counter() - started, 3
        )

        path = Path("storage/runs") / f"{run_id}.json"
        path.write_text(json.dumps(manifest, indent=4))

        Path("storage/runs/latest.json").write_text(
            json.dumps(manifest, indent=4)
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=["batch", "on_demand", "event"],
        default="batch"
    )

    args = parser.parse_args()
    run_pipeline(args.mode)
