# GitHub Actions Triage

Use this reference when a failed workflow may explain a bad release, blocked
deployment, or missing artifact.

## Classification

- `lint` or `unit-test`: Usually blocks delivery but rarely explains a runtime
  regression unless a bad artifact bypassed policy.
- `build` or `package`: Suspect broken dependencies, compiler changes, or bad
  environment assumptions.
- `image-push` or `artifact-publish`: Suspect missing or stale runtime image if
  deployment references a tag that was not produced correctly.
- `deploy`: Suspect rollout interruption, partial apply, bad manifest, or
  environment mismatch.
- `credential` or `permission`: Suspect expired token, cloud auth drift, or
  secret rotation issues.
- `quota`, `rate-limit`, or `timeout`: Suspect transient provider pressure or
  infrastructure bottleneck.

## Investigation Sequence

1. Identify the failing workflow, job, and exact step.
2. Extract the shortest error snippet that explains the failure class.
3. Decide whether the failure prevented deployment, produced a broken artifact,
   or is unrelated to the runtime symptom.
4. Compare the failure time to the incident start time.
5. Check runtime state with `collect_runtime_incident_snapshot` if the workflow
   appears connected to production impact.
6. Check `investigate_deployment_rollout` when the workflow controls rollout or
   image promotion.

## Correlation Rules

- Treat a failed deploy workflow plus degraded rollout health as strong evidence
  of release-related impact.
- Treat a failed test workflow without a production rollout as weak evidence for
  a live incident.
- Treat credential and environment mismatch failures as possible root causes for
  missing deploys, broken rollouts, or stale versions.
- Treat retried or flaky jobs carefully; do not overfit to a single transient
  failure without supporting runtime evidence.
