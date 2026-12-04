"""GitHub-language models — how the grilling refers to and holds a GitHub issue."""

from dataclasses import dataclass
from typing import NewType

# A GitHub repository as "owner/name", and an issue number. Distinct nominal types so a repo
# string or an issue number can't be passed where some other string/int is expected.
RepoName = NewType("RepoName", str)
IssueNumber = NewType("IssueNumber", int)

# Labels that drive the grilling lifecycle (home-repo ADR-0005): an escalation carries GRILL_LABEL
# until a session opens, when it is swapped for ACTIVE_LABEL. The swap is the re-open guard, since
# the poll only looks for GRILL_LABEL.
GRILL_LABEL = "agent:grill-with-docs"
ACTIVE_LABEL = "grilling:active"


@dataclass(frozen=True)
class IssueRef:
    """Locates the GitHub issue a thread is grilling: repo as 'owner/name', plus the number."""

    repo: RepoName
    number: IssueNumber


@dataclass(frozen=True)
class Issue:
    """The grilling's originating issue: its title and body."""

    title: str
    body: str
