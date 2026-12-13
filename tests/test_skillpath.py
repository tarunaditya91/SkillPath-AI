import json
from pathlib import Path

import pytest

from features.feature_store import get_online_features
from engine.learning_plan import generate_learning_plan
from engine.schedule_engine import compare_plans
from orchestration.pipeline import validate_events


@pytest.fixture
def catalogue():
    return json.loads(
        Path("data/raw/learning_catalogue.json").read_text()
    )


@pytest.fixture
def events():
    return json.loads(
        Path("data/raw/schedule_events.json").read_text()
    )


@pytest.mark.parametrize(
    "employee_id,expected",
    [
        ("EMP001", 50.0),
        ("EMP002", 62.5),
        ("EMP003", 0.0)
    ]
)
def test_fitment_score(employee_id, expected):
    feature = get_online_features(employee_id)
    assert feature["fitment_score"] == expected


def test_invalid_employee_excluded():
    assert get_online_features("EMP004") is None


@pytest.mark.parametrize(
    "employee_id,before_week,after_week",
    [
        ("EMP001", 3, 4),
        ("EMP002", 3, 4),
        ("EMP003", 4, 6)
    ]
)
def test_schedule_adjustment(
    employee_id, before_week, after_week,
    catalogue, events
):
    feature = get_online_features(employee_id)

    before = generate_learning_plan(feature, catalogue)
    after = generate_learning_plan(feature, catalogue, events)

    assert before["completion_week"] == before_week
    assert after["completion_week"] == after_week
    assert after["deadline_feasible"] is True

    diff = compare_plans(before, after)

    assert diff["capacity_reduction"] == 9.0
    assert before["plan_version"] != after["plan_version"]


@pytest.mark.parametrize(
    "employee_id",
    ["EMP001", "EMP002", "EMP003"]
)
def test_weekly_capacity(employee_id, catalogue, events):
    feature = get_online_features(employee_id)
    plan = generate_learning_plan(feature, catalogue, events)

    weekly = {}

    for module in plan["modules"]:
        for allocation in module["weekly_allocations"]:
            week = allocation["week"]
            weekly[week] = (
                weekly.get(week, 0) + allocation["hours"]
            )

    for week, hours in weekly.items():
        limit = 1.5 if week <= 2 else 6
        assert hours <= limit


def test_prerequisite_order(catalogue, events):
    feature = get_online_features("EMP003")
    plan = generate_learning_plan(feature, catalogue, events)

    modules = {
        m["skill"].casefold(): m
        for m in plan["modules"]
    }

    assert (
        modules["python"]["completion_week"]
        <= modules["fastapi"]["start_week"]
    )

    assert (
        modules["llm"]["completion_week"]
        <= modules["rag"]["start_week"]
    )

    assert (
        modules["vector database"]["completion_week"]
        <= modules["rag"]["start_week"]
    )


def test_human_approval(catalogue):
    feature = get_online_features("EMP002")
    plan = generate_learning_plan(feature, catalogue)

    assert plan["recommendation_only"] is True
    assert plan["status"] == "draft_pending_human_approval"

    for module in plan["modules"]:
        assert module["approval_status"] == "pending_human_review"
        assert module["reviewer"]
        assert module["hands_on_task"]
        assert 0 <= module["pass_threshold"] <= 100


def test_plan_version_reproducibility(catalogue):
    feature = get_online_features("EMP001")

    first = generate_learning_plan(feature, catalogue)
    second = generate_learning_plan(feature, catalogue)

    assert first["plan_version"] == second["plan_version"]


def test_zero_capacity(catalogue):
    feature = get_online_features("EMP001")
    feature["weekly_learning_hours"] = 0

    plan = generate_learning_plan(feature, catalogue)

    assert plan["deadline_feasible"] is False
    assert plan["unscheduled_hours"] > 0


def test_invalid_schedule_event(events):
    invalid = dict(events[0])
    invalid["updated_weekly_hours"] = -5

    employees = [{
        "employee_id": invalid["employee_id"],
        "weekly_learning_hours": 6
    }]

    with pytest.raises(ValueError):
        validate_events([invalid], employees)


def test_quarantine():
    records = json.loads(
        Path("storage/quarantine/invalid_records.json").read_text()
    )

    assert len(records) == 1
    assert records[0]["record"]["employee_id"] == "EMP004"
    assert len(records[0]["errors"]) > 0
