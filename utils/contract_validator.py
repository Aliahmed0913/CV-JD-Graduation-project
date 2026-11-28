"""Small validator for the project's template-shaped JSON contracts."""
from __future__ import annotations

from typing import Any


NUMBER_FIELDS = {"total_experience_years", "minimum_years", "maximum_years"}
INTEGER_FIELDS = {"pages_processed"}
BOOLEAN_FIELDS = {"is_current"}


def validate_against_template(data: Any, template: Any, path: str = "$", strict: bool = True) -> list[str]:
    """Validate JSON data against a template whose nulls represent scalar fields.

    Lists with an example object validate each member against that example.
    Empty template lists accept JSON arrays of any JSON-compatible members.
    """
    errors: list[str] = []

    if isinstance(template, dict):
        if not isinstance(data, dict):
            return [f"{path}: expected object, got {type(data).__name__}"]
        expected_keys = set(template)
        actual_keys = set(data)
        for missing in sorted(expected_keys - actual_keys):
            errors.append(f"{path}.{missing}: missing required key")
        if strict:
            for extra in sorted(actual_keys - expected_keys):
                errors.append(f"{path}.{extra}: unexpected key")
        for key in expected_keys & actual_keys:
            errors.extend(validate_against_template(data[key], template[key], f"{path}.{key}", strict))
        return errors

    if isinstance(template, list):
        if not isinstance(data, list):
            return [f"{path}: expected array, got {type(data).__name__}"]
        if template:
            sample = template[0]
            for index, item in enumerate(data):
                errors.extend(validate_against_template(item, sample, f"{path}[{index}]", strict))
        return errors

    if template is None:
        if data is None:
            return errors
        field = path.rsplit(".", 1)[-1]
        if field in INTEGER_FIELDS:
            valid = isinstance(data, int) and not isinstance(data, bool)
            expected = "integer"
        elif field in NUMBER_FIELDS:
            valid = isinstance(data, (int, float)) and not isinstance(data, bool)
            expected = "number"
        elif field in BOOLEAN_FIELDS:
            valid = isinstance(data, bool)
            expected = "boolean"
        else:
            valid = isinstance(data, str)
            expected = "string"
        if not valid:
            errors.append(f"{path}: expected {expected} or null, got {type(data).__name__}")
        return errors

    if isinstance(template, bool):
        if not isinstance(data, bool):
            errors.append(f"{path}: expected boolean")
    elif isinstance(template, str):
        if not isinstance(data, str):
            errors.append(f"{path}: expected string")
    elif isinstance(template, (int, float)):
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            errors.append(f"{path}: expected number")
    return errors


def assert_valid(data: Any, template: Any) -> None:
    errors = validate_against_template(data, template)
    if errors:
        raise ValueError("JSON contract validation failed:\n- " + "\n- ".join(errors))
