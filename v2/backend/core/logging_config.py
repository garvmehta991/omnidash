"""OmniDash Structured Logging Configuration.
Sets up rotating file logging and console logging using dictConfig.
"""

import os
from logging.config import dictConfig
from v2.backend.core.config import settings


def get_log_file() -> str:
    """Resolve the active v2 log file path dynamically from settings."""
    return str(getattr(settings, "LOG_FILE", os.path.join(str(settings.DATA_DIR), "app_server.log")))


def setup_logging():
    """Configures structured, rotated logging for OmniDash v2."""
    log_file = get_log_file()
    log_dir = os.path.dirname(log_file)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)

    log_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "standard",
                "level": "INFO",
            },
            "file": {
                "class": "logging.handlers.RotatingFileHandler",
                "formatter": "standard",
                "filename": log_file,
                "maxBytes": 5 * 1024 * 1024,
                "backupCount": 3,
                "encoding": "utf-8",
                "level": "INFO",
            },
        },
        "loggers": {
            "": {
                "handlers": ["console", "file"],
                "level": "INFO",
                "propagate": True,
            },
            "omnidash": {
                "handlers": ["console", "file"],
                "level": "INFO",
                "propagate": False,
            },
            "werkzeug": {
                "handlers": ["console", "file"],
                "level": "WARNING",
                "propagate": False,
            },
        },
    }
    dictConfig(log_config)
