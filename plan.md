# DevOps Agent Skill + Tool Backend Implementation Plan

## Context

AWS DevOps Agent나 Datadog AI Agent처럼 자연어로 인프라를 조회·분석·조작할 수 있는 DevOps AI를 구현하되, 전체를 하나의 독립 실행형 에이전트로 만들기보다 **DevOps tool backend + Skill + host layer** 조합으로 설계한다.

이 방식의 목표는 다음과 같다.

- DevOps Agent에 가까운 문제 해결 성능 확보
- Skill이 잘하는 영역인 운영 플레이북, 조사 순서, 안전 규칙 내재화
- backend가 잘하는 영역인 인증, 권한, 검증, 안전 강제, 구조화된 결과 반환 분리
- 특정 모델이나 특정 채팅 표면에 덜 종속적인 구조 확보

핵심 판단은 다음과 같다.

- **Backend**는 실제 시스템 호출과 안전 강제를 담당한다.
- **Skill**은 backend를 어떻게 써야 하는지에 대한 운영 지식과 워크플로를 담당한다.
- **Host layer**는 대화 UX, 확인 프롬프트, 보고서 저장, 세션 관리를 담당한다.

이 구조는 Skill 가이드의 관점에서 가장 자연스럽다. Skill은 "도구 접근 자체"가 아니라 "도구를 올바르게 활용하는 레시피"를 제공해야 하므로, AWS/Kubernetes/GitHub 호출과 safety enforcement는 backend로 내리고, 인시던트 조사 흐름과 운영 원칙은 Skill로 올리는 것이 적절하다.

---

## Product Goal

사용자가 다음과 같은 요청을 했을 때, 일관된 DevOps 운영 플레이북에 따라 읽기 중심 조사부터 시작하고, 필요할 때만 안전하게 조치를 수행하도록 만든다.

- "프로덕션 EKS에서 CPU 높은 파드 찾아줘"
- "최근 실패한 GitHub Actions 워크플로우 원인 분석해줘"
- "배포 직후 에러율이 올라갔는데 원인 좁혀줘"
- "frontend 디플로이먼트 롤백 가능한지 확인해줘"
- "이 조사 결과를 팀에 공유할 리포트로 저장해줘"

최종적으로 제공해야 할 능력은 세 가지다.

1. **Investigation**: AWS, Kubernetes, GitHub 상태를 읽고 상관관계를 찾아 원인 후보를 좁힌다.
2. **Guided Action**: 안전 검증을 통과한 경우에만 scale, restart, rollback 같은 조치를 수행한다.
3. **Reporting**: MVP에서는 조사 과정과 권고사항을 터미널 요약으로 남기고, post-MVP에서는 HTML 리포트까지 확장한다.

---

## Architecture Overview

```text
User
  │
  ▼
Claude Code / Codex
  ├─ Skill: devops-agent (SKILL.md + references/)
  │    └─ operational playbook, investigation workflows, safety language
  │
  ├─ MCP: devops-backend-mcp  ← 직접 구현
  │    ├─ Kubernetes incident tools
  │    ├─ AWS EKS / EC2 investigation tools
  │    ├─ AWS + Kubernetes runtime snapshot
  │    ├─ guided action tools (plan_* / execute_*)
  │    ├─ approval token issuance / revalidation
  │    └─ safety tier enforcement
  │
  ├─ MCP: GitHub official MCP server  ← 읽기 전용으로 연결
  │    └─ workflow, PR, issues (read-only)
  │
  ├─ MCP: AWS Labs CloudWatch MCP server  ← MVP, 읽기 전용
  │    └─ metrics, alarms, log insights (read-only)
  │
  └─ MCP: Datadog MCP server  ← optional fallback, 없어도 조사 흐름 성립
       └─ logs, metrics, traces, incidents (read-only, MVP에서 선택적)

Host Layer (선택적)
  ├─ post-MVP: session history / HTML report persistence
  ├─ post-MVP: model adapter (Upstage Solar 등 OpenAI 호환 모델 연결 시)
  └─ MVP는 Claude Code 또는 Codex + MCP + Skill만으로 운영
```

이 구조에서 중요한 점은 **Skill이 backend의 사용법을 안내하고, backend는 Skill 없이도 안전하게 동작해야 한다**는 것이다. Safety는 Skill 문장에 의존하지 않고 backend에서 강제한다.

**Backend는 MCP Server로 노출된다.** Skill이 tool을 직접 호출하려면 에이전트 클라이언트가 MCP를 통해 tool에 접근할 수 있어야 한다. Python 패키지만으로는 Skill이 backend를 호출할 방법이 없다. 따라서 backend는 MCP server로 구현되고, Claude Code 또는 Codex의 MCP 연결 설정을 통해 Skill에 노출된다. 이 방식은 multi-model 지원(Upstage Solar 등)도 자연스럽게 가능하게 한다.

### Decision Log

이 계획에서 흔들리면 안 되는 결정은 아래와 같다.

