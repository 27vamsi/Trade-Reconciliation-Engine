import logging
import re
import structlog
from pythonjsonlogger import jsonlogger


class SensitiveDataFilter(logging.Filter):
    _PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
        (re.compile(r"(signature=)[^&\\\"\\s]+", flags=re.IGNORECASE), r"\1***"),
        (re.compile(r"(api[-_]?key=)[^&\\\"\\s]+", flags=re.IGNORECASE), r"\1***"),
        (re.compile(r"(secret=)[^&\\\"\\s]+", flags=re.IGNORECASE), r"\1***"),
    )

    @classmethod
    def _redact(cls, raw: str) -> str:
        redacted = raw
        for pattern, replacement in cls._PATTERNS:
            redacted = pattern.sub(replacement, redacted)
        return redacted

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redact(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    key: (self._redact(value) if isinstance(value, str) else value)
                    for key, value in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(self._redact(v) if isinstance(v, str) else v for v in record.args)
        return True


def configure_logging() -> None:
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    handler.addFilter(SensitiveDataFilter())
    formatter = jsonlogger.JsonFormatter("%(asctime)s %(levelname)s %(message)s")
    handler.setFormatter(formatter)
    root.handlers = [handler]

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    )
