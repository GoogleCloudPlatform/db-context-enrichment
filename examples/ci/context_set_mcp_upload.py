#!/usr/bin/env python3
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Thin headless CI helper for Knowledge Catalog Context Sets and EvalBench gating.

Reuses the package's existing FastMCP client, Google ADC auth, Context Set
validator, and EvalBench summary reader. Run via `uv run`:

    uv run --no-project --with google-cloud-db-context-engineering \
        python examples/ci/context_set_mcp_upload.py upload ...
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

import google.auth
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from google.auth.transport.requests import Request

from google.cloud.db_context_enrichment.common.context_validator import (
    validate_context_set,
)
from google.cloud.db_context_enrichment.evaluate.result_reader import (
    read_summary_rows,
)

MCP_ENDPOINT = "https://dataplex.googleapis.com/mcp/managed-context-sets"
DEFAULT_SCOPE = "https://www.googleapis.com/auth/dataplex.read-write"
_NOT_FOUND_MARKERS = ("was not found", "not_found")


class McpError(RuntimeError):
    """Raised when a Knowledge Catalog Context Sets MCP call or operation fails."""


class GateFailedError(RuntimeError):
    """Raised when EvalBench holdout accuracy fails to meet the required threshold."""


def _auth_headers(quota_project: str) -> dict[str, str]:
    creds, detected_project = google.auth.default(scopes=[DEFAULT_SCOPE])
    creds.refresh(Request())
    if not creds.token:
        raise McpError("Failed to obtain an Application Default Credentials token")
    qp = (
        quota_project
        or getattr(creds, "quota_project_id", None)
        or os.environ.get("GOOGLE_CLOUD_QUOTA_PROJECT")
        or detected_project
    )
    headers = {"Authorization": f"Bearer {creds.token}"}
    if qp:
        headers["X-Goog-User-Project"] = qp
    return headers


def _build_client(quota_project: str) -> Client:
    return Client(
        StreamableHttpTransport(
            url=MCP_ENDPOINT,
            headers=_auth_headers(quota_project),
        )
    )


def _extract_text(result: Any) -> str:
    content = getattr(result, "content", None) or []
    parts = [getattr(item, "text", "") for item in content if getattr(item, "text", "")]
    return "\n".join(parts).strip()


def _is_not_found(text: str) -> bool:
    lower = text.lower()
    return any(marker in lower for marker in _NOT_FOUND_MARKERS)