1. **외부 공식 MCP 서버는 MVP에서 읽기 전용으로만 연결한다.**
   GitHub, CloudWatch, Datadog MCP는 조사와 증거 수집에만 사용한다. 쓰기, 머지, 이슈 생성, 상태 변경 계열 도구는 MVP에서 열지 않는다.

   - **GitHub, CloudWatch**: MVP 핵심 경로에 포함한다.
   - **Datadog**: MVP에서 optional fallback으로 둔다. Datadog 없이도 CloudWatch + Kubernetes 증거만으로 조사가 성립해야 한다. Datadog이 연결된 경우 보강 증거로 사용한다.

2. **모든 변경성 작업은 `devops-backend-mcp`를 통해서만 실행한다.**
   MVP에서 허용하는 변경성 작업은 scale과 rollout undo로 한정한다. 이 작업들은 custom backend의 safety tier와 approval protocol을 반드시 통과해야 한다. SSM command는 post-MVP 범위다.

3. **Cross-MCP orchestration의 소유자는 Skill이다.**
   GitHub, CloudWatch, Datadog 같은 외부 MCP를 여러 개 묶어 조사 순서를 구성하는 책임은 Skill에 둔다. `devops-backend-mcp`는 AWS + Kubernetes 범위의 high-level investigation과 모든 guided action에 집중한다.

   - `collect_runtime_incident_snapshot`은 AWS + Kubernetes 범위만 수집한다. CloudWatch, Datadog 데이터는 포함하지 않는다.
   - CloudWatch, GitHub, Datadog는 Skill이 필요한 시점에 직접 순차 호출한다.
   - backend가 외부 MCP를 내부에서 호출하는 구조는 만들지 않는다.

4. **Approval은 클라이언트의 confirmation UX에만 의존하지 않는다.**
   `plan_*` 도구가 발급한 `approval_token` 없이는 `execute_*`가 동작하지 않도록 backend가 강제한다. Claude Code의 tool permission prompt나 Codex의 approval policy는 보조 안전장치다.

5. **MVP에는 별도 host layer를 포함하지 않는다.**
   MVP는 Claude Code 또는 Codex + MCP + Skill 조합으로 incident investigation과 guided action까지 제공한다. HTML report persistence와 session history는 post-MVP host 기능으로 분리한다.

---

## Layer Responsibilities

### 1. DevOps Tool Backend

Backend는 실제 실행 엔진이다.

책임:

- AWS 및 Kubernetes 인증과 SDK 호출
- 입력 검증과 대상 확인
- destructive operation 차단 및 safety tier 판정
- 재시도, 타임아웃, 오류 코드 정규화
- 조사 결과를 구조화된 JSON으로 반환
- raw API wrapper보다 상위 수준의 DevOps 작업 단위 제공
- approval token 발급과 실행 시점 재검증

backend는 다음 원칙을 따른다.

- low-level API를 그대로 노출하지 않는다.
- 가능한 한 **incident-grade tools**를 제공한다.
- 모든 action tool은 실행 전 검증 가능한 preflight 정보를 반환하거나 강제한다.
- 결과는 LLM 친화적이되, 사람이 읽어도 되는 구조로 정규화한다.

### 2. Skill

Skill은 운영 플레이북이다.

책임:

- 어떤 요청에서 이 Skill이 트리거되어야 하는지 정의
- 문제 유형별 조사 순서 명시
- read-only 우선, minimal intervention, ambiguity escalation 같은 운영 규칙 명시
- backend 도구와 외부 read-only MCP를 어떤 순서와 기준으로 호출할지 안내
- GitHub / CloudWatch / Datadog 증거를 언제 결합할지 판단
- 결과 요약, 권고사항, 리포트 구성을 어떻게 만들지 안내

Skill은 다음 원칙을 따른다.

- tool access를 대체하지 않는다.
- 긴 설명보다 짧고 강한 워크플로를 제공한다.
- 세부 사례와 플레이북은 `references/`로 분리한다.
- 중요한 검증은 자연어 지시만 두지 말고 backend 강제 규칙과 짝지어 설계한다.

### 3. Host Layer

Host layer는 post-MVP 사용자 경험 계층이다.

책임:

- 세션 히스토리 저장
- HTML 리포트 저장
- 선택적으로 Upstage Solar 같은 별도 모델 어댑터 연결

host는 Skill을 대체하지 않고, backend를 직접 해석하지 않는다. MVP는 Claude Code나 Codex가 제공하는 대화 UX를 사용하고, host는 그 기본 UX가 제공하지 않는 persistence 기능이 필요할 때만 추가한다.

---

## MCP Server 전략

기존 공식 MCP 서버와 직접 구현을 역할에 따라 나눈다.

### Tier A: 기존 공식 서버 사용, 읽기 전용

**MVP 핵심 경로 (필수)**:

| 서비스 | MCP 서버 | 사용 방식 |
|---|---|---|
| GitHub | GitHub official MCP server | read-only — workflow, PR, issues 조회 |
| CloudWatch | AWS Labs CloudWatch MCP server | read-only — metric query, alarm, log insights |

**MVP optional fallback**:

| 서비스 | MCP 서버 | 사용 방식 |
|---|---|---|
| Datadog | Datadog MCP server | read-only — logs, metrics, traces 보강 증거. 없어도 조사 흐름 성립 |

상태 변경 계열 tool은 MVP에서 연결하지 않거나 권한 수준에서 차단한다.

### Tier B: 커뮤니티 서버 참조, 직접 구현 필요

