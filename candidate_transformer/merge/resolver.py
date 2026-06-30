import hashlib
import logging
from typing import List, Dict, Any, Optional, Tuple
from schema.canonical import (
    ExtractedProfile,
    CanonicalProfile,
    Provenance,
    Skill,
    Experience,
    Education,
    Location,
    Links
)
from merge.matcher import clean_company_name

logger = logging.getLogger(__name__)

# Base source trust scores (0.0 to 1.0)
SOURCE_TRUST = {
    "ats_json": 0.95,
    "recruiter_csv": 0.90,
    "linkedin_profile": 0.92,
    "resume_pdf": 0.80,
    "github_profile": 0.85,
    "notes_txt": 0.50
}

# Per-field source priority list (first is highest priority)
FIELD_PRIORITIES = {
    # Contact Info favors structured
    "full_name": ["ats_json", "recruiter_csv", "linkedin_profile", "resume_pdf", "github_profile", "notes_txt"],
    "emails": ["ats_json", "recruiter_csv", "linkedin_profile", "resume_pdf", "github_profile", "notes_txt"],
    "phones": ["ats_json", "recruiter_csv", "linkedin_profile", "resume_pdf", "github_profile", "notes_txt"],
    "location": ["ats_json", "recruiter_csv", "linkedin_profile", "resume_pdf", "github_profile", "notes_txt"],
    "links": ["ats_json", "recruiter_csv", "linkedin_profile", "resume_pdf", "github_profile", "notes_txt"],
    # Professional Info favors resume/LinkedIn
    "headline": ["linkedin_profile", "resume_pdf", "ats_json", "github_profile", "recruiter_csv", "notes_txt"],
    "years_experience": ["linkedin_profile", "resume_pdf", "ats_json", "github_profile", "recruiter_csv", "notes_txt"],
    "skills": ["linkedin_profile", "resume_pdf", "ats_json", "github_profile", "recruiter_csv", "notes_txt"],
    "experience": ["linkedin_profile", "resume_pdf", "ats_json", "github_profile", "recruiter_csv", "notes_txt"],
    "education": ["linkedin_profile", "resume_pdf", "ats_json", "github_profile", "recruiter_csv", "notes_txt"]
}

def get_source_type_from_metadata_source(meta_source: str) -> str:
    """
    Extracts the source type from a metadata source string like "recruiter_csv:file.csv" -> "recruiter_csv"
    """
    if not meta_source:
        return ""
    if ":" in meta_source:
        return meta_source.split(":")[0]
    return meta_source

def get_meta_source(meta: Any) -> Optional[str]:
    """
    Safely retrieves the source attribute from a metadata dict or object.
    """
    if not meta:
        return None
    if isinstance(meta, dict):
        return meta.get("source")
    return getattr(meta, "source", None)

def get_meta_method(meta: Any) -> Optional[str]:
    """
    Safely retrieves the method attribute from a metadata dict or object.
    """
    if not meta:
        return None
    if isinstance(meta, dict):
        return meta.get("method")
    return getattr(meta, "method", None)

def get_source_type_from_profile_metadata(p: ExtractedProfile, field_name: str) -> str:
    """
    Retrieves the source type of a field in a profile based on its metadata.
    """
    meta = p.metadata.get(field_name) if p.metadata else None
    src = get_meta_source(meta)
    if not src:
        return "notes_txt"
    return get_source_type_from_metadata_source(src)

def get_source_priority(source_type: str, field_name: str) -> int:
    """
    Returns the priority index of a source type for a given field.
    Lower index means higher priority (0 is highest).
    If source type is not listed, returns a very low priority (e.g. 99).
    """
    priority_list = FIELD_PRIORITIES.get(field_name, [])
    if source_type in priority_list:
        return priority_list.index(source_type)
    return 99

