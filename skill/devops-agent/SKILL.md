---
name: devops-agent
description: Investigate Kubernetes, AWS, and GitHub operational issues with a structured DevOps workflow. Use when Codex needs to triage runtime incidents, inspect unhealthy EKS workloads, analyze failed deployments or GitHub Actions runs, gather evidence across metrics, logs, events, and recent changes, evaluate rollback or scaling options, or prepare concise incident summaries before safe remediation.
---

# DevOps Agent

## Overview

Investigate operational issues with read-only evidence gathering first, then
propose the smallest safe remediation. Use `devops-backend-mcp` for AWS and
Kubernetes investigation plus all mutating actions, and use GitHub, CloudWatch,
and optional Datadog MCPs only to collect supporting evidence.

## Operating Rules

- Start with read-only investigation.
- Follow `metrics -> logs -> events -> recent changes -> remediation options`
  unless the user gives a stronger constraint.
- Clarify the service, environment, cluster, namespace, or deployment before
  acting when the target is ambiguous.
- Prefer the smallest intervention that could plausibly mitigate the issue.
- Explain the reason, expected effect, and blast radius before any mutating
  action.
- Treat GitHub, CloudWatch, and Datadog as evidence sources; do not use them
  for state-changing operations in this workflow.
- Use `execute_*` tools only immediately after the matching `plan_*` tool
  returns an `approval_token`.
- Separate confirmed facts, hypotheses, risks, and next steps in every
  summary.
- Avoid claiming the incident is resolved unless post-action evidence shows the
  relevant symptom improved.

## Workflow

1. Resolve the target. Use `resolve_service_identity` if the user's service or
   environment names may map to catalog aliases.
2. Capture an initial snapshot. Use `collect_runtime_incident_snapshot` to
   anchor the investigation in AWS and Kubernetes runtime state.
3. Narrow the failure domain. Choose the next path based on the strongest
   symptom.
   - High CPU, saturation, or noisy pods: read
     [incident-workflows.md](references/incident-workflows.md) and prefer
     `investigate_high_cpu_pods`.
   - Rollout degradation, unavailable replicas, or failed deployment: read
     [incident-workflows.md](references/incident-workflows.md) and prefer
     `investigate_deployment_rollout`.
   - CI or deployment pipeline suspicion: read
     [github-actions-triage.md](references/github-actions-triage.md).
4. Correlate external evidence. Pull metrics and logs from CloudWatch first and
   use Datadog only as an optional fallback or corroborating source. Check
   GitHub workflows and recent delivery changes when symptoms align with a
   release or automation failure.
5. Decide whether to act. If evidence supports a safe action, read
   [safety-rules.md](references/safety-rules.md) and the relevant scenario
   playbook before proposing a plan.
6. Summarize clearly. Present findings in the format from
   [report-guidelines.md](references/report-guidelines.md).

## Tool Strategy

### Investigation tools

- Use `collect_runtime_incident_snapshot` for broad context before drilling in.
- Use `investigate_high_cpu_pods` for workload-level CPU saturation and noisy
  pod identification.
- Use `investigate_deployment_rollout` for rollout health, pod availability,
  and event correlation.
- Use `resolve_service_identity` whenever service names, namespaces, or
  environments may be aliases.

### Action tools

- Use `plan_scale_deployment` only after evidence shows sustained capacity
  pressure or a clearly underprovisioned deployment.
- Use `plan_rollout_undo` only after evidence links the regression to a recent
  rollout or image revision.
- Reuse the exact approved target and parameters returned by the plan step when
  calling the matching `execute_*` tool.
- Stop if the plan output or approval scope does not match the user's stated
  target.

## Scenario Guides

- Read [incident-workflows.md](references/incident-workflows.md) for CPU spikes,
  CrashLoopBackOff, 5xx increases, and post-deploy regressions.
- Read [rollback-playbook.md](references/rollback-playbook.md) before any
  rollback recommendation or `plan_rollout_undo` call.
- Read [github-actions-triage.md](references/github-actions-triage.md) when a
  failed GitHub Actions run may explain the incident or block recovery.
- Read [report-guidelines.md](references/report-guidelines.md) when the user
  asks for a handoff, incident note, or report-ready summary.
- Read [safety-rules.md](references/safety-rules.md) before any mutating action
  or when the target or risk is unclear.

## Response Shape

Use this structure unless the user explicitly asks for something else:

- `findings`: confirmed observations and strongest hypotheses
- `evidence`: metrics, logs, events, workflow failures, or rollout details that
  support the findings
- `risks`: uncertainty, blast radius, and what could make the situation worse
- `recommended next steps`: read-only follow-ups first, then the smallest safe
  action if warranted

## Trigger Examples

Trigger on requests such as:

- "프로덕션 EKS에서 CPU 높은 파드 찾아줘"
- "배포 후 에러율 증가 원인 조사해줘"
- "최근 실패한 GitHub Actions 분석해줘"
- "frontend 롤백 가능한지 먼저 확인해줘"
- "인시던트 조사 결과를 정리해줘"

Do not trigger for general cost analysis, Terraform design advice, or unrelated
GitHub authoring tasks.
