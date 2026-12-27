"""Git adapter — clones repositories via the `git` CLI. Only git lives here; pure functions."""

from os import killpg
from pathlib import Path
from signal import SIGKILL
from subprocess import PIPE, CalledProcessError, Popen  # nosec B404

from grill_bot.models.git import CloneUrl

_CLONE_TIMEOUT_SECONDS = 120


def clone(url: CloneUrl, into: Path) -> None:
    """Shallow-clones `url`'s default branch into `into`."""
    cmd = ["git", "clone", "--depth", "1", url, str(into)]
    with Popen(  # nosec B603 B607
        cmd, stdout=PIPE, stderr=PIPE, text=True, start_new_session=True
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=_CLONE_TIMEOUT_SECONDS)
        except BaseException:
            killpg(process.pid, SIGKILL)
            raise
    if process.returncode:
        raise CalledProcessError(process.returncode, cmd, stdout, stderr)
