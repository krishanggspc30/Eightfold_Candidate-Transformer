import re
import logging
from typing import Optional
from dateutil import parser as date_parser

logger = logging.getLogger(__name__)

def normalize_date(date_str: str) -> Optional[str]:
    """
    Normalizes a date string to YYYY-MM format.
    Handles standard formats, standalone years, and "Present".
    Returns None if parsing fails.
    """
    if not date_str:
        return None
    
    clean_str = date_str.strip()
    
    # Handle "Present" or "current"
    if clean_str.lower() in ["present", "current", "now", "ongoing", "active"]:
        return "Present"
        
    # Check if it's already YYYY-MM
    if re.match(r"^\d{4}-\d{2}$", clean_str):
        return clean_str

    # Check if it's a standalone 4-digit year (e.g. "2020")
    if re.match(r"^\d{4}$", clean_str):
        return f"{clean_str}-01"

    # Attempt general parsing
    try:
        # fuzzy=True helps ignore surrounding text if any
        parsed_dt = date_parser.parse(clean_str, fuzzy=True)
        return parsed_dt.strftime("%Y-%m")
    except Exception as e:
        logger.warning(f"Failed to parse date string '{date_str}': {e}")
        return None
