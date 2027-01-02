"""Claude adapter — stateful session shell-out to the local claude CLI.

Deliberately a subprocess, not the `anthropic` SDK: `claude -p` authenticates from the local
CLI session (the user's Claude subscription), so turns cost ~€0. The SDK would need an
`ANTHROPIC_API_KEY` and bill per-token. Revisit at deploy (#11), where a container has no local
CLI session and needs its own credential (key via SSM, or WIF) anyway.
"""

import json
import shutil
import subprocess  # nosec B404
import threading
from collections.abc import Callable
from pathlib import Path
from typing import IO

from grill_bot.models.claude import ClaudeSession, GrillingAnswer, OpenedSession, SessionId

_TIMEOUT_SECONDS = 300
_MODEL = "claude-opus-5-6"
# Grilling is read-only: allow reading/searching + sub-agents, nothing that can mutate the repo.
_READ_ONLY_TOOLS = ["Read", "Grep", "Glob", "WebFetch", "Task"]

# Called with each of the session's own text blocks as it arrives, to stream a turn live (#46).
OnChunk = Callable[[str], None]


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


def _consume(stdout: IO[str], on_chunk: OnChunk) -> tuple[SessionId | None, str]:
    """Reads `stream-json` line by line: forwards each of the session's own text blocks to
    `on_chunk` as it arrives, and returns the session id plus those blocks joined.

    A turn can emit several assistant messages; streaming each of the session's own blocks means
    none is dropped and the human sees the grilling unfold live (#46).
    """
    session_id: SessionId | None = None
    blocks: list[str] = []
    for raw in stdout:
        line = raw.strip()
        if not line:
            continue
        event = json.loads(line)
        if event.get("type") == "result":
            session_id = SessionId(str(event["session_id"]))
        elif event.get("type") == "assistant" and event.get("parent_tool_use_id") is None:
            for part in event["message"]["content"]:
                if part.get("type") == "text":
                    text = str(part["text"])
                    blocks.append(text)
                    on_chunk(text)
    return session_id, "\n\n".join(blocks)


def _piped(pipe: IO[str] | None) -> IO[str]:
    if pipe is None:  # pragma: no cover
        raise RuntimeError("claude subprocess is missing its stdio pipes")  # pragma: no mutate
    return pipe


def _run_stream(
    cmd: list[str], stdin_text: str, cwd: Path, timeout: int, on_chunk: OnChunk
) -> tuple[SessionId, str]:
    """Runs the claude CLI, streaming its stdout to `on_chunk` as the turn unfolds.

    Uses `Popen` rather than `run` so blocks reach Slack in real time instead of only when the
    process exits. A watchdog kills the process past `timeout`; a non-zero exit raises, so a
    broken turn surfaces to the caller exactly as it did with `check=True`.
    """
    proc = subprocess.Popen(  # nosec B603
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=cwd,
    )
    stdin, stdout, stderr = _piped(proc.stdin), _piped(proc.stdout), _piped(proc.stderr)
    watchdog = threading.Timer(timeout, proc.kill)
    watchdog.start()
    try:
        stdin.write(stdin_text)
        stdin.close()
        session_id, reply = _consume(stdout, on_chunk)
        returncode = proc.wait()
    finally:
        watchdog.cancel()
    if returncode != 0:
        raise subprocess.CalledProcessError(returncode, cmd, stderr=stderr.read())
    if session_id is None:
        raise RuntimeError("claude ended the turn without a result")
    return session_id, reply


def start_session(
    context: str, cwd: Path, on_chunk: OnChunk, timeout: int = _TIMEOUT_SECONDS
) -> OpenedSession:
    """Starts a fresh claude session in `cwd`; returns the new session and its first reply.

    Each of the session's own blocks is forwarded to `on_chunk` so the opener can stream live.
    """
    session_id, reply = _run_stream(_base_cmd(), context, cwd, timeout, on_chunk)
    return OpenedSession(session=ClaudeSession(id=session_id), reply=reply)


def resume_session(
    session_id: SessionId,
    answer: GrillingAnswer,
    cwd: Path,
    on_chunk: OnChunk,
    timeout: int = _TIMEOUT_SECONDS,
) -> str:
    """Resumes an existing claude session in `cwd` with the human's answer; returns the reply.

    Each of the session's own blocks is forwarded to `on_chunk` so the turn can stream live.
    Tool flags (--model etc.) are re-passed because --resume does not restore them.
    """
    _, reply = _run_stream(
        [*_base_cmd(), "--resume", session_id], answer.text, cwd, timeout, on_chunk
    )
    return reply
