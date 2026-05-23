"""
src/shared/logger.py
Centralised logging configuration.

Call configure_logging(verbose=True) in CLI main() to enable debug output.
Safe to call before or after other src modules are imported — it dynamically
updates the root logger level even if get_logger() was already called.
"""
from __future__ import annotations

import logging
import os

from rich.console import Console
from rich.logging import RichHandler

_configured = False
_stderr_console = Console(stderr=True)

# Third-party loggers that are too noisy — pin to ERROR regardless of verbose flag
_SILENT_LOGGERS = ["httpx", "httpcore", "openai", "urllib3"]


def configure_logging(verbose: bool = False) -> None:
    """
    Set up (or update) the root logger.

    Safe to call multiple times — subsequent calls update the level on
    the already-installed handler rather than adding a new one.
    """
    global _configured
    level = logging.DEBUG if verbose else logging.WARNING

    if not _configured:
        logging.basicConfig(
            level=level,
            format="%(message)s",
            datefmt="[%X]",
            handlers=[
                RichHandler(
                    console=_stderr_console,
                    rich_tracebacks=True,
                    show_path=False,
                    markup=True,
                )
            ],
            force=True,
        )
        _configured = True
    else:
        # Already set up — update the level on root logger and its handlers
        root = logging.getLogger()
        root.setLevel(level)
        for h in root.handlers:
            h.setLevel(level)

    # Always suppress noisy HTTP/SDK loggers regardless of verbose flag
    for name in _SILENT_LOGGERS:
        logging.getLogger(name).setLevel(logging.ERROR)


def get_logger(name: str) -> logging.Logger:
    """
    Return a named logger.

    Default level is WARNING (no --verbose flag) or DEBUG (with --verbose).
    Call configure_logging(verbose=True) in your CLI main() to switch to DEBUG.
    """
    if not _configured:
        verbose = os.environ.get("LOG_LEVEL", "warning").lower() == "debug"
        configure_logging(verbose=verbose)
    return logging.getLogger(name)
