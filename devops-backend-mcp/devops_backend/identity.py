"""Service identity resolution helpers."""

from __future__ import annotations

from difflib import get_close_matches
from pathlib import Path

import yaml

from devops_backend.contracts import ResolveIdentityResult, ResolvedServiceIdentity, ServiceCatalog


def load_service_catalog(path: str | Path) -> ServiceCatalog:
    """Load a service catalog from YAML."""

    catalog_path = Path(path)
    payload = yaml.safe_load(catalog_path.read_text(encoding="utf-8")) or {}
    return ServiceCatalog.model_validate(payload)


def resolve_service_identity(
    *,
    catalog: ServiceCatalog,
    service_name: str,
    environment: str,
) -> ResolveIdentityResult:
    """Resolve a logical service without auto-binding fuzzy matches."""

    normalized_service = service_name.strip().lower()
    normalized_environment = environment.strip().lower()
    canonical_environment = catalog.environment_aliases.get(normalized_environment, normalized_environment)

    for logical_name, entry in catalog.services.items():
        candidate_names = {logical_name.lower(), *(alias.lower() for alias in entry.aliases)}
        if normalized_service not in candidate_names:
            continue

        binding = entry.environments.get(canonical_environment)
        if binding is None:
            return ResolveIdentityResult(
                resolved=None,
                suggestions=[],
                reason="environment_not_found",
            )

        return ResolveIdentityResult(
            resolved=ResolvedServiceIdentity(
                logical_service=logical_name,
                matched_service_name=service_name,
                environment=canonical_environment,
                kubernetes=binding.kubernetes,
                github=binding.github,
                cloudwatch=binding.cloudwatch,
                datadog=binding.datadog,
            ),
            suggestions=[],
            reason=None,
        )

    candidates = list(catalog.services.keys())
    suggestions = get_close_matches(normalized_service, candidates, n=3, cutoff=0.6)
    return ResolveIdentityResult(
        resolved=None,
        suggestions=suggestions,
        reason="service_not_found",
    )

