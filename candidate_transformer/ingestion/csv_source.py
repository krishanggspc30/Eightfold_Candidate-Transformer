import csv
import logging
from typing import Optional
from schema.canonical import RawRecord

logger = logging.getLogger(__name__)

def ingest_csv(file_path: str) -> Optional[RawRecord]:
    """
    Ingests a Recruiter CSV export file.
    Never throws; logs and returns None on failure.
    """
    try:
        with open(file_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            # Read all rows as a list of dicts
            rows = [row for row in reader]
            if not rows:
                logger.warning(f"CSV file {file_path} is empty.")
                return None
            return RawRecord(
                source_type="recruiter_csv",
                source_id=file_path,
                raw_data=rows
            )
    except Exception as e:
        logger.error(f"Failed to ingest CSV file {file_path}: {e}", exc_info=True)
        return None
