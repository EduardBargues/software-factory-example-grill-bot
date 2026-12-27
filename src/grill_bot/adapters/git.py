"""Git adapter — clones repositories via the `git` CLI. Only git lives here; pure functions."""

import os
from pathlib import Path
from subprocess import run  # nosec B404

from grill_bot.models.git import CloneUrl

_CLONE_TIMEOUT_SECONDS = 120


def clone(url: CloneUrl, into: Path) -> None:
    """Shallow-clones `url`'s default branch into `into`."""
    stall_limit = {
        "GIT_HTTP_LOW_SPEED_LIMIT": "1",
        "GIT_HTTP_LOW_SPEED_TIME": str(_CLONE_TIMEOUT_SECONDS),
    }
    run(  # nosec B603 B607
        ["git", "clone", "--depth", "1", url, str(into)],
        check=True,
        capture_output=True,
        text=True,
        timeout=_CLONE_TIMEOUT_SECONDS,
        env={**os.environ, **stall_limit},
    )
