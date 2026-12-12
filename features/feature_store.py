import json
import sqlite3
from pathlib import Path

import pandas as pd

from features.feature_engineering import generate_features

STORE = Path("storage/feature_store")
STORE.mkdir(parents=True, exist_ok=True)


def save_offline_features(features):
    pd.DataFrame(features).to_parquet(
        STORE / "offline_features.parquet",
        index=False
    )

    print("SUCCESS: Offline feature store")


def save_online_features(features):
    with sqlite3.connect(STORE / "online_features.db") as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS features (
                employee_id TEXT PRIMARY KEY,
                feature_version TEXT,
                source_version TEXT,
                feature_json TEXT
            )
        """)

        conn.execute("DELETE FROM features")

        for feature in features:
            conn.execute(
                "INSERT INTO features VALUES (?, ?, ?, ?)",
                (
                    feature["employee_id"],
                    feature["feature_version"],
                    feature["source_version"],
                    json.dumps(feature)
                )
            )

    print("SUCCESS: Online feature store")


def get_online_features(employee_id):
    with sqlite3.connect(STORE / "online_features.db") as conn:
        row = conn.execute(
            "SELECT feature_json FROM features WHERE employee_id = ?",
            (employee_id,)
        ).fetchone()

    return json.loads(row[0]) if row else None


def verify_feature_consistency(features):
    offline = pd.read_parquet(
        STORE / "offline_features.parquet"
    ).set_index("employee_id")

    for expected in features:
        employee_id = expected["employee_id"]

        assert get_online_features(employee_id) == expected

        for field, value in expected.items():
            if field == "employee_id":
                continue

            actual = offline.loc[employee_id, field]

            if hasattr(actual, "tolist"):
                actual = actual.tolist()

            assert actual == value, (
                f"Mismatch: {employee_id}, {field}"
            )

    print("SUCCESS: Offline and online features are consistent")


def build_feature_store(employees, catalogue):
    features = generate_features(employees, catalogue)

    save_offline_features(features)
    save_online_features(features)
    verify_feature_consistency(features)

    return features


if __name__ == "__main__":
    with sqlite3.connect("storage/oltp/skillpath.db") as conn:
        employees = [
            json.loads(row[0])
            for row in conn.execute(
                "SELECT profile_json FROM employees"
            )
        ]

    catalogue = json.loads(
        Path("data/raw/learning_catalogue.json").read_text()
    )

    features = build_feature_store(employees, catalogue)

    print("\nFEATURE ENGINEERING SUMMARY")

    for feature in features:
        print("\nEmployee:", feature["employee_id"])
        print("Journey:", feature["journey"])
        print("Fitment:", feature["fitment_score"], "%")
        print("Skill gaps:", feature["skill_gaps"])
        print("Urgency:", feature["urgency_score"])
        print("Required hours:", feature["required_learning_hours"])
        print("Available hours:", feature["total_learning_capacity"])

    print("\nTotal feature records:", len(features))
