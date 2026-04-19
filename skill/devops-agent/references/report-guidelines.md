# Report Guidelines

Use this reference when the user wants a handoff note, incident summary, or
report-ready output.

## Default Layout

- `findings`: State confirmed observations first, then clearly label the
  strongest hypothesis.
- `evidence`: Include only the most decision-relevant metrics, logs, events,
  rollout facts, or workflow failures.
- `risks`: State uncertainty, blast radius, and what is still unverified.
- `recommended next steps`: Prefer read-only follow-up steps first, then the
  smallest safe action if warranted.

## Writing Rules

- Distinguish facts from inference.
- Use absolute times when a time relationship matters.
- Avoid replaying every tool call; summarize only the evidence that changes the
  decision.
- Avoid saying "resolved" unless validation after action supports it.
- Prefer concise statements over long chronological narration.

## Compact Example

- `findings`: The `frontend` deployment in `prod` degraded immediately after the
  latest rollout. The previous revision is the leading mitigation candidate.
- `evidence`: Warning events increased, unavailable replicas stayed elevated,
  and GitHub deploy workflow `deploy-frontend` failed during the same window.
- `risks`: The issue could still involve a dependency or config regression not
  fixed by rollback.
- `recommended next steps`: Verify rollback eligibility, run
  `plan_rollout_undo`, then re-check rollout health and error rate after any
  approved action.
