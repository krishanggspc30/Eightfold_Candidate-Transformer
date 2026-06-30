from typing import List, Optional, Any, Dict
from pydantic import BaseModel, Field

class RawRecord(BaseModel):
    source_type: str  # e.g., "recruiter_csv", "ats_json", "resume_pdf", "notes_txt", "github_profile"
    source_id: str    # e.g., file path, url, or primary key
    raw_data: Any     # Can be dict, str, etc.

class Location(BaseModel):
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None  # Expected ISO-3166 alpha-2

class Links(BaseModel):
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None
    other: List[str] = Field(default_factory=list)

class Skill(BaseModel):
    name: str
    confidence: float
    sources: List[str] = Field(default_factory=list)

class Experience(BaseModel):
    company: Optional[str] = None
    title: Optional[str] = None
    start: Optional[str] = None  # Expected YYYY-MM
    end: Optional[str] = None    # Expected YYYY-MM
    summary: Optional[str] = None

class Education(BaseModel):
    institution: Optional[str] = None
    degree: Optional[str] = None
    field: Optional[str] = None
    end_year: Optional[int] = None

class Provenance(BaseModel):
    field: str
    source: str
    method: str  # "direct" | "parsed" | "inferred"

class CanonicalProfile(BaseModel):
    candidate_id: str
    full_name: Optional[str] = None
    emails: List[str] = Field(default_factory=list)
    phones: List[str] = Field(default_factory=list)
    location: Optional[Location] = None
    links: Optional[Links] = None
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: List[Skill] = Field(default_factory=list)
    experience: List[Experience] = Field(default_factory=list)
    education: List[Education] = Field(default_factory=list)
    provenance: List[Provenance] = Field(default_factory=list)
    overall_confidence: float = 0.0

class ExtractedFieldMetadata(BaseModel):
    source: str
    method: str  # "direct" | "parsed" | "inferred"
    confidence: float

class ExtractedProfile(BaseModel):
    # A partial profile containing only the fields extracted by this source
    # We use Optional on all fields for extraction output
    full_name: Optional[str] = None
    emails: List[str] = Field(default_factory=list)
    phones: List[str] = Field(default_factory=list)
    location: Optional[Location] = None
    links: Optional[Links] = None
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: List[str] = Field(default_factory=list)  # Extraction yields raw skill names
    experience: List[Experience] = Field(default_factory=list)
    education: List[Education] = Field(default_factory=list)
    
    # Map from canonical field name to its extraction metadata
    metadata: Dict[str, ExtractedFieldMetadata] = Field(default_factory=dict)
