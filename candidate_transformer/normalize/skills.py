import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Canonical mapping lookup table (lowercase key -> Canonical Name)
SKILL_ALIASES = {
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ecmascript": "JavaScript",
    "es6": "JavaScript",
    "py": "Python",
    "python": "Python",
    "python3": "Python",
    "python 3": "Python",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "c++": "C++",
    "cpp": "C++",
    "golang": "Go",
    "go": "Go",
    "go lang": "Go",
    "java": "Java",
    "html": "HTML",
    "html5": "HTML",
    "css": "CSS",
    "css3": "CSS",
    "sql": "SQL",
    "mysql": "SQL",
    "postgres": "SQL",
    "postgresql": "SQL",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "Google Cloud",
    "google cloud": "Google Cloud",
    "google cloud platform": "Google Cloud",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "docker": "Docker",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "ai": "Artificial Intelligence",
    "artificial intelligence": "Artificial Intelligence",
    "nlp": "Natural Language Processing",
    "natural language processing": "Natural Language Processing",
    "git": "Git",
    "github": "Git",
}

def normalize_skill(skill_str: str) -> Optional[str]:
    """
    Normalizes a skill name using an alias table.
    If no alias is found, returns the title-cased and stripped input string.
    Returns None if input is empty.
    """
    if not skill_str:
        return None
        
    clean_str = skill_str.strip()
    if not clean_str:
        return None
        
    lookup_key = clean_str.lower()
    
    if lookup_key in SKILL_ALIASES:
        return SKILL_ALIASES[lookup_key]
        
    # Fallback to Title Case of the stripped string
    # E.g. "software engineering" -> "Software Engineering"
    return clean_str.title()
