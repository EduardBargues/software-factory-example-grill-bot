"""Grilling domain — the turn's transcript, independent of Slack, GitHub, or Claude.

Pure data + one pure function: adapters feed it an issue and the thread's messages, it
returns the transcript a turn sends to the model. No I/O, no knowledge of any adapter.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Issue:
    """The grilling's originating issue: its title and body."""

    title: str
    body: str


@dataclass(frozen=True)
class Message:
    """One message in an owned thread: its text, and whether the bot authored it."""

    text: str
    is_bot: bool


def build_transcript(issue: Issue, messages: list[Message]) -> str:
    """Builds the transcript fed to a turn: the issue (title + body) + the whole thread."""
    lines = [f"# {issue.title}", issue.body, "", "## Thread"]
    for message in messages:
        speaker = "bot" if message.is_bot else "user"
        lines.append(f"[{speaker}] {message.text}")
    return "\n".join(lines)
