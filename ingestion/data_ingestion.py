import json
import logging
import time
import hashlib
from pathlib import Path
from datetime import datetime, timezone

RAW_DIR = Path("data/raw")
BRONZE_DIR = Path("storage/bronze")

BRONZE_DIR.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger(__name__)


def ingest_file(filename, retries=3):
    source = RAW_DIR / filename

    for attempt in range(1, retries + 1):
        try:
            raw_bytes = source.read_bytes()
            records = json.loads(raw_bytes)

            if not isinstance(records, list):
                raise ValueError("Expected a list of records")

            version = hashlib.sha256(
                raw_bytes
            ).hexdigest()[:12]

            metadata = {
                "source": str(source),
                "dataset_version": version,
                "ingested_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "record_count": len(records),
                "records": records
            }

            destination = (
                BRONZE_DIR /
                f"{source.stem}_{version}.json"
            )

            destination.write_text(
                json.dumps(metadata, indent=4)
            )

            logger.info(
                "SUCCESS | source=%s | records=%s | version=%s",
                filename, len(records), version
            )

            return records

        except (OSError, ValueError) as error:
            logger.error(
                "FAILED | source=%s | attempt=%s | error=%s",
                filename, attempt, type(error).__name__
            )

            if attempt == retries:
                raise

            time.sleep(attempt)


def ingest_all():
    return {
        "employees": ingest_file("employees.json"),
        "catalogue": ingest_file("learning_catalogue.json"),
        "events": ingest_file("schedule_events.json")
    }


if __name__ == "__main__":
    Path("logs").mkdir(exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler("logs/ingestion.log"),
            logging.StreamHandler()
        ]
    )

    ingest_all()
    print("Bronze ingestion completed successfully.")
