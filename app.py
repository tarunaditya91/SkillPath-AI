import json
import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

from orchestration.pipeline import run_pipeline

st.set_page_config(
    page_title="SkillPath AI",
    page_icon="🎯",
    layout="wide"
)

st.title("🎯 SkillPath AI")
st.caption(
    "AI-Enabled Learning, Competency, Onboarding "
    "and Career Progression System"
)

STORAGE = Path("storage")


def read_json(path):
    return json.loads(Path(path).read_text())


def load_features():
    with sqlite3.connect(
        STORAGE / "feature_store/online_features.db"
    ) as conn:
        return [
            json.loads(row[0])
            for row in conn.execute(
                "SELECT feature_json FROM features"
            )
        ]


def load_plans(employee_id, manifest):
    versions = manifest["plan_versions"][employee_id]

    before = read_json(
        STORAGE / "plans" /
        f"{employee_id}_before_{versions['before']}.json"
    )

    after = read_json(
        STORAGE / "plans" /
        f"{employee_id}_after_{versions['after']}.json"
    )

    diff = read_json(
        STORAGE / "plans" /
        f"{employee_id}_{versions['after']}_diff.json"
    )

    return before, after, diff


st.sidebar.title("SkillPath AI")

page = st.sidebar.radio(
    "Navigation",
    [
        "Overview",
        "Employee Competency",
        "Learning Plan",
        "Schedule Comparison",
        "Data Quality",
        "Pipeline Monitoring"
    ]
)

st.sidebar.divider()

mode = st.sidebar.selectbox(
    "Execution Mode",
    ["batch", "on_demand", "event"]
)

if st.sidebar.button(
    "Run Pipeline",
    type="primary",
    use_container_width=True
):
    with st.spinner("Executing pipeline..."):
        try:
            run_pipeline(mode)
            st.sidebar.success("Pipeline completed")
        except Exception as error:
            st.sidebar.error(str(error))

manifest_path = STORAGE / "runs/latest.json"

if not manifest_path.exists():
    st.warning("Run the pipeline to generate data.")
    st.stop()

manifest = read_json(manifest_path)

if manifest["status"] != "success":
    st.error("Latest pipeline run failed. Check logs.")
    st.stop()

features = load_features()
df = pd.DataFrame(features)

employee_id = st.sidebar.selectbox(
    "Select Employee",
    df["employee_id"].tolist()
)

feature = next(
    f for f in features
    if f["employee_id"] == employee_id
)

before, after, diff = load_plans(
    employee_id, manifest
)

quarantine = read_json(
    STORAGE / "quarantine/invalid_records.json"
)

monitor = read_json(
    STORAGE / "monitoring/drift_report.json"
)

st.sidebar.info(
    "Recommendation-only system. "
    "All learning and career decisions "
    "require human approval."
)


if page == "Overview":
    st.header("System Overview")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Valid Employees", len(features))
    c2.metric("Quarantined", len(quarantine))
    c3.metric("Learning Plans", len(features))
    c4.metric("Monitoring Alerts", len(monitor["alerts"]))

    st.subheader("Employee Journey Summary")

    st.dataframe(
        df[[
            "employee_id",
            "journey",
            "target_role",
            "fitment_score",
            "urgency_score",
            "required_learning_hours",
            "total_learning_capacity"
        ]],
        use_container_width=True,
        hide_index=True
    )

    st.subheader("Competency Fitment")

    st.bar_chart(
        df.set_index("employee_id")["fitment_score"]
    )

    st.subheader("Learning Urgency")

    st.bar_chart(
        df.set_index("employee_id")["urgency_score"]
    )

    st.subheader("Architecture")

    st.graphviz_chart("""
        digraph {
            rankdir=TB;
            node [shape=box, style=rounded];

            Raw -> Bronze;
            Bronze -> Quality;
            Quality -> Quarantine;
            Quality -> Silver;
            Silver -> SQLite;
            Silver -> DuckDB;
            Silver -> ChromaDB;
            SQLite -> Features;
            Features -> Offline;
            Features -> Online;
            Online -> LearningPlan;
            LearningPlan -> Scheduling;
            Scheduling -> Monitoring;
            Monitoring -> Dashboard;
        }
    """)


elif page == "Employee Competency":
    st.header("Employee Competency Analysis")

    st.write("Employee:", employee_id)
    st.write("Journey:", feature["journey"])
    st.write("Target Role:", feature["target_role"])

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Fitment",
        f"{feature['fitment_score']}%"
    )

    c2.metric(
        "Skill Gaps",
        feature["skill_gap_count"]
    )

    c3.metric(
        "Urgency",
        feature["urgency_score"]
    )

    st.progress(feature["fitment_score"] / 100)

    st.subheader("Matched Skills")
    st.write(", ".join(feature["matched_skills"]) or "None")

    st.subheader("Missing Skills")
    st.write(", ".join(feature["skill_gaps"]) or "None")

    st.subheader("Additional Onboarding Expectations")
    st.write(
        ", ".join(feature["unsaid_expectation_delta"])
        or "Not applicable"
    )

    st.subheader("Promotion Gap")
    st.write(
        ", ".join(feature["promotion_gap"])
        or "Not applicable"
    )

    st.subheader("Technology Stack Delta")
    st.write(
        ", ".join(feature["stack_delta"])
        or "Not applicable"
    )

    with st.expander("Feature Store Record"):
        st.json(feature)


