import json
import logging
from typing import List, Dict, Any, Optional

from schema.canonical import RawRecord, ExtractedProfile, CanonicalProfile
from ingestion.csv_source import ingest_csv
from ingestion.ats_json_source import ingest_ats_json
from ingestion.github_source import ingest_github_profile
from ingestion.resume_source import ingest_resume
from ingestion.notes_source import ingest_notes

from extraction.extractors import extract_profile

from normalize.phone import normalize_phone
from normalize.date import normalize_date
from normalize.location import normalize_location
from normalize.skills import normalize_skill

from merge.matcher import group_candidates
from merge.resolver import merge_group
from schema.projector import Projector

logger = logging.getLogger(__name__)

def classify_and_ingest(file_path: str) -> Optional[RawRecord]:
    """
    Auto-detects the source type of the file and runs the corresponding ingester.
    Never throws; logs and returns None on failure.
    """
    path_lower = file_path.lower()
    
    try:
        if path_lower.endswith(".csv"):
            return ingest_csv(file_path)
            
        elif path_lower.endswith(".pdf"):
            return ingest_resume(file_path)
            
        elif path_lower.endswith(".txt"):
            # Check if it looks like recruiter notes
            return ingest_notes(file_path)
            
        elif path_lower.endswith(".json"):
            # Inspect file content to distinguish between ATS JSON and GitHub profile
            with open(file_path, "r", encoding="utf-8") as f:
                content = json.load(f)
                
            if isinstance(content, dict):
                if "candidate_info" in content or "history" in content or "core_skills" in content:
                    return ingest_ats_json(file_path)
                elif "html_url" in content or "login" in content or "public_repos" in content:
                    return ingest_github_profile(file_path)
                else:
                    # Fallback to general JSON reader
                    return ingest_ats_json(file_path)
            else:
                logger.warning(f"JSON file {file_path} does not contain a dictionary structure.")
                return None
        else:
            logger.warning(f"Unsupported file format for {file_path}. Skipping.")
            return None
    except Exception as e:
        logger.error(f"Failed auto-detecting/ingesting {file_path}: {e}", exc_info=True)
        return None

def normalize_profile(profile: ExtractedProfile) -> ExtractedProfile:
    """
    Applies per-field normalizers to clean up the fields of an ExtractedProfile.
    """
    # 1. Normalize Emails
    profile.emails = list(set([email.lower().strip() for email in profile.emails if email]))
    
    # 2. Normalize Phones
    normalized_phones = []
    for phone in profile.phones:
        norm = normalize_phone(phone)
        if norm:
            normalized_phones.append(norm)
    profile.phones = list(set(normalized_phones))
    
    # 3. Normalize Location
    if profile.location:
        profile.location = normalize_location(profile.location)
        
    # 4. Normalize Skills
    normalized_skills = []
    for skill in profile.skills:
        norm = normalize_skill(skill)
        if norm:
            normalized_skills.append(norm)
    profile.skills = list(set(normalized_skills))
    
    # 5. Normalize Experience Dates
    for exp in profile.experience:
        if exp.start:
            exp.start = normalize_date(exp.start)
        if exp.end:
            exp.end = normalize_date(exp.end)
            
    return profile

class CandidateTransformerPipeline:
    def __init__(self, config_data: Optional[Dict[str, Any]] = None):
        self.config = config_data or {}
        
    def run(self, file_paths: List[str]) -> List[Dict[str, Any]]:
        """
        Runs the full 6-step candidate transformation pipeline:
        1. Ingest
        2. Extract
        3. Normalize
        4. Merge/Dedupe
        5. Confidence/Provenance (integrated in merge)
        6. Project & Validate
        """
        # Step 1: Ingest
        logger.info(f"Step 1: Ingesting {len(file_paths)} raw sources...")
        raw_records = []
        for path in file_paths:
            rec = classify_and_ingest(path)
            if rec:
                raw_records.append(rec)
                
        # Step 2: Extract
        logger.info(f"Step 2: Extracting candidate data from {len(raw_records)} records...")
        extracted_profiles: List[ExtractedProfile] = []
        for record in raw_records:
            profiles = extract_profile(record)
            extracted_profiles.extend(profiles)
            
        # Step 3: Normalize
        logger.info(f"Step 3: Normalizing {len(extracted_profiles)} extracted profiles...")
        normalized_profiles = [normalize_profile(p) for p in extracted_profiles]
        
        # Step 4: Merge/Dedupe (and Step 5: Confidence/Provenance)
        logger.info(f"Step 4 & 5: Matching and merging matched profiles...")
        groups = group_candidates(normalized_profiles)
        logger.info(f"Found {len(groups)} unique candidates from {len(normalized_profiles)} profiles.")
        
        canonical_profiles: List[CanonicalProfile] = []
        for idx, group in enumerate(groups):
            merged = merge_group(group, idx)
            canonical_profiles.append(merged)
            
        # Step 6: Project & Validate
        logger.info(f"Step 6: Reshaping, validating, and projecting {len(canonical_profiles)} profiles...")
        projected_results = []
        for profile in canonical_profiles:
            try:
                projected = Projector.project(profile, self.config)
                projected_results.append(projected)
            except (ValueError, TypeError) as e:
                logger.error(f"Validation failed for candidate {profile.candidate_id}: {e}")
                # We drop or raise based on config, but standard behavior is to log validation fail and skip emitting.
                
        return projected_results
