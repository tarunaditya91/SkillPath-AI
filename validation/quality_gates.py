import json
import re
import logging
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)

ACTIVE_JD_VERSION = "1.0"
ACTIVE_RUBRIC_VERSION = "1.0"

QUARANTINE = Path("storage/quarantine")
QUARANTINE.mkdir(parents=True, exist_ok=True)


class EmployeeSchema(BaseModel):
    employee_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    journey: Literal["onboarding", "promotion", "stack_shift"]
    current_role: str
    target_role: str
    jd_version: str
    current_skills: list[str]
    required_skills: list[str] = Field(min_length=1)
    weekly_learning_hours: float = Field(ge=0, le=40)
    deadline_weeks: int = Field(gt=0)
    improvement_severity: int = Field(ge=1, le=5)
    shift: str
    approved_leave: bool


def scrub_pii(value):
    if isinstance(value, dict):
        return {
            key: "[REDACTED]"
            if key.lower() in {
                "email", "phone", "aadhaar",
                "aadhaar_number", "address"
            }
            else scrub_pii(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [scrub_pii(item) for item in value]

    if isinstance(value, str):
        value = re.sub(
            r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
            "[EMAIL_REDACTED]", value
        )
        value = re.sub(
            r"\b\d{4}\s?\d{4}\s?\d{4}\b",
            "[ID_REDACTED]", value
        )
        value = re.sub(
            r"\b[6-9]\d{9}\b",
            "[PHONE_REDACTED]", value
        )

    return value


def normalize_skills(skills):
    unique = {}
    for skill in skills:
        skill = skill.strip()
        if skill:
            unique.setdefault(skill.casefold(), skill)
    return list(unique.values())


def validate_employee(record):
    errors = []
    clean = scrub_pii(record)

    try:
        EmployeeSchema.model_validate(clean)
    except ValidationError as error:
        for issue in error.errors():
            field = ".".join(map(str, issue["loc"]))
            errors.append(f"{field}: {issue['msg']}")

    if record.get("jd_version") != ACTIVE_JD_VERSION:
        errors.append("Missing or outdated JD version")

    required = {
        "onboarding": [
            "resume", "positive_feedback",
            "improvement_feedback", "week1_expectations"
        ],
        "promotion": [
            "current_jd", "target_jd", "appraisal_score",
            "project_history", "mentor_feedback"
        ],
        "stack_shift": ["poc_brief", "target_platform"]
    }

    for field in required.get(record.get("journey"), []):
        if not record.get(field):
            errors.append(f"Missing journey field: {field}")

    positive = {
        str(x).strip().casefold()
        for x in (record.get("positive_feedback") or [])
    }

    improvement = {
        str(x).strip().casefold()
        for x in (record.get("improvement_feedback") or [])
    }

    if positive & improvement:
        errors.append("Conflicting employee feedback")

    if errors:
        return False, clean, errors

    for field in [
        "current_skills", "required_skills",
        "week1_expectations"
    ]:
        if field in clean:
            clean[field] = normalize_skills(clean[field])

    clean["provenance"] = "data/raw/employees.json"

    return True, clean, []


def validate_catalogue(catalogue):
    ids = set()
    skills = {m["skill"].casefold() for m in catalogue}

    for module in catalogue:
        if module["module_id"] in ids:
            raise ValueError("Duplicate module ID")

        ids.add(module["module_id"])

        if module["rubric_version"] != ACTIVE_RUBRIC_VERSION:
            raise ValueError("Outdated rubric version")

        if module["hours"] <= 0:
            raise ValueError("Invalid module duration")

        if not 0 < module["pass_threshold"] <= 100:
            raise ValueError("Invalid rubric threshold")

        for prerequisite in module["prerequisites"]:
            if prerequisite.casefold() not in skills:
                raise ValueError("Unknown prerequisite")

    return catalogue


def run_quality_gates(records):
    valid_records = []
    quarantined_records = []
    seen_ids = set()

    for record in records:
        valid, clean, errors = validate_employee(record)
        employee_id = record.get("employee_id", "UNKNOWN")

        if employee_id in seen_ids:
            valid = False
            errors.append("Duplicate employee ID")

        seen_ids.add(employee_id)

        if valid:
            valid_records.append(clean)
            logger.info("PASS | employee=%s", employee_id)
        else:
            quarantined_records.append({
                "record": clean,
                "errors": errors
            })
            logger.warning(
                "QUARANTINE | employee=%s | errors=%s",
                employee_id, errors
            )

    (QUARANTINE / "invalid_records.json").write_text(
        json.dumps(quarantined_records, indent=4)
    )

    return valid_records, quarantined_records


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    records = json.loads(
        Path("data/raw/employees.json").read_text()
    )

    valid, invalid = run_quality_gates(records)

    print("Valid records:", len(valid))
    print("Quarantined records:", len(invalid))
