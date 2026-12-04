"""Runtime configuration for the grilling bot — read once from the environment at startup."""

from dataclasses import dataclass
from pathlib import Path

from grill_bot.models.slack import ChannelId


@dataclass(frozen=True)
class GrillConfig:
    """Where the bot grills and where it keeps sessions: the fallback channel + the workdir base."""

    default_channel: ChannelId
    workdir_base: Path
