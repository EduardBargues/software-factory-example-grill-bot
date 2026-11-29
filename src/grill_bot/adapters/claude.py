"""Claude adapter — stateless per-turn shell-out to the local claude CLI."""

import shutil
import subprocess  # nosec B404


def run_turn(context: str) -> str:
    """Runs a stateless Sonnet turn via `claude -p`; raises RuntimeError if the CLI is missing."""
    claude_path = shutil.which("claude")
    if claude_path is None:
        raise RuntimeError("claude CLI not found on PATH; install Claude Code to run turns")
    result = subprocess.run(  # nosec B603
        [claude_path, "-p", "--model", "claude-sonnet-4-6"],
        input=context,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()
