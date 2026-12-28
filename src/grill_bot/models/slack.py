"""Slack-language models — the messages, mentions, and reactions the bot reads and writes."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import NewType

# Opaque Slack identifiers. Distinct nominal types so one can't be passed where another is
# meant (a thread ts where a message ts is expected, say); at runtime each is just its string.
ChannelId = NewType("ChannelId", str)
ThreadTs = NewType("ThreadTs", str)
MessageTs = NewType("MessageTs", str)
UserId = NewType("UserId", str)
TeamId = NewType("TeamId", str)
LinkUrl = NewType("LinkUrl", str)
MarkdownText = NewType("MarkdownText", str)


class Reaction(StrEnum):
    """The emoji reactions the bot puts on a human's message to show a turn's progress."""

    WORKING = "eyes"
    DONE = "white_check_mark"
    FAILED = "warning"


class MarkdownKind(StrEnum):
    PROSE = "prose"
    CODE_SPAN = "code_span"
    VERBATIM = "verbatim"


@dataclass(frozen=True)
class MarkdownPart:
    kind: MarkdownKind
    text: MarkdownText
    code: MarkdownText = MarkdownText("")


@dataclass(frozen=True)
class SlackThread:
    """A Slack thread, located by its channel and the opener message's ts."""

    channel: ChannelId
    thread_ts: ThreadTs


@dataclass(frozen=True)
class StreamHandle:
    """A live streaming message, located by its channel and ts; what append/stop act on."""

    channel: ChannelId
    ts: MessageTs


@dataclass(frozen=True)
class Mention:
    """The @mention the bot reacts to, read off a Slack event.

    `user`/`team` identify who sent it — the recipient a live stream is addressed to
    (chat.startStream requires both when streaming into a channel).
    """

    channel: ChannelId
    thread_ts: ThreadTs | None
    message_ts: MessageTs
    text: str
    user: UserId
    team: TeamId

    @property
    def sent_on(self) -> date:
        return datetime.fromtimestamp(float(self.message_ts), UTC).date()
