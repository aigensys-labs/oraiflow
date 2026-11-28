#!/usr/bin/env python3
"""Check Black formatting for changed Python files in the current CI event."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ZERO_SHA = "0" * 40


def _git(*arguments: str) -> str:
    """Run Git and return its standard output, raising on command failure."""
    result = subprocess.run(
        ["git", *arguments],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _revision_range() -> str | None:
    """Resolve the base/head range for the current supported GitHub event."""
    event_name = os.getenv("CI_EVENT_NAME", "")
    head_sha = os.getenv("CI_HEAD_SHA", "HEAD")
    if event_name == "pull_request":
        base_sha = os.getenv("CI_BASE_SHA", "")
        if not base_sha:
            raise RuntimeError("CI_BASE_SHA is required for pull_request events")
        return f"{base_sha}...{head_sha}"
    if event_name == "push":
        before_sha = os.getenv("CI_BEFORE_SHA", "")
        if not before_sha or before_sha == ZERO_SHA:
            print(
                "::notice::Initial branch push has no prior revision; "
                "Black will be enforced on subsequent pushes and pull requests."
            )
            return None
        return f"{before_sha}..{head_sha}"
    print(f"::notice::Black check is not configured for {event_name!r} events")
    return None


def main() -> int:
    """Run Black in check-only mode for each changed Python file."""
    try:
        revision_range = _revision_range()
        if revision_range is None:
            return 0
        changed_files = sorted(
            path
            for path in _git(
                "diff",
                "--name-only",
                "--diff-filter=ACMRT",
                revision_range,
                "--",
                "*.py",
            ).splitlines()
            if Path(path).is_file()
        )
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"::error::Unable to determine changed Python files: {exc}")
        return 2

    if not changed_files:
        print("No added or modified Python files; Black check is not required.")
        return 0

    print(f"Checking Black formatting across {len(changed_files)} Python file(s).")
    for path in changed_files:
        command = ["uv", "run", "--locked", "black", "--check", "--diff", path]
        result = subprocess.run(command, check=False)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
