"""Runtime configuration for the grilling bot — read once from the environment at startup."""

from dataclasses import dataclass
from pathlib import Path

from grill_bot.models.git import CloneUrl
from grill_bot.models.slack import ChannelId


@dataclass(frozen=True)
class GrillConfig:
    """Bot runtime config: the fallback channel, the session workdir base, and the hub clone URL
    (the skills source, read from `skills-lock.json` at startup)."""

    default_channel: ChannelId
    workdir_base: Path
    hub_url: CloneUrl
