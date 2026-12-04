"""Tests for examples/ci/context_set_mcp_upload.py and result_reader.read_summary_rows."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPT_PATH = REPO_ROOT / "examples" / "ci" / "context_set_mcp_upload.py"


def _load_ci_module():
    spec = importlib.util.spec_from_file_location("context_set_mcp_upload", SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ci = _load_ci_module()


def _tool_result(payload: dict | str, *, is_error: bool = False):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(content=[SimpleNamespace(text=text)], is_error=is_error)


class _FakeClient:
    def __init__(self, handler):
        self._handler = handler
        self.calls: list[tuple[str, dict]] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def call_tool(self, name: str, arguments: dict, raise_on_error: bool = True):
        self.calls.append((name, arguments))
        return self._handler(name, arguments)


def _write_summary(root: Path, content: str, *, encoding: str = "utf-8") -> Path:
    summary = root / "run_1" / "summary.csv"
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text(content, encoding=encoding)
    return summary


@pytest.mark.asyncio
async def test_upload_validates_preserves_databases_and_polls(tmp_path: Path):
    payload_file = tmp_path / "context.json"
    payload_file.write_text(
        json.dumps({"templates": [], "facets": [], "value_searches": []}),
        encoding="utf-8",
    )
    poll_count = 0

    def handler(name: str, _args: dict):
        nonlocal poll_count
        if name == "get_context_set":
            return _tool_result(
                {"databases": [{"databaseType": "ALLOYDB", "databaseId": "existing"}]}
            )
        if name == "upload_context_set":
            return _tool_result(
                {"name": "projects/p/locations/us-east1/operations/op1"}
            )
        if name == "get_operation":
            poll_count += 1
            return _tool_result({"done": poll_count >= 2})
        raise AssertionError(f"Unexpected tool: {name}")

    fake = _FakeClient(handler)
    with (
        mock.patch.object(ci, "_build_client", return_value=fake),
        mock.patch.object(ci, "validate_context_set", return_value={"valid": True}),
    ):
        op = await ci.upload_context_set(
            project="p",
            location="us-east1",
            context_set_id="cs1",
            payload_file=payload_file,
            databases=[{"databaseType": "ALLOYDB", "databaseId": "extra"}],
            preserve_databases=True,
            poll_interval=0.0,
        )

    assert op["done"] is True
    assert [name for name, _ in fake.calls] == [
        "get_context_set",
        "upload_context_set",
        "get_operation",
        "get_operation",
    ]
    upload_args = fake.calls[1][1]
    assert upload_args["databases"] == [
        {"databaseType": "ALLOYDB", "databaseId": "existing"},
        {"databaseType": "ALLOYDB", "databaseId": "extra"},
    ]


@pytest.mark.asyncio
async def test_upload_rejects_invalid_context_set_before_mcp_call(tmp_path: Path):
    payload_file = tmp_path / "bad.json"
    payload_file.write_text("{}", encoding="utf-8")
    with (
        mock.patch.object(ci, "validate_context_set", return_value={"valid": False}),
        mock.patch.object(
            ci, "_build_client", side_effect=AssertionError("must not connect")
        ),
        pytest.raises(ValueError, match="validation failed"),
    ):
        await ci.upload_context_set(
            project="p",
            location="us-east1",
            context_set_id="cs1",
            payload_file=payload_file,
        )


@pytest.mark.asyncio
async def test_upload_raises_on_operation_error(tmp_path: Path):
    payload_file = tmp_path / "ctx.json"
    payload_file.write_text("{}", encoding="utf-8")

    def handler(name: str, _args: dict):
        if name == "upload_context_set":
            return _tool_result(
                {"name": "projects/p/locations/us-east1/operations/op-err"}
            )
        if name == "get_operation":
            return _tool_result(
                {"done": True, "error": {"code": 3, "message": "bad payload"}}
            )
        raise AssertionError(name)

    with (
        mock.patch.object(ci, "_build_client", return_value=_FakeClient(handler)),
        mock.patch.object(ci, "validate_context_set", return_value={"valid": True}),
        pytest.raises(ci.McpError, match="bad payload"),
    ):
        await ci.upload_context_set(
            project="p",
            location="us-east1",
            context_set_id="cs1",
            payload_file=payload_file,
            poll_interval=0.0,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "msg",
    ["Resource was not found.", 'Resource "cs_draft" was not found'],
)
async def test_delete_ignore_not_found_skips_absent_context_set(msg: str):
    def handler(name: str, _args: dict):
        assert name == "get_context_set"
        return _tool_result(msg, is_error=True)

    fake = _FakeClient(handler)
    with mock.patch.object(ci, "_build_client", return_value=fake):
        res = await ci.delete_context_set(
            project="p",
            location="us-east1",
            context_set_id="cs_draft",
            ignore_not_found=True,
        )

    assert res is None
    assert [name for name, _ in fake.calls] == ["get_context_set"]


@pytest.mark.asyncio
async def test_delete_polls_operation_when_present():
    def handler(name: str, _args: dict):
        if name == "get_context_set":
            return _tool_result({"payload": "{}"})
        if name == "delete_context_set":
            return _tool_result(
                {"name": "projects/p/locations/us-east1/operations/op-del"}
            )
        if name == "get_operation":
            return _tool_result({"done": True})
        raise AssertionError(name)

    fake = _FakeClient(handler)
    with mock.patch.object(ci, "_build_client", return_value=fake):
        res = await ci.delete_context_set(
            project="p",
            location="us-east1",
            context_set_id="cs_draft",
            ignore_not_found=True,
            poll_interval=0.0,
        )

    assert res == {"done": True}
    assert [name for name, _ in fake.calls] == [
        "get_context_set",
        "delete_context_set",
        "get_operation",
    ]


def test_check_gate_handles_utf8_bom_and_threshold(tmp_path: Path, capsys):
    _write_summary(
        tmp_path,
        "metric_name,correct_results_count,total_results_count\nllmrater,9,10\n",
        encoding="utf-8-sig",
    )
    res = ci.evaluate_gate(tmp_path, metric_name="llmrater", min_accuracy=0.90)
    assert res["metric"] == "llmrater"
    assert res["accuracy"] == pytest.approx(0.90)
    assert "[PASS] llmrater: 9/10 (0.9000)" in capsys.readouterr().out

    with pytest.raises(ci.GateFailedError):
        ci.evaluate_gate(tmp_path, metric_name="llmrater", min_accuracy=0.95)


@pytest.mark.parametrize(
    ("correct", "total"),
    [
        ("NaN", "10"),
        ("9", "NaN"),
        ("inf", "10"),
        ("0", "0"),
        ("-1", "10"),
        ("11", "10"),
    ],
)
def test_check_gate_fails_closed_on_invalid_counts(
    tmp_path: Path, correct: str, total: str
):
    _write_summary(
        tmp_path,
        f"metric_name,correct_results_count,total_results_count\nllmrater,{correct},{total}\n",
    )
    with pytest.raises(ValueError):
        ci.evaluate_gate(tmp_path, metric_name="llmrater", min_accuracy=0.50)


def test_check_gate_fails_closed_on_nan_threshold_and_min_sample_size(tmp_path: Path):
    _write_summary(
        tmp_path,
        "metric_name,correct_results_count,total_results_count\nllmrater,10,10\n",
    )
    with pytest.raises(ValueError, match="min-accuracy"):
        ci.evaluate_gate(tmp_path, metric_name="llmrater", min_accuracy=float("nan"))
    with pytest.raises(ci.GateFailedError, match="sample size"):
        ci.evaluate_gate(
            tmp_path, metric_name="llmrater", min_accuracy=0.90, min_sample_size=45
        )