elif page == "Learning Plan":
    st.header("Personalized Learning Plan")

    st.write("Target Role:", after["target_role"])

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Required Hours",
        after["total_required_hours"]
    )

    c2.metric(
        "Completion Week",
        after["completion_week"]
    )

    c3.metric(
        "Deadline",
        after["deadline_weeks"]
    )

    if after["deadline_feasible"]:
        st.success("Plan is feasible within the deadline.")
    else:
        st.warning("Manager review required: insufficient capacity.")

    st.info("Status: Draft pending human approval")

    for i, module in enumerate(after["modules"], 1):
        with st.expander(
            f"{i}. {module['skill']} "
            f"— {module['required_hours']} hours",
            expanded=True
        ):
            st.write(
                "Prerequisites:",
                ", ".join(module["prerequisites"]) or "None"
            )

            st.write(
                "Scheduled weeks:",
                module["start_week"],
                "to",
                module["completion_week"]
            )

            st.write(
                "Hands-on task:",
                module["hands_on_task"]
            )

            st.write(
                "Passing threshold:",
                f"{module['pass_threshold']}%"
            )

            st.write("Reviewer:", module["reviewer"])
            st.write("Assessment:", module["assessment_status"])

            st.dataframe(
                pd.DataFrame(module["weekly_allocations"]),
                hide_index=True,
                use_container_width=True
            )

    st.download_button(
        "Download Learning Plan",
        json.dumps(after, indent=4),
        file_name=f"{employee_id}_learning_plan.json",
        mime="application/json"
    )


elif page == "Schedule Comparison":
    st.header("Dynamic Schedule Adjustment")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Original Completion",
        f"Week {before['completion_week']}"
    )

    c2.metric(
        "Adjusted Completion",
        f"Week {after['completion_week']}"
    )

    c3.metric(
        "Delay",
        f"{diff['delay_weeks']} weeks"
    )

    st.subheader("Schedule Events")
    st.dataframe(
        pd.DataFrame(after["schedule_events"]),
        hide_index=True,
        use_container_width=True
    )

    def weekly_load(plan):
        weeks = {
            w: 0.0
            for w in range(1, plan["deadline_weeks"] + 1)
        }

        for module in plan["modules"]:
            for allocation in module["weekly_allocations"]:
                weeks[allocation["week"]] += allocation["hours"]

        return weeks

    comparison = pd.DataFrame({
        "Original": weekly_load(before),
        "Adjusted": weekly_load(after)
    })

    comparison.index.name = "Week"

    st.subheader("Weekly Learning Hours")
    st.bar_chart(comparison)

    st.subheader("Module Schedule Changes")

    changes = pd.DataFrame(diff["changed_modules"])

    if not changes.empty:
        st.dataframe(
            changes[[
                "skill",
                "old_start_week",
                "new_start_week",
                "old_completion_week",
                "new_completion_week"
            ]],
            hide_index=True,
            use_container_width=True
        )
    else:
        st.info("No schedule changes.")

    st.write("Previous version:", before["plan_version"])
    st.write("Updated version:", after["plan_version"])

    st.download_button(
        "Download Versioned Differences",
        json.dumps(diff, indent=4),
        file_name=f"{employee_id}_schedule_diff.json",
        mime="application/json"
    )


elif page == "Data Quality":
    st.header("Data Quality and Governance")

    c1, c2, c3 = st.columns(3)

    total = len(features) + len(quarantine)

    c1.metric("Total Records", total)
    c2.metric("Valid Records", len(features))
    c3.metric("Quarantined Records", len(quarantine))

    st.progress(len(features) / total)

    st.subheader("Quarantine Details")

    for item in quarantine:
        st.error(
            f"Rejected employee: "
            f"{item['record'].get('employee_id')}"
        )

        for error in item["errors"]:
            st.write("-", error)

        with st.expander("Masked Record"):
            st.json(item["record"])

    st.subheader("Governance Policy")

    st.write("""
    - Personal identifiers are masked during validation.
    - Invalid records are excluded from recommendations.
    - JD and rubric versions are validated.
    - Career decisions require human approval.
    - Raw data requires restricted access.
    """)


elif page == "Pipeline Monitoring":
    st.header("Pipeline Monitoring and Versioning")

    c1, c2, c3 = st.columns(3)

    c1.metric("Status", manifest["status"])
    c2.metric("Mode", manifest["execution_mode"])
    c3.metric(
        "Duration",
        f"{manifest['duration_seconds']} sec"
    )

    st.subheader("Execution Stages")

    st.dataframe(
        pd.DataFrame(manifest["stages"]),
        hide_index=True,
        use_container_width=True
    )

    st.subheader("Dataset Versions")
    st.json(manifest["dataset_versions"])

    st.subheader("Monitoring Metrics")
    st.json(monitor["metrics"])

    st.subheader("Monitoring Alerts")

    for alert in monitor["alerts"]:
        st.warning(
            f"{alert.get('employee_id', 'System')} | "
            f"{alert['metric']} | {alert['action']}"
        )

    with st.expander("Complete Run Manifest"):
        st.json(manifest)

st.divider()
st.caption(
    "SkillPath AI | Architecting AI Systems | "
    "Academic Prototype"
)
