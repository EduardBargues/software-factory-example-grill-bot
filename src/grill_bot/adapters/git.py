"""Git adapter — clones repositories via the `git` CLI. Only git lives here; pure functions."""

from pathlib import Path
from subprocess import run  # nosec B404

from grill_bot.models.git import CloneUrl


def clone(url: CloneUrl, into: Path) -> None:
    """Shallow-clones `url`'s default branch into `into`."""
    run(  # nosec B603 B607
        ["git", "clone", "--depth", "1", url, str(into)],
        check=True,
        capture_output=True,
        text=True,
    )
