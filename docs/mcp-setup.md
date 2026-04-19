# MCP Setup Guide

This repository supports both Claude Code and Codex as MCP-capable clients.

This guide explains how to wire `devops-backend-mcp`, the `devops-agent`
skill, and the supporting official MCP servers together for the MVP described
in [plan.md](../plan.md).

The goal is to keep the boundary simple:

- `devops-backend-mcp`: the only server allowed to execute mutating DevOps
  actions
- GitHub MCP: read-only workflow and recent-change evidence
- CloudWatch MCP: read-only metrics, alarms, and logs
- Datadog MCP: optional read-only fallback evidence source

## Client Split

Use the client-native configuration file for each surface:

- Claude Code: project-scoped `.mcp.json`
- Claude Code: project-scoped skills in `.claude/skills/`
- Codex: project-scoped `.codex/config.toml` or user-scoped
  `~/.codex/config.toml`
- Shared repo guidance for Codex: repository `AGENTS.md`
- Shared repo skill for Codex: `.agents/skills/devops-agent`

Use these example files:

- Claude Code: [project.mcp.example.json](examples/project.mcp.example.json)
- Codex: [codex.config.example.toml](examples/codex.config.example.toml)
- Shared environment variables: [mcp.env.example](examples/mcp.env.example)

## Verified Smoke-Test Status

These checks were run from this repository on April 19, 2026.

Verified working:

- `devops-backend` starts through the documented `uv run --project ... fastmcp run ...` command path
- Codex can call `devops-backend/health_check`
- Codex can call `devops-backend/resolve_service_identity` for
  `service_name=frontend`, `environment=prod`
- FastMCP can enumerate the backend tool surface from the same command path the
  clients use

Observed blockers in this workspace:

- `github`: MCP startup fails during initialization with
  `connection closed: initialize response`
- `cloudwatch`: MCP startup times out during initialization with
  `timed out handshaking with MCP server after 20s`
- shell environment at test time did not have `AWS_PROFILE`, `AWS_REGION`, or
  `GITHUB_PERSONAL_ACCESS_TOKEN` set

Because CloudWatch timed out during a cold `uvx` startup, the Codex example now
uses a longer `startup_timeout_sec = 60`.

## Recommended Topology

Use this split for the MVP:

- Project-scoped `.mcp.json`: `devops-backend`, `cloudwatch`, and optionally
  `github` if your team agrees on a shared read-only GitHub setup
- Project-scoped `.codex/config.toml`: the Codex equivalent of the same MCP
  topology
- User-scoped or local-scoped setup: personal tokens, OAuth login state, and
  optional Datadog access
- `skill/devops-agent/`: orchestration and workflow guidance only, never direct
  credentials or server configuration

Do not put literal secrets in shared client configuration. Claude Code supports
environment variable expansion in project-scoped `.mcp.json`, and Codex
supports forwarding environment variables or binding headers from
`config.toml`, so keep shared config secret-free and load credentials from the
shell environment instead.

## Prerequisites

- Python 3.11+
- `uv` available on `PATH`
- AWS credentials configured for the target account
- Local kubeconfig access for the target EKS cluster contexts
- Docker if you want the preferred read-only local GitHub MCP setup
- GitHub PAT with least-privilege read scopes if you enable GitHub MCP
- Optional Datadog access with a dedicated identity that has `MCP Read` only

Use [mcp.env.example](examples/mcp.env.example) as a starting point for local
environment variables.

## MCP Preflight

Before bring-up, run the repository preflight checker from the repo root:

```bash
python3 scripts/mcp_preflight.py
```

For machine-readable output:

```bash
python3 scripts/mcp_preflight.py --json
```

This checker verifies:

- required shared files such as `.mcp.json`, `.codex/config.toml`, `AGENTS.md`,
  and `skill/devops-agent/SKILL.md`
- the project-scoped Claude Code skill link at `.claude/skills/devops-agent`
- the repo-scoped Codex skill link at `.agents/skills/devops-agent`
- local command availability for `uv`, `codex`, and optional `docker`
- whether the shared MCP topology is aligned across Claude Code and Codex for
  `devops-backend`, `cloudwatch`, and `github`
- whether GitHub MCP is still explicitly read-only with the `actions` toolset
  in both client configs
- whether `GITHUB_PERSONAL_ACCESS_TOKEN`, `AWS_PROFILE`, and `AWS_REGION` are
  present when the configured MCP topology requires them
- whether Codex's CloudWatch `startup_timeout_sec` is set to at least 60

Current verified output in this workspace is `warning`, not `error`: all
required files and commands are present, while the remaining warnings are the
missing environment variables for GitHub and CloudWatch.

## Shared Project Examples

Copy [project.mcp.example.json](examples/project.mcp.example.json) to the
project root as `.mcp.json`, then adjust only the values your environment needs.

