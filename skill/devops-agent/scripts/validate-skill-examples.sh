#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
VALIDATOR="/Users/esc/.codex/skills/.system/skill-creator/scripts/quick_validate.py"

required_files=(
  "SKILL.md"
  "agents/openai.yaml"
  "references/incident-workflows.md"
  "references/rollback-playbook.md"
  "references/github-actions-triage.md"
  "references/report-guidelines.md"
  "references/safety-rules.md"
)

python3 "${VALIDATOR}" "${SKILL_DIR}"

for relative_path in "${required_files[@]}"; do
  if [[ ! -f "${SKILL_DIR}/${relative_path}" ]]; then
    echo "missing required file: ${relative_path}" >&2
    exit 1
  fi
done

grep -q "collect_runtime_incident_snapshot" "${SKILL_DIR}/SKILL.md"
grep -q "approval_token" "${SKILL_DIR}/SKILL.md"
grep -q "plan_rollout_undo" "${SKILL_DIR}/references/rollback-playbook.md"
grep -q "read-only investigation" "${SKILL_DIR}/references/safety-rules.md"

echo "skill validation checks passed"
