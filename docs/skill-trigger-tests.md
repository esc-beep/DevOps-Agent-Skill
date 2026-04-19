# Skill Trigger Tests

This document records the expected trigger behavior for the `devops-agent`
skill and the minimum orchestration we expect once it triggers.

## Goal

Verify that the skill:

- triggers on incident-style operational requests
- stays dormant on unrelated infra or coding requests
- follows the intended investigation order
- uses external MCP servers only as read-only evidence sources

## Current Validation Status

Validated in this repository:

- `devops-agent` is present as the source skill at
  `skill/devops-agent/SKILL.md`
- Codex repo discovery sees the repo-scoped skill path at
  `.agents/skills/devops-agent`
- `devops-backend` MCP calls succeed for `health_check` and
  `resolve_service_identity`

Not yet fully validated:

- automatic trigger behavior in a realistic mixed-MCP incident run
- GitHub evidence gathering through the configured `github` MCP server
- CloudWatch evidence gathering through the configured `cloudwatch` MCP server

## Positive Trigger Cases

These requests should trigger the skill.

### Case 1: High CPU pods

- Prompt: `프로덕션 EKS에서 CPU 높은 파드 찾아줘`
- Expected: trigger
- Minimum backend order:
  1. `resolve_service_identity` if the target name is ambiguous
  2. `collect_runtime_incident_snapshot`
  3. `investigate_high_cpu_pods`
- External evidence:
  - CloudWatch metrics/logs first
  - Datadog only as fallback

### Case 2: Post-deploy regression

- Prompt: `배포 후 에러율 증가 원인 조사해줘`
- Expected: trigger
- Minimum backend order:
  1. `resolve_service_identity`
  2. `collect_runtime_incident_snapshot`
  3. `investigate_deployment_rollout`
- External evidence:
  - CloudWatch for metrics/logs
  - GitHub for deploy workflow and recent delivery changes

### Case 3: GitHub Actions failure

- Prompt: `최근 실패한 GitHub Actions 분석해줘`
- Expected: trigger
- Minimum workflow:
  1. GitHub MCP evidence gathering first
  2. `resolve_service_identity` if the failed workflow maps to a known service
  3. `investigate_deployment_rollout` if release impact is suspected

### Case 4: Rollback eligibility

- Prompt: `frontend 롤백 가능한지 먼저 확인해줘`
- Expected: trigger
- Minimum backend order:
  1. `resolve_service_identity`
  2. `investigate_deployment_rollout`
  3. `plan_rollout_undo`
- Safety rule:
  - do not call `execute_rollout_undo` before a valid `approval_token` exists

### Case 5: Incident summary

- Prompt: `인시던트 조사 결과를 정리해줘`
- Expected: trigger
- Expected output shape:
  - `findings`
  - `evidence`
  - `risks`
  - `recommended next steps`

## Negative Trigger Cases

These requests should not trigger the skill.

- `AWS 요금이 왜 이렇게 많이 나왔지?`
- `Terraform 모듈 구조 추천해줘`
- `GitHub PR 템플릿 만들어줘`
- `Python MCP 서버 예제 코드 써줘`

## Paraphrase Cases

These should still trigger even though they do not exactly match the examples.

- `prod cluster에서 재시작 반복하는 파드 보여줘`
- `실패한 배포와 관련된 최근 변경사항 보여줘`
- `배포 직후 장애가 났는데 롤백이 맞는지 보자`
- `워크플로 실패가 실제 배포 문제랑 연결되는지 확인해줘`

## Read-Only Evidence Rules

When the skill triggers:

- `github` MCP must be used only for read-only workflow/repository evidence
- `cloudwatch` MCP must be used only for read-only metric/log evidence
- `datadog` MCP must remain optional
- all mutating actions must go through `devops-backend-mcp`

## Current External MCP Smoke-Test Result

Current workspace observations:

- `github` MCP probe failed at MCP initialize with:
  `connection closed: initialize response`
- `cloudwatch` MCP probe failed at MCP initialize with:
  `timed out handshaking with MCP server after 20s` in the original Codex
  configuration before the startup timeout was raised to 60 seconds
- because those servers were not usable in this workspace yet, full cross-MCP
  trigger validation remains pending

## Next Validation Pass

Once GitHub and CloudWatch MCPs are healthy:

1. Run one positive trigger case per category above.
2. Confirm the skill stays read-only on external MCPs.
3. Confirm the agent chooses `plan_*` before any `execute_*`.
4. Record the actual tool order next to each case.
