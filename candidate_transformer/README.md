# Multi-Source Candidate Data Transformer

A robust, deterministic, and configurable data transformation pipeline in Python to clean, deduplicate, merge, score, and project candidate profile records from multiple structured and unstructured sources.

This project was built as an assignment submission for the Eightfold Engineering Intern role.

---

## Folder Structure

```text
candidate_transformer/
├── cli.py                    # Command-line interface entry point
├── pipeline.py               # Main pipeline execution orchestrator (6 steps)
├── README.md                 # Project documentation and guide
├── requirements.txt          # Python dependencies
├── config/
│   └── default_config.json   # Default schema projection parameters
├── ingestion/
│   ├── csv_source.py         # Recruiter CSV ingester
│   ├── ats_json_source.py     # ATS JSON ingester
│   ├── github_source.py      # GitHub JSON profile ingester
│   ├── resume_source.py      # Resume text/PDF parser
│   └── notes_source.py       # Plain text notes ingester
├── extraction/
│   └── extractors.py         # Per-source adapters mapping raw fields to partial canonical schemas
├── normalize/
│   ├── phone.py              # Phone E.164 normalizer
│   ├── date.py               # Date YYYY-MM normalizer
│   ├── location.py           # Country/Location ISO-3166-1 alpha-2 normalizer
│   └── skills.py             # Skill canonicalization via alias mapping
├── merge/
│   ├── matcher.py            # Candidate group matcher (Email -> Phone -> Name+Company)
│   └── resolver.py           # Field conflict resolver, priority policies, confidence scoring
├── schema/
│   ├── canonical.py          # Pydantic schemas for Extracted, Raw, and Canonical profiles
│   └── projector.py          # Configurable runtime remapper & validator
├── tests/
│   └── test_pipeline.py      # Automated Pytest suite
└── sample_inputs/
    ├── recruiter_csv.csv     # Sample CSV candidates
    ├── ats_json.json         # Sample ATS candidate details
    ├── github_profile.json   # Sample GitHub candidate details
    ├── notes_txt.txt         # Sample plain-text recruiter notes
    └── resume.txt            # Sample plain-text resume
```

---

## Pipeline Execution Stages

The transformer runs through 6 sequential phases:
1. **Ingest**: Reads files based on file contents/extension into a `RawRecord` wrapper. Catches parsing exceptions, logs errors, and degrades gracefully by returning empty/null inputs rather than crashing.
2. **Extract**: Source-specific adapters parse fields into a partial canonical structure. Each field is attached to a metadata block tracking its `{source, method, confidence}`.
3. **Normalize**: Standardizes fields across all profiles:
   - **Phones**: Formatted to E.164 using the `phonenumbers` library.
   - **Dates**: Formatted to `YYYY-MM` (preserving `"Present"` for ongoing items).
   - **Location**: Resolves country names/codes to ISO-3166-1 alpha-2 using `pycountry` and splits text addresses to retrieve City/Region.
   - **Skills**: maps abbreviations (e.g. "JS" -> "JavaScript", "ml" -> "Machine Learning") via an alias mapping.
4. **Merge / Dedupe**:
   - Groups profiles using a fallback matching chain: **Email Match** $\rightarrow$ **Phone Match** $\rightarrow$ **Name + Company Match**.
   - Conflicts are resolved using a **per-field source-priority policy** (favoring structured sources for contact details and resumes/LinkedIn for professional details).
5. **Confidence & Provenance**:
   - Generates provenance mappings for each field.
   - Computes overall confidence by averaging field trust scores, adjusted upwards for cross-source agreement, and decremented for tie-breaker guess penalties.
6. **Project & Validate**:
   - Applies the runtime config (e.g., mapping `emails[0]` to `primary_email`, filtering fields, re-normalizing).
   - Enforces required field constraints and handles missing values according to the policy (`null`, `omit`, or `error`).

---

## Edge Case Handling

1. **Conflicting Identity Names (no shared email/phone)**: 
   "Jon Smith" vs "Jonathan Smith" at Acme Corp are kept separate. Basic company name cleaning is applied (stripping "Corp"/"Inc"), but deep fuzzy name matching is deliberately avoided to prevent incorrect merges (which are worse than separate profiles).
2. **Accidental Merges Guardrail**: 
   "Name + Company" matches require exact matches on cleaned strings. If name or company fields are missing or empty, name-company matching is bypassed.
3. **Source Tie-breaker**: 
   When two sources of equal priority disagree, a deterministic tiebreaker is used (selecting higher years of experience, or last-entered values) and a 20% confidence penalty is applied.
4. **Garbage/Malformed Inputs**: 
   Parsed within `try-except` blocks; unparseable strings are logged and replaced with `null` without crashing.
5. **Low-Trust Single Sources**: 
   Fields only found in a low-trust source (e.g., phone in recruiter notes) are kept, but assigned a lower base confidence (e.g., `0.40`).

---

## Getting Started

### Prerequisites

Install Python 3.8+ and install the requirements:

```bash
pip install -r requirements.txt
```

### Running the CLI

Run the pipeline end-to-end using the default config:

```bash
python cli.py --inputs sample_inputs/recruiter_csv.csv sample_inputs/ats_json.json sample_inputs/github_profile.json sample_inputs/notes_txt.txt sample_inputs/resume.txt
```

You can specify a custom output destination or custom configuration:

```bash
python cli.py --inputs sample_inputs/recruiter_csv.csv --config config/default_config.json --output output.json
```

### Running the Tests

Verify normalizers, grouping rules, resolution policies, and project mappings using Pytest:

```bash
pytest tests/
```
