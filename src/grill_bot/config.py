"""Runtime configuration for the grilling bot — read once from the environment at startup."""

import re
from dataclasses import dataclass
from pathlib import Path

from grill_bot.models.git import CloneUrl
from grill_bot.models.github import RepoName
from grill_bot.models.slack import ChannelId, UserId


@dataclass(frozen=True)
class GrillConfig:
    """Bot runtime config: the fallback channel, the session workdir base, and the hub clone URL
    (the skills source, built from GRILL_HUB_REPO)."""

    default_channel: ChannelId
    workdir_base: Path
    hub_url: CloneUrl
    approvers: frozenset[UserId] = frozenset()


_SLACK_USER_ID_RE = re.compile(r"[UW][A-Z0-9_]+")

DEFAULT_GRILL_REPOS = "EduardBargues/software-factory-example-grill-bot"
DEFAULT_GRILL_HUB_REPO = "EduardBargues/software-factory-example-home-repo"


def _require_owner_repo(value: str, variable: str) -> None:
    owner, sep, repo = value.partition("/")
    if not sep or not owner or not repo or "/" in repo:
        raise ValueError(f"{variable} must be owner/repo, got: {value!r}")


def parse_grill_repos(raw: str | None) -> list[RepoName]:
    text = DEFAULT_GRILL_REPOS if raw is None else raw
    repos = [r.strip() for r in text.split(",") if r.strip()]
    if not repos:
        raise ValueError("GRILL_REPOS must list at least one repo")
    for repo in repos:
        _require_owner_repo(repo, "GRILL_REPOS")
    return [RepoName(r) for r in repos]


def parse_hub_repo(raw: str | None) -> CloneUrl:
    text = DEFAULT_GRILL_HUB_REPO if raw is None else raw
    _require_owner_repo(text, "GRILL_HUB_REPO")
    return CloneUrl(f"https://github.com/{text}.git")


def parse_approvers(raw: str | None) -> frozenset[UserId]:
    user_ids = [user_id.strip() for user_id in (raw or "").split(",") if user_id.strip()]
    for user_id in user_ids:
        if not _SLACK_USER_ID_RE.fullmatch(user_id):
            raise ValueError(f"GRILL_APPROVERS must list Slack user ids (U...), got: {user_id!r}")
    return frozenset(UserId(user_id) for user_id in user_ids)
