import re
import logging
from typing import List, Dict, Tuple, Optional, Set
from schema.canonical import ExtractedProfile

logger = logging.getLogger(__name__)

def clean_company_name(company: str) -> str:
    """
    Normalizes company names by lowercasing, stripping punctuation, and common suffixes
    (e.g., Corp, Corporation, Inc, LLC, Ltd, Co) to aid matching.
    """
    if not company:
        return ""
    # Lowercase and strip whitespace
    name = company.lower().strip()
    # Strip common suffixes (with word boundaries)
    name = re.sub(r'\b(corp|corporation|inc|llc|ltd|co|gmbh|sa|pvt)\b\.?', '', name)
    # Collapse whitespaces and remove non-alphanumeric chars
    name = re.sub(r'[^a-z0-9]', '', name)
    return name

def clean_name(name: str) -> str:
    """
    Normalizes candidate names for comparison.
    """
    if not name:
        return ""
    name = name.lower().strip()
    name = re.sub(r'[^a-z0-9]', '', name)
    return name

def get_current_company(profile: ExtractedProfile) -> Optional[str]:
    """
    Finds the current company from the experience list.
    Favors experiences with "Present" end date, otherwise picks the first experience.
    """
    if not profile.experience:
        return None
        
    for exp in profile.experience:
        if exp.end and exp.end.lower() in ["present", "current"]:
            if exp.company:
                return exp.company.strip()
                
    # Fallback to the first experience item
    first_exp = profile.experience[0]
    return first_exp.company.strip() if first_exp.company else None

def group_candidates(profiles: List[ExtractedProfile]) -> List[List[ExtractedProfile]]:
    """
    Matches and groups profiles belonging to the same candidate.
    Uses sequential fallback matching:
      1. Email match (any shared normalized email)
      2. Phone match (any shared normalized phone)
      3. Name + Company match (fallback: exact match on normalized name + normalized current company)
    """
    # Maps key -> Group Index in the groups list
    email_map: Dict[str, int] = {}
    phone_map: Dict[str, int] = {}
    name_company_map: Dict[Tuple[str, str], int] = {}
    
    groups: List[List[ExtractedProfile]] = []
    
    for profile in profiles:
        group_idx: Optional[int] = None
        
        # 1. Try matching by Email
        for email in profile.emails:
            clean_email = email.lower().strip()
            if clean_email in email_map:
                group_idx = email_map[clean_email]
                break
                
        # 2. Try matching by Phone
        if group_idx is None:
            for phone in profile.phones:
                clean_phone = phone.strip()  # Assumed normalized E.164
                if clean_phone in phone_map:
                    group_idx = phone_map[clean_phone]
                    break
                    
        # 3. Try matching by Name + Company
        if group_idx is None:
            c_name = clean_name(profile.full_name)
            c_company = clean_company_name(get_current_company(profile))
            if c_name and c_company:
                key = (c_name, c_company)
                if key in name_company_map:
                    group_idx = name_company_map[key]
                    
        # Assign to existing group or create a new one
        if group_idx is not None:
            groups[group_idx].append(profile)
        else:
            groups.append([profile])
            group_idx = len(groups) - 1
            
        # Update lookup maps with keys from the profile
        for email in profile.emails:
            clean_email = email.lower().strip()
            email_map[clean_email] = group_idx
            
        for phone in profile.phones:
            clean_phone = phone.strip()
            phone_map[clean_phone] = group_idx
            
        c_name = clean_name(profile.full_name)
        c_company = clean_company_name(get_current_company(profile))
        if c_name and c_company:
            name_company_map[(c_name, c_company)] = group_idx
            
    return groups
