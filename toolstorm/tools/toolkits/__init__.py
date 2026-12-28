"""Importing this package registers every operation."""

from toolstorm.tools.toolkits import (
    calendar,
    database,
    email,
    files,
    messaging,
    near,
    payments,
    repos,
)

__all__ = ["calendar", "database", "email", "files", "messaging", "near", "payments", "repos"]
