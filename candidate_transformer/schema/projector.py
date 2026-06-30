import re
import logging
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel
from schema.canonical import CanonicalProfile
from normalize.phone import normalize_phone
from normalize.skills import normalize_skill

logger = logging.getLogger(__name__)

def get_value_by_path(obj: Any, path: str) -> Any:
    """
    Retrieves a value from a nested object/dictionary using a path string.
    Supports:
      - Direct attributes: "full_name" -> obj.full_name
      - Nested attributes: "location.country" -> obj.location.country
      - List index lookup: "emails[0]" -> obj.emails[0]
      - List projection: "skills[].name" -> list of skill.name for skill in obj.skills
      - Nested list index: "experience[0].company" -> obj.experience[0].company
    """
    if obj is None:
        return None
        
    parts = re.split(r'\.(?![^\[]*\])', path) # Split by dots, ignoring dots inside brackets
    current = obj
    
    for part in parts:
        if current is None:
            return None
            
        # Check if the part references an array lookup like "emails[0]" or "skills[]"
        array_match = re.match(r'^(\w+)\[(.*?)\]$', part)
        if array_match:
            attr_name = array_match.group(1)
            index_str = array_match.group(2)
            
            # Fetch the attribute list
            if isinstance(current, dict):
                val_list = current.get(attr_name)
            else:
                val_list = getattr(current, attr_name, None)
                
            if val_list is None:
                return None
                
            if not isinstance(val_list, (list, tuple)):
                return None
                
            # If the index is empty (e.g. "skills[]"), we are doing a projection
            if index_str == "":
                # We need to project the remaining path on each element of the list
                remaining_path = ".".join(parts[parts.index(part)+1:])
                if not remaining_path:
                    # Just return the list itself
                    return list(val_list)
                    
                projected_results = []
                for item in val_list:
                    p_val = get_value_by_path(item, remaining_path)
                    if p_val is not None:
                        # Flatten list if the projected value is a list
                        if isinstance(p_val, list):
                            projected_results.extend(p_val)
                        else:
                            projected_results.append(p_val)
                return projected_results
            else:
                # Direct index lookup
                try:
                    idx = int(index_str)
                    if 0 <= idx < len(val_list):
                        current = val_list[idx]
                    else:
                        return None
                except ValueError:
                    return None
        else:
            # Direct attribute or dict key lookup
            if isinstance(current, dict):
                current = current.get(part)
            else:
                # If current is a Pydantic model, use getattr
                current = getattr(current, part, None)
                
    return current

def validate_value_type(val: Any, expected_type: str) -> bool:
    """
    Validates that the value matches the expected type shape.
    """
    if val is None:
        return True
        
    if expected_type == "string":
        return isinstance(val, str)
    elif expected_type == "string[]":
        return isinstance(val, list) and all(isinstance(x, str) for x in val)
    elif expected_type == "number":
        return isinstance(val, (int, float))
    elif expected_type == "object":
        return isinstance(val, (dict, BaseModel))
    elif expected_type == "object[]":
        return isinstance(val, list) and all(isinstance(x, (dict, BaseModel)) for x in val)
        
    return True

def convert_to_serializable(val: Any) -> Any:
    """
    Recursively converts Pydantic objects or nested structures to standard Python dicts/lists.
    """
    if isinstance(val, BaseModel):
        return val.model_dump(exclude_none=True)
    if isinstance(val, list):
        return [convert_to_serializable(x) for x in val]
    if isinstance(val, dict):
        return {k: convert_to_serializable(v) for k, v in val.items()}
    return val

class Projector:
    @staticmethod
    def project(profile: CanonicalProfile, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Projects a CanonicalProfile into the output shape defined by the config.
        Applies filtering, renaming, per-field normalization, and validation rules.
        """
        projected = {}
        fields_config = config.get("fields", [])
        global_on_missing = config.get("on_missing", "null") # "null" | "omit" | "error"
        
        for field_cfg in fields_config:
            path = field_cfg.get("from") or field_cfg.get("path")
            target_name = field_cfg.get("path")
            expected_type = field_cfg.get("type", "string")
            is_required = field_cfg.get("required", False)
            norm_action = field_cfg.get("normalize")
            
            # 1. Fetch value from path
            raw_val = get_value_by_path(profile, path)
            
            # 2. Apply projection-level normalization if requested
            val = raw_val
            if val is not None:
                if norm_action == "E.164":
                    if isinstance(val, list):
                        val = [normalize_phone(phone) for phone in val]
                        val = [v for v in val if v is not None]
                    else:
                        val = normalize_phone(val)
                elif norm_action == "canonical":
                    if isinstance(val, list):
                        val = [normalize_skill(skill) for skill in val]
                        val = [v for v in val if v is not None]
                    else:
                        val = normalize_skill(val)
                        
            # 3. Handle missing values
            if val is None or (isinstance(val, list) and not val and expected_type.endswith("[]")):
                if is_required:
                    raise ValueError(f"Required field '{target_name}' (mapped from '{path}') is missing or empty.")
                
                # Check missing value policy
                if global_on_missing == "error":
                    raise ValueError(f"Field '{target_name}' is missing and on_missing policy is 'error'.")
                elif global_on_missing == "omit":
                    continue
                else: # "null"
                    projected[target_name] = None
                    continue
            
            # 4. Type Validation
            if not validate_value_type(val, expected_type):
                raise TypeError(f"Field '{target_name}' expected type '{expected_type}' but got type '{type(val).__name__}'")
                
            projected[target_name] = convert_to_serializable(val)
            
        # 5. Metadata projection (provenance & confidence)
        include_confidence = config.get("include_confidence", True)
        include_provenance = config.get("include_provenance", True)
        
        if include_confidence:
            projected["overall_confidence"] = profile.overall_confidence
            
        if include_provenance:
            projected["provenance"] = [prov.model_dump() for prov in profile.provenance]
            
        return projected
