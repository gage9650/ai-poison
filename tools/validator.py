import json
from pathlib import Path

def validate_against_schema(data: dict, schema_path: Path) -> list[str]:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = []

    for req in schema.get("required", []):
        if req not in data:
            errors.append(f"Missing required field: {req}")

    props = schema.get("properties", {})
    for key, spec in props.items():
        if key not in data or data[key] is None:
            continue
        val = data[key]
        expected_type = spec.get("type")

        if expected_type == "string" and not isinstance(val, str):
            errors.append(f"Field '{key}' must be string")
        elif expected_type == "integer" and (not isinstance(val, int) or isinstance(val, bool)):
            errors.append(f"Field '{key}' must be integer")
        elif expected_type == "number" and (not isinstance(val, (int, float)) or isinstance(val, bool)):
            errors.append(f"Field '{key}' must be number")
        elif expected_type == "array" and not isinstance(val, list):
            errors.append(f"Field '{key}' must be array")
        elif expected_type == "object" and not isinstance(val, dict):
            errors.append(f"Field '{key}' must be object")

        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if "minimum" in spec and val < spec["minimum"]:
                errors.append(f"Field '{key}' < minimum {spec['minimum']}")
            if "maximum" in spec and val > spec["maximum"]:
                errors.append(f"Field '{key}' > maximum {spec['maximum']}")

        if expected_type == "object" and isinstance(val, dict) and "required" in spec:
            for sub_req in spec["required"]:
                if sub_req not in val:
                    errors.append(f"Missing required sub-field: {key}.{sub_req}")

        if expected_type == "array" and isinstance(val, list) and "items" in spec:
            item_spec = spec["items"]
            item_req = item_spec.get("required", [])
            item_props = item_spec.get("properties", {})
            for idx, item in enumerate(val):
                if not isinstance(item, dict):
                    errors.append(f"Field '{key}[{idx}]' must be object")
                    continue
                for r in item_req:
                    if r not in item:
                        errors.append(f"Missing '{key}[{idx}].{r}'")
                for k, s in item_props.items():
                    if k not in item:
                        continue
                    v = item[k]
                    if "enum" in s and v not in s["enum"]:
                        errors.append(f"Field '{key}[{idx}].{k}' invalid enum value: {v}")
                    if s.get("type") == "number" and isinstance(v, (int, float)) and not isinstance(v, bool):
                        if "minimum" in s and v < s["minimum"]:
                            errors.append(f"Field '{key}[{idx}].{k}' < minimum")
                        if "maximum" in s and v > s["maximum"]:
                            errors.append(f"Field '{key}[{idx}].{k}' > maximum")

    return errors
