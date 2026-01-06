"""Utilities for normalizing LumiCore document data."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any, Dict, Iterable, List, Tuple

from dateutil import parser

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "doc_id": ("doc_id", "id", "documentId", "document_id", "ref", "document_ref", "doc_number", "documentNumber"),
    "type": ("type", "docType", "doc_type", "category", "document_type", "documenttype", "doc_category"),
    "counterparty": ("counterparty", "vendorName", "supplier", "partyA", "vendor", "party_name", "party"),
    "project": ("project", "projectName", "project_name", "proj", "meta.project", "meta.project_name"),
    "expiry_date": ("expiry_date", "expiry", "expiryDate", "end_date", "valid_till", "expires_on", "expiration"),
    "amount": ("amount", "value", "contractValue", "amount_aed", "total", "contract_amount"),
}

REQUIRED_FIELDS: Tuple[str, ...] = ("doc_id", "type", "counterparty", "project", "expiry_date", "amount")

AMOUNT_PATTERN = re.compile(r"[-+]?[0-9]*[\.,]?[0-9]+")


@dataclass
class NormalizationResult:
    cleaned: Dict[str, Any]
    errors: List[str]
    warnings: List[str]
    source: Dict[str, Any]
    source_index: int


def flatten_dict(data: Dict[str, Any], parent_key: str = "", sep: str = ".") -> Dict[str, Any]:
    """Flatten nested dictionaries into a dot-notated mapping."""
    items: Dict[str, Any] = {}
    for key, value in data.items():
        new_key = f"{parent_key}{sep}{key}" if parent_key else key
        if isinstance(value, dict):
            items.update(flatten_dict(value, new_key, sep=sep))
        else:
            items[new_key] = value
    return items


def pick_first(flattened: Dict[str, Any], aliases: Iterable[str]) -> Any:
    """Return the first value found in flattened mapping given aliases (case-insensitive)."""
    lower_flat = {k.lower(): v for k, v in flattened.items()}
    for alias in aliases:
        if alias in flattened and flattened[alias] not in (None, ""):
            return flattened[alias]
        lower_alias = alias.lower()
        if lower_alias in lower_flat and lower_flat[lower_alias] not in (None, ""):
            return lower_flat[lower_alias]
    return None


def derive_amount_from_notes(notes: Any) -> Tuple[Any, List[str]]:
    """Attempt to extract a numeric amount from a free-form notes field."""
    if not isinstance(notes, str):
        return None, []
    matches = AMOUNT_PATTERN.findall(notes.replace(",", ""))
    if not matches:
        return None, []
    numeric_values: List[float] = []
    for token in matches:
        try:
            numeric_values.append(float(token))
        except ValueError:
            continue
    if not numeric_values:
        return None, []
    best = max(numeric_values)
    amt = round(best, 2)
    return (int(amt) if float(amt).is_integer() else amt), []


def parse_amount(value: Any) -> Tuple[Any, List[str]]:
    """Normalize an amount field to a numeric type."""
    warnings: List[str] = []
    if value is None:
        return None, warnings
    if isinstance(value, (int, float)):
        amount = round(float(value), 2)
        if float(amount).is_integer():
            return int(amount), warnings
        return amount, warnings
    if isinstance(value, str):
        stripped = value.strip()
        matches = AMOUNT_PATTERN.findall(stripped.replace(",", ""))
        if not matches:
            warnings.append(f"Unable to parse amount from '{value}'")
            return None, warnings
        # Choose the largest numeric value to avoid grabbing "30" from "30 days" over "12400 AED".
        numeric_values: List[float] = []
        for token in matches:
            try:
                numeric_values.append(float(token))
            except ValueError:
                continue
        if not numeric_values:
            warnings.append(f"Invalid numeric amount in '{value}'")
            return None, warnings
        best = max(numeric_values)
        amount = round(best, 2)
        if float(amount).is_integer():
            return int(amount), warnings
        return amount, warnings
    warnings.append(f"Unsupported amount type {type(value).__name__}")
    return None, warnings


def parse_date(value: Any) -> Tuple[Any, List[str]]:
    """Parse expiry date values into ISO formatted strings."""
    warnings: List[str] = []
    if value in (None, ""):
        return None, warnings
    if isinstance(value, datetime):
        return value.date().isoformat(), warnings
    if isinstance(value, (int, float)):
        # Treat as Excel ordinal? assumption: not expected; warn.
        warnings.append("Numeric date encountered; expected string format")
        return None, warnings
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None, warnings
        try:
            parsed = parser.parse(text, dayfirst=True, yearfirst=False)
            return parsed.date().isoformat(), warnings
        except (parser.ParserError, ValueError) as exc:
            warnings.append(f"Unable to parse date '{value}': {exc}")
            return None, warnings
    warnings.append(f"Unsupported date type {type(value).__name__}")
    return None, warnings


def normalize_record(item: Dict[str, Any], index: int) -> NormalizationResult:
    """Normalize a raw record into the standard schema."""
    flattened = flatten_dict(item)
    cleaned: Dict[str, Any] = {}
    errors: List[str] = []
    warnings: List[str] = []

    for field, aliases in FIELD_ALIASES.items():
        cleaned[field] = pick_first(flattened, aliases)

    # Explicit meta.project fallback if still missing
    if cleaned.get("project") in (None, "") and "meta.project" in flattened:
        cleaned["project"] = flattened.get("meta.project")

    # Normalize textual fields
    for text_field in ("doc_id", "type", "counterparty", "project"):
        if cleaned.get(text_field) is not None:
            cleaned[text_field] = str(cleaned[text_field]).strip()

    # Parse amount
    amount, amount_warnings = parse_amount(cleaned.get("amount"))
    if amount is None:
        fallback_amount, note_warnings = derive_amount_from_notes(flattened.get("notes"))
        if fallback_amount is not None:
            amount = fallback_amount
        warnings.extend(note_warnings)
    warnings.extend(amount_warnings)
    cleaned["amount"] = amount

    # Parse expiry date
    expiry, date_warnings = parse_date(cleaned.get("expiry_date"))
    warnings.extend(date_warnings)
    cleaned["expiry_date"] = expiry

    # Validate required fields
    for field in REQUIRED_FIELDS:
        value = cleaned.get(field)
        if value in (None, ""):
            errors.append(f"Missing required field '{field}'")

    result = NormalizationResult(
        cleaned=cleaned,
        errors=errors,
        warnings=warnings,
        source=item,
        source_index=index,
    )
    return result


def deduplicate(results: List[NormalizationResult]) -> Tuple[List[NormalizationResult], List[str]]:
    """Remove duplicates based on doc_id while tracking duplicates.

    Important: records without a doc_id must be preserved so users can fix them
    in the UI. Only items with a non-empty doc_id participate in deduping.
    """
    seen: Dict[str, NormalizationResult] = {}
    duplicates: List[str] = []
    unique_results: List[NormalizationResult] = []

    def filled_count(res: NormalizationResult) -> int:
        return sum(1 for field in REQUIRED_FIELDS if res.cleaned.get(field) not in (None, ""))

    for result in results:
        raw_doc_id = result.cleaned.get("doc_id")
        doc_id = str(raw_doc_id).strip() if raw_doc_id not in (None, "") else ""

        if not doc_id:
            unique_results.append(result)
            continue

        if doc_id in seen:
            existing = seen[doc_id]
            # Prefer the record with more filled required fields.
            if filled_count(result) > filled_count(existing):
                seen[doc_id] = result
            duplicates.append(doc_id)
            continue

        seen[doc_id] = result
        unique_results.append(result)

    return unique_results, duplicates


def validate_clean_items(items: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Validate already-cleaned items submitted by the UI."""
    errors: List[str] = []
    cleaned_items: List[Dict[str, Any]] = []
    for idx, item in enumerate(items):
        normalized = {field: item.get(field) for field in REQUIRED_FIELDS}
        for field in REQUIRED_FIELDS:
            value = normalized.get(field)
            if value in (None, ""):
                errors.append(f"Item {idx}: Missing required field '{field}'")
        # Date validation
        expiry, date_warnings = parse_date(normalized.get("expiry_date"))
        if expiry is None:
            errors.append(f"Item {idx}: Invalid expiry_date '{normalized.get('expiry_date')}'")
        normalized["expiry_date"] = expiry

        # Amount validation
        amount, amount_warnings = parse_amount(normalized.get("amount"))
        if amount is None:
            errors.append(f"Item {idx}: Invalid amount '{normalized.get('amount')}'")
        normalized["amount"] = amount

        cleaned_items.append(normalized)
        # warnings intentionally ignored for end-user validated data
        _ = date_warnings
        _ = amount_warnings
    return cleaned_items, errors
