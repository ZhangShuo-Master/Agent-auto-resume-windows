"""What the reader refuses with: one exception, for one reason - and the one case of it that is no failure yet."""
from __future__ import annotations

# Raised by the platform and history readers, so declared below adapters in domain.errors.
from ..domain.errors import AdapterError, HistoryNotYet, SourceError

__all__ = ["AdapterError", "HistoryNotYet", "SourceError"]