| 서비스 | 참조 서버 | 판단 |
|---|---|---|
| Kubernetes | `containers/kubernetes-mcp-server` (Red Hat) | raw API 수준 — incident-grade tool은 직접 구현 |
| AWS EKS / EC2 운영 | `awslabs/mcp` IaC 서버 | IaC 중심이라 운영 조사에 부족 |

### Tier C: 직접 구현 필수 (devops-backend-mcp)

plan의 핵심 가치인 high-level incident tools은 기존 MCP 서버 어디에도 없다.

- `collect_runtime_incident_snapshot`, `investigate_high_cpu_pods` 등 AWS + Kubernetes 고수준 조사 도구
- `plan_rollout_undo` / `execute_rollout_undo` 같은 guided action 도구
- Safety tier enforcement (TIER_0 / TIER_1 / TIER_2)
- approval token issuance and validation

이것들은 `devops-backend-mcp` 서버로 직접 구현한다.

### MCP 노출 방식을 선택한 이유

- **Skill이 tool을 호출하려면 MCP가 필요하다.** Python 패키지만으로는 Skill이 backend를 호출할 수 없다.
- **Claude Code와 Codex 모두 MCP를 네이티브로 연결할 수 있다.** 각 클라이언트의 설정만 추가하면 Skill이 tool을 쓸 수 있다.
- **Multi-model 지원이 자연스럽다.** MCP는 모델에 무관한 프로토콜이므로 client side(모델)만 교체하면 된다.
- **클라이언트 confirmation UX는 보조 안전장치다.** Claude Code의 tool call permission prompt나 Codex의 approval policy만으로 safety를 완성하지 않고, backend approval token과 함께 사용한다.

---

## Why This Is Better Than a Skill-Only Approach

DevOps Agent를 Skill 하나로만 구현하면 다음 문제가 생긴다.

- AWS/Kubernetes/GitHub 권한과 인증을 Skill이 직접 해결할 수 없다.
- destructive operation 차단을 자연어 규칙에 의존하게 된다.
- 입력 검증, 타임아웃, 재시도, 오류 표준화가 약해진다.
- raw tool을 직접 조합해야 해서 문제 해결 성능이 불안정해진다.

반대로 backend + Skill 조합은 다음 장점을 준다.

- Skill은 조사 전략과 운영 지식에 집중할 수 있다.
- backend가 deterministic validation과 safety enforcement를 담당한다.
- post-MVP host가 persistence 기능을 보완할 수 있다.
- Claude/Codex/별도 OpenAI 호환 모델 등 여러 런타임에 재사용하기 쉽다.

---

## Backend Design

### Design Principles

- raw SDK 함수보다 **고수준 DevOps 업무 단위**를 우선 설계한다.
- 각 도구는 입력, 대상, 권한, 예상 영향 범위를 명확히 갖는다.
- 모든 결과는 `summary`, `evidence`, `recommended_next_steps`, `risk_level` 같은 구조를 가진다.
- action 계열 도구는 가능하면 `plan_*`와 `execute_*`를 분리한다.

예시:

- `plan_rollout_undo`는 rollback 대상, 예상 영향, 사전 확인 항목을 반환한다.
- `execute_rollout_undo`는 확인 토큰과 safety tier 조건을 만족해야만 실제 실행된다.

### Backend Tool Categories

#### A. Runtime Snapshot Tools

AWS + Kubernetes 범위에서 빠르게 현재 상태를 수집하는 도구다.

- `collect_runtime_incident_snapshot`
- `summarize_cluster_health`
- `summarize_ec2_fleet_health`

#### B. AWS Investigation Tools

- `investigate_ec2_instance_health`
- `investigate_eks_cluster_status`

#### C. Kubernetes Investigation Tools

- `investigate_high_cpu_pods`
- `investigate_deployment_rollout`
- `collect_pod_failure_evidence`
- `list_recent_k8s_events`
- `get_pod_log_excerpt`

#### D. Guided Action Tools

MVP 허용 범위:

- `plan_scale_deployment`
- `execute_scale_deployment`
- `plan_rollout_undo`
- `execute_rollout_undo`

post-MVP (SSM은 허용 명령 집합 정책과 감사 로그 없이는 열지 않는다):

- `plan_ssm_command`
- `execute_ssm_command`

**운영 정책**:
- prod 환경에서 허용되는 action: `scale_deployment`, `rollout_undo`
- namespace와 cluster는 모든 action tool에서 명시 필수. 생략 시 backend가 즉시 오류 반환
- replica 변동 폭, rollout history 존재 여부는 execute 전 backend가 검증
- SSM은 post-MVP — 허용 명령 집합(allowlist) 정책과 실행 이유 필드 없이는 open하지 않는다

#### E. Utility Tools

- `validate_service_target`
- `resolve_service_identity`
- `collect_report_inputs`

### Suggested Output Contract

모든 backend 도구는 가능한 한 아래와 비슷한 형태를 따른다.

```json
{
  "status": "ok",
  "summary": "frontend deployment shows 3 pods in CrashLoopBackOff after image update",
  "risk_level": "medium",
  "evidence": [
    {
      "source": "kubernetes",
      "kind": "pod_status",
      "resource": "frontend-6d7c8",
      "details": {
        "namespace": "prod",
        "reason": "CrashLoopBackOff"
      }
    }
  ],
  "recommended_next_steps": [
    "Inspect recent deployment rollout history",
    "Check application logs for startup exceptions"
  ],
  "requires_confirmation": false
}
```

