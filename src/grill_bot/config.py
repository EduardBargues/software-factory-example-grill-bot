from dataclasses import dataclass
from pathlib import Path

from grill_bot.models.git import CloneUrl
from grill_bot.models.slack import ChannelId


@dataclass(frozen=True)
class GrillConfig:
    default_channel: ChannelId
    workdir_base: Path
    hub_url: CloneUrl
    poll_interval_seconds: int
