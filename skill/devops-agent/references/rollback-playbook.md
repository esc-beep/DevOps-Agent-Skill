# Rollback Playbook

Use this reference before recommending or executing any rollback.

## Recommend Rollback When

- A regression begins shortly after a deployment or image revision change.
- `investigate_deployment_rollout` shows degraded rollout health or warning
  events that align with the release window.
- Logs or metrics suggest application or configuration regression rather than
  underlying cluster capacity exhaustion.
- A previously healthy revision exists and the blast radius of reverting is
  smaller than leaving the bad revision in place.

## Avoid Rollback When

- The target deployment or environment is ambiguous.
- The incident is better explained by infrastructure exhaustion, upstream
  dependency failure, or external service outage.
- The latest rollout includes irreversible schema or contract changes and you
  have no evidence the previous revision can run safely.
- You have not checked whether the previous revision was healthy.

## Preflight Checklist

- Confirm the service, environment, cluster, namespace, and deployment.
- Confirm the symptom started after a recent rollout.
- Confirm the previous revision exists in rollout history.
- Confirm the user understands expected effect and possible impact.
- Run `plan_rollout_undo` and inspect the returned target, revision, and
  `approval_token`.

## Rollback Sequence

1. Gather evidence that ties the regression to the rollout.
2. Run `plan_rollout_undo`.
3. Summarize why rollback is appropriate, what revision will be restored, and
   what the blast radius is.
4. Call `execute_rollout_undo` only with the exact approved parameters and
   token from the plan step.
5. Re-check rollout health and the original symptom after the action.

## Post-Action Validation

- Confirm rollout status improves.
- Confirm the user-facing symptom improves or stops worsening.
- State clearly whether the rollback mitigated the incident or only reduced the
  probability of the current hypothesis.
