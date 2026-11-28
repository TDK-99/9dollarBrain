"""Shared helpers for optional features switched on from the environment."""

import os

TRUE_VALUES = {"true", "1", "yes", "on"}


def env_flag(name: str) -> bool:
    """Return True only if the variable is set to true/1/yes/on (any case).

    Missing or empty means off: optional features never start by accident.
    """
    return (os.getenv(name) or "").strip().lower() in TRUE_VALUES


def warn(message: str) -> None:
    """Report a problem without failing: a GitHub Actions warning or a plain line."""
    prefix = "::warning title=second_brain::" if os.getenv("GITHUB_ACTIONS") else "WARNING: "
    print(prefix + message)
