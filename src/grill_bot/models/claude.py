"""Claude-language models — the resumable session, a turn's input, and its result."""

from dataclasses import dataclass
from typing import NewType

# Opaque claude session handle — a distinct nominal type, not interchangeable with other ids.
SessionId = NewType("SessionId", str)


class EmptyAnswerError(ValueError):
    """Raised when a human's grilling answer is blank once the mention is stripped."""


@dataclass(frozen=True)
class GrillingAnswer:
    """A human's answer in a grilling turn: the text sent to resume the session.

    Non-empty by construction — an empty mention is a nudge, never a turn.
    """

    text: str

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise EmptyAnswerError("a grilling answer cannot be blank")


@dataclass(frozen=True)
class ClaudeSession:
    """A resumable claude session, identified by its id."""

    id: SessionId


@dataclass(frozen=True)
class OpenedSession:
    """The result of starting a session: the new session and its first reply."""

    session: ClaudeSession
    reply: str
