"""Domain models — concepts that span vendors, composed from the adapter-language models.

The grilling domain proper: a `GrillingSession` ties a Slack thread, a GitHub issue, and a Claude
session together. Composes `models/{slack,github,claude}`; imports nothing else. See ADR-0001.
"""

from dataclasses import dataclass

from grill_bot.models.claude import ClaudeSession
from grill_bot.models.github import IssueRef
from grill_bot.models.slack import SlackThread


@dataclass(frozen=True)
class GrillingSession:
    """The link a grilling holds together: the Slack thread, the GitHub issue, and the Claude
    session that is grilling it. The session registry is a list of these."""

    slack_thread: SlackThread
    issue: IssueRef
    claude_session: ClaudeSession