### Safety Model

Safety는 backend가 최종 책임을 진다.

#### Tier Definition

- `TIER_0 READ_ONLY`: 즉시 실행 가능
- `TIER_1 CAUTIOUS`: 영향 범위 표시 후 approval token 필요
- `TIER_2 DANGEROUS`: 명시적 대상, 예상 영향, 확인 토큰 필요

#### Enforcement Rules

- `--read-only` 모드에서는 `TIER_1`과 `TIER_2` 요청을 backend가 즉시 거절한다.
- `--dry-run` 또는 이에 준하는 모드에서는 action tool이 실제 실행 대신 plan 결과만 반환한다.
- 모호한 환경 이름, namespace, cluster가 들어오면 backend가 오류를 반환하고 명확한 값을 요구한다.
- destructive tool은 Skill이 요청해도 backend 검증을 통과하지 못하면 실행되지 않는다.

#### Approval Protocol

- 모든 `plan_*` tool은 `approval_token`, `expires_at`, `validated_target`, `risk_level`을 반환한다.
- `execute_*` tool은 동일한 target과 action hash에 묶인 유효한 `approval_token` 없이는 실패한다.
- `execute_*` 실행 직전에 backend는 대상 존재 여부, 정책 위반 여부, token 만료 여부를 다시 검증한다.
- Claude Code의 permission prompt와 Codex의 approval policy는 이 backend approval protocol 위에 덧붙는 보조 장치다.

**Token 구성 상세**:

```
action_hash = sha256(
    target.namespace + "|" +
    target.cluster + "|" +
    target.resource_name + "|" +
    action_type + "|" +
    canonical_json(normalized_params)
)

approval_token = {
    "token_id": uuid4(),
    "action_hash": action_hash,
    "issued_at": utc_now(),
    "expires_at": utc_now() + 300s,   # 기본 TTL: 5분
    "risk_level": "TIER_1" | "TIER_2",
    "validated_target": { namespace, cluster, resource_name }
}
```

**TTL 정책**:
- TIER_1 (CAUTIOUS): 5분
- TIER_2 (DANGEROUS): 5분 (만료 후 plan_* 재호출 필요)
- 조사가 길어져 token이 만료된 경우, Skill은 `plan_*`를 다시 호출해 새 token을 받아야 한다

**재검증 실패 시 에러 형식**:
```json
{
  "status": "error",
  "error_code": "APPROVAL_TOKEN_INVALID",
  "reason": "token_expired | target_mismatch | action_hash_mismatch | target_not_found",
  "summary": "Approval token validation failed. Re-run plan_* to obtain a new token.",
  "risk_level": null,
  "requires_confirmation": false
}
```

#### Validation Examples

- `execute_rollout_undo`: 대상 deployment 존재 여부, 최근 rollout history 존재 여부, namespace 명시 여부 검사
- `execute_ssm_command`: 허용된 명령 집합인지, 대상 instance 범위가 제한되어 있는지, 실행 이유가 명시되었는지 검사
- `execute_scale_deployment`: replica 변동 폭이 정책 한도를 넘지 않는지 검사

### Service Identity Mapping

Cross-MCP 조사에서 가장 큰 실패 원인은 서비스 식별자 불일치다. 따라서 논리 이름과 실제 리소스 이름을 연결하는 catalog를 둔다.

```text
config/
└── service-catalog.yaml
```

예시 필드:

- logical service name: `frontend`
- Kubernetes namespace / deployment name
- GitHub repository / workflow name
- CloudWatch dimension 또는 log group
- Datadog service tag
- environment aliases: `prod`, `production`, `live`

`resolve_service_identity`는 이 catalog를 우선 사용하고, 불충분할 때만 추가 질문을 유도한다.

**관리 정책**:

- **MVP는 수동 YAML이 source of truth**. 자동 discovery는 fallback으로만 허용한다.
- auto-discovery fallback: `service-catalog.yaml`에 없는 이름이 들어오면 Kubernetes namespace 목록과 deployment 목록에서 fuzzy match를 시도한다. 이 결과는 read-only 조사에서 suggestion으로만 사용한다. `plan_*`와 `execute_*`에서는 auto-selected target으로 승격하지 않는다. 불확실하면 오류를 반환하고 명시를 요구한다.
- environment alias 허용 범위: `prod`, `production`, `live`는 동일 환경으로 취급. 그 외 alias는 catalog에 명시된 것만 허용한다.
- catalog를 수정하는 tool은 MVP에 포함하지 않는다. YAML 편집은 운영자가 직접 수행한다.

### Backend Module Structure

backend는 MCP server로 구현한다. GitHub, CloudWatch, Datadog는 읽기 전용 공식 MCP 서버를 사용하므로 이 backend는 Kubernetes와 AWS EKS/EC2 운영, service identity resolution, guided action 도구에 집중한다.

