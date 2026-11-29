"""
Worker dispatcher factory and public exports.
"""

from typing import Optional

from app.core.config import settings
from app.services.workers.base import (
    RemoteWorkerDispatcherStub,
    WorkerConfigurationError,
    WorkerDispatchError,
    WorkerDispatchResult,
    WorkerDispatcher,
    WorkerQueueFullError,
    WorkerUnavailableError,
)
from app.services.workers.local import LocalWorkerDispatcher

_local_dispatcher_singleton: Optional[LocalWorkerDispatcher] = None


def get_worker_dispatcher() -> WorkerDispatcher:
    """Return the active WorkerDispatcher instance based on ``settings.worker_mode``."""
    global _local_dispatcher_singleton
    mode = (settings.worker_mode or "").strip().lower()
    if mode == "local":
        if _local_dispatcher_singleton is None:
            _local_dispatcher_singleton = LocalWorkerDispatcher()
        return _local_dispatcher_singleton
    raise WorkerConfigurationError(
        f"Unsupported WORKER_MODE='{settings.worker_mode}'. "
        "Supported worker modes in Phase 9.1: 'local'."
    )


__all__ = [
    "LocalWorkerDispatcher",
    "RemoteWorkerDispatcherStub",
    "WorkerConfigurationError",
    "WorkerDispatchError",
    "WorkerDispatchResult",
    "WorkerDispatcher",
    "WorkerQueueFullError",
    "WorkerUnavailableError",
    "get_worker_dispatcher",
]