def resolve_single_field(
    profiles_with_field: List[Tuple[ExtractedProfile, Any, str]], 
    field_name: str
) -> Tuple[Any, Provenance, float]:
    """
    Resolves conflicts for a single-valued field.
    `profiles_with_field` is a list of tuples: (profile, field_value, source_type).
    Returns (resolved_value, provenance_object, confidence_score).
    """
    if not profiles_with_field:
        raise ValueError(f"No profiles provided for field {field_name}")

    # Sort profiles by priority (lower priority index first)
    # Tiebreaker: pick the one with later order in list (higher index in candidate group),
    # but lower the confidence if there is a value disagreement.
    sorted_candidates = []
    for idx, (profile, val, src_type) in enumerate(profiles_with_field):
        priority = get_source_priority(src_type, field_name)
        sorted_candidates.append((priority, idx, profile, val, src_type))
        
    sorted_candidates.sort(key=lambda x: (x[0], -x[1])) # Ascending priority, descending index
    
    best_priority, best_idx, best_profile, best_val, best_src_type = sorted_candidates[0]
    meta = best_profile.metadata.get(field_name)
    base_trust = SOURCE_TRUST.get(best_src_type, 0.5)
    
    # Calculate agreement boost / disagreement penalty
    agreement_count = 0
    disagreement_count = 0
    for priority, idx, profile, val, src_type in sorted_candidates:
        if val == best_val:
            agreement_count += 1
        else:
            disagreement_count += 1
            
    confidence = base_trust
    if agreement_count > 1:
        # Boost confidence for consensus (up to a max of 0.98)
        confidence = min(0.98, confidence + 0.05 * (agreement_count - 1))
        
    # Penalty if there was a tie in priority with different values
    has_tie_disagreement = False
    tied_values = [best_val]
    for priority, idx, profile, val, src_type in sorted_candidates[1:]:
        if priority == best_priority:
            if val != best_val:
                has_tie_disagreement = True
                tied_values.append(val)
                
    if has_tie_disagreement:
        # Resolve tie based on field semantics
        if field_name == "years_experience":
            # For years of experience, pick the higher value
            numeric_values = [float(v) for v in tied_values if v is not None]
            if numeric_values:
                best_val = max(numeric_values)
        # Apply tiebreaker penalty
        confidence = max(0.0, confidence - 0.20)
        
    provenance = Provenance(
        field=field_name,
        source=get_meta_source(meta) or best_src_type,
        method=get_meta_method(meta) or "inferred"
    )
    
    return best_val, provenance, confidence