```text
devops-backend-mcp/
├── pyproject.toml
└── devops_backend/
    ├── server.py              # MCP server entrypoint (fastmcp 기반)
    ├── contracts.py           # 공통 request/response schema (Pydantic)
    ├── safety.py              # tier 정의, policy enforcement
    ├── approvals.py           # approval token issuance / validation
    ├── errors.py              # 정규화된 오류 타입
    ├── identity.py            # service catalog resolution
    ├── aws/
    │   ├── auth.py
    │   ├── ec2.py
    │   ├── eks.py
    │   └── ssm.py
    ├── kubernetes/
    │   ├── auth.py
    │   ├── pods.py
    │   ├── deployments.py
    │   ├── events.py
    │   └── rollouts.py
    └── scenarios/
        ├── runtime.py         # AWS + Kubernetes investigation tools
        ├── remediation.py     # plan_* / execute_* action tools
        └── reports.py         # report input normalization
```

---

## Skill Design

### Skill Goal

Skill의 목표는 사용자가 backend 도구와 외부 read-only MCP를 몰라도, 자연어 요청만으로 일관된 DevOps 운영 플레이북을 따라 조사와 조치를 수행하게 만드는 것이다.

### Recommended Skill Package Structure

```text
skill/
└── devops-agent/
    ├── SKILL.md
    ├── references/
    │   ├── incident-workflows.md
    │   ├── rollback-playbook.md
    │   ├── github-actions-triage.md
    │   ├── report-guidelines.md
    │   └── safety-rules.md
    └── scripts/
        └── validate-skill-examples.sh
```

### Suggested Frontmatter

```yaml
---
name: devops-agent
description: Investigates AWS, Kubernetes, and GitHub operational issues using structured DevOps workflows. Use when the user asks to investigate incidents, analyze failed deployments or CI runs, inspect infrastructure health, find root causes, evaluate rollback options, or prepare incident summaries and reports.
compatibility: Requires access to devops-backend-mcp for AWS and Kubernetes investigation plus safety-aware action tools, and read-only GitHub and CloudWatch MCP servers for external evidence gathering. Datadog MCP is an optional fallback source for additional evidence. Optional report persistence is provided by the post-MVP host layer.
metadata:
  author: DevOps-Agent-Skill
  version: 0.1.0
  category: devops
---
```

### Core Skill Instructions

`SKILL.md`에는 아래 운영 원칙을 짧고 강하게 넣는다.

1. 항상 read-only 조사부터 시작한다.
2. 인시던트 조사 순서는 기본적으로 `metrics -> logs -> events -> recent changes -> remediation options`를 따른다.
3. 대상 환경이 모호하면 실행하지 말고 먼저 명확히 한다.
4. destructive action 전에는 이유, 예상 효과, 영향 범위를 설명한다.
5. action이 가능하더라도 가장 작은 개입부터 제안한다.
6. 결과는 `findings`, `evidence`, `risks`, `recommended next steps` 형식으로 요약한다.
7. GitHub / CloudWatch MCP는 read-only evidence gathering 용도로 사용하고, Datadog MCP는 연결된 경우에만 optional fallback evidence source로 사용한다.
8. `execute_*` action은 반드시 직전에 `plan_*`를 호출해 approval token을 받은 뒤에만 사용한다.
9. 사용자가 요청하면 조사 결과를 보고서 저장용 데이터로 정리한다.

### Skill Workflow Examples

#### A. Incident Investigation

- 먼저 `collect_runtime_incident_snapshot`로 AWS + Kubernetes 범위를 넓게 본다.
- metrics와 logs는 CloudWatch 또는 Datadog read-only MCP에서 가져온다.
- 이상 징후가 Kubernetes에 보이면 pod/deployment/event 중심으로 좁힌다.
- 이상 징후가 배포 직후 시작되었으면 GitHub workflow와 recent changes를 교차 확인한다.
- action 제안은 조사 근거가 충분히 쌓인 뒤에만 한다.

#### B. Deployment Rollback

- 즉시 rollback하지 않는다.
- `plan_rollout_undo`로 대상과 영향 범위를 확인한다.
- `plan_rollout_undo`가 반환한 `approval_token`을 확인한다.
- 현재 장애 증거와 rollback 근거를 함께 제시한다.
- 승인 후에만 `execute_rollout_undo`를 사용한다.

#### C. GitHub Actions Failure Analysis

- GitHub 공식 MCP를 읽기 전용으로 사용해 실패한 workflow run의 핵심 단계와 오류 패턴을 요약한다.
- 인프라 이상과 애플리케이션 빌드 오류를 구분한다.
- 필요한 경우 관련 deployment나 cluster health와 연결해 본다.

#### D. Report Generation

- MVP에서는 터미널 요약을 기본으로 한다.
- 조사 과정 전체를 다 나열하지 않고 중요한 evidence만 추린다.
- 타임라인, 지표, 로그 하이라이트, 권고사항을 분리한다.
- 해결 완료와 원인 가설을 혼동하지 않는다.

### Skill Reference Files

- `incident-workflows.md`: CPU spike, CrashLoopBackOff, 5xx 증가, workflow failure 같은 대표 시나리오별 조사 순서
- `rollback-playbook.md`: rollback 적합 조건, 금지 조건, 승인 전 체크리스트
- `github-actions-triage.md`: CI 실패 유형별 해석 규칙
- `report-guidelines.md`: HTML 리포트에 어떤 evidence를 넣을지 기준
- `safety-rules.md`: read-only 우선, 최소 개입, ambiguous target 차단 규칙

