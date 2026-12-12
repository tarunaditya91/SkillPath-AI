import json
import sqlite3
import logging
from pathlib import Path

import pandas as pd
import duckdb
import chromadb

from ingestion.data_ingestion import ingest_all
from validation.quality_gates import (
    run_quality_gates,
    validate_catalogue
)

logger = logging.getLogger(__name__)
STORAGE = Path("storage")

for folder in ["silver", "oltp", "olap", "vector"]:
    (STORAGE / folder).mkdir(parents=True, exist_ok=True)


def save_silver(records):
    df = pd.DataFrame(records)
    df.to_parquet(
        STORAGE / "silver/employees.parquet",
        index=False
    )
    print("SUCCESS: Silver storage")
    return df


def save_oltp(records):
    with sqlite3.connect(STORAGE / "oltp/skillpath.db") as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS employees (
                employee_id TEXT PRIMARY KEY,
                name TEXT,
                journey TEXT,
                target_role TEXT,
                weekly_hours REAL,
                profile_json TEXT
            )
        """)

        conn.execute("DELETE FROM employees")

        for emp in records:
            conn.execute(
                "INSERT INTO employees VALUES (?, ?, ?, ?, ?, ?)",
                (
                    emp["employee_id"],
                    emp["name"],
                    emp["journey"],
                    emp["target_role"],
                    emp["weekly_learning_hours"],
                    json.dumps(emp)
                )
            )

    print("SUCCESS: SQLite OLTP storage")


def save_olap(df):
    conn = duckdb.connect(
        str(STORAGE / "olap/analytics.duckdb")
    )

    try:
        conn.register("employee_data", df)

        conn.execute("""
            CREATE OR REPLACE TABLE employees AS
            SELECT * FROM employee_data
        """)

        result = conn.execute("""
            SELECT journey,
                   COUNT(*) AS employee_count,
                   AVG(weekly_learning_hours) AS avg_hours
            FROM employees
            GROUP BY journey
        """).fetchdf()

        print(result.to_string(index=False))

    finally:
        conn.close()

    print("SUCCESS: DuckDB OLAP storage")


def save_vector_store(records, catalogue):
    client = chromadb.PersistentClient(
        path=str(STORAGE / "vector")
    )

    collection = client.get_or_create_collection(
        name="learning_documents"
    )

    ids = []
    documents = []
    metadata = []

    for emp in records:
        ids.append(emp["employee_id"])

        documents.append(
            f"Target role: {emp['target_role']}. "
            f"Required skills: {', '.join(emp['required_skills'])}. "
            f"{emp.get('target_jd', '')} "
            f"{emp.get('poc_brief', '')} "
            f"{', '.join(emp.get('week1_expectations', []))}"
        )

        metadata.append({
            "type": "role_profile",
            "source": "employees.json",
            "version": emp["jd_version"]
        })

    for module in catalogue:
        ids.append(module["module_id"])

        documents.append(
            f"Skill: {module['skill']}. "
            f"Task: {module['task']}. "
            f"Threshold: {module['pass_threshold']}"
        )

        metadata.append({
            "type": "learning_module",
            "source": "learning_catalogue.json",
            "version": module["rubric_version"]
        })

    collection.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadata
    )

    stale_ids = set(collection.get()["ids"]) - set(ids)

    if stale_ids:
        collection.delete(ids=list(stale_ids))

    print("SUCCESS: ChromaDB vector storage")
    print("Vector documents:", collection.count())


def run_storage_pipeline():
    datasets = ingest_all()

    catalogue = validate_catalogue(
        datasets["catalogue"]
    )

    valid, invalid = run_quality_gates(
        datasets["employees"]
    )

    if not valid:
        raise ValueError("No valid employee records")

    df = save_silver(valid)

    save_oltp(valid)
    save_olap(df)
    save_vector_store(valid, catalogue)

    print("\nPIPELINE SUMMARY")
    print("Total records:", len(datasets["employees"]))
    print("Valid records:", len(valid))
    print("Quarantined records:", len(invalid))

    return valid, catalogue, datasets["events"]


if __name__ == "__main__":
    Path("logs").mkdir(exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        handlers=[
            logging.FileHandler("logs/pipeline.log"),
            logging.StreamHandler()
        ]
    )

    run_storage_pipeline()
