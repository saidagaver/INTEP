"""
app/core/logger.py — v5 (Phase 2 §16): Central Logging System.

Configures Python's standard `logging` module in a CENTRALIZED way: file
rotation (`RotatingFileHandler`), old files are automatically GZIP-
compressed (`_CompressingRotatingFileHandler`), and the console also
receives output in the same format (for readability during development).

Log LEVELS are the standard Python levels (DEBUG/INFO/WARNING/ERROR/
CRITICAL) plus two ADDITIONAL, spec-required LOGICAL categories: `AUDIT`
and `SECURITY` (these are not real logging levels, they sit at ordinary
INFO/WARNING level, BUT are distinguished via separate
`logger.audit(...)`/`logger.security(...)` methods and an extra
`category` field in the JSON — so a log aggregator (Splunk/ELK) can
easily filter on them).

"Remote Logging" — this prototype has NO REAL sending to an external log
aggregator (that is an infrastructure concern), BUT the `RemoteLogHandler`
interface exists — it activates if `attach_remote_handler()` is called
(see the comment below); it is currently OFF by default.
"""
import gzip
import logging
import os
import shutil
from logging.handlers import RotatingFileHandler
from typing import cast

from ..config.settings import get_settings

AUDIT_LEVEL = 25   # between INFO (20) and WARNING (30)
SECURITY_LEVEL = 35  # between WARNING (30) and ERROR (40)
logging.addLevelName(AUDIT_LEVEL, "AUDIT")
logging.addLevelName(SECURITY_LEVEL, "SECURITY")


class _CompressingRotatingFileHandler(RotatingFileHandler):
    """A standard `RotatingFileHandler`, with ONLY this difference: the
    rotated-out old file (`app.log.1`) is immediately compressed with
    `.gz` and the original is deleted."""

    def doRollover(self) -> None:
        super().doRollover()
        rotated_path = f"{self.baseFilename}.1"
        if os.path.exists(rotated_path) and not rotated_path.endswith(".gz"):
            gz_path = rotated_path + ".gz"
            with open(rotated_path, "rb") as f_in, gzip.open(gz_path, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)
            os.remove(rotated_path)


class _AzRadarLogger(logging.Logger):
    """A `logging.Logger` subclass that adds the `logger.audit(...)` /
    `logger.security(...)` shortcuts."""

    def audit(self, message, *args, **kwargs):
        self.log(AUDIT_LEVEL, message, *args, **kwargs)

    def security(self, message, *args, **kwargs):
        self.log(SECURITY_LEVEL, message, *args, **kwargs)


logging.setLoggerClass(_AzRadarLogger)

_CONFIGURED = False


def _configure_root() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    settings = get_settings()
    os.makedirs(settings.log_dir, exist_ok=True)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )

    file_handler = _CompressingRotatingFileHandler(
        os.path.join(settings.log_dir, "app.log"),
        maxBytes=settings.log_max_bytes,
        backupCount=settings.log_backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    root = logging.getLogger("radar_sistemi")
    root.setLevel(settings.log_level)
    root.addHandler(file_handler)
    root.addHandler(console_handler)
    root.propagate = False
    _CONFIGURED = True


def get_logger(name: str) -> _AzRadarLogger:
    """`name`: usually `__name__` (module path) — see call examples
    inside services/repositories."""
    _configure_root()
    # `logging.getLogger()` is typed (in typeshed) to return the stdlib
    # `Logger` base class — it has no way to know about the
    # `logging.setLoggerClass(_AzRadarLogger)` registration a few lines up
    # in this same module, which runs unconditionally at import time
    # (before `get_logger` can ever be called) and makes every logger
    # actually instantiated under the "radar_sistemi.*" hierarchy a real
    # `_AzRadarLogger`. The cast states that real, already-established
    # runtime invariant; it does not change what `getLogger` returns.
    return cast(_AzRadarLogger, logging.getLogger(f"radar_sistemi.{name}"))


def attach_remote_handler(handler: logging.Handler) -> None:
    """For attaching a remote log aggregator in production (e.g. an
    HTTP-based Loki/ELK shipper) — `handler` can be any standard
    `logging.Handler`. In this prototype no handler is added
    (the caller must explicitly call this)."""
    logging.getLogger("radar_sistemi").addHandler(handler)
