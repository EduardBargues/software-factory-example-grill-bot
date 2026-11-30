"""Claude adapter — stateless per-turn shell-out to the local claude CLI."""

import shutil
import subprocess  # nosec B404

_TIMEOUT_SECONDS = 300


def run_turn(context: str, timeout: int = _TIMEOUT_SECONDS) -> str:
    """Runs a stateless Sonnet turn via `claude -p`.

    Raises RuntimeError if the CLI is missing, subprocess.TimeoutExpired if the turn outruns
    `timeout`, and CalledProcessError on a non-zero exit. The timeout bounds a hung CLI so it
    can't block the handler thread forever.
    """
    claude_path = shutil.which("claude")
    if claude_path is None:
        raise RuntimeError("claude CLI not found on PATH; install Claude Code to run turns")
    result = subprocess.run(  # nosec B603
        [claude_path, "-p", "--model", "claude-sonnet-4-6"],
        input=context,
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    )
    return result.stdout.strip()