async def _call_tool(
    client: Client, tool_name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    res = await client.call_tool(tool_name, arguments, raise_on_error=False)
    text = _extract_text(res)
    if getattr(res, "is_error", False):
        raise McpError(f"{tool_name} failed: {text or 'unknown error'}")
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise McpError(f"{tool_name} returned non-JSON response: {text[:200]}") from exc
    if not isinstance(parsed, dict):
        raise McpError(f"{tool_name} returned unexpected JSON type: {type(parsed)}")
    return parsed


async def _poll_operation(
    client: Client,
    project: str,
    location: str,
    operation_name: str,
    *,
    poll_interval: float = 5.0,
    timeout: float = 300.0,
) -> dict[str, Any]:
    op_id = operation_name.rsplit("/", 1)[-1]
    deadline = time.monotonic() + timeout
    while True:
        op = await _call_tool(
            client,
            "get_operation",
            {"projectId": project, "location": location, "operationId": op_id},
        )
        if op.get("error"):
            raise McpError(f"Operation {op_id} failed: {op['error']}")
        if op.get("done") is True:
            return op
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Timed out waiting for operation {op_id}")
        await asyncio.sleep(poll_interval)


def _parse_databases_json(raw: str | None) -> list[dict[str, Any]]:
    if not raw or not raw.strip():
        return []
    parsed = json.loads(raw)
    if not isinstance(parsed, list) or not all(isinstance(x, dict) for x in parsed):
        raise ValueError("--databases-json must be a JSON array of database objects")
    return parsed


def _merge_databases(
    existing: list[dict[str, Any]], desired: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in [*existing, *desired]:
        key = json.dumps(entry, sort_keys=True)
        if key not in seen:
            seen.add(key)
            merged.append(entry)
    return merged


async def upload_context_set(
    *,
    project: str,
    location: str,
    context_set_id: str,
    payload_file: Path,
    databases: list[dict[str, Any]] | None = None,
    preserve_databases: bool = False,
    description: str | None = None,
    display_name: str | None = None,
    quota_project: str = "",
    validate: bool = True,
    poll_interval: float = 5.0,
    timeout: float = 300.0,
) -> dict[str, Any]:
    if validate:
        report = validate_context_set(str(payload_file))
        if not report.get("valid"):
            raise ValueError(
                f"Context Set validation failed for {payload_file}: "
                f"{json.dumps(report, indent=2)}"
            )
    payload_str = payload_file.read_text(encoding="utf-8")
    # Ensure payload is valid JSON before sending.
    json.loads(payload_str)

    desired_dbs = list(databases or [])
    async with _build_client(quota_project or project) as client:
        if preserve_databases:
            res = await client.call_tool(
                "get_context_set",
                {
                    "projectId": project,
                    "location": location,
                    "contextSetId": context_set_id,
                },
                raise_on_error=False,
            )
            text = _extract_text(res)
            if getattr(res, "is_error", False):
                if not _is_not_found(text):
                    raise McpError(f"get_context_set failed: {text}")
            elif text:
                existing = json.loads(text).get("databases") or []
                if isinstance(existing, list):
                    desired_dbs = _merge_databases(existing, desired_dbs)

        args: dict[str, Any] = {
            "projectId": project,
            "location": location,
            "contextSetId": context_set_id,
            "contextPayload": payload_str,
        }
        if desired_dbs:
            args["databases"] = desired_dbs
        if description:
            args["description"] = description
        if display_name:
            args["displayName"] = display_name

        op = await _call_tool(client, "upload_context_set", args)
        op_name = op.get("name")
        if not op_name:
            raise McpError(f"upload_context_set did not return operation name: {op}")
        return await _poll_operation(
            client,
            project,
            location,
            op_name,
            poll_interval=poll_interval,
            timeout=timeout,
        )


async def delete_context_set(
    *,
    project: str,
    location: str,
    context_set_id: str,
    ignore_not_found: bool = False,
    quota_project: str = "",
    poll_interval: float = 5.0,
    timeout: float = 300.0,
) -> dict[str, Any] | None:
    async with _build_client(quota_project or project) as client:
        if ignore_not_found:
            res = await client.call_tool(
                "get_context_set",
                {
                    "projectId": project,
                    "location": location,
                    "contextSetId": context_set_id,
                },
                raise_on_error=False,
            )
            text = _extract_text(res)
            if getattr(res, "is_error", False):
                if _is_not_found(text):
                    return None
                raise McpError(f"get_context_set failed: {text}")

        op = await _call_tool(
            client,
            "delete_context_set",
            {
                "projectId": project,
                "location": location,
                "contextSetId": context_set_id,
            },
        )
        op_name = op.get("name")
        if not op_name:
            raise McpError(f"delete_context_set did not return operation name: {op}")
        return await _poll_operation(
            client,
            project,
            location,
            op_name,
            poll_interval=poll_interval,
            timeout=timeout,
        )


def evaluate_gate(
    reports_dir: Path,
    *,
    metric_name: str,
    min_accuracy: float,
    min_sample_size: int = 0,
) -> dict[str, Any]:
    if not math.isfinite(min_accuracy) or not (0.0 <= min_accuracy <= 1.0):
        raise ValueError(
            f"--min-accuracy must be finite in [0.0, 1.0], got {min_accuracy}"
        )
    if min_sample_size < 0:
        raise ValueError(f"--min-sample-size must be >= 0, got {min_sample_size}")
    if not reports_dir.is_dir():
        raise ValueError(f"Reports directory does not exist: {reports_dir}")

    summaries = sorted(
        reports_dir.rglob("summary.csv"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not summaries:
        raise ValueError(f"No summary.csv found under {reports_dir}")

    summary_path = summaries[0]
    rows = read_summary_rows(str(summary_path.parent))
    if not rows:
        raise ValueError(f"Empty summary.csv: {summary_path}")

    requested = metric_name.strip()
    if requested:
        matches = [r for r in rows if (r.get("metric_name") or "").strip() == requested]
        if not matches:
            available = [(r.get("metric_name") or "").strip() for r in rows]
            raise ValueError(
                f"Metric {requested!r} not found in {summary_path}; available: {available}"
            )
        row, resolved = matches[0], requested
    elif len(rows) == 1:
        row = rows[0]
        resolved = (row.get("metric_name") or "").strip() or "unknown"
    else:
        available = [(r.get("metric_name") or "").strip() for r in rows]
        raise ValueError(
            f"Multiple metrics in {summary_path} ({available}); pass --metric-name"
        )

    try:
        correct = float(row["correct_results_count"])
        total = float(row["total_results_count"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid counts for {resolved!r} in {summary_path}") from exc

    if not (
        math.isfinite(correct)
        and math.isfinite(total)
        and total > 0
        and 0 <= correct <= total
    ):
        raise ValueError(
            f"Invalid counts for {resolved!r}: correct={correct!r}, total={total!r}"
        )
    if min_sample_size > 0 and total < min_sample_size:
        raise GateFailedError(
            f"[FAIL] {resolved}: sample size {total:g} < min_sample_size={min_sample_size}"
        )

    accuracy = correct / total
    passed = math.isfinite(accuracy) and accuracy >= min_accuracy
    status = "PASS" if passed else "FAIL"
    print(
        f"[{status}] {resolved}: {correct:g}/{total:g} ({accuracy:.4f}) "
        f"vs MIN_HOLDOUT_ACCURACY={min_accuracy:.4f} ({summary_path})"
    )
    if not passed:
        raise GateFailedError(
            f"{resolved} accuracy {accuracy:.4f} < {min_accuracy:.4f}"
        )
    return {
        "metric": resolved,
        "correct": correct,
        "total": total,
        "accuracy": accuracy,
        "summary_path": str(summary_path),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Headless CI helper for Knowledge Catalog Context Sets and EvalBench gating."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_up = sub.add_parser("upload", help="Validate and upload a Context Set.")
    p_up.add_argument("--project", required=True)
    p_up.add_argument("--location", required=True)
    p_up.add_argument("--context-set-id", required=True)
    p_up.add_argument("--payload-file", type=Path, required=True)
    p_up.add_argument("--databases-json", default="")
    p_up.add_argument("--preserve-databases", action="store_true")
    p_up.add_argument("--description", default="")
    p_up.add_argument("--display-name", default="")
    p_up.add_argument("--quota-project", default="")
    p_up.add_argument("--skip-validate", action="store_true")
    p_up.add_argument("--timeout", type=float, default=300.0)

    p_del = sub.add_parser("delete", help="Delete a Context Set.")
    p_del.add_argument("--project", required=True)
    p_del.add_argument("--location", required=True)
    p_del.add_argument("--context-set-id", required=True)
    p_del.add_argument("--ignore-not-found", action="store_true")
    p_del.add_argument("--quota-project", default="")
    p_del.add_argument("--timeout", type=float, default=300.0)

    p_gate = sub.add_parser(
        "check-gate", help="Check EvalBench summary.csv accuracy against threshold."
    )
    p_gate.add_argument("--reports-dir", type=Path, required=True)
    p_gate.add_argument("--metric-name", default="llmrater")
    p_gate.add_argument("--min-accuracy", type=float, default=0.90)
    p_gate.add_argument("--min-sample-size", type=int, default=0)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    if args.command == "upload":
        asyncio.run(
            upload_context_set(
                project=args.project,
                location=args.location,
                context_set_id=args.context_set_id,
                payload_file=args.payload_file,
                databases=_parse_databases_json(args.databases_json),
                preserve_databases=args.preserve_databases,
                description=args.description or None,
                display_name=args.display_name or None,
                quota_project=args.quota_project,
                validate=not args.skip_validate,
                timeout=args.timeout,
            )
        )
        print(
            f"Uploaded projects/{args.project}/locations/{args.location}/contextSets/{args.context_set_id}"
        )
    elif args.command == "delete":
        res = asyncio.run(
            delete_context_set(
                project=args.project,
                location=args.location,
                context_set_id=args.context_set_id,
                ignore_not_found=args.ignore_not_found,
                quota_project=args.quota_project,
                timeout=args.timeout,
            )
        )
        if res is None:
            print(f"Already absent: {args.context_set_id}")
        else:
            print(
                f"Deleted projects/{args.project}/locations/{args.location}/contextSets/{args.context_set_id}"
            )
    elif args.command == "check-gate":
        evaluate_gate(
            args.reports_dir,
            metric_name=args.metric_name,
            min_accuracy=args.min_accuracy,
            min_sample_size=args.min_sample_size,
        )


if __name__ == "__main__":
    try:
        main()
    except (McpError, GateFailedError, ValueError, TimeoutError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
