"""Slack-language models — the messages, mentions, and reactions the bot reads and writes."""

from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

# Opaque Slack identifiers. Distinct nominal types so one can't be passed where another is
# meant (a thread ts where a message ts is expected, say); at runtime each is just its string.
ChannelId = NewType("ChannelId", str)
ThreadTs = NewType("ThreadTs", str)
MessageTs = NewType("MessageTs", str)


class Reaction(StrEnum):
    """The emoji reactions the bot puts on a human's message to show a turn's progress."""

    WORKING = "eyes"
    DONE = "white_check_mark"
    FAILED = "warning"


@dataclass(frozen=True)
class SlackThread:
    """A Slack thread, located by its channel and the opener message's ts."""

    channel: ChannelId
    thread_ts: ThreadTs


@dataclass(frozen=True)
class Mention:
    """The @mention the bot reacts to, read off a Slack event."""

    channel: ChannelId
    thread_ts: ThreadTs | None
    message_ts: MessageTs
    text: str