For Codex, copy [codex.config.example.toml](examples/codex.config.example.toml)
to `.codex/config.toml` in the repository root, or merge the relevant
`[mcp_servers.*]` tables into `~/.codex/config.toml`.

The shared example intentionally includes:

- `devops-backend`: local stdio server started from this repository
- `cloudwatch`: local stdio server using AWS Labs' CloudWatch MCP server
- `github`: local Docker-based official GitHub MCP server forced into
  read-only mode with the `actions` toolset enabled

The shared example intentionally does not include Datadog because the Datadog
MCP server is optional, preview-gated, and often authenticated per-user.

## Current Workspace Blockers

Before expecting GitHub or CloudWatch evidence gathering to work in this exact
workspace, address these preconditions:

- run `python3 scripts/mcp_preflight.py` and confirm only expected warnings
  remain
- export `GITHUB_PERSONAL_ACCESS_TOKEN` for the local GitHub MCP container path
- export `AWS_PROFILE` and `AWS_REGION` for the CloudWatch MCP path
- re-run `/mcp` after environment changes so the client restarts the servers
- if CloudWatch still times out on first startup, keep the longer Codex startup
  timeout and retry after the initial `uvx` install completes

## Codex Discovery

Codex uses two repository-native discovery paths that are worth wiring up:

- `AGENTS.md` in the repository root for project-level working guidance
- `.agents/skills/` for repository-scoped skills

This repository uses both:

- `AGENTS.md` points Codex at the backend, setup docs, and safe action
  boundaries
- `.agents/skills/devops-agent` points at the same skill source used elsewhere

That means Codex can discover the `devops-agent` workflow without copying the
skill into a personal directory first.

## Server Notes

### 1. devops-backend-mcp

Use a local stdio server for the custom backend.

The shared example starts it with:

```bash
uv run --project devops-backend-mcp \
  fastmcp run devops-backend-mcp/devops_backend/server.py:create_server \
  --project devops-backend-mcp
```

Why this shape:

- `uv run --project ...` resolves dependencies from `devops-backend-mcp`
- `fastmcp run ...:create_server` follows the current FastMCP factory pattern
- the backend stays local to the same machine as the MCP client

This server is the only place where mutating operations are allowed. Even here,
mutating actions still require the `plan_* -> approval_token -> execute_*`
sequence enforced by the backend itself.

### 2. CloudWatch MCP

Use the AWS Labs CloudWatch MCP server as a local stdio server. AWS documents
that this server must run on the same host as the LLM client.

The shared example uses:

```bash
uvx awslabs.cloudwatch-mcp-server@latest
```

Recommended environment:

- `AWS_PROFILE`
- `AWS_REGION`
- `FASTMCP_LOG_LEVEL=ERROR`

For Codex, prefer a longer startup timeout than the backend server uses because
`uvx` cold start and dependency resolution can exceed 20 seconds on first run.

Use CloudWatch as the primary external evidence source for:

- metrics
- alarms
- log analysis

### 3. GitHub MCP

For the MVP, prefer the local official GitHub MCP server in read-only mode.
This is the cleanest way to keep the tool surface aligned with the plan.

The shared example runs the official Docker image with:

- `GITHUB_READ_ONLY=1`
- `GITHUB_TOOLSETS=default,actions`

That gives the agent repository and GitHub Actions visibility without exposing
write tools. It matches the MVP policy better than the remote HTTP server,
which is easier to connect but does not itself express the same explicit
read-only contract in the recommended setup path.

If you need the remote GitHub MCP server later, keep it user-scoped and use a
least-privilege PAT or OAuth flow instead of committing it to `.mcp.json`.

In this workspace's smoke test, the local GitHub MCP process closed during MCP
initialize. Given that `GITHUB_PERSONAL_ACCESS_TOKEN` was unset, treat token
configuration as the first thing to fix before deeper debugging.

### 4. Datadog MCP (Optional)

Datadog is an optional fallback evidence source, not part of the minimum path.

Only enable it when all of the following are true:

- your org has Datadog MCP access enabled
- preview usage is acceptable for the environment
- you can use a dedicated identity with `MCP Read` only

Recommended first URL when using remote HTTP:

```text
https://mcp.${DD_SITE:-datadoghq.com}/api/unstable/mcp-server/mcp?toolsets=core
```

Start with `toolsets=core` only. Add `software-delivery` later only if you
really need Datadog CI Visibility in the incident workflow.

Prefer user-scoped setup for Datadog so OAuth or API-key auth remains personal
and does not create noisy shared project prompts for teammates who do not have
access.

## Claude Code Bring-Up

Once `.mcp.json` is in place:

1. Run `python3 scripts/mcp_preflight.py` from the repository root.
2. Confirm the project skill exists at `.claude/skills/devops-agent`.
3. Start Claude Code in this repository.
4. If `.claude/skills/` was created during an already-running session, restart Claude Code so the new top-level skill directory is watched.
5. Run `/mcp` and confirm all configured servers show up.
6. Authenticate any remote HTTP servers that require OAuth.
7. Approve the project-scoped servers the first time Claude Code asks.
8. Run these smoke prompts in order:

