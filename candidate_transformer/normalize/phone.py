import logging
import phonenumbers
from typing import Optional

logger = logging.getLogger(__name__)

def normalize_phone(phone_str: str, default_region: str = "US") -> Optional[str]:
    """
    Normalizes a phone number to E.164 format.
    Returns None if parsing fails or number is invalid.
    """
    if not phone_str:
        return None
    
    clean_str = phone_str.strip()
    if clean_str.lower() in ["n/a", "none", "null", "call him", "call her"]:
        return None

    try:
        # If the number doesn't start with '+', parse it using default region
        parsed_number = phonenumbers.parse(clean_str, default_region)
        if phonenumbers.is_possible_number(parsed_number):
            return phonenumbers.format_number(parsed_number, phonenumbers.PhoneNumberFormat.E164)
        else:
            logger.warning(f"Phone number {phone_str} parsed but is not a valid number.")
            return None
    except Exception as e:
        logger.warning(f"Failed to parse phone number {phone_str}: {e}")
        return None
