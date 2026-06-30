import logging
from typing import Optional
from schema.canonical import RawRecord

logger = logging.getLogger(__name__)

def ingest_notes(file_path: str) -> Optional[RawRecord]:
    """
    Ingests Recruiter notes (.txt) file.
    Never throws; logs and returns None on failure.
    """
    try:
        with open(file_path, mode='r', encoding='utf-8') as f:
            text = f.read()
        return RawRecord(
            source_type="notes_txt",
            source_id=file_path,
            raw_data=text
        )
    except Exception as e:
        logger.error(f"Failed to ingest recruiter notes {file_path}: {e}", exc_info=True)
        return None
