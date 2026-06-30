import sys
import os
import pytest

# Add candidate_transformer directory to system path to import modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from schema.canonical import ExtractedProfile, CanonicalProfile, Experience, Location, Links, Skill
from normalize.phone import normalize_phone
from normalize.date import normalize_date
from normalize.location import normalize_location, normalize_country
from normalize.skills import normalize_skill
from merge.matcher import group_candidates, clean_company_name, clean_name
from merge.resolver import merge_group, resolve_single_field
from schema.projector import Projector, get_value_by_path

# --- NORMALIZER TESTS ---

def test_phone_normalization():
    assert normalize_phone("+1 (555) 019-2834") == "+15550192834"
    assert normalize_phone("5550192834") == "+15550192834" # defaults to US
    assert normalize_phone("call him") is None
    assert normalize_phone("") is None

def test_date_normalization():
    assert normalize_date("2018-05") == "2018-05"
    assert normalize_date("05/2018") == "2018-05"
    assert normalize_date("May 2018") == "2018-05"
    assert normalize_date("2018") == "2018-01"
    assert normalize_date("Present") == "Present"
    assert normalize_date("ongoing") == "Present"
    assert normalize_date("invalid-date") is None

def test_country_normalization():
    assert normalize_country("United States") == "US"
    assert normalize_country("USA") == "US"
    assert normalize_country("United Kingdom") == "GB"
    assert normalize_country("uk") == "GB"
    assert normalize_country("India") == "IN"
    assert normalize_country("invalid_country") is None

def test_location_normalization():
    loc_str = "San Francisco, CA, USA"
    norm_loc = normalize_location(loc_str)
    assert norm_loc.city == "San Francisco"
    assert norm_loc.region == "CA"
    assert norm_loc.country == "US"

def test_skill_normalization():
    assert normalize_skill("JS") == "JavaScript"
    assert normalize_skill("python3") == "Python"
    assert normalize_skill("software engineering") == "Software Engineering"
    assert normalize_skill("") is None

# --- MATCHER TESTS (DEDUPLICATION) ---

def test_candidate_grouping():
    # Profile 1: John Doe, john@example.com
    p1 = ExtractedProfile(
        full_name="John Doe",
        emails=["john@example.com"],
        phones=["+15551234567"],
        experience=[Experience(company="Acme Corp")]
    )
    # Profile 2: John Doe, no email, same phone
    p2 = ExtractedProfile(
        full_name="John Doe",
        emails=[],
        phones=["+15551234567"]
    )
    # Profile 3: Johnny Doe, same email, different phone
    p3 = ExtractedProfile(
        full_name="Johnny Doe",
        emails=["john@example.com"],
        phones=["+15559999999"]
    )
    # Profile 4: John Doe, no email/phone, same name & company (Acme Corp)
    p4 = ExtractedProfile(
        full_name="John Doe",
        experience=[Experience(company="Acme Corp")]
    )
    p5 = ExtractedProfile(
        full_name="John Doe",
        experience=[Experience(company="Acme Corporation")]
    )
    # Profile 6: Different person
    p6 = ExtractedProfile(
        full_name="Jane Smith",
        emails=["jane@example.com"]
    )
    
    profiles = [p1, p2, p3, p4, p5, p6]
    groups = group_candidates(profiles)
    
    # John Doe groups should merge (p1, p2, p3, p4, p5) and Jane Smith (p6) is separate
    assert len(groups) == 2
    
    # Find group containing John Doe
    john_group = next(g for g in groups if any(x.full_name == "John Doe" for x in g))
    assert len(john_group) == 5
    assert p6 in next(g for g in groups if g != john_group)

# --- CONFLICT RESOLUTION & CONVERGENCE ---

def test_merge_conflict_resolution():
    # ATS JSON (high trust) vs Notes (low trust)
    p_ats = ExtractedProfile(
        full_name="Jonathan Smith",
        emails=["jsmith@acme.com"],
        phones=["+15550192834"],
        experience=[Experience(company="Acme Corp", title="Lead Engineer")]
    )
    p_ats.metadata = {
        "full_name": {"source": "ats_json:file", "method": "direct", "confidence": 0.95},
        "emails": {"source": "ats_json:file", "method": "direct", "confidence": 0.95},
        "phones": {"source": "ats_json:file", "method": "direct", "confidence": 0.95},
        "experience": {"source": "ats_json:file", "method": "direct", "confidence": 0.95}
    }
    
    p_notes = ExtractedProfile(
        full_name="Jon Smith",
        emails=["jsmith@acme.com"],
        skills=["Python", "Go"]
    )
    p_notes.metadata = {
        "full_name": {"source": "notes_txt:file", "method": "parsed", "confidence": 0.5},
        "emails": {"source": "notes_txt:file", "method": "parsed", "confidence": 0.5},
        "skills": {"source": "notes_txt:file", "method": "parsed", "confidence": 0.5}
    }
    
    merged = merge_group([p_ats, p_notes], 0)
    
    # Should resolve name to "Jonathan Smith" from high-trust ATS source
    assert merged.full_name == "Jonathan Smith"
    # Should merge skills from notes
    assert len(merged.skills) == 2
    # Check overall confidence is computed
    assert merged.overall_confidence > 0.0

# --- PROJECTOR TESTS ---

def test_projection_and_validation():
    profile = CanonicalProfile(
        candidate_id="cand_123",
        full_name="Jonathan Smith",
        emails=["jsmith@acme.com", "jon@smith.org"],
        phones=["+15550192834"],
        skills=[
            Skill(name="Python", confidence=0.9, sources=["ats_json"]),
            Skill(name="JavaScript", confidence=0.8, sources=["notes_txt"])
        ],
        overall_confidence=0.92
    )
    
    config = {
        "fields": [
            {"path": "full_name", "type": "string", "required": True},
            {"path": "primary_email", "from": "emails[0]", "type": "string", "required": True},
            {"path": "phone", "from": "phones[0]", "type": "string"},
            {"path": "skills", "from": "skills[].name", "type": "string[]"}
        ],
        "include_confidence": True,
        "on_missing": "null"
    }
    
    projected = Projector.project(profile, config)
    
    assert projected["full_name"] == "Jonathan Smith"
    assert projected["primary_email"] == "jsmith@acme.com"
    assert projected["phone"] == "+15550192834"
    assert projected["skills"] == ["Python", "JavaScript"]
    assert projected["overall_confidence"] == 0.92

def test_projector_required_field_missing():
    profile = CanonicalProfile(
        candidate_id="cand_123",
        full_name=None,
        overall_confidence=0.5
    )
    config = {
        "fields": [
            {"path": "full_name", "type": "string", "required": True}
        ]
    }
    with pytest.raises(ValueError, match="Required field 'full_name' .* is missing or empty"):
        Projector.project(profile, config)
