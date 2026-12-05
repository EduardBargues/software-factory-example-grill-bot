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
        "stream-json",
        "--verbose",
        "--allowedTools",
        *_READ_ONLY_TOOLS,
    ]


def _parse_stream(stdout: str) -> tuple[SessionId, str]:
    """Parses `stream-json` output: the session id, plus every assistant text block joined.

    A turn can emit several assistant messages (the skill may run a sub-agent); joining them all
    here means none is dropped. Live streaming of these blocks to Slack is #46 (slice 2).
    """
    session_id = ""
    blocks: list[str] = []
    for raw in stdout.splitlines():
        line = raw.strip()
        if not line:
            continue
        event = json.loads(line)
        if event.get("type") == "assistant":
            for part in event.get("message", {}).get("content", []):
                if part.get("type") == "text":
                    blocks.append(str(part.get("text", "")))
        elif event.get("type") == "result":
            session_id = str(event.get("session_id", ""))
    return SessionId(session_id), "\n\n".join(blocks)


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
    session_id, reply = _parse_stream(result.stdout)
    return OpenedSession(session=ClaudeSession(id=session_id), reply=reply)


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
    _, reply = _parse_stream(result.stdout)
    return reply
