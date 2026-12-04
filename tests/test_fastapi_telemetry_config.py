"""Static regression checks for the shared FastAPI telemetry configuration."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPLICATIONS = (
    "services/api/main.py",
    "services/agent_runtime/main.py",
    "services/mcp/main.py",
)


def test_every_production_fastapi_application_disables_native_otel_logs():
    for relative_path in APPLICATIONS:
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        module = ast.parse(source, filename=relative_path)
        app_calls = [
            node.value
            for node in module.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "app" for target in node.targets)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "FastAPI"
        ]
        assert len(app_calls) == 1, relative_path
        telemetry = next(
            (keyword.value for keyword in app_calls[0].keywords if keyword.arg == "telemetry"),
            None,
        )
        assert telemetry is not None, relative_path
        assert ast.literal_eval(telemetry) == {"logs": False}, relative_path


def test_fastapi_minimum_includes_native_telemetry_configuration():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    fastapi_requirement = next(
        dependency
        for dependency in project["project"]["dependencies"]
        if dependency.startswith("fastapi<") or dependency.startswith("fastapi>")
    )
    assert fastapi_requirement == "fastapi>=0.142,<1"


def test_production_health_endpoints_do_not_call_opentelemetry_get_logger(monkeypatch):
    import importlib
    import inspect

    import pytest
    from fastapi import FastAPI

    if "telemetry" not in inspect.signature(FastAPI).parameters:
        pytest.skip("Installed FastAPI predates native telemetry configuration")

    try:
        applications = [
            importlib.import_module(module_name).app
            for module_name in (
                "services.api.main",
                "services.agent_runtime.main",
                "services.mcp.main",
            )
        ]
    except ModuleNotFoundError as exc:
        if exc.name in {"langchain_core", "langgraph"}:
            pytest.skip(f"Agent Runtime dependencies are unavailable: {exc.name}")
        raise

    from fastapi.testclient import TestClient
    from opentelemetry import _logs

    def unexpected_native_logger_call(*args, **kwargs):
        raise AssertionError("FastAPI native OTel logs must stay disabled")

    monkeypatch.setattr(_logs, "get_logger", unexpected_native_logger_call)

    for app in applications:
        response = TestClient(app).get("/healthz")
        assert response.status_code == 200
