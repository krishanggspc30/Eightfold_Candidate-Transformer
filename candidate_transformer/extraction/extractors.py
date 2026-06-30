import re
import logging
from typing import Optional, List, Dict, Any
from schema.canonical import (
    RawRecord,
    ExtractedProfile,
    ExtractedFieldMetadata,
    Experience,
    Education,
    Location,
    Links
)

logger = logging.getLogger(__name__)

# --- REGEX UTILITIES ---
EMAIL_regex = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
# Simplistic regex for phone numbers (e.g. +1-234-567-8900, (123) 456-7890, etc.)
PHONE_regex = re.compile(r'\+?\d{1,3}[-.\s]?\(?\d{2,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{4}\b')
LINK_regex = re.compile(r'https?://[^\s,]+')

# A checklist of skills to search for in unstructured text
KNOWN_SKILLS = [
    "JavaScript", "JS", "Python", "TypeScript", "TS", "React", "ReactJS", "Node.js", "NodeJS", "Node",
    "C++", "C#", "Golang", "Go", "Java", "HTML", "CSS", "SQL", "MySQL", "Postgres", "PostgreSQL",
    "AWS", "GCP", "Kubernetes", "K8s", "Docker", "Machine Learning", "ML", "AI", "Natural Language Processing", "NLP"
]

def extract_from_recruiter_csv(rows: List[Dict[str, Any]], source_id: str) -> List[ExtractedProfile]:
    """
    Extracts profiles from parsed CSV rows.
    Assumes each CSV row represents an extraction target (one candidate per row).
    Returns a list of ExtractedProfile objects.
    """
    profiles = []
    if not rows:
        return profiles
    
    # If rows is a single dict somehow, wrap in list
    row_list = rows if isinstance(rows, list) else [rows]
    
    for idx, row in enumerate(row_list):
        name = row.get("name") or row.get("full_name")
        email = row.get("email")
        phone = row.get("phone")
        company = row.get("current_company") or row.get("company")
        title = row.get("title") or row.get("job_title")
        
        profile = ExtractedProfile()
        # Append row index to distinguish candidates in same CSV source
        meta_src = f"recruiter_csv:{source_id}#row_{idx}"
        
        if name:
            profile.full_name = name.strip()
            profile.metadata["full_name"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.9)
        if email:
            profile.emails = [email.strip()]
            profile.metadata["emails"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.9)
        if phone:
            profile.phones = [phone.strip()]
            profile.metadata["phones"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.9)
        if company or title:
            profile.experience = [Experience(company=company.strip() if company else None, title=title.strip() if title else None)]
            profile.metadata["experience"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.8)
            
        profiles.append(profile)
        
    return profiles

def extract_from_ats_json(data: Dict[str, Any], source_id: str) -> Optional[ExtractedProfile]:
    """
    Extracts profile from ATS JSON blob.
    Accepts schemas containing candidate details, job history, and skills.
    """
    profile = ExtractedProfile()
    meta_src = f"ats_json:{source_id}"
    
    # Extract candidate name & contact
    cand_info = data.get("candidate_info", {})
    first_name = cand_info.get("first_name") or ""
    last_name = cand_info.get("last_name") or ""
    full_name = cand_info.get("full_name") or f"{first_name} {last_name}".strip()
    
    if full_name:
        profile.full_name = full_name
        profile.metadata["full_name"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.95)
        
    contact = cand_info.get("contact", {})
    email = contact.get("email_address") or contact.get("email")
    phone = contact.get("phone_no") or contact.get("phone")
    
    if email:
        profile.emails = [email.strip()]
        profile.metadata["emails"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.95)
    if phone:
        profile.phones = [phone.strip()]
        profile.metadata["phones"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.95)
        
    # Extract location if available
    loc_data = cand_info.get("location")
    if loc_data:
        # Check if dict or string
        if isinstance(loc_data, dict):
            profile.location = Location(
                city=loc_data.get("city"),
                region=loc_data.get("region"),
                country=loc_data.get("country")
            )
        else:
            # string
            profile.location = Location(city=str(loc_data))
        profile.metadata["location"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.9)

    # Extract headline
    headline = cand_info.get("headline") or cand_info.get("summary")
    if headline:
        profile.headline = headline
        profile.metadata["headline"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.9)
        
    # Extract skills
    skills = data.get("core_skills") or data.get("skills")
    if skills:
        profile.skills = [s.strip() for s in skills if s.strip()]
        profile.metadata["skills"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.95)
        
    # Extract experience list
    history = data.get("history") or data.get("experience") or []
    experience_list = []
    for item in history:
        exp = Experience(
            company=item.get("company_name") or item.get("company"),
            title=item.get("job_title") or item.get("title"),
            start=item.get("start_date") or item.get("start"),
            end=item.get("end_date") or item.get("end"),
            summary=item.get("description") or item.get("summary")
        )
        experience_list.append(exp)
        
    if experience_list:
        profile.experience = experience_list
        profile.metadata["experience"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.95)
        
    # Extract education list
    edu_history = data.get("education") or []
    education_list = []
    for item in edu_history:
        edu = Education(
            institution=item.get("institution_name") or item.get("institution") or item.get("school"),
            degree=item.get("degree_name") or item.get("degree"),
            field=item.get("field_of_study") or item.get("field") or item.get("major"),
            end_year=item.get("end_year") or item.get("graduation_year")
        )
        education_list.append(edu)
        
    if education_list:
        profile.education = education_list
        profile.metadata["education"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.95)
        
    # Extract years of experience if present
    years_exp = data.get("years_experience")
    if years_exp is not None:
        profile.years_experience = float(years_exp)
        profile.metadata["years_experience"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.95)
        
    return profile

