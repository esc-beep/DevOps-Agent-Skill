"""Shared contracts for the DevOps backend MCP server."""

from __future__ import annotations

import datetime as dt
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class SafetyTier(str, Enum):
    """Safety tiers used by guided action tools."""

    READ_ONLY = "TIER_0"
    CAUTIOUS = "TIER_1"
    DANGEROUS = "TIER_2"


class ValidatedTarget(BaseModel):
    """Explicitly validated target for an action."""

    cluster: str
    namespace: str
    resource_name: str


class EvidenceItem(BaseModel):
    """Normalized evidence returned to the model."""

    source: str
    kind: str
    resource: str
    details: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    """Normalized tool result returned by backend handlers."""

    status: Literal["ok", "error", "not_implemented"]
    summary: str
    risk_level: SafetyTier | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    recommended_next_steps: list[str] = Field(default_factory=list)
    requires_confirmation: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class ApprovalToken(BaseModel):
    """Issued by plan_* actions and required by execute_* actions."""

    token_id: str
    action_hash: str
    issued_at: dt.datetime
    expires_at: dt.datetime
    risk_level: SafetyTier
    validated_target: ValidatedTarget


class KubernetesBinding(BaseModel):
    """Kubernetes mapping for a logical service."""

    cluster: str
    namespace: str
    deployment: str


class GitHubBinding(BaseModel):
    """GitHub mapping for a logical service."""

    repository: str
    workflow: str | None = None


class CloudWatchBinding(BaseModel):
    """CloudWatch mapping for a logical service."""

    dimension: str | None = None
    log_group: str | None = None


class DatadogBinding(BaseModel):
    """Datadog mapping for a logical service."""

    service: str


class ServiceEnvironmentBinding(BaseModel):
    """Per-environment bindings for a logical service."""

    kubernetes: KubernetesBinding
    github: GitHubBinding | None = None
    cloudwatch: CloudWatchBinding | None = None
    datadog: DatadogBinding | None = None


class ServiceCatalogEntry(BaseModel):
    """Logical service with aliases and environment bindings."""

    aliases: list[str] = Field(default_factory=list)
    environments: dict[str, ServiceEnvironmentBinding]


class ServiceCatalog(BaseModel):
    """Top-level service catalog structure."""

    environment_aliases: dict[str, str] = Field(default_factory=dict)
    services: dict[str, ServiceCatalogEntry]


class ResolvedServiceIdentity(BaseModel):
    """Resolved service identity used by runtime and action tools."""

    logical_service: str
    matched_service_name: str
    environment: str
    kubernetes: KubernetesBinding
    github: GitHubBinding | None = None
    cloudwatch: CloudWatchBinding | None = None
    datadog: DatadogBinding | None = None


class ResolveIdentityResult(BaseModel):
    """Identity resolution outcome."""

    resolved: ResolvedServiceIdentity | None = None
    suggestions: list[str] = Field(default_factory=list)
    reason: str | None = None

