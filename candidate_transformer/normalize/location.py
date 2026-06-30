import logging
import pycountry
from typing import Optional, Union, Dict, Any
from schema.canonical import Location

logger = logging.getLogger(__name__)

def normalize_country(country_str: str) -> Optional[str]:
    """
    Resolves country names or codes to ISO-3166 alpha-2 country codes.
    Returns None if unresolved.
    """
    if not country_str:
        return None
    
    clean_str = country_str.strip().lower()
    
    # Common custom overrides to speed up / handle aliases
    custom_map = {
        "usa": "US",
        "united states": "US",
        "united states of america": "US",
        "uk": "GB",
        "united kingdom": "GB",
        "england": "GB",
        "great britain": "GB",
        "india": "IN",
        "germany": "DE",
        "canada": "CA",
        "france": "FR",
        "australia": "AU"
    }
    
    if clean_str in custom_map:
        return custom_map[clean_str]
        
    try:
        # Check standard lookup
        country = pycountry.countries.lookup(clean_str)
        return country.alpha_2
    except Exception:
        # Second-pass search by name (e.g. partial matches)
        try:
            for c in pycountry.countries:
                if clean_str in c.name.lower():
                    return c.alpha_2
        except Exception:
            pass
            
    # Fallback: if it's a 2-letter uppercase word, guess it's valid
    if len(country_str) == 2 and country_str.isalpha():
        return country_str.upper()
        
    return None

def normalize_location(loc_input: Union[str, Dict[str, Any], Location, None]) -> Optional[Location]:
    """
    Normalizes a location input into a standardized Location schema.
    Tolerates strings (e.g. "San Francisco, CA, USA") and dicts/objects.
    """
    if not loc_input:
        return None
        
    if isinstance(loc_input, Location):
        normalized_country = normalize_country(loc_input.country) if loc_input.country else None
        return Location(
            city=loc_input.city.strip() if loc_input.city else None,
            region=loc_input.region.strip() if loc_input.region else None,
            country=normalized_country
        )
        
    if isinstance(loc_input, dict):
        city = loc_input.get("city")
        region = loc_input.get("region")
        country = loc_input.get("country")
        normalized_country = normalize_country(country) if country else None
        return Location(
            city=city.strip() if city else None,
            region=region.strip() if region else None,
            country=normalized_country
        )
        
    if isinstance(loc_input, str):
        # Heuristic: split by commas.
        # E.g. "San Francisco, CA, USA" -> city="San Francisco", region="CA", country="USA"
        parts = [p.strip() for p in loc_input.split(",") if p.strip()]
        if not parts:
            return None
            
        if len(parts) == 1:
            # Check if it's a country
            country_code = normalize_country(parts[0])
            if country_code:
                return Location(country=country_code)
            else:
                return Location(city=parts[0])
        elif len(parts) == 2:
            # e.g., "London, UK" -> city="London", country="UK"
            country_code = normalize_country(parts[1])
            if country_code:
                return Location(city=parts[0], country=country_code)
            else:
                return Location(city=parts[0], region=parts[1])
        else:
            # e.g., "San Francisco, CA, USA"
            country_code = normalize_country(parts[-1])
            region = parts[-2]
            city = ", ".join(parts[:-2])
            return Location(city=city, region=region, country=country_code)
            
    return None
