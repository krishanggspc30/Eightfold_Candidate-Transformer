import json
import logging
from typing import Optional
from schema.canonical import RawRecord

logger = logging.getLogger(__name__)

def ingest_github_profile(file_path: str) -> Optional[RawRecord]:
    """
    Ingests a public GitHub Profile JSON file.
    Never throws; logs and returns None on failure.
    """
    try:
        with open(file_path, mode='r', encoding='utf-8') as f:
            data = json.load(f)
            return RawRecord(
                source_type="github_profile",
                source_id=file_path,
                raw_data=data
            )
    except Exception as e:
        logger.error(f"Failed to ingest GitHub profile file {file_path}: {e}", exc_info=True)
        return None
