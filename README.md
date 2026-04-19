# DevOps Agent Skill

DevOps Agent Skill is a repository for building a DevOps investigation workflow
that combines:

- a custom MCP backend for Kubernetes and AWS investigation plus guarded
  remediation
- a reusable `devops-agent` skill for operational reasoning and tool
  orchestration
- official read-only MCP servers for GitHub and CloudWatch

The current implementation targets Claude Code and Codex first, with a
post-MVP host layer reserved for optional report persistence and additional
model adapters.

## Current Scope

The repository currently includes:

- `devops-backend-mcp/`: a FastMCP-based backend skeleton with investigation
  tools, approval-token-based remediation flow, and unit tests
- `skill/devops-agent/`: the operational skill package and reference playbooks
- `config/service-catalog.yaml`: logical service to runtime target mapping
- `docs/mcp-setup.md`: Claude Code and Codex MCP setup guide
- `docs/skill-trigger-tests.md`: expected trigger and orchestration behavior
- `docs/e2e-scenarios.md`: MVP scenario definitions and validation criteria
- `scripts/mcp_preflight.py`: local preflight checks for MCP and skill wiring

## Verified Working Paths

The following paths have been verified in the current workspace:

- `devops-backend` MCP server starts successfully through `uv run ... fastmcp run`
- `health_check` succeeds
- `resolve_service_identity(frontend, prod)` succeeds
- the `devops-agent` skill is discoverable from both Codex and Claude Code

External read-only evidence paths are wired in project config, but live
CloudWatch and GitHub validation still depends on local credentials and MCP
server startup in the active client session.

## Architecture

```text
Claude Code / Codex
  ├─ devops-agent skill
  ├─ devops-backend-mcp
  ├─ GitHub MCP (read-only)
  ├─ CloudWatch MCP (read-only)
  └─ Datadog MCP (optional fallback)
```

Key design choices:

- all mutating actions go through `devops-backend-mcp`
- external MCP servers are evidence sources only
- skill logic owns investigation order and correlation workflow
- approval tokens are required before execution of mutating actions

## Quick Start

1. Ensure `uv`, `docker`, and client prerequisites are installed.
2. Export required environment variables:

```bash
export AWS_PROFILE=default
export AWS_REGION=ap-northeast-2
export GITHUB_PERSONAL_ACCESS_TOKEN=github_pat_xxx
```

3. Run the preflight check:

```bash
python3 scripts/mcp_preflight.py
```

4. Follow the client-specific setup guide in
   [docs/mcp-setup.md](docs/mcp-setup.md).

## Status

This repository is currently at the MVP integration stage:

- backend and skill wiring are implemented
- Claude Code and Codex project integration are working
- cross-MCP live validation is in progress
- optional host-layer model adapter work is intentionally left for post-MVP

## Notes

This repository focuses on the MCP backend + skill architecture itself.
Additional private experiments, including alternative LLM integration work, may
exist outside this repository and are not represented here unless explicitly
added later.
