"""Centralized file management subsystem."""

from bitget_agent.services.file_manager.backends import (
    LocalStorageBackend,
    StorageBackend,
)
from bitget_agent.services.file_manager.service import (
    FileManager,
    FileRef,
    FileAccessPolicy,
)

__all__ = [
    "FileManager",
    "FileRef",
    "FileAccessPolicy",
    "StorageBackend",
    "LocalStorageBackend",
]
