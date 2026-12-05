"""Claude adapter — stateful session shell-out to the local claude CLI.

Deliberately a subprocess, not the `anthropic` SDK: `claude -p` authenticates from the local
CLI session (the user's Claude subscription), so turns cost ~€0. The SDK would need an
`ANTHROPIC_API_KEY` and bill per-token. Revisit at deploy (#11), where a container has no local
CLI session and needs its own credential (key via SSM, or WIF) anyway.
"""

import json
import shutil
import subprocess  # nosec B404
from pathlib import Path

from grill_bot.models.claude import ClaudeSession, GrillingAnswer, OpenedSession, SessionId

_TIMEOUT_SECONDS = 300
_MODEL = "claude-sonnet-4-6"
# Grilling is read-only: allow reading/searching + sub-agents, nothing that can mutate the repo.
_READ_ONLY_TOOLS = ["Read", "Grep", "Glob", "WebFetch", "Task"]


def _base_cmd() -> list[str]:
    path = shutil.which("claude")
    if path is None:
        raise RuntimeError("claude CLI not found on PATH; install Claude Code to run turns")
    return [
        path,
        "-p",
        "--model",
        _MODEL,
        "--output-format",
        "json",
        "--allowedTools",
        *_READ_ONLY_TOOLS,
    ]


def start_session(context: str, cwd: Path, timeout: int = _TIMEOUT_SECONDS) -> OpenedSession:
    """Starts a fresh claude session in `cwd`; returns the new session and its first reply."""
    result = subprocess.run(  # nosec B603
        _base_cmd(),
        input=context,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    )
    data = json.loads(result.stdout)
    return OpenedSession(
        session=ClaudeSession(id=SessionId(str(data["session_id"]))),
        reply=str(data["result"]),
    )


def resume_session(
    session_id: SessionId, answer: GrillingAnswer, cwd: Path, timeout: int = _TIMEOUT_SECONDS
) -> str:
    """Resumes an existing claude session in `cwd` with the human's answer; returns the reply.

    Tool flags (--model etc.) are re-passed because --resume does not restore them.
    """
    result = subprocess.run(  # nosec B603
        [*_base_cmd(), "--resume", session_id],
        input=answer.text,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    )
    data = json.loads(result.stdout)
    return str(data["result"])
