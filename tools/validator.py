import json
import re
from pathlib import Path


def _check_string_rules(key: str, val: str, spec: dict, errors: list[str]) -> None:
    if "enum" in spec and val not in spec["enum"]:
        errors.append(f"Field '{key}' invalid enum value: {val}")
    if "pattern" in spec and not re.search(spec["pattern"], val):
        errors.append(f"Field '{key}' does not match pattern {spec['pattern']}: {val}")


def validate_against_schema(data: dict, schema_path: Path) -> list[str]:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors: list[str] = []

    if not isinstance(data, dict):
        return ["Root value must be object"]

    for req in schema.get("required", []):
        if req not in data or data[req] is None:
            errors.append(f"Missing required field: {req}")

    props = schema.get("properties", {})
    for key, spec in props.items():
        if key not in data or data[key] is None:
            continue
        val = data[key]
        expected_type = spec.get("type")

        if expected_type == "string":
            if not isinstance(val, str):
                errors.append(f"Field '{key}' must be string")
            else:
                _check_string_rules(key, val, spec, errors)
        elif expected_type == "integer":
            if not isinstance(val, int) or isinstance(val, bool):
                errors.append(f"Field '{key}' must be integer")
        elif expected_type == "number":
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                errors.append(f"Field '{key}' must be number")
        elif expected_type == "array":
            if not isinstance(val, list):
                errors.append(f"Field '{key}' must be array")
        elif expected_type == "object":
            if not isinstance(val, dict):
                errors.append(f"Field '{key}' must be object")

        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if "minimum" in spec and val < spec["minimum"]:
                errors.append(f"Field '{key}' < minimum {spec['minimum']}")
            if "maximum" in spec and val > spec["maximum"]:
                errors.append(f"Field '{key}' > maximum {spec['maximum']}")

        if expected_type == "object" and isinstance(val, dict) and "required" in spec:
            for sub_req in spec["required"]:
                if sub_req not in val or val[sub_req] is None:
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
                    if r not in item or item[r] is None:
                        errors.append(f"Missing '{key}[{idx}].{r}'")
                for k, s in item_props.items():
                    if k not in item or item[k] is None:
                        continue
                    v = item[k]
                    item_path = f"{key}[{idx}].{k}"
                    st = s.get("type")
                    if st == "string":
                        if not isinstance(v, str):
                            errors.append(f"Field '{item_path}' must be string")
                        else:
                            _check_string_rules(item_path, v, s, errors)
                    elif st == "integer" and (not isinstance(v, int) or isinstance(v, bool)):
                        errors.append(f"Field '{item_path}' must be integer")
                    elif st == "number" and (not isinstance(v, (int, float)) or isinstance(v, bool)):
                        errors.append(f"Field '{item_path}' must be number")
                    elif st == "object" and not isinstance(v, dict):
                        errors.append(f"Field '{item_path}' must be object")
                    if "enum" in s and st != "string" and v not in s["enum"]:
                        errors.append(f"Field '{item_path}' invalid enum value: {v}")
                    if st in ("number", "integer") and isinstance(v, (int, float)) and not isinstance(v, bool):
                        if "minimum" in s and v < s["minimum"]:
                            errors.append(f"Field '{item_path}' < minimum {s['minimum']}")
                        if "maximum" in s and v > s["maximum"]:
                            errors.append(f"Field '{item_path}' > maximum {s['maximum']}")

    return errors
