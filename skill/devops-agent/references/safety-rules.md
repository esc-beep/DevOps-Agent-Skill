# Safety Rules

Use this reference before any mutating action and whenever the target or impact
is unclear.

## Non-Negotiable Rules

- Start with read-only investigation.
- Do not mutate state when the service, environment, cluster, namespace, or
  deployment is ambiguous.
- Prefer the smallest reversible action that could plausibly mitigate the
  symptom.
- Do not use GitHub, CloudWatch, or Datadog MCPs for state-changing operations
  in this workflow.
- Do not call any `execute_*` tool without a fresh matching `approval_token`
  from the corresponding `plan_*` tool.

## Action Gate

1. Gather enough evidence to justify an action.
2. Explain reason, expected effect, and blast radius.
3. Run the matching `plan_*` tool.
4. Verify the plan output matches the intended target and parameters.
5. Run the matching `execute_*` tool with the exact approved scope.
6. Validate whether the symptom improved after the action.

## Escalate Instead Of Acting When

- The failure domain is still unclear.
- The planned action could affect the wrong workload or environment.
- The previous healthy state is unknown.
- The user asks for a larger action than the evidence supports.

## Post-Action Discipline

- Re-check the original symptom, not just the action status.
- State whether evidence improved, stayed flat, or worsened.
- Keep the next step conservative if the first action does not clearly help.