### Skill Trigger Test Cases

자동 트리거 기대 문장:

- "EKS에서 CPU 높은 파드 찾아줘"
- "최근 실패한 GitHub Actions 분석해줘"
- "배포 후 에러율 증가 원인 조사해줘"
- "롤백 가능한지 먼저 확인해줘"
- "인시던트 조사 결과를 정리해줘"

트리거되면 안 되는 문장:

- "AWS 요금이 왜 이렇게 많이 나왔지?"
- "Terraform 모듈 구조 추천해줘"
- "GitHub PR 템플릿 만들어줘"

---

## Host Layer Design

Host layer는 post-MVP 선택적 계층이다. Claude Code 또는 Codex + MCP 구성만으로 MVP 기능이 동작하기 때문에, host는 기본 클라이언트가 제공하지 않는 기능(HTML 리포트 저장, 세션 기록, 별도 모델 연결)이 필요할 때만 구현한다.

**Claude Code / Codex가 이미 제공하는 것:**
- tool call 단위 permission prompt (confirmation UX)
- read-only / dry-run은 MCP server의 safety tier로 처리
- 스트리밍 출력

### Host Responsibilities

- 세션 기록 저장
- HTML 리포트 저장
- Upstage Solar 등 OpenAI 호환 모델 연결 시 model adapter

### Host Feature Set (post-MVP)

#### If host is implemented

- report save path
- tool call timeline capture
- HTML template rendering

#### Optional

- Upstage Solar 같은 OpenAI 호환 모델 어댑터
- SQLite 기반 세션 저장
- Rich 기반 터미널 패널 출력
- multi-turn conversation replay

### Host Module Structure

```text
host/
└── devops_host/
    ├── cli.py
    ├── session.py
    ├── approvals.py
    ├── display.py
    ├── reporting.py
    └── model_adapters/
        ├── claude_like.py
        └── openai_compatible.py
```

### Report Output

HTML 리포트 생성은 post-MVP host 책임으로 둔다.

리포트 구성:

- 헤더: 제목, 생성 시각, 환경, 세션 ID
- Executive Summary
- Findings
- Timeline of tool calls
- Metric charts
- Log highlights
- Resource status tables
- Recommendations

host는 backend에서 받은 구조화된 evidence를 저장하고, Skill이 정의한 요약 규칙에 따라 보여준다.

---

## Project Structure

```text
devops-agent-skill/
├── AGENTS.md                    # Codex repo-level instruction file
├── .agents/
│   └── skills/
│       └── devops-agent -> ../../skill/devops-agent
├── devops-backend-mcp/          # 직접 구현하는 MCP server
│   ├── pyproject.toml
│   ├── devops_backend/
│   └── tests/
├── config/
│   └── service-catalog.yaml
├── skill/
│   └── devops-agent/
│       ├── SKILL.md
│       ├── references/
│       └── scripts/
├── host/                        # 선택적 — HTML report, session history 등
│   ├── pyproject.toml
│   ├── devops_host/
│   └── tests/
└── docs/
    ├── mcp-setup.md             # Claude Code / Codex MCP 연결 설정 가이드
    ├── backend-contracts.md
    ├── skill-trigger-tests.md
    └── e2e-scenarios.md
```

---

## Dependency Strategy

### devops-backend-mcp (MCP Server)

- `fastmcp` — MCP server 구현 프레임워크
- `boto3` — AWS SDK
- `kubernetes` — Kubernetes SDK
- `pydantic` — request/response schema
- `structlog` — 구조화된 로깅
- `pyyaml`

### 공식 MCP 서버 (별도 설치, 직접 구현 아님, MVP에서는 read-only)

- `github/github-mcp-server` — GitHub workflow, PR, issues
- `awslabs/mcp` CloudWatch server — metrics, alarms, log insights
- Datadog MCP server — logs, metrics, traces

### Host (선택적)

- `click`
- `rich`
- `jinja2`
- `python-dotenv`

### Skill

- 최소 구성 유지
- 자세한 문서는 `references/`로 분리
- 필요시 검증 보조 스크립트만 `scripts/`에 둔다

### Operational Constraints

- GitHub, CloudWatch, Datadog MCP 연결은 `docs/mcp-setup.md`에 Claude Code와 Codex 양쪽 기준의 권한 범위와 read-only 설정을 명시한다.
- CloudWatch MCP는 로컬 실행 전제를 확인해야 하므로 Claude Code와 Codex 양쪽에서의 설정 절차를 문서화한다.
- Datadog MCP는 preview 및 usage limit 전제를 검토하고, MVP 핵심 경로에서 fallback 조사 경로를 함께 정의한다.

---

## Verification Strategy

검증은 레이어별로 분리한다.

### 테스트 전략 원칙

- MVP 테스트의 주축은 **local mocked test**다. AWS, Kubernetes, GitHub SDK 호출은 mock으로 대체한다.
- **smoke test** (실제 MCP 연동)는 선택적으로 구성하되, CI에 필수로 묶지 않는다. 로컬 개발 환경과 실제 클러스터 접근이 있을 때만 실행한다.
- 실제 prod 클러스터에 영향을 주는 테스트는 작성하지 않는다.

### 1. Backend Tests

