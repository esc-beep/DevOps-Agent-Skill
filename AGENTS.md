# Repository Guidance

This repository builds a DevOps investigation and remediation workflow as:

- `devops-backend-mcp/` for deterministic MCP tools and safety enforcement
- `skill/devops-agent/` for investigation playbooks and remediation guidance
- `docs/mcp-setup.md` for client setup in Claude Code and Codex

## Working Rules

- Treat `devops-backend-mcp` as the only mutating control plane in the MVP.
- Treat GitHub, CloudWatch, and Datadog MCP servers as evidence sources only.
- Follow the `plan_* -> approval_token -> execute_*` sequence for any scale or
  rollback action.
- Prefer the repository skill `devops-agent` for incident-style requests.
- Keep the skill source of truth in `skill/devops-agent/`; the repo-scoped
  skill path should only point at it.

## Useful Files

- `plan.md`
- `docs/mcp-setup.md`
- `config/service-catalog.yaml`
- `skill/devops-agent/SKILL.md`

## Verification

- Backend tests:
  `PYTHONPATH=devops-backend-mcp python3 -m unittest discover -s devops-backend-mcp/tests -v`
- Backend import sanity:
  `python3 -m compileall devops-backend-mcp/devops_backend`

## Codex Hints

- Repository instructions should come from this `AGENTS.md`.
- Repository skill discovery should come from `.agents/skills/devops-agent`.
- If the skill does not appear in Codex, restart Codex and check `/skills`.
