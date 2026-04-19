"""Approval token helpers."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from typing import Any

from pydantic import ValidationError

from devops_backend.contracts import ApprovalToken, SafetyTier, ValidatedTarget
from devops_backend.errors import DevOpsBackendError


class ApprovalValidationError(DevOpsBackendError):
    """Raised when an approval token is invalid for execution."""


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def build_action_hash(
    validated_target: ValidatedTarget,
    action_type: str,
    normalized_params: dict[str, Any],
) -> str:
    """Create the deterministic action hash described in the plan."""

    parts = [
        validated_target.namespace,
        validated_target.cluster,
        validated_target.resource_name,
        action_type,
        _canonical_json(normalized_params),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def issue_approval_token(
    *,
    validated_target: ValidatedTarget | dict[str, Any],
    action_type: str,
    normalized_params: dict[str, Any],
    risk_level: SafetyTier | str,
    now: dt.datetime | None = None,
    ttl_seconds: int = 300,
) -> ApprovalToken:
    """Issue an approval token for a planned action."""

    issued_at = now or dt.datetime.now(dt.timezone.utc)
    target = (
        validated_target
        if isinstance(validated_target, ValidatedTarget)
        else ValidatedTarget.model_validate(validated_target)
    )

    return ApprovalToken(
        token_id=str(uuid.uuid4()),
        action_hash=build_action_hash(target, action_type, normalized_params),
        issued_at=issued_at,
        expires_at=issued_at + dt.timedelta(seconds=ttl_seconds),
        risk_level=SafetyTier(risk_level),
        validated_target=target,
    )


def validate_approval_token(
    *,
    token: ApprovalToken | dict[str, Any],
    validated_target: ValidatedTarget | dict[str, Any],
    action_type: str,
    normalized_params: dict[str, Any],
    now: dt.datetime | None = None,
) -> ApprovalToken:
    """Validate an approval token for an execute_* action."""

    current_time = now or dt.datetime.now(dt.timezone.utc)

    try:
        parsed_token = token if isinstance(token, ApprovalToken) else ApprovalToken.model_validate(token)
    except ValidationError as exc:
        raise ApprovalValidationError(
            error_code="APPROVAL_TOKEN_INVALID",
            reason="token_schema_invalid",
            summary="Approval token payload is malformed.",
        ) from exc

    target = (
        validated_target
        if isinstance(validated_target, ValidatedTarget)
        else ValidatedTarget.model_validate(validated_target)
    )

    if parsed_token.expires_at < current_time:
        raise ApprovalValidationError(
            error_code="APPROVAL_TOKEN_INVALID",
            reason="token_expired",
            summary="Approval token validation failed. Re-run plan_* to obtain a new token.",
        )

    if parsed_token.validated_target != target:
        raise ApprovalValidationError(
            error_code="APPROVAL_TOKEN_INVALID",
            reason="target_mismatch",
            summary="Approval token validation failed. Re-run plan_* to obtain a new token.",
        )

    expected_hash = build_action_hash(target, action_type, normalized_params)
    if parsed_token.action_hash != expected_hash:
        raise ApprovalValidationError(
            error_code="APPROVAL_TOKEN_INVALID",
            reason="action_hash_mismatch",
            summary="Approval token validation failed. Re-run plan_* to obtain a new token.",
        )

    return parsed_token