- safety tier enforcement
- approval token: issuance / expiry / target mismatch / action hash mismatch
- ambiguous target rejection
- high-level incident tool success cases (mocked SDK)
- SDK/API error normalization
- service catalog identity resolution

```bash
pytest devops-backend-mcp/tests/test_safety.py -v
pytest devops-backend-mcp/tests/test_approvals.py -v
pytest devops-backend-mcp/tests/test_runtime.py -v
pytest devops-backend-mcp/tests/test_remediation.py -v
pytest devops-backend-mcp/tests/test_identity.py -v
```

### 2. Skill Tests

- 명시적 trigger 문장 테스트
- paraphrase trigger 테스트
- unrelated query non-trigger 테스트
- workflow 지침 준수 여부 수동 검증
- 외부 MCP read-only 사용 규칙 검증

예시 검증 질문:

- "prod cluster에서 재시작 반복하는 파드 보여줘"
- "실패한 배포와 관련된 최근 변경사항 보여줘"
- "그냥 AWS 공부 자료 추천해줘" -> 트리거되면 안 됨

### 3. Host Tests

post-MVP에만 수행한다.

- HTML report persistence
- timeline rendering
- session replay

예시:

```bash
pytest host/tests/test_session.py -v
pytest host/tests/test_reporting.py -v
```

### 4. End-to-End Scenarios

- EKS high CPU pod investigation
- deployment rollback planning and approval
- failed GitHub Actions workflow analysis
- CloudWatch / Datadog fallback investigation path
- post-MVP: incident report save

---

## Implementation Roadmap

### Phase 1. devops-backend-mcp 서버 구현

- 공통 request/response contract 정의 (Pydantic)
- safety tier와 enforcement 구현
- approval token protocol 구현
- `config/service-catalog.yaml` 정의
- AWS (EKS, EC2), Kubernetes 인증 계층 구현
- raw adapter보다 먼저 high-level scenario entrypoint를 설계
- `fastmcp` 기반 MCP server entrypoint 작성

### Phase 2. High-Level Incident Tools

- `collect_runtime_incident_snapshot`
- `investigate_high_cpu_pods`
- `investigate_deployment_rollout`
- `plan_rollout_undo` / `execute_rollout_undo`
- Claude Code와 Codex MCP 연결 설정으로 동작 검증

### Phase 3. Skill Package + 공식 MCP 서버 연결

문서 우선순위: **`SKILL.md` 먼저 작성**한다. `docs/mcp-setup.md`는 Claude Code와 Codex의 MCP 연결 검증 이후 작성한다.

- `SKILL.md` 초안 작성 (trigger phrase, 조사 순서, safety 원칙)
- incident, rollback, report 관련 `references/` 작성
- trigger / over-trigger 테스트 케이스 문서화
- GitHub, CloudWatch MCP를 read-only로 연결 및 Skill에서 orchestration 테스트
- Datadog MCP optional 연결 — fallback 조사 경로 검증
- `docs/mcp-setup.md` 작성 (MCP 연결 검증 완료 후)

### Phase 4. Host Layer (선택적)

- post-MVP 범위인지 다시 확인
- HTML 리포트 저장 흐름 작성
- session history 저장
- Upstage Solar 등 OpenAI 호환 모델 어댑터 연결 (필요 시)

### Phase 5. Reporting and Polish

- HTML 리포트 템플릿 작성
- metric/log/resource evidence 매핑
- 대표 E2E 시나리오 검증
- 문서화와 예제 프롬프트 보강

### Current Status Snapshot (2026-04-19)

현재까지 확인된 상태는 아래와 같다.

- `devops-backend-mcp` 기본 contract, approval token, service catalog resolution, Kubernetes investigation/remediation skeleton 구현 완료
- FastMCP 실제 기동 경로 검증 완료
- Codex project-scoped MCP 설정과 repo-scoped skill discovery (`AGENTS.md`, `.agents/skills/devops-agent`) 연결 완료
- `health_check`, `resolve_service_identity(frontend, prod)`를 Codex에서 실제 MCP tool call로 검증 완료
- Skill package (`skill/devops-agent/`)와 setup 문서 (`docs/mcp-setup.md`) 작성 완료
- repository preflight checker (`scripts/mcp_preflight.py`)와 회귀 테스트 (`tests/test_mcp_preflight.py`) 추가 완료
- 현재 워크스페이스 기준 preflight 결과는 `warning`이며, 미해결 항목은 `GITHUB_PERSONAL_ACCESS_TOKEN`, `AWS_PROFILE`, `AWS_REGION` 환경 변수 부재다.
- preflight는 이제 Claude Code용 `.mcp.json`과 Codex용 `.codex/config.toml` 사이의 공통 서버 정렬 상태와 GitHub read-only 정책까지 점검한다.

이번 smoke test에서 확인한 추가 판단:

- FastMCP에 직접 노출되는 tool 함수는 `Callable` 같은 내부 테스트용 인자를 가지면 안 된다.
- internal test hook (`provider_factory`, `now` 등)와 MCP public surface는 분리해야 한다.
- 현재 MVP는 **backend local MCP smoke test + service catalog resolution**까지는 실제 동작이 검증되었다.
- external MCP bring-up 전 단계에서 설정 파일, repo skill link, CLI 의존성, Codex timeout 값을 빠르게 점검하는 preflight 경로가 생겼다.
- 아직 **CloudWatch / GitHub / Datadog live 연결**, 그리고 **real kubeconfig 기반 workload investigation**은 검증되지 않았다.

