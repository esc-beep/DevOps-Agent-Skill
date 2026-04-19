# Incident Workflows

Use this reference when the symptom is already known and you need a short,
repeatable investigation path.

## High CPU Or Saturation

1. Resolve the service and environment with `resolve_service_identity` if the
   target name may be an alias.
2. Capture broad runtime state with `collect_runtime_incident_snapshot`.
3. Run `investigate_high_cpu_pods` to identify the hottest pods and recent
   workload events.
4. Correlate with CloudWatch metrics and logs. Use Datadog only if CloudWatch
   is unavailable or if an extra signal helps confirm the pattern.
5. Check recent rollout or image changes if CPU spiked near a deployment.
6. Recommend `plan_scale_deployment` only when saturation is sustained and no
   stronger evidence points to a bad release, configuration issue, or runaway
   dependency.

## CrashLoopBackOff Or Repeated Restarts

1. Start with `collect_runtime_incident_snapshot`.
2. Run `investigate_deployment_rollout` to inspect rollout health, unavailable
   replicas, and warning events.
3. Read recent logs from CloudWatch or Datadog to classify the failure:
   startup exception, missing config, readiness failure, OOM, or dependency
   timeout.
4. Check recent changes in GitHub if the loop started soon after a release.
5. Avoid scaling as the first answer when pods are crashing on startup.
6. Prefer rollback planning if the issue started after a rollout and the
   previous revision was healthy.

## 5xx Increase Or User-Facing Error Spike

1. Confirm the time window and affected service.
2. Use CloudWatch metrics first to confirm whether latency, error rate, or
   saturation moved at the same time.
3. Run `collect_runtime_incident_snapshot` and then
   `investigate_deployment_rollout` if the service depends on Kubernetes.
4. Check events and workload availability before assuming an application bug.
5. Inspect recent GitHub workflows, deploy jobs, and merged changes when the
   spike begins near a release.
6. Recommend rollback only when the timing and evidence align with a recent
   deployment change.

## Post-Deploy Regression

1. Treat the rollout itself as a first-class suspect.
2. Run `investigate_deployment_rollout` and inspect event history.
3. Compare the current revision with recent GitHub workflow output and release
   metadata.
4. Look for image, config, migration, or dependency changes before acting.
5. Read [rollback-playbook.md](rollback-playbook.md) before recommending
   `plan_rollout_undo`.

## GitHub Actions Failure With Possible Runtime Impact

1. Identify the failing workflow, job, and step.
2. Classify the failure with
   [github-actions-triage.md](github-actions-triage.md).
3. Decide whether the failure blocked a rollout, produced a broken artifact, or
   is unrelated to production symptoms.
4. Correlate with runtime evidence before recommending cluster changes.
