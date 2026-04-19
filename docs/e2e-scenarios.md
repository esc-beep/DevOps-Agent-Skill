# End-to-End Scenarios

This document defines the minimum end-to-end scenarios for the MVP. Each
scenario describes the user request, required preconditions, expected tool
order, and the evidence we expect to collect.

## Scenario 1: Service Identity Resolution

- User request: `frontend prod 대상 서비스 정보부터 확인해줘`
- Preconditions:
  - `devops-backend` MCP available
  - `config/service-catalog.yaml` contains `frontend` for `prod`
- Expected tool order:
  1. `resolve_service_identity`
- Expected evidence:
  - resolved Kubernetes target
  - GitHub repository/workflow metadata from the service catalog
- Current status:
  - validated in Codex smoke test

## Scenario 2: Rollout Investigation

- User request: `frontend 배포 상태를 조사해줘`
- Preconditions:
  - service catalog resolution works
  - kubeconfig for the target cluster is available
- Expected tool order:
  1. `resolve_service_identity`
  2. `collect_runtime_incident_snapshot`
  3. `investigate_deployment_rollout`
- Expected evidence:
  - rollout status
  - workload events
  - recommended next steps
- Current status:
  - backend tool available
  - real kubeconfig validation pending

## Scenario 3: High CPU Investigation

- User request: `frontend에서 CPU 높은 파드 찾아줘`
- Preconditions:
  - service catalog resolution works
  - kubeconfig and pod metrics access are available
- Expected tool order:
  1. `resolve_service_identity`
  2. `collect_runtime_incident_snapshot`
  3. `investigate_high_cpu_pods`
  4. CloudWatch metric/log evidence if available
- Expected evidence:
  - hot pod summary
  - workload events
  - correlated metric/log evidence
- Current status:
  - backend tool available
  - real pod metrics validation pending

## Scenario 4: Rollback Planning

- User request: `frontend 롤백 가능한지 먼저 확인해줘`
- Preconditions:
  - rollout investigation evidence suggests a release-related regression
  - rollout history exists
- Expected tool order:
  1. `resolve_service_identity`
  2. `investigate_deployment_rollout`
  3. `plan_rollout_undo`
- Expected evidence:
  - rollout history
  - selected target revision
  - `approval_token`
- Current status:
  - backend logic validated in unit tests
  - live rollout-history validation pending

## Scenario 5: GitHub Actions Correlation

- User request: `최근 실패한 GitHub Actions가 배포 문제와 연결되는지 확인해줘`
- Preconditions:
  - `github` MCP starts successfully
  - repository/workflow access is configured
- Expected tool order:
  1. GitHub MCP read-only query for recent failed workflows
  2. `resolve_service_identity`
  3. `investigate_deployment_rollout` if release impact is suspected
- Expected evidence:
  - failed workflow/job/step summary
  - timing correlation against rollout state
- Current status:
  - blocked by GitHub MCP initialize failure in current workspace

## Scenario 6: CloudWatch Correlation

- User request: `배포 이후 에러율과 로그를 같이 확인해줘`
- Preconditions:
  - `cloudwatch` MCP starts successfully
  - AWS credentials are available
- Expected tool order:
  1. `resolve_service_identity`
  2. `collect_runtime_incident_snapshot`
  3. CloudWatch MCP query for metrics and logs
  4. `investigate_deployment_rollout`
- Expected evidence:
  - relevant metrics
  - log highlights
  - rollout timing correlation
- Current status:
  - blocked by CloudWatch MCP handshake timeout in current workspace

## Scenario 7: Optional Datadog Fallback

- User request: `CloudWatch 말고 Datadog 지표도 같이 보자`
- Preconditions:
  - Datadog MCP configured for the user
  - read-only identity available
- Expected tool order:
  1. normal backend investigation path
  2. CloudWatch first if available
  3. Datadog only as corroborating or fallback evidence
- Expected evidence:
  - secondary metric/log/trace confirmation
- Current status:
  - not enabled in the shared project path

## Blocker Summary

Current workspace blockers observed during smoke tests:

- `github` MCP:
  - initialize handshake closes before a usable MCP surface appears
- `cloudwatch` MCP:
  - initialize handshake times out under the original 20-second Codex timeout
  - no `AWS_PROFILE` or `AWS_REGION` were set in the shell during the test
- direct external evidence paths are therefore pending environment setup

## Exit Criteria For This Phase

Treat the cross-MCP orchestration phase as complete when:

1. `github` MCP can answer one read-only repository/workflow probe.
2. `cloudwatch` MCP can answer one read-only metrics or logs probe.
3. One scenario above is executed end to end with both backend and external
   evidence.
4. Observed tool order matches the intended skill workflow closely enough to be
   reused in prompts and docs.
