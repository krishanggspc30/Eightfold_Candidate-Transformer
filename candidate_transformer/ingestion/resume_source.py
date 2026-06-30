import logging
from typing import Optional
from schema.canonical import RawRecord

logger = logging.getLogger(__name__)

def ingest_resume(file_path: str) -> Optional[RawRecord]:
    """
    Ingests a Resume file (PDF or TXT).
    Never throws; logs and returns None on failure.
    """
    try:
        if file_path.lower().endswith(".pdf"):
            import pypdf
            reader = pypdf.PdfReader(file_path)
            text_parts = []
            for i, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
            text = "\n".join(text_parts)
        else:
            # Fallback to plain text
            with open(file_path, mode='r', encoding='utf-8') as f:
                text = f.read()
        
        if not text.strip():
            logger.warning(f"Resume file {file_path} extracted empty text.")
            return None
            
        return RawRecord(
            source_type="resume_pdf",
            source_id=file_path,
            raw_data=text
        )
    except Exception as e:
        logger.error(f"Failed to ingest resume file {file_path}: {e}", exc_info=True)
        return None
