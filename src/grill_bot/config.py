"""Runtime configuration for the grilling bot — read once from the environment at startup."""

from dataclasses import dataclass
from pathlib import Path

from grill_bot.models.git import CloneUrl
from grill_bot.models.slack import ChannelId


@dataclass(frozen=True)
class GrillConfig:
    """Bot runtime config: the fallback channel, the session workdir base, and the hub clone URL
    (the skills source, built from GRILL_HUB_REPO)."""

    default_channel: ChannelId
    workdir_base: Path
    hub_url: CloneUrl


DEFAULT_GRILL_REPOS = "EduardBargues/software-factory-example-grill-bot"


def parse_grill_repos(raw: str | None) -> list[str]:
    return [
        r.strip() for r in (DEFAULT_GRILL_REPOS if raw is None else raw).split(",") if r.strip()
    ]