def merge_group(group: List[ExtractedProfile], candidate_idx: int) -> CanonicalProfile:
    """
    Merges a matched group of profiles into a single CanonicalProfile.
    """
    if not group:
        raise ValueError("Cannot merge an empty group.")
        
    # Generate deterministic candidate ID
    # Use email or phone or name to make it stable
    hash_input = ""
    for p in group:
        if p.emails:
            hash_input = p.emails[0]
            break
    if not hash_input:
        for p in group:
            if p.phones:
                hash_input = p.phones[0]
                break
    if not hash_input:
        for p in group:
            if p.full_name:
                hash_input = p.full_name
                break
    if not hash_input:
        hash_input = str(candidate_idx)
        
    cand_hash = hashlib.md5(hash_input.encode('utf-8')).hexdigest()[:8]
    candidate_id = f"cand_{cand_hash}"
    
    provenance_list: List[Provenance] = []
    field_confidences: Dict[str, float] = {}
    
    # 1. Resolve full_name
    name_candidates = []
    for p in group:
        if p.full_name:
            src_type = get_source_type_from_profile_metadata(p, "full_name")
            name_candidates.append((p, p.full_name, src_type))
            
    resolved_name = None
    if name_candidates:
        resolved_name, name_prov, name_conf = resolve_single_field(name_candidates, "full_name")
        provenance_list.append(name_prov)
        field_confidences["full_name"] = name_conf
    else:
        field_confidences["full_name"] = 0.0

    # 2. Resolve emails
    all_emails: Dict[str, Tuple[ExtractedProfile, str]] = {}
    for p in group:
        for email in p.emails:
            clean_email = email.lower().strip()
            # If email already exists, favor the higher priority source
            src_type = get_source_type_from_profile_metadata(p, "emails")
            if clean_email not in all_emails:
                all_emails[clean_email] = (p, src_type)
            else:
                existing_src = all_emails[clean_email][1]
                if get_source_priority(src_type, "emails") < get_source_priority(existing_src, "emails"):
                    all_emails[clean_email] = (p, src_type)
                    
    resolved_emails = list(all_emails.keys())
    if resolved_emails:
        # Provenance from highest priority email source
        best_email = resolved_emails[0]
        p_obj, src_t = all_emails[best_email]
        meta = p_obj.metadata.get("emails")
        provenance_list.append(Provenance(
            field="emails",
            source=get_meta_source(meta) or src_t,
            method=get_meta_method(meta) or "parsed"
        ))
        # Compute email confidence based on source trust
        field_confidences["emails"] = SOURCE_TRUST.get(src_t, 0.5)
    else:
        field_confidences["emails"] = 0.0

    # 3. Resolve phones
    all_phones: Dict[str, Tuple[ExtractedProfile, str]] = {}
    for p in group:
        for phone in p.phones:
            clean_phone = phone.strip()
            src_type = get_source_type_from_profile_metadata(p, "phones")
            if clean_phone not in all_phones:
                all_phones[clean_phone] = (p, src_type)
            else:
                existing_src = all_phones[clean_phone][1]
                if get_source_priority(src_type, "phones") < get_source_priority(existing_src, "phones"):
                    all_phones[clean_phone] = (p, src_type)
                    
    resolved_phones = list(all_phones.keys())
    if resolved_phones:
        best_phone = resolved_phones[0]
        p_obj, src_t = all_phones[best_phone]
        meta = p_obj.metadata.get("phones")
        provenance_list.append(Provenance(
            field="phones",
            source=get_meta_source(meta) or src_t,
            method=get_meta_method(meta) or "parsed"
        ))
        field_confidences["phones"] = SOURCE_TRUST.get(src_t, 0.5)
    else:
        field_confidences["phones"] = 0.0

    # 4. Resolve location
    location_candidates = []
    for p in group:
        if p.location:
            src_type = get_source_type_from_profile_metadata(p, "location")
            location_candidates.append((p, p.location, src_type))
            
    resolved_location = None
    if location_candidates:
        resolved_location, loc_prov, loc_conf = resolve_single_field(location_candidates, "location")
        provenance_list.append(loc_prov)
        field_confidences["location"] = loc_conf
    else:
        field_confidences["location"] = 0.0

    # 5. Resolve links
    resolved_links = Links()
    links_candidates = []
    for p in group:
        if p.links:
            src_type = get_source_type_from_profile_metadata(p, "links")
            links_candidates.append((p, p.links, src_type))
            
    if links_candidates:
        # Merge individual link types favoring highest source
        # Sort by priority ascending (0 is highest)
        sorted_links = sorted(links_candidates, key=lambda x: get_source_priority(x[2], "links"))
        best_p, best_links, best_src = sorted_links[0]
        
        # Pull best individual links
        for p_link, l_val, s_type in sorted_links:
            if l_val.linkedin and not resolved_links.linkedin:
                resolved_links.linkedin = l_val.linkedin
            if l_val.github and not resolved_links.github:
                resolved_links.github = l_val.github
            if l_val.portfolio and not resolved_links.portfolio:
                resolved_links.portfolio = l_val.portfolio
            for other_l in l_val.other:
                if other_l not in resolved_links.other:
                    resolved_links.other.append(other_l)
                    
        meta = best_p.metadata.get("links")
        provenance_list.append(Provenance(
            field="links",
            source=get_meta_source(meta) or best_src,
            method=get_meta_method(meta) or "parsed"
        ))
        field_confidences["links"] = SOURCE_TRUST.get(best_src, 0.5)
    else:
        field_confidences["links"] = 0.0

    # 6. Resolve headline
    headline_candidates = []
    for p in group:
        if p.headline:
            src_type = get_source_type_from_profile_metadata(p, "headline")
            headline_candidates.append((p, p.headline, src_type))
            
    resolved_headline = None
    if headline_candidates:
        resolved_headline, head_prov, head_conf = resolve_single_field(headline_candidates, "headline")
        provenance_list.append(head_prov)
        field_confidences["headline"] = head_conf
    else:
        field_confidences["headline"] = 0.0

    # 7. Resolve years_experience
    years_candidates = []
    for p in group:
        if p.years_experience is not None:
            src_type = get_source_type_from_profile_metadata(p, "years_experience")
            years_candidates.append((p, p.years_experience, src_type))
            
    resolved_years = None
    if years_candidates:
        resolved_years, years_prov, years_conf = resolve_single_field(years_candidates, "years_experience")
        provenance_list.append(years_prov)
        field_confidences["years_experience"] = years_conf
    else:
        field_confidences["years_experience"] = 0.0

    # 8. Resolve skills
    skill_sources: Dict[str, List[str]] = {}
    for p in group:
        for skill in p.skills:
            if skill not in skill_sources:
                skill_sources[skill] = []
            src_type = get_source_type_from_profile_metadata(p, "skills")
            skill_sources[skill].append(src_type)
            
    resolved_skills: List[Skill] = []
    for skill_name, src_types in skill_sources.items():
        # Find highest source priority for base trust
        best_src = min(src_types, key=lambda s: get_source_priority(s, "skills"))
        base_trust = SOURCE_TRUST.get(best_src, 0.5)
        # Agreement boost: +0.05 per additional source
        skill_conf = min(0.98, base_trust + 0.05 * (len(src_types) - 1))
        resolved_skills.append(Skill(
            name=skill_name,
            confidence=skill_conf,
            sources=list(set(src_types))
        ))
        
    if resolved_skills:
        # Add skills field provenance based on highest overall skill source
        best_overall_skill_src = min(skill_sources.values(), key=lambda lst: min(get_source_priority(s, "skills") for s in lst))[0]
        provenance_list.append(Provenance(
            field="skills",
            source=best_overall_skill_src,
            method="parsed"
        ))
        # Confidence score is average of skills
        field_confidences["skills"] = sum(s.confidence for s in resolved_skills) / len(resolved_skills)
    else:
        field_confidences["skills"] = 0.0

    # 9. Resolve experience
    # Group experiences by normalized company name
    experience_by_company: Dict[str, List[Tuple[Experience, str]]] = {}
    for p in group:
        for exp in p.experience:
            if not exp.company:
                continue
            norm_comp = clean_company_name(exp.company)
            if norm_comp not in experience_by_company:
                experience_by_company[norm_comp] = []
            src_type = get_source_type_from_profile_metadata(p, "experience")
            experience_by_company[norm_comp].append((exp, src_type))
            
    resolved_experience: List[Experience] = []
    for norm_comp, items in experience_by_company.items():
        # Sort items by source priority
        items_sorted = sorted(items, key=lambda x: get_source_priority(x[1], "experience"))
        best_exp, best_src = items_sorted[0]
        
        # Merge start, end, summary from other items if best_exp has them missing
        start = best_exp.start
        end = best_exp.end
        summary = best_exp.summary
        
        for item_exp, item_src in items_sorted[1:]:
            if not start and item_exp.start:
                start = item_exp.start
            if not end and item_exp.end:
                end = item_exp.end
            if not summary and item_exp.summary:
                summary = item_exp.summary
                
        resolved_experience.append(Experience(
            company=best_exp.company,
            title=best_exp.title,
            start=start,
            end=end,
            summary=summary
        ))
        
    if resolved_experience:
        # Find highest priority source that provided experience
        prov_sources = []
        for p in group:
            if p.experience:
                meta = p.metadata.get("experience")
                src = get_meta_source(meta)
                if src:
                    prov_sources.append(get_source_type_from_metadata_source(src))
        best_overall_exp_src = sorted(prov_sources, key=lambda s: get_source_priority(s, "experience"))[0] if prov_sources else "notes_txt"
        provenance_list.append(Provenance(
            field="experience",
            source=best_overall_exp_src,
            method="parsed"
        ))
        field_confidences["experience"] = SOURCE_TRUST.get(best_overall_exp_src, 0.5)
    else:
        field_confidences["experience"] = 0.0

    # 10. Resolve education
    # Group education by institution
    education_by_inst: Dict[str, List[Tuple[Education, str]]] = {}
    for p in group:
        for edu in p.education:
            if not edu.institution:
                continue
            norm_inst = edu.institution.lower().strip()
            if norm_inst not in education_by_inst:
                education_by_inst[norm_inst] = []
            src_type = get_source_type_from_profile_metadata(p, "education")
            education_by_inst[norm_inst].append((edu, src_type))
            
    resolved_education: List[Education] = []
    for norm_inst, items in education_by_inst.items():
        items_sorted = sorted(items, key=lambda x: get_source_priority(x[1], "education"))
        best_edu, best_src = items_sorted[0]
        
        degree = best_edu.degree
        field = best_edu.field
        end_year = best_edu.end_year
        
        for item_edu, item_src in items_sorted[1:]:
            if not degree and item_edu.degree:
                degree = item_edu.degree
            if not field and item_edu.field:
                field = item_edu.field
            if not end_year and item_edu.end_year:
                end_year = item_edu.end_year
                
        resolved_education.append(Education(
            institution=best_edu.institution,
            degree=degree,
            field=field,
            end_year=end_year
        ))
        
    if resolved_education:
        prov_sources = []
        for p in group:
            if p.education:
                meta = p.metadata.get("education")
                src = get_meta_source(meta)
                if src:
                    prov_sources.append(get_source_type_from_metadata_source(src))
        best_overall_edu_src = sorted(prov_sources, key=lambda s: get_source_priority(s, "education"))[0] if prov_sources else "notes_txt"
        provenance_list.append(Provenance(
            field="education",
            source=best_overall_edu_src,
            method="parsed"
        ))
        field_confidences["education"] = SOURCE_TRUST.get(best_overall_edu_src, 0.5)
    else:
        field_confidences["education"] = 0.0

    # Calculate overall confidence
    # We take the average confidence of all fields that have content,
    # or a default of 0.0 if empty.
    active_confidences = [c for f, c in field_confidences.items() if c > 0.0]
    overall_confidence = sum(active_confidences) / len(active_confidences) if active_confidences else 0.0
    
    # Cap overall confidence at 1.0
    overall_confidence = min(1.0, round(overall_confidence, 2))

    return CanonicalProfile(
        candidate_id=candidate_id,
        full_name=resolved_name,
        emails=resolved_emails,
        phones=resolved_phones,
        location=resolved_location,
        links=resolved_links if (resolved_links.linkedin or resolved_links.github or resolved_links.portfolio or resolved_links.other) else None,
        headline=resolved_headline,
        years_experience=resolved_years,
        skills=resolved_skills,
        experience=resolved_experience,
        education=resolved_education,
        provenance=provenance_list,
        overall_confidence=overall_confidence
    )
