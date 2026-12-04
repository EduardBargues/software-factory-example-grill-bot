"""Claude-language models — the resumable session the grilling drives."""

from dataclasses import dataclass
from typing import NewType

# Opaque claude session handle — a distinct nominal type, not interchangeable with other ids.
SessionId = NewType("SessionId", str)


@dataclass(frozen=True)
class ClaudeSession:
    """A resumable claude session, identified by its id."""

    id: SessionId
