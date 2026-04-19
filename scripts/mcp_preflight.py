#!/usr/bin/env python3
"""Preflight checks for the local MCP setup used by this repository."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


REQUIRED_FILES = (
    ".mcp.json",
    ".codex/config.toml",
    "AGENTS.md",
    "skill/devops-agent/SKILL.md",
)
REQUIRED_SHARED_SERVERS = (
    "devops-backend",
    "cloudwatch",
    "github",
)

OPTIONAL_COMMANDS = {
    "docker": "required for the local GitHub MCP container path",
}

REQUIRED_COMMANDS = {
    "uv": "required for devops-backend and CloudWatch MCP startup",
    "codex": "required for Codex-based MCP smoke tests",
}


@dataclass(frozen=True, slots=True)
class CheckResult:
    status: str
    code: str
    summary: str
    details: dict[str, Any]


def _repo_root_from(script_path: Path) -> Path:
    return script_path.resolve().parents[1]


def _load_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        return tomllib.load(handle)


def _load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _result(status: str, code: str, summary: str, **details: Any) -> CheckResult:
    return CheckResult(
        status=status,
        code=code,
        summary=summary,
        details=details,
    )


def _check_required_files(repo_root: Path) -> list[CheckResult]:
    results: list[CheckResult] = []
    for relative_path in REQUIRED_FILES:
        path = repo_root / relative_path
        if path.exists():
            results.append(
                _result(
                    "ok",
                    "required_file_present",
                    f"Found required file: {relative_path}",
                    path=str(path),
                )
            )
        else:
            results.append(
                _result(
                    "error",
                    "required_file_missing",
                    f"Missing required file: {relative_path}",
                    path=str(path),
                )
            )
    return results


def _check_repo_skill_link(repo_root: Path) -> CheckResult:
    return _check_skill_link(
        repo_root=repo_root,
        relative_path=".agents/skills/devops-agent",
        missing_code="repo_skill_missing",
        not_symlink_code="repo_skill_not_symlink",
        ok_code="repo_skill_ok",
        mismatch_code="repo_skill_target_mismatch",
        label="Repo-scoped",
    )


def _check_claude_skill_link(repo_root: Path) -> CheckResult:
    return _check_skill_link(
        repo_root=repo_root,
        relative_path=".claude/skills/devops-agent",
        missing_code="claude_skill_missing",
        not_symlink_code="claude_skill_not_symlink",
        ok_code="claude_skill_ok",
        mismatch_code="claude_skill_target_mismatch",
        label="Claude project-scoped",
    )


def _check_skill_link(
    *,
    repo_root: Path,
    relative_path: str,
    missing_code: str,
    not_symlink_code: str,
    ok_code: str,
    mismatch_code: str,
    label: str,
) -> CheckResult:
    link_path = repo_root / relative_path
    if not link_path.exists() and not link_path.is_symlink():
        return _result(
            "error",
            missing_code,
            f"Missing {label.lower()} skill link at {relative_path}",
            path=str(link_path),
        )

    if not link_path.is_symlink():
        return _result(
            "warning",
            not_symlink_code,
            f"{label} skill path exists but is not a symlink.",
            path=str(link_path),
        )

    target = os.readlink(link_path)
    resolved = link_path.resolve(strict=False)
    expected = (repo_root / "skill" / "devops-agent").resolve()
    status = "ok" if resolved == expected else "warning"
    code = ok_code if status == "ok" else mismatch_code
    summary = (
        f"{label} skill link points to skill/devops-agent."
        if status == "ok"
        else f"{label} skill link does not point at skill/devops-agent."
    )
    return _result(
        status,
        code,
        summary,
        path=str(link_path),
        target=target,
        resolved=str(resolved),
        expected=str(expected),
    )


def _check_commands() -> list[CheckResult]:
    results: list[CheckResult] = []
    for command, reason in REQUIRED_COMMANDS.items():
        resolved = shutil.which(command)
        if resolved:
            results.append(
                _result(
                    "ok",
                    "command_present",
                    f"Found command: {command}",
                    command=command,
                    path=resolved,
                )
            )
        else:
            results.append(
                _result(
                    "error",
                    "command_missing",
                    f"Missing required command: {command}",
                    command=command,
                    reason=reason,
                )
            )

    for command, reason in OPTIONAL_COMMANDS.items():
        resolved = shutil.which(command)
        if resolved:
            results.append(
                _result(
                    "ok",
                    "optional_command_present",
                    f"Found optional command: {command}",
                    command=command,
                    path=resolved,
                )
            )
        else:
            results.append(
                _result(
                    "warning",
                    "optional_command_missing",
                    f"Missing optional command: {command}",
                    command=command,
                    reason=reason,
                )
            )
    return results


def _check_shared_server_configs(repo_root: Path) -> list[CheckResult]:
    claude_config_path = repo_root / ".mcp.json"
    codex_config_path = repo_root / ".codex" / "config.toml"
    if not claude_config_path.exists() or not codex_config_path.exists():
        return []

    claude_servers = _load_json(claude_config_path).get("mcpServers", {})
    codex_servers = _load_toml(codex_config_path).get("mcp_servers", {})

    results: list[CheckResult] = []
    for server_name in REQUIRED_SHARED_SERVERS:
        in_claude = server_name in claude_servers
        in_codex = server_name in codex_servers
        if in_claude and in_codex:
            results.append(
                _result(
                    "ok",
                    "shared_server_ok",
                    f"Shared MCP server '{server_name}' is present in both Claude and Codex config.",
                    server=server_name,
                )
            )
        else:
            results.append(
                _result(
                    "warning",
                    "shared_server_missing",
                    f"Shared MCP server '{server_name}' is not configured in both Claude and Codex config.",
                    server=server_name,
                    present_in_claude=in_claude,
                    present_in_codex=in_codex,
                )
            )

    github_claude = claude_servers.get("github")
    github_codex = codex_servers.get("github")
    if github_claude and github_codex:
        claude_env = github_claude.get("env", {})
        codex_env = github_codex.get("env", {})
        claude_read_only = claude_env.get("GITHUB_READ_ONLY") == "1"
        codex_read_only = codex_env.get("GITHUB_READ_ONLY") == "1"
        claude_toolsets = {
            item.strip()
            for item in claude_env.get("GITHUB_TOOLSETS", "").split(",")
            if item.strip()
        }
        codex_toolsets = {
            item.strip()
            for item in codex_env.get("GITHUB_TOOLSETS", "").split(",")
            if item.strip()
        }
        has_actions = "actions" in claude_toolsets and "actions" in codex_toolsets

        if claude_read_only and codex_read_only and has_actions:
            results.append(
                _result(
                    "ok",
                    "github_read_only_ok",
                    "GitHub MCP is configured as read-only with the actions toolset in both clients.",
                )
            )
        else:
            results.append(
                _result(
                    "warning",
                    "github_read_only_mismatch",
                    "GitHub MCP read-only or toolset configuration differs from the MVP policy.",
                    claude_read_only=claude_read_only,
                    codex_read_only=codex_read_only,
                    claude_toolsets=sorted(claude_toolsets),
                    codex_toolsets=sorted(codex_toolsets),
                )
            )

    return results


def _check_env_vars(repo_root: Path, env: dict[str, str]) -> list[CheckResult]:
    results: list[CheckResult] = []
    config_path = repo_root / ".codex" / "config.toml"
    if not config_path.exists():
        return results

    config = _load_toml(config_path)
    servers = config.get("mcp_servers", {})

    if "github" in servers:
        value = env.get("GITHUB_PERSONAL_ACCESS_TOKEN", "")
        status = "ok" if value else "warning"
        code = "github_token_present" if value else "github_token_missing"
        summary = (
            "GITHUB_PERSONAL_ACCESS_TOKEN is set for the GitHub MCP server."
            if value
            else "GITHUB_PERSONAL_ACCESS_TOKEN is not set for the GitHub MCP server."
        )
        results.append(_result(status, code, summary))

    if "cloudwatch" in servers:
        for key in ("AWS_PROFILE", "AWS_REGION"):
            value = env.get(key, "")
            status = "ok" if value else "warning"
            code = (
                f"{key.lower()}_present"
                if value
                else f"{key.lower()}_missing"
            )
            summary = (
                f"{key} is set for the CloudWatch MCP server."
                if value
                else f"{key} is not set for the CloudWatch MCP server."
            )
            results.append(_result(status, code, summary))

    return results


def _check_cloudwatch_timeout(repo_root: Path) -> CheckResult:
    config_path = repo_root / ".codex" / "config.toml"
    if not config_path.exists():
        return _result(
            "warning",
            "cloudwatch_timeout_skipped",
            "Skipped cloudwatch timeout check because .codex/config.toml is missing.",
        )

    config = _load_toml(config_path)
    cloudwatch = config.get("mcp_servers", {}).get("cloudwatch", {})
    timeout = cloudwatch.get("startup_timeout_sec")
    if timeout is None:
        return _result(
            "warning",
            "cloudwatch_timeout_missing",
            "cloudwatch.startup_timeout_sec is not configured in .codex/config.toml.",
        )
    if timeout < 60:
        return _result(
            "warning",
            "cloudwatch_timeout_low",
            "cloudwatch.startup_timeout_sec is below the recommended 60 seconds.",
            startup_timeout_sec=timeout,
        )
    return _result(
        "ok",
        "cloudwatch_timeout_ok",
        "cloudwatch.startup_timeout_sec is set to at least 60 seconds.",
        startup_timeout_sec=timeout,
    )


def build_report(repo_root: Path, env: dict[str, str] | None = None) -> dict[str, Any]:
    active_env = dict(os.environ if env is None else env)
    checks: list[CheckResult] = []
    checks.extend(_check_required_files(repo_root))
    checks.append(_check_repo_skill_link(repo_root))
    checks.append(_check_claude_skill_link(repo_root))
    checks.extend(_check_commands())
    checks.extend(_check_shared_server_configs(repo_root))
    checks.extend(_check_env_vars(repo_root, active_env))
    checks.append(_check_cloudwatch_timeout(repo_root))

    has_errors = any(check.status == "error" for check in checks)
    has_warnings = any(check.status == "warning" for check in checks)
    summary = {
        "status": "error" if has_errors else "warning" if has_warnings else "ok",
        "errors": sum(check.status == "error" for check in checks),
        "warnings": sum(check.status == "warning" for check in checks),
        "ok": sum(check.status == "ok" for check in checks),
    }

    return {
        "repo_root": str(repo_root),
        "summary": summary,
        "checks": [asdict(check) for check in checks],
    }


def _print_human(report: dict[str, Any]) -> None:
    summary = report["summary"]
    print(f"repo_root: {report['repo_root']}")
    print(
        "summary: "
        f"status={summary['status']} ok={summary['ok']} "
        f"warnings={summary['warnings']} errors={summary['errors']}"
    )
    for check in report["checks"]:
        print(f"[{check['status']}] {check['summary']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the report as JSON instead of human-readable text.",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Override the repository root path. Defaults to the script's parent repo.",
    )
    args = parser.parse_args(argv)

    repo_root = args.repo_root or _repo_root_from(Path(__file__))
    report = build_report(repo_root=repo_root)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_human(report)

    return 1 if report["summary"]["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
