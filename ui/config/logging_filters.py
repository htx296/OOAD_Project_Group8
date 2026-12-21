"""Logging filters to prevent leaking credentials or session tokens."""
import logging
import re

_SECRET_KEYS = r"(?:password|session_token|staff_session_token|device_token|session_id)"
_KV_PATTERN = re.compile(
    rf"(?i)([\"']?)({_SECRET_KEYS})\1(\s*[=:]\s*)([\"']?)([^'\",\s&;}}\]]+)\4"
)
_REDACTED = "[REDACTED]"


def redact_sensitive_text(text: str) -> str:
    return _KV_PATTERN.sub(rf"\1\2\1\3\4{_REDACTED}\4", text)


class SensitiveDataFilter(logging.Filter):
    """Mask sensitive key-value fields in log records before emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
        except Exception:
            rendered = str(record.msg)
        redacted = redact_sensitive_text(rendered)
        if redacted != rendered:
            record.msg = redacted
            record.args = ()
        return True
