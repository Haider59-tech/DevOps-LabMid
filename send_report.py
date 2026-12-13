"""Parse Jest results.json, generate test-report.json, and POST it to RECEIVER_URL."""

import json
import os
import re
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

DEFAULT_REPOSITORY = "Haider59-tech/DevOps-LabMid"
DEFAULT_RECEIVER_URL = "http://host.docker.internal:5001/report"


def _git_output(args):
    """Return trimmed stdout from a git command, or None if unavailable."""
    try:
        output = subprocess.check_output(
            ["git", *args],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return output or None
    except (subprocess.SubprocessError, OSError):
        return None


def _extract_repo_slug(value):
    """Extract owner/repo from a GitHub URL or return the value as-is."""
    if not value:
        return None
    cleaned = value.strip().rstrip("/")
    match = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?$", cleaned)
    if match:
        return match.group(1)
    return cleaned


def _get_repository():
    """Resolve repository slug from CI environment variables or git remote."""
    for env_var in ("GITHUB_REPOSITORY", "GIT_URL"):
        val = os.environ.get(env_var)
        if val:
            return _extract_repo_slug(val) or DEFAULT_REPOSITORY
    remote_url = _git_output(["config", "--get", "remote.origin.url"])
    return _extract_repo_slug(remote_url) or DEFAULT_REPOSITORY


def _get_branch():
    """Resolve branch name from CI environment variables or git HEAD."""
    for env_var in ("BRANCH_NAME", "GIT_BRANCH", "GITHUB_REF_NAME"):
        val = os.environ.get(env_var)
        if val:
            return re.sub(r"^origin/", "", val.strip())
    branch = _git_output(["rev-parse", "--abbrev-ref", "HEAD"])
    if branch and branch != "HEAD":
        return re.sub(r"^origin/", "", branch)
    return "main"


def _get_commit_sha():
    """Resolve commit SHA from CI environment variables or git HEAD."""
    for env_var in ("GIT_COMMIT", "GITHUB_SHA"):
        val = os.environ.get(env_var)
        if val:
            return val.strip()
    return _git_output(["rev-parse", "HEAD"]) or "unknown"


def _get_pipeline_run_id():
    """Resolve pipeline run ID from Jenkins or GitHub Actions env vars."""
    for env_var in ("BUILD_NUMBER", "BUILD_ID", "GITHUB_RUN_ID"):
        val = os.environ.get(env_var)
        if val:
            return val.strip()
    return "local"


def _get_node_name():
    """Resolve agent node name from NODE_NAME or system hostname."""
    return os.environ.get("NODE_NAME") or socket.gethostname()


def build_report(results_path: Path = Path.cwd() / "results.json") -> dict:
    """Read Jest results JSON and build the normalized test report payload."""
    try:
        raw_text = results_path.read_text(encoding="utf-8")
        results = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Error reading {results_path}: {exc}", file=sys.stderr)
        sys.exit(1)

    tests = []
    suite_failures_added = False
    for suite in results.get("testResults", []):
        assertions = suite.get("assertionResults") or []
        if not assertions and suite.get("status") == "failed":
            suite_failures_added = True
            message = suite.get("message") or "Test suite failed to execute"
            tests.append(
                {
                    "name": suite.get("name") or "unknown suite",
                    "status": "failed",
                    "failureMessage": message,
                }
            )
            continue

        for assertion in assertions:
            raw_status = assertion.get("status", "failed")
            status = "passed" if raw_status == "passed" else "failed"
            failure_messages = assertion.get("failureMessages") or []
            tests.append(
                {
                    "name": assertion.get("title") or assertion.get("fullName") or "unnamed test",
                    "status": status,
                    "failureMessage": "\n".join(failure_messages) if failure_messages else None,
                }
            )

    jest_total = results.get("numTotalTests")
    jest_passed = results.get("numPassedTests")
    jest_failed = results.get("numFailedTests")

    if (
        not suite_failures_added
        and jest_total is not None
        and jest_passed is not None
        and jest_failed is not None
        and (not tests or int(jest_total) == len(tests))
    ):
        total = int(jest_total)
        passed = int(jest_passed)
        failed = int(jest_failed)
    else:
        total = len(tests)
        passed = sum(1 for test in tests if test["status"] == "passed")
        failed = total - passed

    counts = {
        "total": total,
        "passed": passed,
        "failed": failed,
    }
    overall_status = (
        "PASSED"
        if (bool(results.get("success", False)) and failed == 0 and total > 0)
        else "FAILED"
    )

    return {
        "repository": _get_repository(),
        "branch": _get_branch(),
        "commitSha": _get_commit_sha(),
        "pipelineRunId": _get_pipeline_run_id(),
        "nodeName": _get_node_name(),
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "tests": tests,
        "counts": counts,
        "overallStatus": overall_status,
    }


def main():
    """Generate test-report.json locally and POST it to RECEIVER_URL."""
    cwd = Path.cwd()
    report = build_report(cwd / "results.json")

    report_path = cwd / "test-report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"Generated {report_path} | overallStatus={report['overallStatus']} | "
        f"counts={report['counts']}",
        flush=True,
    )

    receiver_url = os.environ.get("RECEIVER_URL", DEFAULT_RECEIVER_URL)
    try:
        response = requests.post(receiver_url, json=report, timeout=10)
        response.raise_for_status()
        print(f"Report sent to {receiver_url} (HTTP {response.status_code})", flush=True)
    except requests.RequestException as exc:
        print(f"Error sending report to {receiver_url}: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
