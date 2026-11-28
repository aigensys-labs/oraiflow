"""Regression tests for changed-file Black enforcement in GitHub Actions."""

from types import SimpleNamespace

import pytest

import scripts.check_changed_black as black_check
from scripts.check_changed_black import ZERO_SHA, _revision_range


def test_pull_request_uses_base_to_head_three_dot_range(monkeypatch):
    monkeypatch.setenv("CI_EVENT_NAME", "pull_request")
    monkeypatch.setenv("CI_BASE_SHA", "base-sha")
    monkeypatch.setenv("CI_HEAD_SHA", "head-sha")

    assert _revision_range() == "base-sha...head-sha"


def test_pull_request_requires_base_sha(monkeypatch):
    monkeypatch.setenv("CI_EVENT_NAME", "pull_request")
    monkeypatch.delenv("CI_BASE_SHA", raising=False)

    with pytest.raises(RuntimeError, match="CI_BASE_SHA is required"):
        _revision_range()


def test_push_uses_before_to_head_two_dot_range(monkeypatch):
    monkeypatch.setenv("CI_EVENT_NAME", "push")
    monkeypatch.setenv("CI_BEFORE_SHA", "before-sha")
    monkeypatch.setenv("CI_HEAD_SHA", "head-sha")

    assert _revision_range() == "before-sha..head-sha"


@pytest.mark.parametrize("before_sha", ["", ZERO_SHA])
def test_initial_push_skips_missing_revision_range(monkeypatch, before_sha, capsys):
    monkeypatch.setenv("CI_EVENT_NAME", "push")
    monkeypatch.setenv("CI_BEFORE_SHA", before_sha)

    assert _revision_range() is None
    assert "Initial branch push" in capsys.readouterr().out


def test_unsupported_event_is_skipped_with_notice(monkeypatch, capsys):
    monkeypatch.setenv("CI_EVENT_NAME", "workflow_dispatch")

    assert _revision_range() is None
    assert "not configured" in capsys.readouterr().out


def test_main_runs_full_file_black_check_for_each_changed_python_file(monkeypatch, tmp_path):
    (tmp_path / "z.py").write_text("z = 1\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(black_check, "_revision_range", lambda: "base...head")
    monkeypatch.setattr(black_check, "_git", lambda *_args: "z.py\na.py")
    commands = []

    def fake_run(command, check=False):
        commands.append(command)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(black_check.subprocess, "run", fake_run)

    assert black_check.main() == 0
    assert commands == [
        ["uv", "run", "--locked", "black", "--check", "--diff", "a.py"],
        ["uv", "run", "--locked", "black", "--check", "--diff", "z.py"],
    ]