```text
Run health_check from devops-backend.
Resolve service identity for frontend in prod.
Collect a runtime incident snapshot for frontend in prod.
Investigate deployment rollout for frontend in prod.
```

Expected MVP behavior today:

- `health_check` should succeed when the backend starts correctly
- identity resolution should succeed against `config/service-catalog.yaml`
- the `devops-agent` skill should be invokable as `/devops-agent`
- live Kubernetes investigation requires valid kubeconfig and installed
  dependencies
- CloudWatch, GitHub, and Datadog evidence paths depend on local credentials
  and external server availability

## Codex Bring-Up

Once `.codex/config.toml` is in place:

1. Run `python3 scripts/mcp_preflight.py` from the repository root.
2. Start Codex in this repository root.
3. Run `/mcp` and confirm all configured servers show up.
4. Run `/skills` or type `$` and confirm `devops-agent` appears in the skill
   picker.
5. Ask Codex to summarize active repository instructions if you want to confirm
   `AGENTS.md` loaded.
6. Run these smoke prompts in order:

```text
Run health_check from devops-backend.
Use $devops-agent to resolve service identity for frontend in prod.
Use $devops-agent to collect a runtime incident snapshot for frontend in prod.
Use $devops-agent to investigate deployment rollout for frontend in prod.
```

Expected MVP behavior today is the same as the Claude Code path, plus:

- repo-level `AGENTS.md` should load automatically
- repo-scoped skills should be available from `.agents/skills`

## Recommended Scope Choices

- `devops-backend`: project scope
- `cloudwatch`: project scope if you only share env placeholders, otherwise
  local scope
- `github`: project scope only for the read-only local Docker setup; otherwise
  user scope
- `datadog`: user scope

Recommended Codex placement:

- use project-scoped `.codex/config.toml` when the team shares the same local
  server topology
- use `~/.codex/config.toml` for personal or secret-bearing servers
- keep repo-shared Codex behavior in `AGENTS.md` and `.agents/skills/`

This follows Claude Code's scope model well:

- project scope creates a shared `.mcp.json` in the repo root
- local and user scopes stay in the user's Claude configuration
- Claude Code asks for approval before using project-scoped servers

Codex differs slightly:

- project-scoped MCP config lives in `.codex/config.toml`
- repository instructions live in `AGENTS.md`
- repository skills live in `.agents/skills/`

Recommended initial Codex timeout values from current smoke tests:

- `devops-backend`: `startup_timeout_sec = 20`
- `cloudwatch`: `startup_timeout_sec = 60`
- `github`: `startup_timeout_sec = 20` is acceptable, but if the server still
  exits during initialize, fix token/config first rather than only increasing
  timeout

## Read/Write Boundary Checklist

Before treating the setup as MVP-compliant, confirm all of the following:

- GitHub MCP is read-only in practice
- CloudWatch MCP is used only for evidence gathering
- Datadog, if present, uses a read-only identity
- only `devops-backend-mcp` can execute scale or rollback actions
- no secret values are committed to `.mcp.json`
- the skill source of truth stays in `skill/devops-agent/`
- Codex repo discovery points at the same skill through `.agents/skills/`

## Known Validation Limits

This repository now includes documented config examples for both clients. In
this workspace, the `codex` CLI was available and its MCP command surface was
checked locally, but the Claude-side CLI was not available and `fastmcp` was
not installed globally. The full live server connection flow was therefore not
executed end to end here. The commands and configuration patterns below were
aligned to the official upstream documentation and local CLI help on April 19,
2026.

The most concrete live evidence currently available is:

- successful `python3 scripts/mcp_preflight.py` execution in this repository
- successful Codex calls to `devops-backend/health_check`
- successful Codex calls to `devops-backend/resolve_service_identity`
- failed GitHub MCP initialize handshake
- failed CloudWatch MCP initialize handshake due startup timeout in the
  original 20-second Codex configuration

## References

- Claude Code MCP docs: <https://code.claude.com/docs/en/mcp>
- Codex MCP docs: <https://developers.openai.com/codex/mcp>
- Codex AGENTS.md docs: <https://developers.openai.com/codex/guides/agents-md>
- Codex skills docs: <https://developers.openai.com/codex/skills>
- GitHub official MCP server: <https://github.com/github/github-mcp-server>
- GitHub toolset docs: <https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp-in-your-ide/configure-toolsets>
- AWS Labs CloudWatch MCP server:
  <https://awslabs.github.io/mcp/servers/cloudwatch-mcp-server>
- Datadog MCP server:
  <https://docs.datadoghq.com/bits_ai/mcp_server/?lang_pref=en>
- Datadog LLM Observability MCP setup examples:
  <https://docs.datadoghq.com/llm_observability/mcp_server>
