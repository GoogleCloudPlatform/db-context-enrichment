"""Validation and safe persistence for golden evaluation datasets."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import threading
from typing import Any

REQUIRED_ENTRY_KEYS = frozenset({"id", "database", "nlq", "golden_sql"})
_UMASK_LOCK = threading.Lock()


def _validate_id(raw_id: Any, index: int, source: str) -> str:
    if isinstance(raw_id, bool) or not isinstance(raw_id, (str, int)):
        raise ValueError(
            f"Entry at index {index} in {source} has invalid id {raw_id!r}; "
            "id must be a non-empty string or integer."
        )
    eid = str(raw_id).strip()
    if not eid:
        raise ValueError(f"Entry at index {index} in {source} has an empty id.")
    return eid


def _validate_entries(
    data: Any, *, source: str = "input batch"
) -> list[dict[str, Any]]:
    if not isinstance(data, list):
        raise ValueError("Dataset entries must be a list of objects.")
    seen_ids: set[str] = set()
    for i, entry in enumerate(data):
        if not isinstance(entry, dict):
            raise ValueError(f"Entry at index {i} is not an object.")
        missing_keys = REQUIRED_ENTRY_KEYS - set(entry.keys())
        if missing_keys:
            raise ValueError(
                f"Entry at index {i} in {source} is missing required keys: {missing_keys}"
            )
        eid = _validate_id(entry["id"], i, source)
        if eid in seen_ids:
            raise ValueError(
                f"Duplicate dataset entry id {eid!r} in {source} at index {i}."
            )
        seen_ids.add(eid)
    return data


def _current_umask() -> int:
    with _UMASK_LOCK:
        umask = os.umask(0o022)
        os.umask(umask)
    return umask


def _atomic_write_json(path: str, payload: list[dict[str, Any]]) -> None:
    abs_path = os.path.realpath(os.path.abspath(path))
    parent = os.path.dirname(abs_path)
    os.makedirs(parent, exist_ok=True)

    target_mode: int
    if os.path.exists(abs_path):
        target_mode = stat.S_IMODE(os.stat(abs_path).st_mode)
    else:
        target_mode = 0o666 & ~_current_umask()

    fd, tmp_path = tempfile.mkstemp(prefix=".dataset_", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        os.chmod(tmp_path, target_mode)
        os.replace(tmp_path, abs_path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def _load_existing_entries(
    abs_path: str, display_path: str
) -> tuple[bool, list[dict[str, Any]] | None, str | None]:
    """Reads an existing file to determine whether it holds non-empty entries.

    Returns `(has_content, parsed_list_or_none, parse_error_or_none)`.
    Empty files, whitespace-only files, and empty JSON lists (`[]`) are treated as
    having no existing entries so writing to them is non-destructive.
    """
    if not os.path.isfile(abs_path):
        return False, None, None
    try:
        with open(abs_path, encoding="utf-8-sig") as f:
            raw_text = f.read()
    except (UnicodeDecodeError, OSError) as e:
        return (
            True,
            None,
            f"{display_path} could not be read as UTF-8 JSON ({e}); use overwrite=True to replace.",
        )
    if not raw_text.strip():
        return False, None, None
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as e:
        return (
            True,
            None,
            f"{display_path} is not valid JSON ({e}); use overwrite=True to replace.",
        )
    if isinstance(parsed, list) and len(parsed) == 0:
        return False, [], None
    if isinstance(parsed, list):
        return True, parsed, None
    return (
        True,
        None,
        f"Existing file {display_path} is not a JSON list; use overwrite=True to replace.",
    )


async def generate_dataset(
    dataset_entries_json: str,
    output_file_path: str,
    overwrite: bool = False,
    merge: bool = False,
) -> str:
    """Validates and saves evaluation dataset entries with overwrite protection.

    Args:
        dataset_entries_json: JSON string of a list of `{id, database, nlq, golden_sql}` dicts.
        output_file_path: Target path for the dataset JSON file.
        overwrite: If True, explicitly replace an existing non-empty file.
        merge: If True, merge into an existing JSON list by `id` (preserving
            existing entries and updating matching IDs). Mutually exclusive with
            `overwrite=True`.

    Returns:
        A status message describing the saved or merged dataset, or an error.
    """
    try:
        if overwrite and merge:
            raise ValueError(
                "Cannot specify both overwrite=True and merge=True; choose one."
            )

        incoming = _validate_entries(
            json.loads(dataset_entries_json), source="input batch"
        )
        abs_path = os.path.realpath(os.path.abspath(output_file_path))
        has_content, existing_list, parse_err = _load_existing_entries(
            abs_path, output_file_path
        )

        if has_content and not overwrite and not merge:
            existing_desc = (
                f"{len(existing_list)} existing entries"
                if existing_list is not None
                else "an existing dataset"
            )
            return (
                f"Error saving dataset: {output_file_path} already exists with "
                f"{existing_desc}. Refusing to silently overwrite; pass "
                "merge=True to append/update entries by id or overwrite=True to replace."
            )

        if has_content and merge:
            if parse_err is not None or existing_list is None:
                raise ValueError(parse_err or f"Cannot merge into {output_file_path}.")
            existing_valid = _validate_entries(
                existing_list, source=f"existing file {output_file_path}"
            )
            existing_map: dict[str, dict[str, Any]] = {
                str(item["id"]).strip(): item for item in existing_valid
            }
            added = 0
            updated = 0
            for entry in incoming:
                eid = str(entry["id"]).strip()
                if eid in existing_map:
                    updated += 1
                else:
                    added += 1
                existing_map[eid] = entry
            merged = list(existing_map.values())
            _atomic_write_json(abs_path, merged)
            return (
                f"Successfully merged dataset at {output_file_path} "
                f"(existing={len(existing_valid)}, added={added}, updated={updated}, "
                f"total={len(merged)})"
            )

        prev_count = (
            len(existing_list) if (has_content and existing_list is not None) else None
        )
        _atomic_write_json(abs_path, incoming)
        if prev_count is not None and overwrite:
            return (
                f"Successfully saved dataset to {output_file_path} "
                f"(overwrote {prev_count} existing entries with {len(incoming)} entries)"
            )
        return (
            f"Successfully saved dataset to {output_file_path} "
            f"({len(incoming)} entries)"
        )
    except (json.JSONDecodeError, ValueError, OSError) as e:
        return f"Error saving dataset: {str(e)}"
