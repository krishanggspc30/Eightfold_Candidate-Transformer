import json
import logging
from typing import Optional
from schema.canonical import RawRecord

logger = logging.getLogger(__name__)

def ingest_ats_json(file_path: str) -> Optional[RawRecord]:
    """
    Ingests an ATS JSON blob file.
    Never throws; logs and returns None on failure.
    """
    try:
        with open(file_path, mode='r', encoding='utf-8') as f:
            data = json.load(f)
            return RawRecord(
                source_type="ats_json",
                source_id=file_path,
                raw_data=data
            )
    except Exception as e:
        logger.error(f"Failed to ingest ATS JSON file {file_path}: {e}", exc_info=True)
        return None
