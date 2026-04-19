"""Common backend error types."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class DevOpsBackendError(Exception):
    """Base typed error used by backend helpers."""

    error_code: str
    reason: str
    summary: str

    def __str__(self) -> str:
        return f"{self.error_code}: {self.summary}"

