"""Utility package."""

from bitget_agent.utils.crypto import (
    aes_decrypt,
    aes_encrypt,
    generate_api_key,
    generate_secret,
    hash_password,
    verify_password,
)
from bitget_agent.utils.logging import setup_logging
from bitget_agent.utils.metrics import (
    MetricsMiddleware,
    MetricsTimer,
    BitgetAgentMetrics,
    get_metrics,
    reset_metrics,
    track_metrics,
)
from bitget_agent.utils.validators import (
    detect_prompt_injection,
    sanitize_input,
    validate_file_size,
    validate_file_type,
    validate_uuid,
)

__all__ = [
    "aes_decrypt",
    "aes_encrypt",
    "detect_prompt_injection",
    "generate_api_key",
    "generate_secret",
    "get_metrics",
    "hash_password",
    "MetricsMiddleware",
    "MetricsTimer",
    "reset_metrics",
    "sanitize_input",
    "setup_logging",
    "track_metrics",
    "validate_file_size",
    "validate_file_type",
    "validate_uuid",
    "verify_password",
    "BitgetAgentMetrics",
]