def extract_from_github_profile(data: Dict[str, Any], source_id: str) -> Optional[ExtractedProfile]:
    """
    Extracts profile fields from public GitHub JSON profile.
    Infer languages as skills.
    """
    profile = ExtractedProfile()
    meta_src = f"github_profile:{source_id}"
    
    name = data.get("name") or data.get("login")
    if name:
        profile.full_name = name
        profile.metadata["full_name"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.8)
        
    email = data.get("email")
    if email:
        profile.emails = [email]
        profile.metadata["emails"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.9)
        
    bio = data.get("bio")
    if bio:
        profile.headline = bio
        profile.metadata["headline"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.8)
        
    # Extract links
    html_url = data.get("html_url")
    blog = data.get("blog")
    links = Links(github=html_url)
    if blog:
        links.other.append(blog)
    profile.links = links
    profile.metadata["links"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.95)
    
    # Location
    loc = data.get("location")
    if loc:
        profile.location = Location(city=loc)
        profile.metadata["location"] = ExtractedFieldMetadata(source=meta_src, method="direct", confidence=0.8)
        
    # Infer skills from primary languages
    languages = data.get("languages") or []
    if isinstance(languages, dict):
        skills_inferred = list(languages.keys())
    elif isinstance(languages, list):
        skills_inferred = languages
    else:
        skills_inferred = []
        
    if skills_inferred:
        profile.skills = [s for s in skills_inferred]
        profile.metadata["skills"] = ExtractedFieldMetadata(source=meta_src, method="inferred", confidence=0.75)
        
    # Experience (Current company info if present)
    company = data.get("company")
    if company:
        profile.experience = [Experience(company=company, title="Developer")]
        profile.metadata["experience"] = ExtractedFieldMetadata(source=meta_src, method="inferred", confidence=0.7)
        
    return profile

def extract_from_resume_pdf(text: str, source_id: str) -> Optional[ExtractedProfile]:
    """
    Regex-based heuristic parsing on resume text.
    Extracts name, email, phone, links, skills, and experience details.
    """
    profile = ExtractedProfile()
    meta_src = f"resume_pdf:{source_id}"
    
    # 1. Extract Email
    emails = EMAIL_regex.findall(text)
    if emails:
        profile.emails = list(set([e.strip() for e in emails]))
        profile.metadata["emails"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.9)
        
    # 2. Extract Phone
    phones = PHONE_regex.findall(text)
    if phones:
        profile.phones = list(set([p.strip() for p in phones]))
        profile.metadata["phones"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.8)
        
    # 3. Extract Name (Heuristic: first non-empty lines, looking for something that is not email/url/skills)
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    name_found = None
    for line in lines[:5]:  # Look in the first 5 lines
        if "@" in line or "http" in line or len(line) > 50 or any(kw in line.lower() for kw in ["resume", "cv", "page", "phone", "email"]):
            continue
        # Check if line looks like a name (mostly alphabets)
        if re.match(r"^[A-Za-z\s\.\-\']+$", line):
            name_found = line
            break
    if name_found:
        profile.full_name = name_found
        profile.metadata["full_name"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.75)
        
    # 4. Extract Links
    links_found = LINK_regex.findall(text)
    if links_found:
        links_obj = Links()
        for link in links_found:
            link_lower = link.lower()
            if "linkedin.com" in link_lower:
                links_obj.linkedin = link
            elif "github.com" in link_lower:
                links_obj.github = link
            elif "portfolio" in link_lower or "personal" in link_lower or "me" in link_lower:
                links_obj.portfolio = link
            else:
                links_obj.other.append(link)
        profile.links = links_obj
        profile.metadata["links"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.85)

    # 5. Extract Skills (Keyword matching from KNOWN_SKILLS)
    skills_found = []
    text_lower = text.lower()
    for skill in KNOWN_SKILLS:
        # Match word boundaries for skills (e.g. "go" should be \bgo\b)
        pattern = r'\b' + re.escape(skill.lower()) + r'\b'
        if re.search(pattern, text_lower):
            skills_found.append(skill)
            
    if skills_found:
        profile.skills = list(set(skills_found))
        profile.metadata["skills"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.8)

    # 6. Extract Headline/Bio (Look for "Summary" or "Objective" section)
    summary_match = re.search(r'(?:summary|objective|professional summary)\b:?\s*(.*?)(?=\b(?:experience|education|skills|projects|employment)\b|$)', text, re.IGNORECASE | re.DOTALL)
    if summary_match:
        headline = summary_match.group(1).strip()
        # Keep it to a reasonable length
        headline = re.sub(r'\s+', ' ', headline)
        if 10 < len(headline) < 250:
            profile.headline = headline
            profile.metadata["headline"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.75)

    # 7. Extract Experience (Regex matching "worked at [Company] as [Title] from [Start] to [End]")
    # Heuristic: search for company + title patterns
    exp_pattern = re.compile(
        r'(?:work experience|experience|employment history)\b.*?\n(.*)',
        re.IGNORECASE | re.DOTALL
    )
    exp_match = exp_pattern.search(text)
    if exp_match:
        # Check first few lines of experience section
        exp_text = exp_match.group(1)[:1000]
        # Look for "Company Name" and "Title" along with years
        # Let's extract structured segments if possible
        # e.g., "Google - Software Engineer (2018-2020)"
        job_matches = re.findall(
            r'([A-Za-z0-9\s]+?)\s*[-|–]\s*([A-Za-z0-9\s\(\)]+?)\s*\((\d{4}[-\d{2}]*)\s*[-|–]\s*([A-Za-z0-9]+)\)',
            exp_text
        )
        exp_list = []
        for match in job_matches:
            comp, title, start, end = match
            exp_list.append(Experience(
                company=comp.strip(),
                title=title.strip(),
                start=start.strip(),
                end=end.strip()
            ))
        if exp_list:
            profile.experience = exp_list
            profile.metadata["experience"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.75)

    return profile

