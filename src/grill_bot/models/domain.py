"""Domain models — concepts that span vendors, composed from the adapter-language models.

The grilling domain proper: a `GrillingSession` ties a Slack thread, a GitHub issue, and a Claude
session together. Composes `models/{slack,github,claude}`; imports nothing else. See ADR-0001.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import NewType

from grill_bot.models.claude import ClaudeSession
from grill_bot.models.github import IssueRef
from grill_bot.models.slack import SlackThread, UserId

REPO_CLONE_DIR = Path("repo")

DoorName = NewType("DoorName", str)
DesignText = NewType("DesignText", str)


@dataclass(frozen=True)
class ProposedDesign:
    door: DoorName
    design: DesignText


@dataclass(frozen=True)
class GrillingSession:
    """The link a grilling holds together: the Slack thread, the GitHub issue, the Claude session
    grilling it, and the on-disk working dir it runs in. The registry is a list of these.

    `claude_session` is None until the first mention in the thread kicks the grilling off — the
    opener only posts an invite and prepares the workdir; Claude starts when a human replies."""

    slack_thread: SlackThread
    issue: IssueRef
    claude_session: ClaudeSession | None
    workdir: Path
    proposed_design: ProposedDesign | None = None
    approvers: frozenset[UserId] = frozenset()