### Immediate Next Steps

바로 다음 구현 우선순위는 아래 순서를 권장한다.

1. **preflight 기반 환경 정리**
   - `python3 scripts/mcp_preflight.py`를 기준점으로 사용한다.
   - `GITHUB_PERSONAL_ACCESS_TOKEN`, `AWS_PROFILE`, `AWS_REGION`를 채우고 warning이 줄어드는지 확인한다.
   - 팀 공유 문서에는 "project-scoped config"와 "개인 환경 변수"의 경계를 계속 유지한다.

2. **외부 read-only MCP live smoke test**
   - GitHub official MCP를 read-only로 실제 연결한다.
   - CloudWatch MCP를 실제 연결한다.
   - Codex 또는 Claude Code에서 각각 최소 1회 tool call을 실행해 인증/권한/응답 형식을 확인한다.
   - 결과를 `docs/mcp-setup.md`에 "verified path"와 "known limitations"로 반영한다.

3. **real environment investigation smoke test**
   - 유효한 kubeconfig context가 있는 환경에서 `investigate_deployment_rollout` 또는 `investigate_high_cpu_pods`를 1회 검증한다.
   - AWS/Kubernetes live dependency 부족 시 어떤 에러 코드와 summary를 반환하는지도 기록한다.
   - 실제 provider 연결 결과를 기준으로 summary/evidence shape이 충분한지 점검한다.

4. **Skill orchestration 검증 보강**
   - `docs/skill-trigger-tests.md`에 실제 관측된 tool order를 덧붙인다.
   - explicit trigger / paraphrase / non-trigger 케이스별 live evidence 여부를 표시한다.
   - GitHub/CloudWatch evidence를 언제 호출해야 하는지 representative prompt 단위로 보강한다.

5. **E2E scenario 실측값 반영**
   - `docs/e2e-scenarios.md`에 live validation 결과를 반영한다.
   - 최소 시나리오:
     - `frontend prod` service identity resolution
     - rollout investigation
     - rollback planning
     - GitHub Actions failure correlation
     - CloudWatch metrics/logs correlation
   - 각 시나리오에 기대 tool order와 실제 관측 상태를 함께 적는다.

6. **Datadog optional path 정리**
   - MVP 핵심 경로에는 넣지 않는다.
   - 연결 가능한 경우에만 fallback evidence source로 검증한다.
   - preview / auth / usage limit 전제를 `docs/mcp-setup.md`와 `docs/e2e-scenarios.md`에 분리해 적는다.

### Recommended Next Execution Target

다음 한 턴에서 끝내기 가장 좋은 목표는 아래 하나다.

> **GitHub + CloudWatch MCP live smoke test를 완료하고, 그 결과를 `docs/skill-trigger-tests.md`와 `docs/e2e-scenarios.md` 초안으로 정리한다.**

이 목표를 먼저 수행하면:

- preflight warning을 실제 외부 MCP 연결 가능 상태로 바꿀 수 있고
- Skill이 backend만 보는 구조에서 벗어나 **real cross-MCP orchestration** 단계로 넘어갈 수 있고
- plan의 MVP 차별점인 **read-only external evidence + guided backend action** 흐름이 처음으로 end-to-end에 가까워진다.

---

## Competitive Positioning

이 구조의 차별점은 다음과 같다.

- **AWS DevOps Agent 대비**: AWS 전용이 아니라 Kubernetes와 GitHub를 함께 다룰 수 있다.
- **Datadog AI Agent 대비**: 관측 중심을 넘어서 실제 rollout/rollback/CI 흐름까지 backend 도구로 연결할 수 있다.
- **Skill 기반 장점**: 특정 벤더의 단일 에이전트 런타임에 묶이지 않고 운영 플레이북을 재사용할 수 있다.
- **안전성 장점**: destructive action을 Skill 문구가 아니라 backend 정책으로 강제한다.

핵심 포지셔닝은 다음과 같다.

> 완전한 독립 에이전트를 처음부터 다시 만드는 대신, DevOps 운영 지식을 Skill로, 실행 안정성을 backend로, 사용자 경험을 host로 분리해 실제 운영에 가까운 성능과 더 나은 재사용성을 동시에 노린다.

---

## Success Criteria

### MVP Success Criteria

- 대표 DevOps 조사 요청에서 Skill이 안정적으로 트리거된다.
- backend 도구만으로도 AWS + Kubernetes 조사 결과가 구조화되고 재사용 가능하다.
- 외부 공식 MCP는 read-only로만 연결된다.
- action 요청은 read-only / dry-run / approval token 정책을 항상 통과해야만 실행된다.
- 사용자가 "무엇을 먼저 해야 하지?"를 다시 설명하지 않아도 incident workflow가 자연스럽게 이어진다.

### Post-MVP Success Criteria

- HTML 리포트가 조사 결과 공유에 실제로 쓸 수 있을 정도로 일관되게 생성된다.
- 세션 기록과 timeline persistence가 조사 재현에 도움이 된다.