def extract_from_notes_txt(text: str, source_id: str) -> Optional[ExtractedProfile]:
    """
    Regex-based extraction from recruiter plain-text notes.
    Regex searches for "Candidate: Name", "Email: Email", "Phone: Phone", and list of skills mentioned.
    """
    profile = ExtractedProfile()
    meta_src = f"notes_txt:{source_id}"
    
    # 1. Extract Name (e.g. "Candidate: John Doe" or "Name: John Doe")
    name_match = re.search(r'(?:candidate|name):\s*([A-Za-z\s\.\-\']+)', text, re.IGNORECASE)
    if name_match:
        profile.full_name = name_match.group(1).strip()
        profile.metadata["full_name"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.8)
        
    # 2. Extract Email
    emails = EMAIL_regex.findall(text)
    if emails:
        profile.emails = list(set([e.strip() for e in emails]))
        profile.metadata["emails"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.85)
        
    # 3. Extract Phone
    phones = PHONE_regex.findall(text)
    if phones:
        profile.phones = list(set([p.strip() for p in phones]))
        profile.metadata["phones"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.8)
        
    # 4. Extract Skills
    skills_found = []
    text_lower = text.lower()
    for skill in KNOWN_SKILLS:
        pattern = r'\b' + re.escape(skill.lower()) + r'\b'
        if re.search(pattern, text_lower):
            skills_found.append(skill)
    if skills_found:
        profile.skills = list(set(skills_found))
        profile.metadata["skills"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.75)
        
    # 5. Extract Experience (e.g. "worked at Google as a Software Engineer")
    exp_match = re.search(r'(?:worked at|at)\s+([A-Za-z0-9\s]+?)\s+as\s+(?:a|an)?\s*([A-Za-z0-9\s]+?)(?:\.|\bfrom|$)', text, re.IGNORECASE)
    if exp_match:
        profile.experience = [Experience(
            company=exp_match.group(1).strip(),
            title=exp_match.group(2).strip()
        )]
        profile.metadata["experience"] = ExtractedFieldMetadata(source=meta_src, method="parsed", confidence=0.7)
        
    return profile

def extract_profile(raw_record: RawRecord) -> List[ExtractedProfile]:
    """
    Main extraction router. Receives a RawRecord and forwards it to the
    source-appropriate extraction adapter. Returns a list of extracted profiles.
    """
    if not raw_record:
        return []
        
    try:
        if raw_record.source_type == "recruiter_csv":
            return extract_from_recruiter_csv(raw_record.raw_data, raw_record.source_id)
        
        # Single profile sources
        single_profile = None
        if raw_record.source_type == "ats_json":
            single_profile = extract_from_ats_json(raw_record.raw_data, raw_record.source_id)
        elif raw_record.source_type == "github_profile":
            single_profile = extract_from_github_profile(raw_record.raw_data, raw_record.source_id)
        elif raw_record.source_type == "resume_pdf":
            single_profile = extract_from_resume_pdf(raw_record.raw_data, raw_record.source_id)
        elif raw_record.source_type == "notes_txt":
            single_profile = extract_from_notes_txt(raw_record.raw_data, raw_record.source_id)
        else:
            logger.error(f"Unknown source_type '{raw_record.source_type}' for extraction.")
            return []
            
        return [single_profile] if single_profile else []
    except Exception as e:
        logger.error(f"Failed extracting profile from source {raw_record.source_id}: {e}", exc_info=True)
        return []
